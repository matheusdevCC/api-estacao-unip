"""API complementar da Estacao Meteorologica UNIP.

Consulta feeds PUBLICOS do Adafruit IO. Nao recebe MQTT diretamente,
nao substitui o broker e nao persiste dados em banco relacional.
"""
import math
import os
import threading
import time
from datetime import datetime, timezone
from statistics import mean

import requests
import psycopg
from flask import Flask, jsonify, request

app = Flask(__name__)

USUARIO = os.environ.get('AIO_USUARIO', 'mborgess1')
BASE_URL = 'https://io.adafruit.com/api/v2/{}/feeds'.format(USUARIO)
INTERVALO_CACHE = max(15, int(os.environ.get('CACHE_SEGUNDOS', '30')))
FEEDS = {
    'temperatura': {'min': -40, 'max': 80, 'unidade': 'C'},
    'umidade': {'min': 0, 'max': 100, 'unidade': '%'},
    'luminosidade': {'min': 0, 'max': 1, 'unidade': 'digital'},
}
_cache = {}
_lock = threading.Lock()

DATABASE_URL = os.environ.get('DATABASE_URL', '')
_db_last_error = None
_db_last_ok = None
_db_lock = threading.Lock()




SCHEMA = """
CREATE TABLE IF NOT EXISTS estacao (
    id_estacao INTEGER PRIMARY KEY,
    nome TEXT NOT NULL,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION
);
CREATE TABLE IF NOT EXISTS leitura (
    id_leitura BIGSERIAL PRIMARY KEY,
    id_estacao INTEGER NOT NULL REFERENCES estacao(id_estacao),
    feed TEXT NOT NULL CHECK (feed IN ('temperatura', 'umidade', 'luminosidade')),
    origem_id TEXT NOT NULL,
    valor DOUBLE PRECISION NOT NULL,
    data_hora TIMESTAMPTZ NOT NULL,
    UNIQUE (feed, origem_id)
);
CREATE INDEX IF NOT EXISTS idx_leitura_data ON leitura (data_hora DESC);
"""


