import os
import argparse
import json
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt


def read_csv(path):
    try:
        df = pd.read_csv(path)
        return df
    except Exception:
        return pd.DataFrame()


def read_metrics_log(path):
    out = []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    out.append(obj)
                except Exception:
                    # linha não JSON: ignorar
                    continue
    except Exception:
        pass
    return pd.DataFrame(out)


def ensure_outdir(path):
    os.makedirs(path, exist_ok=True)
    return path


def plot_throughput(df_csv, outdir, show):
    if df_csv.empty:
        print("CSV vazio: sem dados de throughput.")
        return
    # escolher eixo X de maneira segura
    if "elapsed_s" in df_csv.columns and not df_csv["elapsed_s"].dropna().empty:
        x = df_csv["elapsed_s"]
    else:
        x = df_csv.index
    # escolher Y de maneira segura
    if (
        "throughput_bps" in df_csv.columns
        and not df_csv["throughput_bps"].dropna().empty
    ):
        y = df_csv["throughput_bps"]
    else:
        print("Coluna 'throughput_bps' ausente ou vazia no CSV.")
        return

    plt.figure()
    plt.plot(x, y, marker="o")
    plt.xlabel("elapsed_s")
    plt.ylabel("throughput_bps")
    plt.title("Throughput (bytes/s)")
    plt.grid(True)
    fp = os.path.join(outdir, "throughput.png")
    plt.savefig(fp)
    print("Salvo:", fp)
    if show:
        plt.show()
    plt.close()


def plot_rtt(df_log, outdir, show):
    if df_log.empty:
        print("metrics.log vazio: sem dados de RTT.")
        return
    # procurar colunas com "rtt" em nome (ex: "rtt_ms", "client_rtt_ms", "upstream_rtt_ms")
    rtt_cols = [c for c in df_log.columns if "rtt" in c]
    if not rtt_cols:
        print("Nenhuma coluna RTT encontrada em metrics.log.")
        return

    # escolher eixo X de maneira segura
    if "elapsed_s" in df_log.columns and not df_log["elapsed_s"].dropna().empty:
        x = df_log["elapsed_s"]
    else:
        x = df_log.index

    plt.figure()
    for c in rtt_cols:
        series = pd.to_numeric(df_log[c], errors="coerce")
        if series.dropna().empty:
            continue
        plt.plot(x, series, marker=".", label=c)
    plt.xlabel("elapsed_s")
    plt.ylabel("rtt (ms)")
    plt.title("RTT (ms) ao longo do tempo")
    plt.legend()
    plt.grid(True)
    fp = os.path.join(outdir, "rtt.png")
    plt.savefig(fp)
    print("Salvo:", fp)
    if show:
        plt.show()
    plt.close()


def plot_cwnd(df_log, outdir, show):
    if df_log.empty:
        print("metrics.log vazio: sem dados de cwnd.")
        return
    cw_cols = [c for c in df_log.columns if "cwnd" in c or "snd_cwnd" in c]
    if not cw_cols:
        # tentar chave direta
        cw_cols = [c for c in df_log.columns if c.endswith("_snd_cwnd") or "cwnd" in c]
    if not cw_cols:
        print("Nenhuma coluna cwnd encontrada em metrics.log.")
        return

    # escolher eixo X de maneira segura
    if "elapsed_s" in df_log.columns and not df_log["elapsed_s"].dropna().empty:
        x = df_log["elapsed_s"]
    else:
        x = df_log.index

    plt.figure()
    any_plotted = False
    for c in cw_cols:
        series = pd.to_numeric(df_log[c], errors="coerce")
        if series.dropna().empty:
            continue
        plt.plot(x, series, marker=".", label=c)
        any_plotted = True
    if not any_plotted:
        print("Colunas cwnd presentes, mas sem valores numéricos úteis.")
        return
    plt.xlabel("elapsed_s")
    plt.ylabel("cwnd (segments/bytes)")
    plt.title("Congestion Window (cwnd) ao longo do tempo")
    plt.legend()
    plt.grid(True)
    fp = os.path.join(outdir, "cwnd.png")
    plt.savefig(fp)
    print("Salvo:", fp)
    if show:
        plt.show()
    plt.close()


def main():
    p = argparse.ArgumentParser(description="Plot de métricas do proxy")
    p.add_argument(
        "--csv",
        default="metrics.csv",
        help="Caminho para metrics.csv (padrão: metrics.csv)",
    )
    p.add_argument(
        "--log",
        default="metrics.log",
        help="Caminho para metrics.log (padrão: metrics.log)",
    )
    p.add_argument(
        "--outdir",
        default="../plots",
        help="Diretório de saída para PNGs (padrão: ../plots)",
    )
    p.add_argument("--show", action="store_true", help="Mostrar gráficos na tela")
    args = p.parse_args()

    csv_path = Path(args.csv)
    log_path = Path(args.log)
    outdir = ensure_outdir(
        os.path.abspath(os.path.join(os.path.dirname(csv_path), args.outdir))
    )

    df_csv = read_csv(csv_path) if csv_path.exists() else pd.DataFrame()
    df_log = read_metrics_log(log_path) if log_path.exists() else pd.DataFrame()

    # normalizar: garantir elapsed_s na df_log se constar em entradas JSON
    if "elapsed_s" not in df_log.columns and "elapsed" in df_log.columns:
        df_log = df_log.rename(columns={"elapsed": "elapsed_s"})
    # converter timestamp do CSV para elapsed se necessário (já tem elapsed_s)
    plot_throughput(df_csv, outdir, args.show)
    plot_rtt(df_log, outdir, args.show)
    plot_cwnd(df_log, outdir, args.show)
    print("Concluído. Arquivos em:", outdir)


if __name__ == "__main__":
    main()
