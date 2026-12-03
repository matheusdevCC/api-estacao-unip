# API UNIP com PostgreSQL — Implantacao

## Como publicar sem criar outro web service

1. No GitHub, abra `matheusdevCC/api-estacao-unip`.
2. Substitua os arquivos da raiz pelos arquivos deste ZIP (`app.py`, `requirements.txt`, `render.yaml`, `schema.sql`, etc.).
3. Commit na branch `main`.
4. No Render > Blueprints, abra o Blueprint existente e sincronize com a ultima versao do `render.yaml`. Antes de aprovar confira que **api-estacao-unip continua no plano free** e **banco-estacao-unip no plano free**.
5. Acesse `https://api-estacao-unip.onrender.com/api/leituras` uma vez para iniciar captura de registros recentes.
6. Confirme `https://api-estacao-unip.onrender.com/api/banco/status` e `https://api-estacao-unip.onrender.com/api/banco/leituras`.

## Funcionamento

O codigo preserva `/api/leituras`, `/api/historico/<sensor>` e `/api/estatisticas/<sensor>`.
Quando estas rotas consultam o Adafruit IO, elas salvam os registros validos no PostgreSQL, ignorando duplicatas por ID de leitura.
Nao inventa registros nem grava MQ-135 simulado.
A captura depende de chamadas a API: sem visitas ou job agendado, nao ha coleta continua.
Nao altera frontend nem firmware.
Na primeira gravacao a API cria as tabelas e a estacao.
Se a conexao PostgreSQL falhar, a consulta a Adafruit continua funcionando.

## Limites

Banco gratuito Render: 1 GB, expira em 30 dias, sem backup automatico.
O `/api/banco/status` e `/api/banco/leituras` sao publicos para demonstracao; nao armazenar dados pessoais.
