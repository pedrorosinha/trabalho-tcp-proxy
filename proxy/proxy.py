import asyncio

# ...arquivo pequeno: apenas inicia o servidor principal...
from server import main

if __name__ == "__main__":
    try:
        print("Iniciando proxy TCP (entrando)...")
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Proxy finalizado pelo usuário.")
