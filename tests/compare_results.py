import os
import json
import csv
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "tests" / "results"
OUT = ROOT / "tests" / "results_summary.csv"

# garantir que o diretório de resultados existe (evita FileNotFoundError no Windows)
RESULTS.mkdir(parents=True, exist_ok=True)


def read_csv_metrics(path):
    try:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            return rows
    except Exception:
        return []


def read_log_rtts(path):
    rtts = []
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                try:
                    obj = json.loads(line)
                    # procurar campos rtt (client_rtt_ms / rtt_ms / upstream_rtt_ms)
                    for k in ("client_rtt_ms", "rtt_ms", "upstream_rtt_ms"):
                        if k in obj:
                            rtts.append(float(obj[k]))
                            break
                except Exception:
                    continue
    except Exception:
        pass
    return rtts


rows_out = []

# se não houver subpastas em RESULTS, avisar e criar CSV com header vazio
scenarios = sorted([p for p in RESULTS.iterdir() if p.is_dir()])
if not scenarios:
    print(
        "Aviso: diretório tests/results existe mas não contém cenários. Nenhum dado para agregar."
    )
for scen in scenarios:
    for mode in ("direct", "proxy_noopt", "proxy_opt"):
        csv_path = scen / f"metrics_{mode}.csv"
        log_path = scen / f"metrics_{mode}.log"
        # fallback: some runs may use different filenames
        if not csv_path.exists():
            csv_path = scen / f"metrics_{mode}.csv"
        if csv_path.exists():
            csv_rows = read_csv_metrics(csv_path)
            throughputs = [
                float(r.get("throughput_bps", 0))
                for r in csv_rows
                if r.get("throughput_bps")
            ]
            avg_thr = mean(throughputs) if throughputs else None
        else:
            avg_thr = None
        rtts = read_log_rtts(log_path) if log_path.exists() else []
        avg_rtt = mean(rtts) if rtts else None
        rows_out.append(
            {
                "scenario": scen.name,
                "mode": mode,
                "avg_throughput_bps": round(avg_thr, 2) if avg_thr is not None else "",
                "avg_rtt_ms": round(avg_rtt, 3) if avg_rtt is not None else "",
            }
        )

# gravar resumo (mesmo que rows_out esteja vazio, escreve header)
with open(OUT, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(
        f, fieldnames=["scenario", "mode", "avg_throughput_bps", "avg_rtt_ms"]
    )
    writer.writeheader()
    for r in rows_out:
        writer.writerow(r)

print("Resumo gravado em:", OUT)
