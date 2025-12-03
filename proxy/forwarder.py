import asyncio
import time
import json
import os
import csv
from collections import deque

from config import RATE_LIMIT_BPS, DELAY_MS, METRICS_INTERVAL, METRICS_LOG, METRICS_CSV, ENABLE_PACING, ENABLE_ADAPT_SOCKBUF, ENABLE_DELAYED_ACK_ADAPTIVE
from pacing import TokenBucket
from tcpinfo import read_tcp_info, adjust_sock_buffers

# registro global de conexões ativas (usado pelo servidor HTTP de métricas)
active_conns = {}

async def forward(reader, writer, name, metrics, policy):
    """Encaminha dados entre sockets com políticas (delay, pacing, buffer adaptativo)."""
    sbuf = deque()
    tb = TokenBucket(policy.get("rate", 0))
    delay = policy.get("delay_ms", 0) / 1000.0
    adaptive_buf = policy.get("adaptive_buf", True)
    last_report = time.time()
    while True:
        try:
            data = await reader.read(policy.get("bufsize", 16384))
        except Exception:
            break
        if not data:
            break
        metrics['bytes'] += len(data)
        if delay > 0:
            sbuf.append(data)
            await asyncio.sleep(delay)
            send_chunk = sbuf.popleft()
        else:
            send_chunk = data

        sent = 0
        while sent < len(send_chunk):
            allowed = tb.consume(len(send_chunk) - sent)
            if allowed <= 0:
                await asyncio.sleep(0.01)
                continue
            writer.write(send_chunk[sent:sent+allowed])
            try:
                await writer.drain()
            except Exception:
                break
            sent += allowed

        if adaptive_buf and time.time() - last_report > 0.5:
            now = time.time()
            dt = now - last_report
            bps = (metrics['bytes'] - metrics.get('last_bytes', 0)) / max(dt, 1e-6)
            metrics['last_bytes'] = metrics['bytes']
            new_buf = int(min(max(1024, bps / 10), 64*1024))
            policy['bufsize'] = new_buf
            last_report = now
    try:
        writer.close()
        await writer.wait_closed()
    except Exception:
        pass

async def handle_client(c_reader, c_writer):
    c_addr = c_writer.get_extra_info("peername")
    metrics = {"client": c_addr, "bytes": 0, "start": time.time(), "last_bytes": 0}
    conn_id = f"{c_addr}-{time.time()}"
    active_conns[conn_id] = {"client": c_addr, "start": metrics["start"], "bytes": 0}

    policy = {
        "rate": RATE_LIMIT_BPS if ENABLE_PACING else 0,
        "delay_ms": DELAY_MS,
        "bufsize": 16384,
        "adaptive_buf": True
    }

    try:
        s_reader, s_writer = await asyncio.open_connection(__import__("config").UPSTREAM_HOST, __import__("config").UPSTREAM_PORT)
    except Exception:
        c_writer.close()
        await c_writer.wait_closed()
        return

    try:
        c_sock = c_writer.get_extra_info("socket")
        s_sock = s_writer.get_extra_info("socket")
        metrics.update(read_tcp_info(c_sock) or {})
        metrics.update({"upstream_"+k: v for k, v in (read_tcp_info(s_sock) or {}).items()})
        if ENABLE_ADAPT_SOCKBUF:
            b = adjust_sock_buffers(c_sock, metrics.get("rtt_ms"), metrics.get("rttvar_ms"))
            if b:
                metrics["client_sockbuf"] = b
            b2 = adjust_sock_buffers(s_sock, metrics.get("upstream_rtt_ms"), metrics.get("upstream_rttvar_ms"))
            if b2:
                metrics["upstream_sockbuf"] = b2
    except Exception:
        pass

    task1 = asyncio.create_task(forward(c_reader, s_writer, "c->s", metrics, policy))
    task2 = asyncio.create_task(forward(s_reader, c_writer, "s->c", metrics, policy))

    async def reporter():
        while not task1.done() and not task2.done():
            await asyncio.sleep(METRICS_INTERVAL)
            try:
                c_sock = c_writer.get_extra_info("socket")
                s_sock = s_writer.get_extra_info("socket")
                if c_sock:
                    for k, v in read_tcp_info(c_sock).items():
                        metrics["client_"+k] = v
                if s_sock:
                    for k, v in read_tcp_info(s_sock).items():
                        metrics["upstream_"+k] = v

                if ENABLE_DELAYED_ACK_ADAPTIVE:
                    rtt = metrics.get("client_rtt_ms") or metrics.get("upstream_rtt_ms") or 1.0
                    rttvar = metrics.get("client_rttvar_ms") or metrics.get("upstream_rttvar_ms") or 0.0
                    adaptive_delay = int(min(max((rtt * 0.05) + (rttvar * 0.2), 0), 200))
                    policy["delay_ms"] = adaptive_delay
                    metrics["policy_delay_ms"] = adaptive_delay
                else:
                    policy["delay_ms"] = DELAY_MS

                if ENABLE_ADAPT_SOCKBUF and (c_sock or s_sock):
                    try:
                        if c_sock:
                            buf = adjust_sock_buffers(c_sock, metrics.get("client_rtt_ms"), metrics.get("client_rttvar_ms"))
                            if buf:
                                metrics["client_sockbuf"] = buf
                        if s_sock:
                            buf2 = adjust_sock_buffers(s_sock, metrics.get("upstream_rtt_ms"), metrics.get("upstream_rttvar_ms"))
                            if buf2:
                                metrics["upstream_sockbuf"] = buf2
                    except Exception:
                        pass
            except Exception:
                pass

            elapsed = time.time() - metrics['start']
            throughput = metrics['bytes'] / max(elapsed, 1e-6)
            active_conns[conn_id].update({"bytes": metrics['bytes'], "elapsed_s": round(elapsed,3), "throughput_bps": int(throughput), "policy": dict(policy)})
            log = {
                "client": metrics['client'],
                "elapsed_s": round(elapsed, 3),
                "bytes": metrics['bytes'],
                "throughput_bps": int(throughput),
                "policy": policy,
            }
            log.update({k: v for k, v in metrics.items() if k not in ("client","bytes","start","last_bytes")})
            print(json.dumps(log, default=str))
            with open(METRICS_LOG, "a") as f:
                f.write(json.dumps(log, default=str) + "\n")
            # escreve também CSV resumido para análises/visualização
            try:
                csv_row = {
                    "timestamp": time.time(),
                    "client": str(metrics['client']),
                    "elapsed_s": round(elapsed,3),
                    "bytes": metrics['bytes'],
                    "throughput_bps": int(throughput),
                    "policy": json.dumps(policy, default=str)
                }
                _append_csv_row(csv_row, METRICS_CSV)
            except Exception:
                pass
    rep = asyncio.create_task(reporter())

    await asyncio.gather(task1, task2)
    rep.cancel()
    try:
        del active_conns[conn_id]
    except Exception:
        pass
    try:
        s_writer.close()
        await s_writer.wait_closed()
    except Exception:
        pass

def _append_csv_row(row, path):
    try:
        header = ["timestamp","client","elapsed_s","bytes","throughput_bps","policy"]
        exists = os.path.exists(path)
        with open(path, "a", newline="") as cf:
            writer = csv.DictWriter(cf, fieldnames=header)
            if not exists:
                writer.writeheader()
            writer.writerow(row)
    except Exception:
        pass
