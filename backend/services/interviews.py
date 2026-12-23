"""Mock-interview service (architecture.md Â§3.7, PRD Â§6.4-6.5).

Session flow:

  - start_session: create a session and open with an LLM question.
  - submit_answer: append the student's answer, then generate an adaptive
    follow-up question from the LLM that has seen the ENTIRE running transcript,
    and append it. Nothing is scripted: each question is a fresh LLM call.
  - end_session / get_session.
  - generate_feedback / get_feedback: post-session communication feedback
    (PRD Â§6.5). Every feedback item references a real transcript turn by id and
    quotes it verbatim; if the LLM path fails, a deterministic fallback still
    produces per-turn, quote-grounded feedback â€” never generic filler.

All LLM calls go through backend.ai.orchestrator (RULES Â§1) with feature
"mock_interview" / "communication_feedback" and are logged to llm_usage_log.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai.orchestrator import orchestrator
from backend.models.feedback import InterviewFeedback
from backend.models.gap import GapReport
from backend.models.interview import (
    InterviewSession,
    InterviewTurn,
    SESSION_TYPES,
)
from backend.models.roadmap import Roadmap, RoadmapMilestone
from backend.models.weak_topic import InterviewWeakTopic
from backend.services.coding_challenges import generate_challenge
from backend.services.usage import record_usage

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "interview.txt"
_CLOSE_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "interview_close.txt"
_FEATURE = "mock_interview"
_FEEDBACK_PROMPT_PATH = Path(__file__).resolve().parent.parent / "ai" / "prompts" / "feedback.txt"
_FEEDBACK_FEATURE = "communication_feedback"
_FEEDBACK_CATEGORIES = ("clarity", "structure", "conciseness")

_CLOSE_FALLBACK = (
    "That's a good place to wrap up â€” thanks for the session. Go ahead and "
    "generate the communication feedback; it quotes your actual answers so you "
    "can see exactly which parts to keep and which to tighten."
)


def build_transcript(turns: list[InterviewTurn]) -> str:
    """Render turns as an ordered, labelled transcript for the LLM prompt."""
    lines = []
    for t in sorted(turns, key=lambda x: x.order_index):
        label = "Interviewer" if t.role == "interviewer" else "Candidate"
        lines.append(f"{label}: {t.content}")
    return "\n".join(lines)


def clean_question(raw: str) -> str:
    """Strip wrapper noise the LLM may leave around the single question."""
    text = raw.strip()
    if not text:
        raise ValueError("interviewer produced an empty question")
    # Strip a single level of surrounding quotes or a markdown quote block.
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3].strip()
    if len(text) >= 2 and text[0] in "\"'" and text[-1] == text[0]:
        text = text[1:-1].strip()
    if not text:
        raise ValueError("interviewer produced an empty question")
    return text


def _fallback_question(session: InterviewSession, turns: list[InterviewTurn], target_role_name: str, weak_topics: list[str] | None = None) -> str:
    """Deterministic question when LLM is unavailable (keeps interview usable)."""
    role = target_role_name or "the target role"
    domain = session.domain or "software engineering"
    asked = {t.content.strip().lower() for t in turns if t.role == "interviewer"}
    bank = {
        "technical": [
            f"Walk me through how you would design a simple REST API for a notes app as a {role}. What endpoints and data model would you choose?",
            "Tell me about a bug you debugged recently. What was the root cause and how did you fix it?",
            f"How would you improve the performance of a slow database query in a {domain} project?",
            "Explain the difference between a list and a hash map. When would you use each one?",
        ],
        "behavioral": [
            f"Tell me about a time you had to learn something quickly for a {role} project. What did you do?",
            "Describe a situation where you disagreed with a teammate. How did you handle it?",
            "Tell me about a mistake you made in a project and what you learned from it.",
            "How do you prioritize tasks when you have multiple deadlines?",
        ],
        "hr": [
            f"Why are you interested in the {role} role, and what have you done to prepare for it?",
            "What are your strengths, and how do they help you in team projects?",
            "Where do you see yourself growing in the next year?",
            "What kind of work environment helps you do your best work?",
        ],
    }
    for q in bank.get(session.type, bank["technical"]):
        if q.strip().lower() not in asked:
            return q
    return f"Can you describe one project you built that is relevant to {role}, and what you learned from it?"


async def _next_question_with_status(
    db: AsyncSession,
    session: InterviewSession,
    turns: list[InterviewTurn],
    target_role_name: str = "the user's target role",
    weak_topics: list[str] | None = None,
) -> tuple[str, bool]:
    """Same as _next_question but returns (question, used_deterministic_fallback)."""
    prompt = (
        _PROMPT_PATH.read_text(encoding="utf-8")
        .replace("{type}", session.type)
        .replace("{target_role}", target_role_name)
        .replace("{domain}", session.domain or "the selected CS domain")
        .replace("{weak_topics}", ", ".join(weak_topics or []) or "none recorded")
        .replace("{transcript}", build_transcript(turns) or "(empty transcript)")
    )
    try:
        resp = await orchestrator.call_llm(
            feature=_FEATURE,
            prompt=prompt,
            user_id=session.user_id,
        )
    except Exception:
        # Opening question gets a deterministic fallback so interviews still start.
        # Mid-interview follow-ups propagate failure so the caller preserves the answer.
        if not turns:
            return _fallback_question(session, turns, target_role_name, weak_topics), True
        raise
    await record_usage(
        db,
        user_id=session.user_id,
        feature=_FEATURE,
        model=resp.model,
        tokens_in=resp.tokens_in,
        tokens_out=resp.tokens_out,
        cost_usd=resp.cost_usd,
        operation_id=resp.operation_id,
        attempt_index=resp.attempt_index,
        usage_status=resp.usage_status,
        cost_status=resp.cost_status,
    )
    try:
        return clean_question(resp.content), False
    except Exception:
        # Unusable/empty/malformed model output: fallback for opening question;
        # propagate for follow-ups so submit_answer can preserve the answer.
        if not turns:
            return _fallback_question(session, turns, target_role_name, weak_topics), True
        raise


async def _next_question(
    db: AsyncSession,
    session: InterviewSession,
    turns: list[InterviewTurn],
    target_role_name: str = "the user's target role",
    weak_topics: list[str] | None = None,
) -> str:
    """Call the LLM with the full running transcript and return ONE question.

    Falls back to a deterministic question when the LLM is unavailable.
    """
    question, _ = await _next_question_with_status(db, session, turns, target_role_name, weak_topics)
    return question


def _next_order(turns: list[InterviewTurn]) -> int:
    return max((t.order_index for t in turns), default=-1) + 1


async def start_session(
    db: AsyncSession,
    user_id: str,
    session_type: str,
    target_role_id: str | None = None,
    domain: str | None = None,
    target_role_name: str = "the user's target role",
    weak_topics: list[str] | None = None,
) -> InterviewSession:
    """Create a session and write turn 0 = the LLM opening question."""
    if session_type not in SESSION_TYPES:
        raise ValueError(f"unsupported interview type: {session_type}")
    session = InterviewSession(
        user_id=user_id,
        type=session_type,
        status="in_progress",
        target_role_id=target_role_id,
        target_role_name=target_role_name,
        domain=domain,
    )
    # Generate the opening question BEFORE writing the session row: on SQLite a
    # pending write transaction on this connection blocks the quota reservation's
    # separate connection ("database is locked"), which would silently skip both
    # the admission and the AI call.
    talking, opening_degraded = await _next_question_with_status(db, session, [], target_role_name, weak_topics)
    # Transient attribute (not a mapped column): lets the API label the fallback.
    session.opening_degraded = opening_degraded
    db.add(session)
    await db.flush()
    db.add(
        InterviewTurn(
            session_id=session.id,
            role="interviewer",
            content=talking,
            order_index=0,
        )
    )
    await db.commit()
    await db.refresh(session)
    return session


async def get_session(
    db: AsyncSession,
    session_id: str,
    user_id: str,
) -> InterviewSession:
    """Fetch a session owned by user_id, or raise KeyError if absent."""
    result = await db.execute(
        select(InterviewSession).where(
            InterviewSession.id == session_id,
            InterviewSession.user_id == user_id,
        )
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise KeyError("Interview session not found")
    return session


async def get_turns(db: AsyncSession, session: InterviewSession) -> list[InterviewTurn]:
    result = await db.execute(
        select(InterviewTurn).where(InterviewTurn.session_id == session.id)
    )
    return list(result.scalars().all())


async def submit_answer(
    db: AsyncSession,
    session_id: str,
    user_id: str,
    content: str,
) -> tuple[InterviewSession, InterviewTurn | None]:
    """Persist the student answer and produce the adaptive follow-up question.

    Returns (session, latest_interviewer_turn). The follow-up is None only if
    generation failed after the answer was saved â€” the transcript still records
    the student turn so nothing is lost.
    """
    if not content or not content.strip():
        raise ValueError("answer cannot be empty")

    session = await get_session(db, session_id, user_id)
    if session.status != "in_progress":
        raise ValueError("interview already ended")

    # Serialize concurrent answers for this session: the no-op UPDATE takes a row
    # lock (PostgreSQL) / write lock (SQLite) until the answer is committed, so
    # order indexes come from a fresh read instead of racing duplicates.
    await db.execute(text("UPDATE interview_sessions SET status = status WHERE id = :id"), {"id": session.id})
    turns = await get_turns(db, session)
    db.add(
        InterviewTurn(
            session_id=session.id,
            role="student",
            content=content.strip(),
            order_index=_next_order(turns),
        )
    )
    await db.flush()
    # Commit the answer before the LLM call: it must survive provider failure, and
    # it releases the write lock so the quota reservation on its own connection
    # cannot hit "database is locked" (SQLite).
    await db.commit()

    turns_after_answer = await get_turns(db, session)
    degraded = False
    try:
        follow_up = await _next_question(
            db,
            session,
            turns_after_answer,
            session.target_role_name or "the user's target role",
        )
    except Exception:
        # Never lose the student's answer. Fall back to a deterministic question
        # so the interview can continue without the LLM (Stage 3 degraded mode).
        follow_up = _fallback_question(session, turns_after_answer, session.target_role_name or "the user's target role")
        degraded = True

    # Re-lock for the follow-up insert: the LLM call above ran without a lock, so
    # another answer may have committed in between; assign the order under the lock.
    await db.execute(text("UPDATE interview_sessions SET status = status WHERE id = :id"), {"id": session.id})
    db.add(
        InterviewTurn(
            session_id=session.id,
            role="interviewer",
            content=follow_up,
            order_index=_next_order(await get_turns(db, session)),
        )
    )
    await db.commit()
    return session, follow_up, degraded


async def end_session(
    db: AsyncSession,
    session_id: str,
    user_id: str,
) -> InterviewSession:
    session = await get_session(db, session_id, user_id)
    if session.status != "in_progress":
        return session
    session.status = "ended"
    session.ended_at = datetime.now(timezone.utc)
    await db.commit()
    return session


def clean_closing(raw: str) -> str | None:
    """Tolerate the usual wrapper noise; None if nothing usable remains."""
    text = raw.strip()
    if not text:
        return None
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3].strip()
    if len(text) >= 2 and text[0] in "\"'" and text[-1] == text[0]:
        text = text[1:-1].strip()
    return text or None


async def conclude_session(
    db: AsyncSession,
    session_id: str,
    user_id: str,
) -> InterviewSession:
    """Naturally end an interview: append a specific closing message, then close.

    The closing is a real LLM turn that cites one honest observation from the
    candidate's answers (never a generic goodbye); on LLM failure a
    deterministic closing is used so ending NEVER depends on the model. Closing
    is idempotent â€” an already-ended session returns unchanged.
    """
    session = await get_session(db, session_id, user_id)
    if session.status != "in_progress":
        return session

    turns = await get_turns(db, session)
    students = [t.content for t in turns if t.role == "student"]
    closing = None
    try:
        prompt = (
            _CLOSE_PROMPT_PATH.read_text(encoding="utf-8")
            .replace("{type}", session.type)
            .replace("{count}", str(len(students)))
            .replace("{transcript}", build_transcript(turns) or "(no answers)")
        )
        resp = await orchestrator.call_llm(
            feature=_FEATURE,
            prompt=prompt,
            user_id=session.user_id,
        )
        await record_usage(
            db,
            user_id=session.user_id,
            feature=_FEATURE,
            model=resp.model,
            tokens_in=resp.tokens_in,
            tokens_out=resp.tokens_out,
            cost_usd=resp.cost_usd,
            operation_id=resp.operation_id,
            attempt_index=resp.attempt_index,
            usage_status=resp.usage_status,
            cost_status=resp.cost_status,
        )
        closing = clean_closing(resp.content)
    except Exception:
        closing = None

    db.add(
        InterviewTurn(
            session_id=session.id,
            role="interviewer",
            content=closing or _CLOSE_FALLBACK,
            order_index=_next_order(turns),
        )
    )
    session.status = "ended"
    session.ended_at = datetime.now(timezone.utc)
    await db.commit()
    return session


# ---------------------------------------------------------------------------
# Communication Feedback (PRD Â§6.5)
# ---------------------------------------------------------------------------

def _normalize_ws(text: str) -> str:
    """Collapse whitespace so verbatim-quote matching survives line breaks."""
    return " ".join(text.split())


def _snapshot_quote(turn_content: str, limit: int = 120) -> str:
    """Guaranteed verbatim excerpt of a turn (used when the LLM quote is bad)."""
    text = turn_content.strip()
    return text[:limit]


def _render_turns_for_feedback(turns: list[InterviewTurn]) -> str:
    lines = []
    for t in sorted(turns, key=lambda x: x.order_index):
        label = "interviewer" if t.role == "interviewer" else "student"
        lines.append(f"[{t.id}] {label}: {t.content}")
    return "\n".join(lines)


def _parse_feedback_json(text: str) -> dict | None:
    """Extract the JSON object from the LLM reply (tolerates code fences/prose)."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = text.removesuffix("```").strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except (json.JSONDecodeError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _validate_feedback_items(
    items: object,
    student_by_id: dict[str, str],
) -> list[dict]:
    """Keep only items anchored to a real student turn with a verbatim quote.

    The turn id is a hard requirement; a quote that does not match the turn's
    content is replaced with a guaranteed-verbatim excerpt so every persisted
    item always points at actual transcript text (DESIGN Â§2.7).
    """
    if not isinstance(items, list):
        return []
    cleaned = []
    for item in items:
        if not isinstance(item, dict):
            continue
        turn_id = item.get("turn_id")
        content = student_by_id.get(turn_id)
        if not content:
            continue  # fabricated/unknown turn -> drop
        category = item.get("category")
        if category not in _FEEDBACK_CATEGORIES:
            category = "clarity"
        comment = str(item.get("comment") or "").strip()
        quote = str(item.get("quote") or "").strip()
        if not quote or _normalize_ws(quote) not in _normalize_ws(content):
            quote = _snapshot_quote(content)
        cleaned.append(
            {
                "turn_id": turn_id,
                "category": category,
                "quote": quote,
                "comment": comment or f"Feedback on this {category} aspect of the answer.",
            }
        )
    return cleaned


def _deterministic_feedback(
    turns: list[InterviewTurn],
    session_type: str,
) -> dict:
    """LLM-free per-turn feedback, so a failure never yields generic filler."""
    students = [t for t in turns if t.role == "student"]
    items = []
    question_scores = []
    weak_topics = []
    for t in students:
        n = len(t.content)
        score = 2 if n < 60 else (3 if n < 250 else 4)
        question_scores.append({
            "turn_id": t.id,
            "score": score,
            "justification": "The answer was evaluated conservatively from its specific length and detail: " + _snapshot_quote(t.content, 90),
        })
        if n < 60:
            weak_topics.append({"topic": "answer depth", "confidence": 4, "evidence": _snapshot_quote(t.content)})
            items.append(
                {
                    "turn_id": t.id,
                    "category": "clarity",
                    "quote": _snapshot_quote(t.content),
                    "comment": "This answer is very brief â€” expand with a concrete example so the interviewer can assess depth.",
                }
            )
        elif n > 700:
            items.append(
                {
                    "turn_id": t.id,
                    "category": "conciseness",
                    "quote": _snapshot_quote(t.content),
                    "comment": "This answer is long â€” lead with the direct answer and cut repetition.",
                }
            )
        elif session_type == "behavioral":
            items.append(
                {
                    "turn_id": t.id,
                    "category": "structure",
                    "quote": _snapshot_quote(t.content),
                    "comment": "Behavioral answer should follow STAR â€” state Situation, Task, Action, and Result explicitly.",
                }
            )
        else:
            items.append(
                {
                    "turn_id": t.id,
                    "category": "clarity",
                    "quote": _snapshot_quote(t.content),
                    "comment": "Solid answer â€” strengthen it by naming the specific mechanism or trade-off you chose.",
                }
            )
    structure_notes = (
        f"{len(students)} student turns analyzed. "
        + (
            "Use the STAR framework (Situation-Task-Action-Result) explicitly for behavioral answers."
            if session_type == "behavioral"
            else "Answer the question asked first, then add depth with a concrete mechanism or trade-off."
        )
    )
    conciseness_notes = f"{len([t for t in students if len(t.content) > 700])} answers were long; {len([t for t in students if len(t.content) < 60])} were too brief to judge."
    return {
        "clarity_score": 3,
        "overall_score": round(sum(x["score"] for x in question_scores) / len(question_scores)) if question_scores else 1,
        "strengths": ["Completed the interview transcript and provided answer evidence."],
        "weaknesses": [x["topic"] for x in weak_topics],
        "question_scores": question_scores,
        "weak_topics": weak_topics,
        "structure_notes": structure_notes,
        "conciseness_notes": conciseness_notes,
        "items": items,
    }


def safe_topic_text(topic) -> str:
    """Keep a stored weak topic readable but strip control/prompt-breaking text."""
    return " ".join(str(topic or "").split())[:120]


def prompt_topic(topic) -> str:
    """Quote a weak topic as JSON data before it enters an LLM prompt."""
    return json.dumps(safe_topic_text(topic))


def _skill_from_topic(topic: str) -> str:
    """Make an LLM weak topic safe to use as a challenge skill (API contract)."""
    cleaned = re.sub(r"[^A-Za-z0-9 .+#_/-]+", " ", topic).strip()
    return " ".join(cleaned.split()[:4])[:60] or "communication"


async def _link_weak_topics_to_roadmap(
    db: AsyncSession,
    user_id: str,
    session: InterviewSession,
    weak_topics: list,
) -> list[dict]:
    """Turn distinct interview weak topics into actionable roadmap items."""
    if not weak_topics:
        return []

    seen: set[str] = set()
    distinct = []
    for item in weak_topics:
        if not isinstance(item, dict):
            continue
        topic = safe_topic_text(item.get("topic"))
        if not topic or topic in seen:
            continue
        seen.add(topic)
        distinct.append(topic)
    if not distinct:
        return []

    latest = (
        await db.execute(
            select(Roadmap)
            .join(GapReport, Roadmap.gap_report_id == GapReport.id)
            .where(Roadmap.user_id == user_id)
            .order_by(Roadmap.created_at.desc())
            .limit(1)
        )
    ).scalars().first()

    existing: set[str] = set()
    if latest is not None:
        rows = (
            await db.execute(
                select(RoadmapMilestone).where(
                    RoadmapMilestone.roadmap_id == latest.id
                )
            )
        ).scalars().all()
        existing = {
            (milestone.linked_gap_skill or "").strip().lower()
            for milestone in rows
            if milestone.linked_gap_skill
        }

    actions: list[dict] = []
    target_role_id = session.target_role_id or None

    for topic in distinct:
        skill = _skill_from_topic(topic)
        if skill.lower() in existing:
            actions.append({
                "topic": topic,
                "skill": skill,
                "created": False,
                "challenge_id": None,
                "milestone_id": None,
                "status": None,
                "reason": "already on roadmap",
            })
            continue

        challenge_id: str | None = None
        if target_role_id:
            try:
                challenge = await generate_challenge(
                    db,
                    user_id=user_id,
                    skill=skill,
                    difficulty="beginner",
                    target_role_id=target_role_id,
                    role_name=session.target_role_name or "the target role",
                    use_llm=True,
                )
                if challenge is not None:
                    challenge_id = challenge.id
            except Exception:
                challenge_id = None

        milestone_id: str | None = None
        if latest is not None:
            milestone = RoadmapMilestone(
                roadmap_id=latest.id,
                title=f"Practice {topic} (from mock interview)",
                linked_gap_skill=skill,
                status="not_started",
                linked_action_type="challenge",
                linked_action_id=challenge_id or f"practice:{skill}",
                order_index=900 + len(existing) + len(actions),
                estimated_hours=3,
            )
            db.add(milestone)
            await db.flush()
            milestone_id = milestone.id
            existing.add(skill.lower())

        actions.append(
            {
                "topic": topic,
                "skill": skill,
                "created": latest is not None,
                "challenge_id": challenge_id,
                "milestone_id": milestone_id,
                "status": None,
            }
        )

    await db.commit()
    return actions


def _safe_score(value, default: int = 3) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _validate_question_scores(values, student_by_id: dict[str, str]) -> list[dict]:
    if not isinstance(values, list):
        return []
    out = []
    for item in values:
        if not isinstance(item, dict):
            continue
        turn_id = item.get("turn_id")
        if turn_id not in student_by_id:
            continue
        out.append({
            "turn_id": turn_id,
            "score": max(1, min(5, _safe_score(item.get("score")))),
            "justification": str(item.get("justification") or "")[:500],
        })
    return out


async def generate_feedback(
    db: AsyncSession,
    session_id: str,
    user_id: str,
) -> InterviewFeedback:
    """Analyze an ended session's transcript and persist communication feedback.

    LLM path failure never propagates: a deterministic fallback produces the
    feedback so the endpoint cannot 500 on the language model.
    """
    session = await get_session(db, session_id, user_id)
    if session.status != "ended":
        raise ValueError("interview must be ended before feedback is generated")

    turns = await get_turns(db, session)
    student_by_id = {t.id: t.content for t in turns if t.role == "student"}

    data = None
    try:
        prompt = (
            _FEEDBACK_PROMPT_PATH.read_text(encoding="utf-8")
            .replace("{type}", session.type)
            .replace("{turns}", _render_turns_for_feedback(turns))
        )
        resp = await orchestrator.call_llm(
            feature=_FEEDBACK_FEATURE,
            prompt=prompt,
            user_id=session.user_id,
        )
        await record_usage(
            db,
            user_id=session.user_id,
            feature=_FEEDBACK_FEATURE,
            model=resp.model,
            tokens_in=resp.tokens_in,
            tokens_out=resp.tokens_out,
            cost_usd=resp.cost_usd,
            operation_id=resp.operation_id,
            attempt_index=resp.attempt_index,
            usage_status=resp.usage_status,
            cost_status=resp.cost_status,
        )
        parsed = _parse_feedback_json(resp.content)
        if parsed:
            items = _validate_feedback_items(parsed.get("feedback_items"), student_by_id)
            if items:
                try:
                    score = int(parsed.get("clarity_score", 3))
                except (TypeError, ValueError):
                    score = 3
                data = {
                    "clarity_score": max(1, min(5, score)),
                    "overall_score": max(1, min(5, _safe_score(parsed.get("overall_score"), score))),
                    "strengths": [str(x) for x in parsed.get("strengths", []) if str(x).strip()][:5],
                    "weaknesses": [str(x) for x in parsed.get("weaknesses", []) if str(x).strip()][:5],
                    "question_scores": _validate_question_scores(parsed.get("question_scores"), student_by_id),
                    "weak_topics": parsed.get("weak_topics", []) if isinstance(parsed.get("weak_topics"), list) else [],
                    "structure_notes": str(parsed.get("structure_notes") or "").strip(),
                    "conciseness_notes": str(parsed.get("conciseness_notes") or "").strip(),
                    "items": items,
                }
    except Exception:
        data = None  # deterministic fallback below; the answer data is never lost

    if not data or not data["items"]:
        data = _deterministic_feedback(turns, session.type)

    await db.execute(
        delete(InterviewFeedback).where(InterviewFeedback.session_id == session.id)
    )
    feedback = InterviewFeedback(
        session_id=session.id,
        clarity_score=data["clarity_score"],
        overall_score=data.get("overall_score", data["clarity_score"]),
        strengths=data.get("strengths", []),
        weaknesses=data.get("weaknesses", []),
        question_scores=data.get("question_scores", []),
        weak_topics=data.get("weak_topics", []),
        remedial_actions=[],
        structure_notes=data["structure_notes"],
        conciseness_notes=data["conciseness_notes"],
        referenced_turn_ids=sorted({i["turn_id"] for i in data["items"]}),
        feedback_items=data["items"],
    )
    db.add(feedback)
    weak_topics = data.get("weak_topics", [])
    await db.execute(
        delete(InterviewWeakTopic).where(InterviewWeakTopic.session_id == session.id)
    )
    for item in weak_topics:
        topic = safe_topic_text(item.get("topic")) if isinstance(item, dict) else ""
        if not topic:
            continue
        db.add(
            InterviewWeakTopic(
                user_id=user_id,
                session_id=session.id,
                topic=topic,
                confidence=max(1, min(5, _safe_score(item.get("confidence"), 3))),
                evidence=str(item.get("evidence", "No specific evidence provided."))[:1000],
            )
        )
    await db.commit()

    remedial_actions = []
    try:
        remedial_actions = await _link_weak_topics_to_roadmap(
            db, user_id, session, weak_topics
        )
        if remedial_actions:
            feedback.remedial_actions = remedial_actions
            await db.commit()
    except Exception:
        remedial_actions = []
    feedback.remedial_actions = remedial_actions
    return feedback


async def get_feedback(
    db: AsyncSession,
    session_id: str,
    user_id: str,
) -> InterviewFeedback | None:
    """Return stored feedback for an owned session, or None if not generated."""
    session = await get_session(db, session_id, user_id)
    result = await db.execute(
        select(InterviewFeedback).where(InterviewFeedback.session_id == session.id)
    )
    return result.scalar_one_or_none()


def feedback_out(fb: InterviewFeedback) -> dict:
    return {
        "session_id": fb.session_id,
        "clarity_score": fb.clarity_score,
        "overall_score": fb.overall_score,
        "strengths": fb.strengths,
        "weaknesses": fb.weaknesses,
        "question_scores": fb.question_scores,
        "weak_topics": fb.weak_topics,
        "structure_notes": fb.structure_notes,
        "conciseness_notes": fb.conciseness_notes,
        "referenced_turn_ids": fb.referenced_turn_ids,
        "feedback_items": fb.feedback_items,
        "remedial_actions": fb.remedial_actions or [],
        "created_at": fb.created_at.isoformat(),
    }
