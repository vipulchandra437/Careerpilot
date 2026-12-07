"""Simple API benchmark/load smoke (local)."""
import asyncio, time, statistics
from httpx import AsyncClient, ASGITransport
from backend.main import app

ENDPOINTS = ["/api/health"]


async def one(c, path):
    t0=time.perf_counter(); r=await c.get(path); dt=(time.perf_counter()-t0)*1000
    return dt, r.status_code


async def main():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        # warmup
        for p in ENDPOINTS:
            await c.get(p)
        for p in ENDPOINTS:
            times=[]; codes=[]
            for _ in range(30):
                dt,code=await one(c,p); times.append(dt); codes.append(code)
            times.sort()
            p95=times[int(len(times)*0.95)-1]
            p99=times[-1]
            print(p, "n=30", "avg_ms", round(statistics.mean(times),1), "p95_ms", round(p95,1), "p99_ms", round(p99,1), "ok", all(x==200 for x in codes))
        # concurrent smoke
        async def burst():
            dt,code=await one(c,"/api/health"); return code
        results = await asyncio.gather(*[burst() for _ in range(50)])
        print("concurrent_50_health_ok", sum(1 for x in results if x==200))

if __name__ == "__main__":
    asyncio.run(main())
