import asyncio, time, os
HOST = os.getenv("PROXY_HOST", "proxy")
PORT = int(os.getenv("PROXY_PORT", "15000"))
async def run():
    r,w = await asyncio.open_connection(HOST, PORT)
    for i in range(10):
        msg = f"ping {i} " + "x"*1000
        t0 = time.time()
        w.write(msg.encode())
        await w.drain()
        data = await r.read(len(msg)+10)
        rtt = (time.time()-t0)*1000
        print(f"pkt {i} rtt_ms={rtt:.2f} recv={len(data)}")
        await asyncio.sleep(0.5)
    w.close()
    await w.wait_closed()
if __name__ == "__main__":
    asyncio.run(run())
