import json
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, status
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.models.user import User
from backend.models.profile import ProfileSnapshot
from backend.models.target_role import TargetRoleProfile
from backend.api.dependencies import get_current_user
from backend.auth import create_github_oauth_state, decode_github_oauth_state
from backend.services.resume_ai import parse_resume_with_ai
from backend.services.resume_analysis import analyze_resume
from backend.services.resume_builder import build_resume_pdf, normalize_resume, render_resume_html
from backend.services.github import get_github_auth_url, connect_github_account, get_github_data
from backend.services.linkedin import parse_linkedin_import, parse_linkedin_paste
from backend.services.profile_merge import compute_merge
from backend.services.file_storage import upload_file as upload_file_to_s3, delete_file as delete_s3_file, get_presigned_url

router = APIRouter(prefix="/profile", tags=["profile"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_AVATAR_BYTES = 5 * 1024 * 1024
ALLOWED_AVATAR_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
# shortcut: in-memory nonce set is per process; use a shared store for multi-instance serverless.
_used_github_states: OrderedDict[str, None] = OrderedDict()
MAX_USED_GITHUB_STATES = 1024


async def _read_upload_with_limit(file: UploadFile, max_bytes: int = MAX_UPLOAD_BYTES, detail: str = "File size must be under 10MB") -> bytes:
    """Read an upload in bounded chunks so oversized bodies do not exhaust memory."""
    chunks = []
    total = 0
    while chunk := await file.read(1024 * 1024):
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
        chunks.append(chunk)
    return b"".join(chunks)


class UserProfile(BaseModel):
    email: str
    role: str
    is_active: bool
    created_at: datetime


class PersonalInfo(BaseModel):
    full_name: str | None = None
    headline: str | None = None
    bio: str | None = None
    location: str | None = None
    phone: str | None = None
    website: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    avatar_url: str | None = None


class PersonalInfoUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    headline: str | None = Field(default=None, max_length=200)
    bio: str | None = Field(default=None, max_length=1000)
    location: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=300)
    linkedin_url: str | None = Field(default=None, max_length=300)
    github_url: str | None = Field(default=None, max_length=300)
    # Optional manual profile data used by gap analysis when no resume/GitHub exists.
    skills: list[str] | None = Field(default=None, max_length=200)
    projects: list[dict] | None = Field(default=None, max_length=50)
    education: list[dict] | None = Field(default=None, max_length=20)
    experience: list[dict] | None = Field(default=None, max_length=20)


class SnapshotResponse(BaseModel):
    id: uuid.UUID | None = None
    user: UserProfile
    personal: PersonalInfo
    avatar_key: str | None = None
    resume_data: dict | None
    github_data: dict | None
    linkedin_data: dict | None
    merged: dict | None
    computed_at: datetime | None = None


class LinkedInPasteRequest(BaseModel):
    content: str = Field(max_length=50_000)


class ResumeAnalyzeRequest(BaseModel):
    target_role_id: str | None = None
    job_description: str | None = Field(default=None, max_length=8000)


class ResumeBuildRequest(BaseModel):
    resume: dict

    @field_validator("resume")
    @classmethod
    def limit_payload(cls, value: dict) -> dict:
        if len(json.dumps(value)) > 200_000:
            raise ValueError("Resume data is too large")
        return value


@router.post("/resume", response_model=dict)
async def upload_resume(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload and parse a resume (PDF/DOCX)."""
    allowed_types = [
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
        "text/plain",
    ]
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF, DOCX, and TXT files are supported",
        )

    content = await _read_upload_with_limit(file)

    try:
        parsed = await parse_resume_with_ai(
            file.filename or "resume.pdf", content, str(user.id), db
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )

    # Store parsed data
    resume_data = {
        "skills": parsed.skills,
        "experience": parsed.experience,
        "education": parsed.education,
        "projects": parsed.projects,
        "filename": file.filename,
    }

    # Get or create snapshot
    result = await db.execute(
        select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id)
    )
    snapshot = result.scalar_one_or_none()

    if snapshot:
        snapshot.resume_data = resume_data
        snapshot.computed_at = datetime.now(timezone.utc)
    else:
        snapshot = ProfileSnapshot(user_id=user.id, resume_data=resume_data)
        db.add(snapshot)

    await db.commit()
    await db.refresh(snapshot)

    return {"status": "ok", "data": resume_data}


@router.get("/github/auth-url")
async def get_github_auth_url_endpoint(
    user: User = Depends(get_current_user),
):
    """Get GitHub OAuth authorization URL with a signed, user-bound state token."""
    state = create_github_oauth_state(str(user.id))
    url = get_github_auth_url(state)
    return {"url": url, "state": state}


@router.post("/github/connect", response_model=dict)
async def connect_github_endpoint(
    code: str,
    request: Request,
    state: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Connect GitHub account via OAuth code and its verified state token."""
    if not state:
        try:
            body = await request.json()
            state = body.get("state") if isinstance(body, dict) else None
        except Exception:
            state = None
    nonce = decode_github_oauth_state(state, str(user.id)) if state else None
    if not nonce:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired GitHub OAuth state",
        )
    if nonce in _used_github_states:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub OAuth state already used",
        )
    _used_github_states[nonce] = None
    while len(_used_github_states) > MAX_USED_GITHUB_STATES:
        _used_github_states.popitem(last=False)

    try:
        result = await connect_github_account(db, user.id, code)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    return {"status": "ok", "data": result}


