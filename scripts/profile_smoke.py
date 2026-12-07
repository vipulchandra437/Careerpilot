"""Lightweight profiling smoke for key code paths."""
import asyncio, time, tracemalloc
from httpx import AsyncClient, ASGITransport
from backend.main import app

async def main():
    tracemalloc.start()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        t0=time.perf_counter(); r=await c.get("/api/health"); t1=time.perf_counter()
        print("health", r.status_code, f"{(t1-t0)*1000:.1f}ms")
    current, peak = tracemalloc.get_traced_memory()
    print("memory_current_mb", round(current/1024/1024,2))
    print("memory_peak_mb", round(peak/1024/1024,2))
    tracemalloc.stop()

if __name__ == "__main__":
    asyncio.run(main())
