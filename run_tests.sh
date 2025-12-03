#!/usr/bin/env bash
set -euo pipefail

# Sobe serviços necessários (rebuild)
docker-compose up -d --build

# Pequena espera para estabilizar
sleep 2

# Executa os cenários de teste (script existente)
./tests/run_scenarios.sh

# Gera o resumo dos resultados
python ./tests/compare_results.py

echo "Testes concluídos. Resumo em: ./tests/results_summary.csv"
