import uuid
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.user import User
from backend.models.profile import ProfileSnapshot
from backend.models.target_role import TargetRoleProfile
from backend.models.gap import GapReport
from backend.api.dependencies import get_current_user
from backend.services.profile_merge import compute_merge
from backend.services.gap_engine import run_gap_analysis
from backend import cache

router = APIRouter(prefix="/gap", tags=["gap-analysis"])


def _role_slug(name: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")


# Explicit aliases for frontend static IDs whose names don't slug-match backend role names.
_ROLE_ALIASES = {
    "software-engineer": "software-engineer",
    "frontend-developer": "frontend-engineer",
    "backend-developer": "backend-engineer",
    "fullstack-developer": "full-stack-engineer",
    "mobile-developer": "mobile-app-developer",
    "android-developer": "android-developer",
    "ios-developer": "ios-developer",
    "data-analyst": "data-analyst",
    "data-scientist": "data-scientist",
    "data-engineer": "data-engineer",
    "ml-engineer": "ml-engineer",
    "ai-engineer": "ai-engineer",
    "mlops-engineer": "mlops-engineer",
    "nlp-engineer": "nlp-engineer",
    "computer-vision-engineer": "computer-vision-engineer",
    "devops-engineer": "devops-engineer",
    "cloud-engineer": "cloud-engineer",
    "sre-engineer": "site-reliability-engineer",
    "cybersecurity-analyst": "cybersecurity-engineer",
    "blockchain-developer": "blockchain-developer",
    "game-developer": "game-developer",
    "embedded-engineer": "embedded-systems-engineer",
    "qa-engineer": "qa-automation-engineer",
    "dba": "database-administrator",
    "ui-ux-designer": "ui-engineer",
    "product-manager": None,  # no backend role; handled explicitly
}


def _resolve_role_by_slug(roles, slug: str):
    slug = _role_slug(slug)
    mapped = _ROLE_ALIASES.get(slug, slug)
    if mapped is None:
        return None, "no_backend_role"
    for r in roles:
        if _role_slug(r.name) == mapped:
            return r, None
    # fallback: direct slug match
    for r in roles:
        if _role_slug(r.name) == slug:
            return r, None
    return None, "not_found"


class RoleOption(BaseModel):
    id: uuid.UUID
    name: str
    slug: str = ""


class AnalyzeRequest(BaseModel):
    target_role_id: str


class GapResponse(BaseModel):
    id: uuid.UUID
    snapshot_id: str
    target_role_id: uuid.UUID
    target_role_name: str
    gaps: list
    created_at: object
    stale: bool = False
    stale_reason: str | None = None


@router.get("/roles", response_model=list[RoleOption])
async def list_target_roles(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Public (student) list of target roles available for analysis."""
    cached, ok = cache.get("gap:roles")
    if ok:
        return cached
    with cache.locked("gap:roles"):
        cached, ok = cache.get("gap:roles")
        if ok:
            return cached
        result = await db.execute(select(TargetRoleProfile).order_by(TargetRoleProfile.name))
        roles = [RoleOption(id=uuid.UUID(r.id), name=r.name, slug=_role_slug(r.name)) for r in result.scalars().all()]
        cache.set("gap:roles", roles, ttl_seconds=300)
        return roles


@router.get("/roles/resolve")
async def resolve_target_role(
    slug: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Resolve a frontend/static role slug to an authoritative backend role."""
    result = await db.execute(select(TargetRoleProfile).order_by(TargetRoleProfile.name))
    roles = list(result.scalars().all())
    role, err = _resolve_role_by_slug(roles, slug)
    if err == "no_backend_role":
        return {"resolved": False, "reason": "no_backend_role", "slug": _role_slug(slug)}
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target role not found")
    return {"resolved": True, "id": role.id, "name": role.name, "slug": _role_slug(role.name), "requested_slug": _role_slug(slug)}


@router.post("/analyze", response_model=GapResponse)
async def analyze(
    req: AnalyzeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Run (or re-run, updating) the skill gap analysis for the user's snapshot."""
    snapshot_result = await db.execute(
        select(ProfileSnapshot)
        .where(ProfileSnapshot.user_id == user.id)
        .order_by(ProfileSnapshot.computed_at.desc())
        .limit(1)
    )
    snapshot = snapshot_result.scalar_one_or_none()
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No profile snapshot found. Upload a resume or connect GitHub first.",
        )

    role_result = await db.execute(
        select(TargetRoleProfile).where(TargetRoleProfile.id == req.target_role_id)
    )
    role = role_result.scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target role not found")

    merged = compute_merge(snapshot.github_data, snapshot.resume_data, snapshot.linkedin_data, snapshot.profile_data)

    report = await run_gap_analysis(db, snapshot.id, role, merged, str(user.id))

    return GapResponse(
        id=uuid.UUID(report.id),
        snapshot_id=report.snapshot_id,
        target_role_id=uuid.UUID(report.target_role_id),
        target_role_name=role.name,
        gaps=report.gaps,
        created_at=report.created_at,
    )


@router.get("/report", response_model=GapResponse)
async def get_report(
    target_role_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch the latest gap report for the user + target role (404 if none yet)."""
    snapshot_result = await db.execute(
        select(ProfileSnapshot)
        .where(ProfileSnapshot.user_id == user.id)
        .order_by(ProfileSnapshot.computed_at.desc())
        .limit(1)
    )
    snapshot = snapshot_result.scalar_one_or_none()
    if not snapshot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No profile snapshot found")

    result = await db.execute(
        select(GapReport).where(
            GapReport.snapshot_id == snapshot.id,
            GapReport.target_role_id == target_role_id,
        )
    )
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No gap report yet. Run POST /api/gap/analyze first.",
        )

    role_result = await db.execute(
        select(TargetRoleProfile).where(TargetRoleProfile.id == report.target_role_id)
    )
    role = role_result.scalar_one_or_none()
    role_name = role.name if role else "Unknown"

    stale = False
    stale_reason = None
    try:
        snap_at = snapshot.computed_at if snapshot else None
        rep_at = report.created_at
        if snap_at and rep_at:
            # normalize tz-naive/aware for safe comparison
            if snap_at.tzinfo is None:
                snap_at = snap_at.replace(tzinfo=timezone.utc)
            if rep_at.tzinfo is None:
                rep_at = rep_at.replace(tzinfo=timezone.utc)
            if snap_at > rep_at:
                stale = True
                stale_reason = "Profile changed after this analysis. Re-run gap analysis for fresh results."
    except Exception:
        stale = False
    return GapResponse(
        id=uuid.UUID(report.id),
        snapshot_id=report.snapshot_id,
        target_role_id=uuid.UUID(report.target_role_id),
        target_role_name=role_name,
        gaps=report.gaps,
        created_at=report.created_at,
        stale=stale,
        stale_reason=stale_reason,
    )
