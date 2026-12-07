"""Tests for small hardening additions (cache, logout, data export/delete)."""
import uuid
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend import cache
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.user import User


@pytest_asyncio.fixture(autouse=True)
async def _schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    cache.clear()


def _client(ip: str) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app, client=(ip, 123)), base_url="http://test")


async def _signup(client: AsyncClient) -> dict:
    email = f"t-{uuid.uuid4().hex[:10]}@example.com"
    r = await client.post("/api/auth/signup", json={"email": email, "password": "securepassword123"})
    assert r.status_code == 201, r.text
    return r.json()


def _auth(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_cache_set_get_delete_and_stats():
    cache.clear()
    assert cache.get("k") == (None, False)
    cache.set("k", {"v": 1}, ttl_seconds=60)
    assert cache.get("k") == ({"v": 1}, True)
    s = cache.stats()
    assert s["hits"] >= 1 and s["misses"] >= 1 and s["max_entries"] == 256
    cache.delete("k")
    assert cache.get("k")[1] is False


def test_cache_ttl_expiry_and_limit():
    cache.clear()
    cache.set("exp", 1, ttl_seconds=-1)
    assert cache.get("exp")[1] is False
    for i in range(260):
        cache.set(f"k{i}", i, ttl_seconds=60)
    assert cache.stats()["entries"] <= 256


@pytest.mark.asyncio
async def test_logout_revokes_tokens():
    async with _client("10.77.0.1") as c:
        tokens = await _signup(c)
        r = await c.post("/api/auth/logout", headers=_auth(tokens))
        assert r.status_code == 200
        me = await c.get("/api/profile/export", headers=_auth(tokens))
        assert me.status_code == 401


@pytest.mark.asyncio
async def test_export_and_delete_account():
    async with _client("10.77.0.2") as c:
        tokens = await _signup(c)
        ex = await c.get("/api/profile/export", headers=_auth(tokens))
        assert ex.status_code == 200
        body = ex.json()
        assert body["user"]["email"].endswith("@example.com")
        assert "profile_snapshot" in body

        d = await c.delete("/api/profile/account", headers=_auth(tokens))
        assert d.status_code == 200
        assert d.json()["status"] == "deleted"

        me = await c.get("/api/profile/export", headers=_auth(tokens))
        assert me.status_code == 401

    # verify anonymized in DB
    async with async_session() as db:
        res = await db.execute(select(User).where(User.email.like("deleted-%@deleted.local")))
        assert res.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_gap_roles_cached():
    async with _client("10.77.0.3") as c:
        tokens = await _signup(c)
        r1 = await c.get("/api/gap/roles", headers=_auth(tokens))
        r2 = await c.get("/api/gap/roles", headers=_auth(tokens))
        assert r1.status_code == 200 and r2.status_code == 200
        assert r1.json() == r2.json()
        assert cache.stats()["hits"] >= 1

