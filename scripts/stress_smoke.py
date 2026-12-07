"""Quick stress/spike smoke (local ASGI). Uses unique IPs per burst to measure app behavior; rate-limit is tested separately."""
import asyncio, time
from httpx import AsyncClient, ASGITransport
from backend.main import app

async def burst(n, ip):
    transport = ASGITransport(app=app, client=(ip, 123))
    async with AsyncClient(transport=transport, base_url='http://test') as c:
        t0=time.perf_counter()
        res = await asyncio.gather(*[c.get('/api/health') for _ in range(n)], return_exceptions=True)
        dt=time.perf_counter()-t0
        codes={}
        for r in res:
            code=getattr(r,'status_code','err')
            codes[code]=codes.get(code,0)+1
        return n, codes, round(dt*1000,1)

async def main():
    for i,n in enumerate([20,50,100], start=1):
        n,codes,ms = await burst(n, f"10.99.{i}.1")
        print(f'burst={n} codes={codes} total_ms={ms}')
    # spike: low -> high -> low
    n1,c1,ms1 = await burst(10, "10.99.10.1")
    n2,c2,ms2 = await burst(100, "10.99.10.2")
    n3,c3,ms3 = await burst(10, "10.99.10.3")
    print(f'spike 10/100/10 codes={c1},{c2},{c3} ms={ms1},{ms2},{ms3}')

if __name__=='__main__':
    asyncio.run(main())