@router.get("/github/data", response_model=dict)
async def get_github_data_endpoint(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get GitHub data for the current user."""
    try:
        data = await get_github_data(db, user.id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    return {"status": "ok", "data": data}


@router.post("/linkedin/import", response_model=dict)
async def import_linkedin_endpoint(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Import LinkedIn data from file upload (JSON/CSV export)."""
    content = await _read_upload_with_limit(file)

    try:
        text = content.decode("utf-8")
        parsed = parse_linkedin_import(text, file.filename or "linkedin.txt")
    except (UnicodeDecodeError, ValueError) as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="LinkedIn export must be valid UTF-8 text: " + str(e),
        )

    linkedin_data = {
        "name": parsed.name,
        "headline": parsed.headline,
        "summary": parsed.summary,
        "skills": parsed.skills,
        "experience": parsed.experience,
        "education": parsed.education,
        "filename": file.filename,
    }

    # Get or create snapshot
    result = await db.execute(
        select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id)
    )
    snapshot = result.scalar_one_or_none()

    if snapshot:
        snapshot.linkedin_data = linkedin_data
        snapshot.computed_at = datetime.now(timezone.utc)
    else:
        snapshot = ProfileSnapshot(user_id=user.id, linkedin_data=linkedin_data)
        db.add(snapshot)

    await db.commit()
    await db.refresh(snapshot)

    return {"status": "ok", "data": linkedin_data}


