import asyncio
import json
import urllib.parse
from config import LISTEN_HOST, LISTEN_PORT, METRICS_HTTP_PORT, METRICS_LOG
from forwarder import handle_client, active_conns

# Servidor principal e servidor HTTP de métricas.
# - metrics_http_server: endpoint simples para /metrics com filtros (client, min_throughput, format=csv/json).
# - tail_lines: helper que lê as últimas N linhas do metrics.log para preencher a resposta.
# - main: inicia o servidor de métricas (se habilitado) e o servidor TCP (handle_client).

def tail_lines(path, n=20):
    """Lê as últimas n linhas do arquivo path, tenta parsear JSON por linha.
    Uso: usado pelo endpoint /metrics para retornar 'recent_metrics' junto com conexões ativas.
    Observação: se o arquivo não existir ou não for legível, retorna lista vazia.
    """
    try:
        with open(path, "rb") as f:
            # leitura em bloco desde o fim (versão simples e robusta)
            f.seek(0, 2)
            filesize = f.tell()
            block = 1024
            data = b""
            ptr = filesize
            while ptr > 0 and data.count(b"\n") <= n:
                read_size = min(block, ptr)
                ptr -= read_size
                f.seek(ptr)
                data = f.read(read_size) + data
                if ptr == 0:
                    break
            lines = data.splitlines()[-n:]
            out = []
            for l in lines:
                try:
                    out.append(json.loads(l.decode()))
                except Exception:
                    out.append(l.decode(errors="replace"))
            return out
    except Exception:
        return []

# servidor HTTP simples para /metrics (retorna JSON com conexões ativas)
async def metrics_http_server(port):
    async def handle(reader, writer):
        try:
            # Leitura da request-line (ex: GET /metrics?client=172.18... HTTP/1.1)
            data = await reader.readline()
            if not data:
                writer.close()
                await writer.wait_closed()
                return
            line = data.decode(errors="ignore").strip().split()
            path_with_qs = line[1] if len(line) >= 2 else "/"
            parsed = urllib.parse.urlparse(path_with_qs)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            # drain rest of headers
            while True:
                h = await reader.readline()
                if not h or h == b"\r\n":
                    break

            if path == "/metrics":
                # parâmetros aceitos:
                # - client: prefixo ou IP do cliente para filtrar conexões
                # - min_throughput: filtrar conexões com throughput mínimo (bytes/s)
                # - active: se 1, retorna apenas conexões com bytes > 0
                # - limit: limita número de resultados
                # - format=csv: retorna CSV em vez de JSON
                client_q = qs.get("client", [None])[0]      # prefix/IP
                min_thr = qs.get("min_throughput", [None])[0]
                min_thr = float(min_thr) if min_thr is not None else None
                active_only = qs.get("active", [None])[0] == "1"
                limit = qs.get("limit", [None])[0]
                limit = int(limit) if limit is not None else None
                out_format = qs.get("format", ["json"])[0].lower()

                # filtrar conexões ativas
                conns = list(active_conns.values())
                if client_q:
                    conns = [c for c in conns if client_q in str(c.get("client",""))]
                if min_thr is not None:
                    conns = [c for c in conns if float(c.get("throughput_bps",0)) >= min_thr]
                if active_only:
                    conns = [c for c in conns if c.get("bytes",0) > 0]
                if limit:
                    conns = conns[:limit]

                # filtrar recent_metrics (tenta aplicar client/min_thr se linhas JSON)
                recent = tail_lines(METRICS_LOG, 200)
                filtered_recent = []
                for item in recent:
                    try:
                        # item é dict se parseou
                        if isinstance(item, dict):
                            ok = True
                            if client_q:
                                cl = item.get("client")
                                ok = ok and (client_q in str(cl))
                            if min_thr is not None:
                                ok = ok and (float(item.get("throughput_bps",0)) >= min_thr)
                            if ok:
                                filtered_recent.append(item)
                        else:
                            # string: include when no strong filters or when client_q matches text
                            if client_q is None and min_thr is None:
                                filtered_recent.append(item)
                            elif client_q and client_q in item:
                                filtered_recent.append(item)
                    except Exception:
                        continue
                if limit:
                    filtered_recent = filtered_recent[:limit]

                # resposta em CSV se solicitada
                if out_format == "csv":
                    # construir CSV simples a partir das conexões filtradas
                    import io, csv
                    buf = io.StringIO()
                    csv_writer = csv.writer(buf)
                    header = ["client","elapsed_s","bytes","throughput_bps","policy"]
                    csv_writer.writerow(header)
                    for c in conns:
                        csv_writer.writerow([
                            c.get("client"),
                            c.get("elapsed_s"),
                            c.get("bytes"),
                            c.get("throughput_bps"),
                            json.dumps(c.get("policy",{}), ensure_ascii=False)
                        ])
                    body = buf.getvalue().encode()
                    resp = b"HTTP/1.1 200 OK\r\nContent-Type: text/csv\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
                    buf.close()
                    # enviar resposta CSV usando o stream writer (não sobrescrever a variável 'writer' com o csv.writer)
                    writer.write(resp)
                    await writer.drain()
                else:
                    # resposta JSON padrão: { active, connections, recent_metrics }
                    # recent_metrics é preenchido com as últimas linhas de metrics.log (quando possível)
                    resp_obj = {
                        "active": len(conns),
                        "connections": conns,
                        "recent_metrics": filtered_recent
                    }
                    body = json.dumps(resp_obj, default=str).encode()
                    resp = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
                    writer.write(resp)
                    await writer.drain()
            else:
                # resposta simples para outras rotas (OK)
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nOK")
                await writer.drain()
        except Exception:
            # Em produção, logar exceção; aqui suprimimos para manter servidor simples
            pass
        # fechar conexão de forma segura
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass

    # inicia servidor HTTP na porta configurada
    server = await asyncio.start_server(handle, "0.0.0.0", port)
    async with server:
        await server.serve_forever()

async def main():
    # Inicializa o servidor HTTP de métricas (se habilitado) e o servidor TCP principal do proxy.
    # O handle_client (em forwarder.py) lida com a lógica de encaminhamento e coleta de métricas.
    if METRICS_HTTP_PORT and METRICS_HTTP_PORT > 0:
        asyncio.create_task(metrics_http_server(METRICS_HTTP_PORT))
    server = await asyncio.start_server(handle_client, LISTEN_HOST, LISTEN_PORT)
    addr = server.sockets[0].getsockname()
    print(f"Proxy escutando em {addr}, repassando para upstream (HTTP métricas em {METRICS_HTTP_PORT})")
    async with server:
        await server.serve_forever()
