import asyncio, os
HOST = "0.0.0.0"
PORT = int(os.getenv("ECHO_PORT", "16000"))
async def handle(r, w):
    addr = w.get_extra_info('peername')
    print("conn from", addr)
    try:
        while True:
            data = await r.read(16384)
            if not data:
                break
            # echo back
            w.write(data)
            await w.drain()
    except Exception:
        pass
    try:
        w.close()
        await w.wait_closed()
    except Exception:
        pass
async def main():
    s = await asyncio.start_server(handle, HOST, PORT)
    print("echo server on", (HOST, PORT))
    async with s:
        await s.serve_forever()
if __name__ == "__main__":
    asyncio.run(main())
