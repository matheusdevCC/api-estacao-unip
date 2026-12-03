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
            dados = obter_feed(nome, 1)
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