@router.post("/linkedin/paste", response_model=dict)
async def import_linkedin_paste_endpoint(
    req: LinkedInPasteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Import LinkedIn data from pasted text."""
    try:
        parsed = parse_linkedin_paste(req.content)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )

    linkedin_data = {
        "name": parsed.name,
        "headline": parsed.headline,
        "summary": parsed.summary,
        "skills": parsed.skills,
        "experience": parsed.experience,
        "education": parsed.education,
    }

    result = await db.execute(
        select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id)
    )
    snapshot = result.scalar_one_or_none()

    if snapshot:
        snapshot.linkedin_data = linkedin_data
        snapshot.computed_at = datetime.now(timezone.utc)
    else:
        snapshot = ProfileSnapshot(user_id=user.id, linkedin_data=linkedin_data)
        db.add(snapshot)

    await db.commit()
    await db.refresh(snapshot)

    return {"status": "ok", "data": linkedin_data}


def _avatar_url(snapshot: ProfileSnapshot | None) -> str | None:
    key = snapshot.avatar_key if snapshot else None
    if not key:
        return None
    # Data URLs and old stored absolute URLs are kept as-is; new keys go via the
    # authenticated proxy so no long-lived presigned URL reaches the browser.
    if key.startswith(("data:image/", "http://", "https://")):
        return key
    return f"/api/profile/avatar/file?key={quote(key, safe='')}"


@router.get("/avatar/file")
async def get_avatar_file(
    key: str,
    user: User = Depends(get_current_user),
):
    """Redirect to the private avatar object via a short-lived presigned URL."""
    try:
        url = await get_presigned_url(uuid.UUID(user.id), key, expires_in=60)
    except (PermissionError, ValueError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
    return RedirectResponse(url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)


def _personal(snapshot: ProfileSnapshot | None, user: User) -> PersonalInfo:
    if not snapshot:
        return PersonalInfo()
    return PersonalInfo(
        full_name=snapshot.full_name,
        headline=snapshot.headline,
        bio=snapshot.bio,
        location=snapshot.location,
        phone=snapshot.phone,
        website=snapshot.website,
        linkedin_url=snapshot.linkedin_url,
        github_url=snapshot.github_url,
        avatar_url=_avatar_url(snapshot),
    )


def _user_profile(user: User) -> UserProfile:
    return UserProfile(email=user.email, role=user.role.value, is_active=user.is_active, created_at=user.created_at)


@router.get("/snapshot", response_model=SnapshotResponse)
async def get_snapshot_endpoint(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the user's profile, personal info, and merged snapshot."""
    result = await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))
    snapshot = result.scalar_one_or_none()

    merged = None
    if snapshot and (snapshot.resume_data or snapshot.github_data or snapshot.linkedin_data):
        m = compute_merge(snapshot.github_data, snapshot.resume_data, snapshot.linkedin_data, snapshot.profile_data)
        merged = {
            "skills": [{"name": s.name, "source": s.source, "confidence": s.confidence} for s in m.skills],
            "experience": m.experience,
            "education": m.education,
            "projects": m.projects,
            "languages_used": m.languages_used,
            "conflicts": [
                {
                    "skill": c.skill,
                    "github_signal": c.github_signal,
                    "resume_signal": c.resume_signal,
                    "linkedin_signal": c.linkedin_signal,
                    "resolution": c.resolution,
                }
                for c in m.conflicts
            ],
        }

    return SnapshotResponse(
        id=snapshot.id if snapshot else None,
        user=_user_profile(user),
        personal=_personal(snapshot, user),
        avatar_key=snapshot.avatar_key if snapshot else None,
        resume_data=snapshot.resume_data if snapshot else None,
        github_data=snapshot.github_data if snapshot else None,
        linkedin_data=snapshot.linkedin_data if snapshot else None,
        merged=merged,
        computed_at=snapshot.computed_at if snapshot else None,
    )


