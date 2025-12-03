"""
tcpinfo.py
- Funções para tentar extrair métricas do kernel via TCP_INFO (quando disponível).
- Retorna campos como rtt_ms, rttvar_ms, retransmissions, snd_cwnd, snd_ssthresh.
- A leitura usa heurísticas: diferentes kernels/arquiteturas colocam campos em offsets distintos,
  por isso tentamos vários offsets conhecidos e validamos valores plausíveis.
- Também oferece ajuste heurístico de SO_SNDBUF / SO_RCVBUF baseado em rtt/rtvar.
"""

import socket
import struct

def read_tcp_info(sock):
    """Tenta extrair campos úteis de TCP_INFO (RTT, RTTVAR, retrans, cwnd, ssthresh).
    Observações:
    - A estrutura tcp_info varia entre versões do kernel; por isso usamos uma lista de offsets
      candidatos para cada campo e retornamos os primeiros valores plausíveis.
    - Os valores de RTT lidos estão em microssegundos no kernel; convertemos para ms.
    - Se qualquer operação falhar (por permissões/ambiente/container), retorna {} silenciosamente.
    """
    try:
        # lê bloco (tamanho suficiente para cobrir várias versões)
        data = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 104)
        def extract_uint(data, offsets, maxv=None):
            # tenta vários offsets até encontrar um uint plausível
            for off in offsets:
                if len(data) >= off + 4:
                    v = struct.unpack_from("I", data, off)[0]
                    if v != 0 and (maxv is None or v <= maxv):
                        return v
            return 0

        # Offsets candidatos (bytes) — empiricamente escolhidos de layouts comuns
        rtt_us = extract_uint(data, [68, 64, 72, 20, 24, 16, 32], 10_000_000)
        rttvar_us = extract_uint(data, [72, 68, 76, 24, 28, 36], 10_000_000)
        retrans = extract_uint(data, [36, 32, 12, 16, 40, 28], 1_000_000)
        snd_ssthresh = extract_uint(data, [76, 64, 72, 60, 56], 1_000_000)
        snd_cwnd = extract_uint(data, [80, 76, 84, 88, 72], 1_000_000)

        res = {}
        if rtt_us:
            res["rtt_ms"] = rtt_us / 1000.0
        if rttvar_us:
            res["rttvar_ms"] = rttvar_us / 1000.0
        if retrans:
            res["retransmissions"] = retrans
        if snd_cwnd:
            res["snd_cwnd"] = snd_cwnd
        if snd_ssthresh:
            res["snd_ssthresh"] = snd_ssthresh
        return res
    except Exception:
        # ambiente/container pode não permitir TCP_INFO ou campo pode não existir
        return {}

def adjust_sock_buffers(sock, rtt_ms=None, rttvar_ms=None):
    """Ajusta SO_SNDBUF / SO_RCVBUF heurísticamente com base em rtt/rtvar.
    Heurística:
    - aumenta buffers quando a variação de RTT é alta (possível maior jitter/queueing).
    - mantém valores dentro de limites seguros (4KB .. 512KB).
    Retorna o tamanho aplicado ou None se falhar.
    """
    try:
        rtt = max(rtt_ms or 1.0, 1.0)
        rvar = rttvar_ms or 0.0
        factor = 1.0 + (rvar / max(rtt, 1.0))
        target = int(64*1024 * min(max(factor, 0.5), 8.0))
        target = max(4096, min(target, 512*1024))
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, target)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, target)
        return target
    except Exception:
        return None
