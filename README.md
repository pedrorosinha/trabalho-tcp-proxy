# Proxy TCP — Resumo rápido

## O que é

- Um proxy TCP assíncrono que intercepta conexões entre cliente e servidor.
- Monitora métricas (RTT, RTTVAR, retransmissões, cwnd quando disponíveis, throughput).
- Aplica políticas simples: pacing (limite de taxa), delayed-forward (simula delayed ACK), ajuste heurístico de buffers.
- Registra métricas em JSON (metrics.log) e CSV (metrics.csv). Oferece endpoint HTTP de métricas (/metrics).

## Componentes

- `proxy/`: código fonte do proxy (`proxy.py`, módulos).
- `proxy/examples/`: exemplos (echo server, echo client, script de plot).
- `docker-compose.yml`: levanta proxy, upstream (echo server), client opcional, plotter e testes.
- `tests/`: scripts de execução automática de cenários e agregação de resultados.

## Como rodar com Docker (rápido)

1. Build e subir serviços:

   ```bash
   docker-compose up --build
   ```

## Testar o fluxo

- Rodar client de teste:

  ```bash
  docker-compose run --rm client
  ```

- Acessar métricas ativas (JSON):

  ```bash
  curl http://localhost:15001/metrics
  ```

- Arquivos no host (quando `./proxy` montado):
  - `./proxy/metrics.log`  (linhas JSON periódicas)
  - `./proxy/metrics.csv`  (linhas CSV para análise)
  - `./proxy/plots/*`      (gráficos gerados pelo plotter)

## Testes automatizados (cenários TC)

- Scripts em `tests/` executam cenários controlados usando `tc` no container `upstream`:
  - rtt0: RTT baixo, sem perda
  - rtt50_loss1: 50 ms atraso, 1% perda
  - rtt100_loss2: 100 ms atraso, 2% perda
  - bw5mbit: limitação de banda 5 Mbps

- Modos testados:
  1) Conexão TCP direta (cliente -> upstream)
  2) Via proxy sem otimização (pacing/desativado)
  3) Via proxy com otimização (pacing + delayed ACK adaptativo)

- Comando único (a partir da raiz do projeto) — executa tudo: sobe containers, roda cenários e gera resumo:

  ```bash
  # tornar executável (uma vez)
  chmod +x ./run_tests.sh

  # rodar todos os testes (Linux / macOS / WSL)
  ./run_tests.sh
  ```

- Resultado:
  - Saída detalhada por cenário em `tests/results/<cenario>/`
  - Resumo agregado em `tests/results_summary.csv`

## Testes no Windows (rápido)

- Recomendado: usar WSL2 (Windows Subsystem for Linux) ou Git Bash para executar os scripts de teste.
- Opções:
  1) Usando WSL (recomendado):
     - Abra PowerShell, na raiz do projeto rode:

       ```powershell
       wsl bash -lc "cd $(wslpath 'C:\Users\pedro\OneDrive\Documentos\trabalho-tcp') && ./run_tests.sh"
       ```

     - Alternativamente use o helper PowerShell:

       ```powershell
       .\run_tests.ps1
       ```

       (o script detecta WSL e chama ./run_tests.sh dentro do WSL)
  2) Usando Git Bash / terminal com suporte a bash:
     - Na raiz do projeto execute:

       ```bash
       ./run_tests.sh
       ```

- Observação: os testes usam `tc` dentro do container upstream; portanto execute em ambiente Docker com NET_ADMIN (Docker Desktop + WSL2 recomendado).

## Gerar gráficos (local)

- Requisitos: Python com pandas e matplotlib instalados.
- Comandos (no diretório do projeto):
  - Windows:

    ```bash
    python .\proxy\examples\plot_metrics.py --csv .\proxy\metrics.csv --log .\proxy\metrics.log --outdir .\proxy\plots --show
    ```

  - Linux/macOS:

    ```bash
    python proxy/examples/plot_metrics.py --csv proxy/metrics.csv --log proxy/metrics.log --outdir proxy/plots --show
    ```

## Variáveis de configuração importantes

- `PROXY_LISTEN_HOST`, `PROXY_LISTEN_PORT` (onde o proxy escuta)
- `PROXY_UPSTREAM_HOST`, `PROXY_UPSTREAM_PORT` (upstream)
- `PROXY_RATE_LIMIT_BPS` (pacing, bytes/s; 0 = sem limite)
- `PROXY_DELAY_MS` (atraso fixo em ms; usado se `ENABLE_DELAYED_ACK_ADAPTIVE=0`)
- `PROXY_METRICS_INTERVAL` (segundos entre logs)
- `PROXY_METRICS_LOG` / `PROXY_METRICS_CSV` (caminhos dos arquivos de métricas)
- `METRICS_HTTP_PORT` (porta do endpoint /metrics)
- `ENABLE_DELAYED_ACK_ADAPTIVE`, `ENABLE_PACING`, `ENABLE_ADAPT_SOCKBUF` (0/1)

## Observações e limitações

- O "delayed ACK adaptativo" é simulado atrasando o encaminhamento no espaço do usuário — não altera ACKs TCP reais.
- Leitura de campos como cwnd e retransmissões depende do suporte tcp_info do kernel; em containers esses campos podem faltar.
- Para análises aprofundadas (retransmissões por pacote), capture pcap (tcpdump) ou use ferramentas com acesso a estatísticas do kernel.