@router.put("/personal", response_model=SnapshotResponse)
async def update_personal_info(
    req: PersonalInfoUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))
    snapshot = result.scalar_one_or_none()
    data = req.model_dump(exclude_unset=True)
    for k, v in data.items():
        if isinstance(v, str):
            data[k] = v.strip() or None

    # Manual skills/projects/education/experience: store explicitly in profile_data
    # and also merge into resume_data so existing gap/profile merge keeps working.
    manual_keys = ("skills", "projects", "education", "experience")
    manual = {k: data.pop(k) for k in manual_keys if k in data}
    if manual:
        base = dict(snapshot.resume_data) if snapshot and isinstance(snapshot.resume_data, dict) else {}
        profile_base = dict(snapshot.profile_data) if snapshot and isinstance(snapshot.profile_data, dict) else {}
        for k, v in manual.items():
            if v is None:
                continue
            if k == "skills":
                cleaned = [s.strip() for s in v if isinstance(s, str) and s.strip()]
                cleaned = list(dict.fromkeys(cleaned))
                old_manual = profile_base.get("skills")
                existing_resume = [s for s in (base.get("skills") or []) if isinstance(s, str)]
                if isinstance(old_manual, list):
                    # profile_data.skills is authoritative for manual entries; allow removal.
                    old_manual_norm = {s.lower().strip() for s in old_manual if isinstance(s, str)}
                    resume_only = [s for s in existing_resume if s.lower().strip() not in old_manual_norm]
                    base["skills"] = list(dict.fromkeys([*resume_only, *cleaned]))
                else:
                    # Legacy: no explicit manual set known; additive merge to avoid data loss.
                    base["skills"] = list(dict.fromkeys([*existing_resume, *cleaned]))
                profile_base["skills"] = cleaned
            elif k in ("projects", "education", "experience"):
                cleaned_items = [item for item in v if isinstance(item, dict)]
                old_manual = profile_base.get(k)
                existing_resume = [x for x in (base.get(k) or []) if isinstance(x, dict)]
                if isinstance(old_manual, list):
                    old_keys = {json.dumps(x, sort_keys=True, default=str) for x in old_manual if isinstance(x, dict)}
                    resume_only = [x for x in existing_resume if json.dumps(x, sort_keys=True, default=str) not in old_keys]
                    merged_items = list(resume_only)
                    seen = {json.dumps(x, sort_keys=True, default=str) for x in merged_items}
                    for item in cleaned_items:
                        key = json.dumps(item, sort_keys=True, default=str)
                        if key not in seen:
                            merged_items.append(item)
                            seen.add(key)
                    base[k] = merged_items
                else:
                    # Legacy: additive merge to avoid data loss.
                    seen = {json.dumps(x, sort_keys=True, default=str) for x in existing_resume}
                    for item in cleaned_items:
                        key = json.dumps(item, sort_keys=True, default=str)
                        if key not in seen:
                            existing_resume.append(item)
                            seen.add(key)
                    base[k] = existing_resume
                profile_base[k] = cleaned_items
        data["resume_data"] = base
        data["profile_data"] = profile_base

    evidence_keys = {"resume_data", "profile_data", "github_data", "linkedin_data"}
    evidence_changed = any(k in evidence_keys for k in data.keys())
    if snapshot:
        for k, v in data.items():
            setattr(snapshot, k, v)
        # Only bump freshness timestamp when analysis-relevant evidence changes.
        if evidence_changed:
            snapshot.computed_at = datetime.now(timezone.utc)
    else:
        snapshot = ProfileSnapshot(user_id=user.id, **data)
        db.add(snapshot)

    await db.commit()
    await db.refresh(snapshot)
    return await get_snapshot_endpoint(user=user, db=db)


@router.post("/avatar", response_model=SnapshotResponse)
async def upload_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    ct = (file.content_type or "").lower()
    if ct not in ALLOWED_AVATAR_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only JPG, PNG, and WEBP images are supported")
    content = await _read_upload_with_limit(file, max_bytes=MAX_AVATAR_BYTES, detail="Profile picture is too large. Please upload an image up to 5 MB.")

    ext = ALLOWED_AVATAR_TYPES[ct]
    key = None
    try:
        key = await upload_file_to_s3(uuid.UUID(user.id), f"avatar.{ext}", content)
    except Exception:
        # Fallback when S3 is not configured/reachable: store a small data URL in avatar_key.
        import base64
        key = f"data:{ct};base64,{base64.b64encode(content).decode('ascii')}"

    result = await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))
    snapshot = result.scalar_one_or_none()
    old_key = snapshot.avatar_key if snapshot else None
    if snapshot:
        snapshot.avatar_key = key
        # Avatar is cosmetic; do not invalidate analysis freshness.
    else:
        snapshot = ProfileSnapshot(user_id=user.id, avatar_key=key)
        db.add(snapshot)
    await db.commit()
    await db.refresh(snapshot)

    if old_key and old_key != key:
        try:
            await delete_s3_file(uuid.UUID(user.id), old_key)
        except Exception:
            pass
    return await get_snapshot_endpoint(user=user, db=db)


@router.delete("/avatar", response_model=SnapshotResponse)
async def delete_avatar(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))
    snapshot = result.scalar_one_or_none()
    if snapshot and snapshot.avatar_key:
        old_key = snapshot.avatar_key
        snapshot.avatar_key = None
        # Avatar is cosmetic; do not invalidate analysis freshness.
        await db.commit()
        await db.refresh(snapshot)
        try:
            await delete_s3_file(uuid.UUID(user.id), old_key)
        except Exception:
            pass
    return await get_snapshot_endpoint(user=user, db=db)


