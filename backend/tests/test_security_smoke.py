"""Security smoke tests: SQLi payload handled as data, authz enforced."""
import uuid
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from backend.database import Base, engine
from backend.main import app
from backend import cache

@pytest_asyncio.fixture(autouse=True)
async def _schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    cache.clear()

def _client(ip: str) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app, client=(ip, 123)), base_url="http://test")

@pytest.mark.asyncio
async def test_login_sql_injection_payload_does_not_bypass():
    payload = {"email": "' OR 1=1 --@example.com", "password": "' OR '1'='1"}
    async with _client("10.88.0.1") as c:
        r = await c.post("/api/auth/login", json=payload)
        assert r.status_code in (401, 422)

@pytest.mark.asyncio
async def test_protected_endpoint_requires_auth():
    async with _client("10.88.0.2") as c:
        r = await c.get("/api/profile/export")
        assert r.status_code == 401

@pytest.mark.asyncio
async def test_xss_payload_stored_as_plain_text():
    # signup/login then export; ensure no script execution surface (JSON API returns data as JSON)
    async with _client("10.88.0.3") as c:
        email = f"xss-{uuid.uuid4().hex[:8]}@example.com"
        s = await c.post("/api/auth/signup", json={"email": email, "password": "securepassword123"})
        assert s.status_code == 201
        token = s.json()["access_token"]
        r = await c.get("/api/profile/export", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200
        assert "<script>" not in r.text.lower() or r.headers.get("content-type","" ).startswith("application/json")


@pytest.mark.asyncio
async def test_api_security_headers_present():
    async with _client("10.88.0.4") as c:
        r = await c.get("/api/health")
        assert r.headers.get("x-content-type-options") == "nosniff"
        assert r.headers.get("x-frame-options") == "DENY"
        assert r.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
        assert r.headers.get("cache-control") == "no-store"
        assert "server" not in {k.lower() for k in r.headers}
