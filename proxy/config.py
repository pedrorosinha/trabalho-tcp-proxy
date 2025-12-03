import os

# Configurações via variáveis de ambiente
LISTEN_HOST = os.getenv("PROXY_LISTEN_HOST", "0.0.0.0")
LISTEN_PORT = int(os.getenv("PROXY_LISTEN_PORT", "15000"))
UPSTREAM_HOST = os.getenv("PROXY_UPSTREAM_HOST", "upstream")
UPSTREAM_PORT = int(os.getenv("PROXY_UPSTREAM_PORT", "16000"))
RATE_LIMIT_BPS = int(os.getenv("PROXY_RATE_LIMIT_BPS", "0"))  # 0 = sem limite
DELAY_MS = int(os.getenv("PROXY_DELAY_MS", "0"))  # atraso inicial (ms)
METRICS_INTERVAL = float(os.getenv("PROXY_METRICS_INTERVAL", "1.0"))
METRICS_LOG = os.getenv("PROXY_METRICS_LOG", "metrics.log")
# novo: arquivo CSV para métricas resumidas
METRICS_CSV = os.getenv("PROXY_METRICS_CSV", "/app/proxy/metrics.csv")

# Flags de políticas
ENABLE_DELAYED_ACK_ADAPTIVE = os.getenv("ENABLE_DELAYED_ACK_ADAPTIVE", "1") == "1"
ENABLE_PACING = os.getenv("ENABLE_PACING", "1") == "1"
ENABLE_ADAPT_SOCKBUF = os.getenv("ENABLE_ADAPT_SOCKBUF", "1") == "1"
METRICS_HTTP_PORT = int(os.getenv("METRICS_HTTP_PORT", "15001"))