@router.post("/resume/analyze", response_model=dict)
async def analyze_resume_endpoint(
    req: ResumeAnalyzeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))
    snapshot = result.scalar_one_or_none()
    if not snapshot or not snapshot.resume_data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No resume found. Upload a resume first.")

    target_role = None
    if req.target_role_id:
        role_result = await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == req.target_role_id))
        target_role = role_result.scalar_one_or_none()
        if not target_role:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target role not found")

    analysis = await analyze_resume(
        db,
        user_id=str(user.id),
        resume_data=snapshot.resume_data,
        target_role=target_role,
        job_description=req.job_description,
    )
    return {"status": "ok", "analysis": analysis, "target_role": target_role.name if target_role else None}


@router.post("/resume/build/preview", response_model=dict)
async def resume_build_preview(
    req: ResumeBuildRequest,
    user: User = Depends(get_current_user),
):
    normalized = normalize_resume(req.resume)
    return {"status": "ok", "html": render_resume_html(normalized), "resume": normalized}


@router.post("/resume/build/export")
async def resume_build_export(
    req: ResumeBuildRequest,
    user: User = Depends(get_current_user),
):
    pdf = build_resume_pdf(req.resume)
    name = normalize_resume(req.resume).get("name") or "resume"
    safe = "".join(c for c in name if c.isalnum() or c in (" ", "-", "_")).strip().replace(" ", "_") or "resume"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe}.pdf"'},
    )


@router.get("/export")
async def export_my_data(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Export current user's data (data portability)."""
    snapshot_result = await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))
    snapshot = snapshot_result.scalar_one_or_none()
    from backend.models.github import GitHubToken as _GitHubToken
    github_result = await db.execute(select(_GitHubToken).where(_GitHubToken.user_id == user.id))
    github = github_result.scalar_one_or_none()
    return {
        "user": {"id": str(user.id), "email": user.email, "role": user.role.value, "created_at": user.created_at.isoformat() if user.created_at else None},
        "profile_snapshot": {
            "resume_data": snapshot.resume_data if snapshot else None,
            "github_data": snapshot.github_data if snapshot else None,
            "linkedin_data": snapshot.linkedin_data if snapshot else None,
            "computed_at": snapshot.computed_at.isoformat() if snapshot and snapshot.computed_at else None,
        } if snapshot else None,
        "github_connection": {"github_username": github.github_username} if github else None,
    }