def gravar_no_banco(nome, itens):
    """Persiste dados autenticos do Adafruit; nunca cria valores simulados."""
    global _db_last_error, _db_last_ok
    if not DATABASE_URL or not itens:
        return
    registros = []
    for item in itens:
        registro_id = item.get('id')
        dt = item.get('created_at')
        valor = validar(nome, item.get('value'))
        if not registro_id or not dt or valor is None:
            continue
        registros.append((nome, str(registro_id), valor, dt))
    if not registros:
        return
    try:
        # Ligacao efemera: adequada ao baixo trafego da demonstracao.
        with _db_lock:
            with psycopg.connect(DATABASE_URL, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    for instrucao in SCHEMA.split(";"):
                        if instrucao.strip():
                            cur.execute(instrucao)
                    cur.execute("""INSERT INTO estacao (id_estacao, nome)
                        VALUES (1, 'Estacao Meteorologica UNIP - Marques de Sao Vicente')
                        ON CONFLICT (id_estacao) DO NOTHING""")
                    cur.executemany("""INSERT INTO leitura
                        (id_estacao, feed, origem_id, valor, data_hora)
                        VALUES (1, %s, %s, %s, %s)
                        ON CONFLICT (feed, origem_id) DO NOTHING""", registros)
        _db_last_ok = datetime.now(timezone.utc).isoformat()
        _db_last_error = None
    except Exception as exc:
        _db_last_error = type(exc).__name__
        app.logger.warning('Banco indisponivel: %s', _db_last_error)


@app.get('/api/banco/status')
def banco_status():
    if not DATABASE_URL:
        return jsonify({'status': 'nao_configurado', 'instrucoes': 'Definir DATABASE_URL no Render'}), 503
    try:
        with psycopg.connect(DATABASE_URL, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT 1')
                cur.fetchone()
                cur.execute("SELECT to_regclass('public.leitura')")
                existe = cur.fetchone()[0] is not None
                total = 0
                if existe:
                    cur.execute('SELECT COUNT(*) FROM leitura')
                    total = cur.fetchone()[0]
        return jsonify({'status': 'online', 'tabelas_criadas': existe,
                        'registros': total, 'ultima_gravacao_utc': _db_last_ok,
                        'ultimo_erro': _db_last_error})
    except Exception as exc:
        return jsonify({'status': 'indisponivel', 'tipo_erro': type(exc).__name__}), 503


@app.get('/api/banco/leituras')
def banco_leituras():
    if not DATABASE_URL:
        return jsonify({'erro': 'Banco nao configurado'}), 503
    try:
        with psycopg.connect(DATABASE_URL, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute("""SELECT feed, valor, data_hora
                    FROM leitura ORDER BY data_hora DESC LIMIT 30""")
                linhas = cur.fetchall()
        return jsonify({'total': len(linhas), 'leituras': [
            {'sensor': n, 'valor': v, 'data_hora': dt.isoformat()}
            for n, v, dt in linhas]})
    except Exception as exc:
        return jsonify({'erro': 'Banco ainda sem tabelas ou indisponivel',
                        'tipo': type(exc).__name__}), 503

def validar(nome, valor):
    """Retorna float finito ou rejeita valores nao numericos/fora da faixa."""
    if nome not in FEEDS:
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    faixa = FEEDS[nome]
    if not math.isfinite(numero) or not faixa['min'] <= numero <= faixa['max']:
        return None
    if nome == 'luminosidade' and numero not in (0, 1):
        return None
    return numero


def obter_feed(nome, limite=30):
    """Busca historico com cache, evitando excesso de chamadas ao Adafruit."""
    chave = (nome, limite)
    agora = time.monotonic()
    with _lock:
        salvo = _cache.get(chave)
        if salvo and agora - salvo['quando'] < INTERVALO_CACHE:
            return salvo['dados']

    resposta = requests.get(
        '{}/{}/data'.format(BASE_URL, nome),
        params={'limit': limite}, timeout=8,
        headers={'User-Agent': 'Estacao-UNIP-API/1.0'},
    )
    resposta.raise_for_status()
    bruto = resposta.json()
    if not isinstance(bruto, list):
        raise ValueError('Formato inesperado da API Adafruit')
    validos = []
    rejeitados = 0
    for item in bruto:
        if not isinstance(item, dict):
            rejeitados += 1
            continue
        valor = validar(nome, item.get('value'))
        if valor is None:
            rejeitados += 1
            continue
        validos.append({'valor': int(valor) if nome == 'luminosidade' else valor,
                        'data_hora': item.get('created_at')})
    gravar_no_banco(nome, bruto)
    dados = {'leituras': validos, 'rejeitados': rejeitados}
    with _lock:
        _cache[chave] = {'quando': time.monotonic(), 'dados': dados}
    return dados


def resposta_erro(erro):
    if isinstance(erro, requests.HTTPError) and erro.response is not None:
        status = erro.response.status_code
        if status in (401, 403, 404):
            return jsonify({'erro': 'Feed indisponivel ou privado no Adafruit IO'}), 502
        if status == 429:
            return jsonify({'erro': 'Limite de requisicoes do Adafruit IO atingido'}), 503
    return jsonify({'erro': 'Nao foi possivel consultar o Adafruit IO'}), 503


@app.get('/')
def inicio():
    return jsonify({'projeto': 'Estacao Meteorologica Inteligente - UNIP',
                    'descricao': 'API de leitura e validacao; fonte Adafruit IO publico',
                    'rotas': ['/api/health', '/api/leituras', '/api/historico/temperatura',
                              '/api/estatisticas/temperatura']})


@app.get('/api/health')
def health():
    return jsonify({'status': 'online', 'fonte': 'Adafruit IO',
                    'horario_utc': datetime.now(timezone.utc).isoformat(),
                    'observacao': 'Saude da API, nao prova conexao com o sensor'})


@app.get('/api/leituras')
def leituras():
    resultado = {}
    for nome in FEEDS:
        try:
            dados = obter_feed(nome, 30 if DATABASE_URL else 1)
            resultado[nome] = {
                'valor': dados['leituras'][0]['valor'] if dados['leituras'] else None,
                'data_hora': dados['leituras'][0]['data_hora'] if dados['leituras'] else None,
                'unidade': FEEDS[nome]['unidade'],
                'rejeitados': dados['rejeitados'],
            }
        except (requests.RequestException, ValueError) as erro:
            return resposta_erro(erro)
    resultado['mq-135'] = {'valor': None, 'status': 'Leitura real nao validada'}
    return jsonify({'fonte': 'Adafruit IO (feeds publicos)',
                    'cache_segundos': INTERVALO_CACHE, 'sensores': resultado})


@app.get('/api/historico/<nome>')
def historico(nome):
    if nome not in FEEDS:
        return jsonify({'erro': 'Sensor desconhecido'}), 404
    try:
        limite = int(request.args.get('limite', 30))
    except ValueError:
        return jsonify({'erro': 'Limite invalido'}), 400
    if not 1 <= limite <= 100:
        return jsonify({'erro': 'Informe limite entre 1 e 100'}), 400
    try:
        dados = obter_feed(nome, limite)
    except (requests.RequestException, ValueError) as erro:
        return resposta_erro(erro)
    return jsonify({'sensor': nome, 'unidade': FEEDS[nome]['unidade'], **dados})


@app.get('/api/estatisticas/<nome>')
def estatisticas(nome):
    if nome not in FEEDS:
        return jsonify({'erro': 'Sensor desconhecido'}), 404
    try:
        limite = int(request.args.get('limite', 30))
    except ValueError:
        return jsonify({'erro': 'Limite invalido'}), 400
    if not 1 <= limite <= 100:
        return jsonify({'erro': 'Informe limite entre 1 e 100'}), 400
    try:
        dados = obter_feed(nome, limite)
    except (requests.RequestException, ValueError) as erro:
        return resposta_erro(erro)
    valores = [leitura['valor'] for leitura in dados['leituras']]
    return jsonify({'sensor': nome, 'total_validos': len(valores),
                    'rejeitados': dados['rejeitados'],
                    'media': round(mean(valores), 2) if valores else None,
                    'minimo': min(valores) if valores else None,
                    'maximo': max(valores) if valores else None,
                    'unidade': FEEDS[nome]['unidade']})


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
