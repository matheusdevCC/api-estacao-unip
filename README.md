# API Python - Estacao Meteorologica UNIP

Este backend Flask e **complementar** ao site Netlify e ao firmware ESP32. Sem banco de dados. Consulta somente os feeds publicos `temperatura`, `umidade` e `luminosidade` da conta `mborgess1` no Adafruit IO. Nao armazena sua chave Adafruit.

## Rodar no Windows (PowerShell)

```powershell
cd api_estacao_unip
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Abra `http://127.0.0.1:5000/api/health` e `http://127.0.0.1:5000/api/leituras`.

## Endpoints

- `/api/health`: API em execucao (nao valida sensores)
- `/api/leituras`: ultima leitura valida por sensor
- `/api/historico/temperatura?limite=30`: ate 100 amostras validas, com data/hora
- `/api/estatisticas/temperatura?limite=30`: media, minima, maxima e rejeitados
- Substitua `temperatura` por `umidade` ou `luminosidade` nos dois ultimos.

Validacao: temperatura -40 a 80 C; umidade 0 a 100%; luminosidade exclusivamente 0 ou 1. Os intervalos sao regras simplificadas de validacao, nao provas de calibracao. MQ-135 nao e apresentado como leitura real.

Cache em memoria por 30 segundos evita repetidas consultas a API publica, sem afetar os envios MQTT. A API **nao atende ao requisito de atualizacao em ate 5 segundos**; isso exigiria rever o fluxo de transmissoes, limites do Adafruit e atualizacao do dashboard.

## Publicar opcionalmente no Render

1. Crie repositorio GitHub publico ou privado e envie esta pasta (sem credenciais).
2. No Render: New > Web Service, conecte o repositorio.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app`
5. Teste `https://SEU-SERVICO.onrender.com/api/leituras`.

Servico gratuito do Render pode hibernar na inatividade, portanto nao garante disponibilidade imediata nem baixa latencia. **Nao precisa mudar o Netlify** para demonstrar a API separadamente.

## Observacoes

- Publicar um feed torna suas leituras acessiveis a qualquer pessoa.
- Nao inclua chave MQTT ou senha do Wi-Fi no repositorio.
- Os campos `data_hora` sao horarios registrados pelo Adafruit, em UTC.
- A rota `/api/leituras` devolve o ultimo dado consultado, mesmo que antigo; utilize `data_hora` para avaliar atualizacao.
