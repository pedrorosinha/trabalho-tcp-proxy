#!/usr/bin/env bash
set -euo pipefail
# Script de testes automatizados (executar a partir da raiz do projeto)
# Requisitos: docker-compose, bash. Rodar em Linux/macOS. Containers precisam de cap_add NET_ADMIN (já no docker-compose).

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RESULTS_DIR="$ROOT/tests/results"
TMP_OVERRIDE="$ROOT/docker-compose.test.override.yml"

mkdir -p "$RESULTS_DIR"

# cenários: nome|delay_ms|loss_percent|rate (eg "5mbit" or empty)
SCENARIOS=(
  "rtt0|0|0|"
  "rtt50_loss1|50|1|"
  "rtt100_loss2|100|2|"
  "bw5mbit|0|0|5mbit"
)

# aplica tc no container 'upstream'
apply_tc() {
  local delay_ms=$1
  local loss_pct=$2
  local rate=$3
  echo "Aplicando tc -> delay=${delay_ms}ms loss=${loss_pct}% rate=${rate:-none}"
  # limpar qdisc antes
  docker-compose exec -T upstream sh -c "tc qdisc del dev eth0 root 2>/dev/null || true"
  # se houver rate, adiciona tbf como root e netem como child; se não, apenas netem
  if [ -n "$rate" ]; then
    docker-compose exec -T upstream sh -c "tc qdisc add dev eth0 root handle 1: tbf rate $rate burst 32kbit limit 30000 || true"
    if [ "$delay_ms" -ne 0 ] || [ "$loss_pct" -ne 0 ]; then
      docker-compose exec -T upstream sh -c "tc qdisc add dev eth0 parent 1:1 handle 10: netem delay ${delay_ms}ms loss ${loss_pct}% || true"
    fi
  else
    if [ "$delay_ms" -ne 0 ] || [ "$loss_pct" -ne 0 ]; then
      docker-compose exec -T upstream sh -c "tc qdisc add dev eth0 root netem delay ${delay_ms}ms loss ${loss_pct}% || true"
    fi
  fi
}

clear_tc() {
  echo "Removendo tc no upstream"
  docker-compose exec -T upstream sh -c "tc qdisc del dev eth0 root 2>/dev/null || true"
}

# cria override temporário para reiniciar proxy com flags diferentes
create_override() {
  local pacing=$1
  local delayed=$2
  cat > "$TMP_OVERRIDE" <<EOF
version: '3.8'
services:
  proxy:
    environment:
      ENABLE_PACING: "${pacing}"
      ENABLE_DELAYED_ACK_ADAPTIVE: "${delayed}"
EOF
}

cleanup_override() {
  rm -f "$TMP_OVERRIDE"
  # recria proxy com configurações originais
  docker-compose -f docker-compose.yml up -d --no-deps --force-recreate proxy
}

# executa client e salva saída
run_client_direct() {
  local out=$1
  echo "Executando cliente (direto -> upstream)"
  docker-compose run --rm -e PROXY_HOST=upstream -e PROXY_PORT=16000 client > "$out" 2>&1 || true
}

run_client_via_proxy() {
  local out=$1
  echo "Executando cliente (via proxy)"
  docker-compose run --rm client > "$out" 2>&1 || true
}

timestamp() { date +%s.%N; }

# loop de cenários e modos
for sc in "${SCENARIOS[@]}"; do
  IFS='|' read -r name delay loss rate <<< "$sc"
  scenedir="$RESULTS_DIR/$name"
  mkdir -p "$scenedir"
  echo "=== CENÁRIO: $name ==="

  apply_tc "$delay" "$loss" "$rate"

  # 1) conexão direta
  out="$scenedir/direct.txt"
  run_client_direct "$out"
  cp -f proxy/metrics.log "$scenedir/metrics_direct.log" 2>/dev/null || true
  cp -f proxy/metrics.csv "$scenedir/metrics_direct.csv" 2>/dev/null || true

  # 2) via proxy sem otimização (desliga pacing + delayed ack adaptativo)
  create_override "0" "0"
  docker-compose -f docker-compose.yml -f "$TMP_OVERRIDE" up -d --no-deps --force-recreate proxy
  sleep 1
  out="$scenedir/proxy_noopt.txt"
  run_client_via_proxy "$out"
  cp -f proxy/metrics.log "$scenedir/metrics_proxy_noopt.log" 2>/dev/null || true
  cp -f proxy/metrics.csv "$scenedir/metrics_proxy_noopt.csv" 2>/dev/null || true

  # 3) via proxy com otimização (lamp: pacing + delayed ack adaptativo ON)
  create_override "1" "1"
  docker-compose -f docker-compose.yml -f "$TMP_OVERRIDE" up -d --no-deps --force-recreate proxy
  sleep 1
  out="$scenedir/proxy_opt.txt"
  run_client_via_proxy "$out"
  cp -f proxy/metrics.log "$scenedir/metrics_proxy_opt.log" 2>/dev/null || true
  cp -f proxy/metrics.csv "$scenedir/metrics_proxy_opt.csv" 2>/dev/null || true

  # limpar override entre iterações
  cleanup_override

  clear_tc
  echo "Resultados salvos em: $scenedir"
done

echo "Testes concluídos. Ver diretório: $RESULTS_DIR"