@router.get("/progress-summary")
async def progress_summary(
    target_role_id: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Authoritative progress summary for dashboard/readiness (FastAPI-side)."""
    from backend.models.gap import GapReport
    from backend.models.roadmap import Roadmap, RoadmapMilestone
    from backend.models.challenge import ChallengeAttempt, UserProblemProgress
    from backend.models.interview import InterviewSession

    snap = (await db.execute(
        select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id).order_by(ProfileSnapshot.computed_at.desc()).limit(1)
    )).scalar_one_or_none()

    resume = (snap.resume_data or {}) if snap and isinstance(snap.resume_data, dict) else {}
    def has_text(v):
        return isinstance(v, str) and v.strip() != ""
    def has_items(v):
        return isinstance(v, list) and len(v) > 0
    sections = [has_text(resume.get("name")), has_text(resume.get("summary")), has_items(resume.get("skills")),
                has_items(resume.get("experience")), has_items(resume.get("education")), has_items(resume.get("projects"))]
    profile_completion = round((sum(1 for x in sections if x) / len(sections)) * 100)

    gap = None
    target_role_name = None
    gap_stale = False
    gap_stale_reason = None
    if snap:
        gap_q = select(GapReport).where(GapReport.snapshot_id == snap.id)
        if target_role_id:
            gap_q = gap_q.where(GapReport.target_role_id == target_role_id)
        gap_q = gap_q.order_by(GapReport.created_at.desc()).limit(1)
        gap = (await db.execute(gap_q)).scalar_one_or_none()
        if gap:
            from backend.models.target_role import TargetRoleProfile
            role = (await db.execute(select(TargetRoleProfile).where(TargetRoleProfile.id == gap.target_role_id))).scalar_one_or_none()
            target_role_name = role.name if role else None
            try:
                snap_at = snap.computed_at
                rep_at = gap.created_at
                if snap_at and rep_at:
                    if snap_at.tzinfo is None:
                        snap_at = snap_at.replace(tzinfo=timezone.utc)
                    if rep_at.tzinfo is None:
                        rep_at = rep_at.replace(tzinfo=timezone.utc)
                    if snap_at > rep_at:
                        gap_stale = True
                        gap_stale_reason = "Profile changed after this analysis. Re-run gap analysis for fresh results."
            except Exception:
                gap_stale = False

    roadmap = None
    milestones = []
    if gap:
        roadmap = (await db.execute(select(Roadmap).where(Roadmap.gap_report_id == gap.id))).scalar_one_or_none()
        if roadmap:
            milestones = (await db.execute(select(RoadmapMilestone).where(RoadmapMilestone.roadmap_id == roadmap.id))).scalars().all()

    solved = (await db.execute(select(UserProblemProgress).where(UserProblemProgress.user_id == user.id, UserProblemProgress.status == "solved"))).scalars().all()
    attempts = (await db.execute(select(ChallengeAttempt).where(ChallengeAttempt.user_id == user.id))).scalars().all()
    interviews = (await db.execute(select(InterviewSession).where(InterviewSession.user_id == user.id))).scalars().all()

    total_ms = len(milestones)
    done_ms = sum(1 for m in milestones if m.status == "done")
    return {
        "profile_completion": profile_completion,
        "gap": {
            "id": gap.id,
            "target_role_id": gap.target_role_id,
            "target_role_name": target_role_name,
            "created_at": gap.created_at.isoformat() if gap and gap.created_at else None,
            "gaps_count": len(gap.gaps or []),
            "stale": gap_stale,
            "stale_reason": gap_stale_reason,
        } if gap else None,
        "roadmap": {
            "id": roadmap.id,
            "status": getattr(roadmap, "status", "ready"),
            "total_milestones": total_ms,
            "completed_milestones": done_ms,
            "progress_percent": round((done_ms / total_ms) * 100) if total_ms else 0,
            "created_at": roadmap.created_at.isoformat() if roadmap.created_at else None,
            "gap_report_id": roadmap.gap_report_id,
        } if roadmap else None,
        "coding": {
            "solved_count": len(solved),
            "attempt_count": len(attempts),
            "unique_solved_challenges": len({p.challenge_id for p in solved}),
        },
        "interviews": {"count": len(interviews), "completed_count": sum(1 for i in interviews if getattr(i, "status", None) == "completed")},
    }


@router.delete("/account")
async def delete_my_account(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete account PII and revoke access (right to erasure)."""
    from backend.models.mentor import MentorMessage, MentorConversation
    from backend.models.github import GitHubToken as _GitHubToken
    from backend.models.roadmap import Roadmap

    # remove profile assets
    snap_result = await db.execute(select(ProfileSnapshot).where(ProfileSnapshot.user_id == user.id))
    snap = snap_result.scalar_one_or_none()
    if snap:
        for key in [snap.avatar_key, getattr(snap, "resume_file_key", None)]:
            if key:
                try:
                    await delete_s3_file(uuid.UUID(user.id), key)
                except Exception:
                    pass
        await db.delete(snap)

    gh_result = await db.execute(select(_GitHubToken).where(_GitHubToken.user_id == user.id))
    gh = gh_result.scalar_one_or_none()
    if gh:
        await db.delete(gh)

    for model in [MentorMessage, MentorConversation, Roadmap]:
        rows = (await db.execute(select(model).where(model.user_id == user.id))).scalars().all()
        for row in rows:
            await db.delete(row)

    user.is_active = False
    user.token_version = (user.token_version or 0) + 1
    user.email = f"deleted-{user.id}@deleted.local"
    user.password_hash = None
    await db.commit()
    return {"status": "deleted"}


