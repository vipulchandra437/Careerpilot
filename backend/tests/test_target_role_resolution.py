import uuid
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend import cache
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.target_role import TargetRoleProfile

# Frontend static IDs (from frontend/lib/targets.ts) we expect to support via alias/slug.
FRONTEND_ROLE_IDS = [
    "software-engineer","frontend-developer","backend-developer","fullstack-developer","mobile-developer",
    "android-developer","ios-developer","data-analyst","data-scientist","data-engineer","ml-engineer",
    "ai-engineer","mlops-engineer","nlp-engineer","computer-vision-engineer","devops-engineer","cloud-engineer",
    "sre-engineer","cybersecurity-analyst","blockchain-developer","game-developer","embedded-engineer",
    "qa-engineer","dba","ui-ux-designer","product-manager",
]

# Expected explicit mapping for supported frontend IDs. None = intentionally unresolved (no backend role).
EXPECTED = {
    "software-engineer": "Software Engineer",
    "frontend-developer": "Frontend Engineer",
    "backend-developer": "Backend Engineer",
    "fullstack-developer": "Full-Stack Engineer",
    "mobile-developer": "Mobile App Developer",
    "android-developer": "Android Developer",
    "ios-developer": "iOS Developer",
    "data-analyst": "Data Analyst",
    "data-scientist": "Data Scientist",
    "data-engineer": "Data Engineer",
    "ml-engineer": "ML Engineer",
    "ai-engineer": "AI Engineer",
    "mlops-engineer": "MLOps Engineer",
    "nlp-engineer": "NLP Engineer",
    "computer-vision-engineer": "Computer Vision Engineer",
    "devops-engineer": "DevOps Engineer",
    "cloud-engineer": "Cloud Engineer",
    "sre-engineer": "Site Reliability Engineer",
    "cybersecurity-analyst": "Cybersecurity Engineer",
    "blockchain-developer": "Blockchain Developer",
    "game-developer": "Game Developer",
    "embedded-engineer": "Embedded Systems Engineer",
    "qa-engineer": "QA / Automation Engineer",
    "dba": "Database Administrator",
    "ui-ux-designer": "UI Engineer",
    "product-manager": None,
}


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
    body = r.json()
    body["email"] = email
    return body


def _auth(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _ensure_roles():
    names = [v for v in EXPECTED.values() if v]
    names.append("Custom Robotics Coach")
    async with async_session() as db:
        existing = {(r.name) for r in (await db.execute(select(TargetRoleProfile))).scalars().all()}
        for name in names:
            if name not in existing:
                db.add(TargetRoleProfile(name=name, required_skills=[{"skill": "python", "weight": 1, "min_depth": "basic"}]))
        await db.commit()


@pytest.mark.asyncio
async def test_roles_list_includes_slug_and_is_backward_compatible():
    await _ensure_roles()
    async with _client("10.91.0.1") as c:
        tokens = await _signup(c)
        r = await c.get("/api/gap/roles", headers=_auth(tokens))
        assert r.status_code == 200
        roles = r.json()
        assert isinstance(roles, list) and roles
        assert {"id", "name"}.issubset(roles[0].keys())
        assert "slug" in roles[0]  # serialized in actual response
        be = next(x for x in roles if x["name"] == "Backend Engineer")
        assert be["slug"] == "backend-engineer"
        uuid.UUID(be["id"])


@pytest.mark.asyncio
async def test_resolve_known_aliases_and_normalization():
    await _ensure_roles()
    async with _client("10.91.0.2") as c:
        tokens = await _signup(c)
        r = await c.get("/api/gap/roles/resolve", params={"slug": "backend-developer"}, headers=_auth(tokens))
        assert r.status_code == 200
        body = r.json()
        assert body["resolved"] is True and body["name"] == "Backend Engineer"

        r2 = await c.get("/api/gap/roles/resolve", params={"slug": "sre-engineer"}, headers=_auth(tokens))
        assert r2.status_code == 200 and r2.json()["name"] == "Site Reliability Engineer"

        r3 = await c.get("/api/gap/roles/resolve", params={"slug": "Backend-Engineer"}, headers=_auth(tokens))
        assert r3.status_code == 200 and r3.json()["resolved"] is True

        # duplicate request consistent, no new records
        before = len((await c.get("/api/gap/roles", headers=_auth(tokens))).json())
        r4 = await c.get("/api/gap/roles/resolve", params={"slug": "backend-developer"}, headers=_auth(tokens))
        after = len((await c.get("/api/gap/roles", headers=_auth(tokens))).json())
        assert r4.json()["id"] == body["id"]
        assert before == after


@pytest.mark.asyncio
async def test_resolve_unknown_missing_and_unmapped():
    await _ensure_roles()
    async with _client("10.91.0.3") as c:
        tokens = await _signup(c)
        r = await c.get("/api/gap/roles/resolve", params={"slug": "product-manager"}, headers=_auth(tokens))
        assert r.status_code == 200
        body = r.json()
        assert body["resolved"] is False and body["reason"] == "no_backend_role"

        r2 = await c.get("/api/gap/roles/resolve", params={"slug": "not-a-real-role"}, headers=_auth(tokens))
        assert r2.status_code == 404

        r3 = await c.get("/api/gap/roles/resolve", params={"slug": "   "}, headers=_auth(tokens))
        assert r3.status_code == 404


@pytest.mark.asyncio
async def test_resolve_does_not_create_duplicates_and_custom_role_supported():
    await _ensure_roles()
    async with _client("10.91.0.4") as c:
        tokens = await _signup(c)
        before = (await c.get("/api/gap/roles", headers=_auth(tokens))).json()
        for _ in range(3):
            res = await c.get("/api/gap/roles/resolve", params={"slug": "backend-developer"}, headers=_auth(tokens))
            assert res.status_code == 200
        after = (await c.get("/api/gap/roles", headers=_auth(tokens))).json()
        assert len(after) == len(before)

        r = await c.get("/api/gap/roles/resolve", params={"slug": "custom-robotics-coach"}, headers=_auth(tokens))
        assert r.status_code == 200 and r.json()["name"] == "Custom Robotics Coach"


@pytest.mark.asyncio
async def test_all_frontend_static_roles_mapping_matrix():
    """Covers every static frontend role ID with explicit expected outcome."""
    await _ensure_roles()
    async with _client("10.91.0.5") as c:
        tokens = await _signup(c)
        seen = set()
        for slug in FRONTEND_ROLE_IDS:
            assert slug not in seen
            seen.add(slug)
            r = await c.get("/api/gap/roles/resolve", params={"slug": slug}, headers=_auth(tokens))
            expected = EXPECTED[slug]
            if expected is None:
                assert r.status_code == 200
                body = r.json()
                assert body["resolved"] is False and body["reason"] == "no_backend_role"
            else:
                assert r.status_code == 200, (slug, r.text)
                body = r.json()
                assert body["resolved"] is True
                assert body["name"] == expected, (slug, body["name"], expected)
