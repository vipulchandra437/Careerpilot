"""Basic DB checks (run manually): EXPLAIN key queries and show index presence."""
import asyncio
from sqlalchemy import text
from backend.database import engine

QUERIES = [
    "SELECT id, name FROM target_role_profiles ORDER BY name",
    "SELECT id, email FROM users ORDER BY id LIMIT 1",
]

async def main():
    async with engine.begin() as conn:
        for q in QUERIES:
            print("---")
            print(q)
            try:
                r = await conn.execute(text("EXPLAIN " + q))
                for row in r.fetchall():
                    print(row[0])
            except Exception as e:
                print("explain unavailable:", e)
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
