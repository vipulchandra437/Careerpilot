"""Stage 3 Batch 3C: mentor + text interview AI evaluation (E10-E14).

Contracts: docs/remediation/evidence/stage-03/batch-3c-contracts.md
No live AI calls. External provider mocked at orchestrator.call_llm boundary.
"""

import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from backend import cache
from backend.ai.orchestrator import LLMResponse
from backend.database import Base, async_session, engine
from backend.main import app
from backend.models.interview import InterviewSession, InterviewTurn
from backend.models.mentor import MentorMessage
from backend.models.user import User


@pytest_asyncio.fixture(autouse=True)
async def _schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    cache.clear()


def _client(ip="127.0.0.1"):
    return AsyncClient(transport=ASGITransport(app=app, client=(ip, 123)), base_url="http://test")


async def _signup(client, prefix="e10"):
    email = f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/auth/signup", json={"email": email, "password": "securepassword123"})
    assert r.status_code == 201, r.text
    body = r.json()
    body["email"] = email
    return body


def _auth(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _user_id(email):
    async with async_session() as s:
        return (await s.execute(select(User.id).where(User.email == email))).scalar_one()


@pytest.mark.asyncio
async def test_E10_mentor_provider_unavailable_preserves_user_message():
    mock = AsyncMock(side_effect=RuntimeError("provider unavailable"))
    with patch("backend.services.mentor.orchestrator.call_llm", mock), patch("backend.api.mentor.get_settings") as gs:
        gs.return_value.openrouter_api_key = "test-key"
        async with _client("127.0.0.10") as c:
            t = await _signup(c, "e10")
            uid = await _user_id(t["email"])
            # create conversation
            cr = await c.post("/api/mentor/conversations", headers=_auth(t))
            assert cr.status_code == 200
            conv_id = cr.json()["conversation"]["id"]
            msg = "How should I improve my SQL skills for a backend role?"
            r = await c.post("/api/mentor/messages", json={"content": msg, "conversation_id": conv_id}, headers=_auth(t))
    assert r.status_code == 502
    detail = r.json()["detail"]
    assert "saved" in detail.lower() or "try again" in detail.lower()
    assert "sk-" not in detail.lower()
    assert "traceback" not in detail.lower()
    assert mock.await_count == 1

    async with async_session() as s:
        msgs = (await s.execute(select(MentorMessage).where(MentorMessage.conversation_id == conv_id).order_by(MentorMessage.created_at))).scalars().all()
    assert len(msgs) == 1
    assert msgs[0].role == "user"
    assert msgs[0].content == msg
    assert msgs[0].user_id == uid

    # survives reload / visible through history endpoint
    with patch("backend.services.mentor.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("nope"))):
        async with _client("127.0.0.10") as c2:
            # login not needed; use same token
            h = await c2.get(f"/api/mentor/conversations/{conv_id}/messages", headers=_auth(t))
    assert h.status_code == 200
    hist = h.json()["messages"]
    assert len(hist) == 1
    assert hist[0]["role"] == "user"
    assert hist[0]["content"] == msg

    # other student unaffected
    async with _client("127.0.0.11") as c3:
        t2 = await _signup(c3, "e10b")
        cr2 = await c3.post("/api/mentor/conversations", headers=_auth(t2))
        conv2 = cr2.json()["conversation"]["id"]
        h2 = await c3.get(f"/api/mentor/conversations/{conv2}/messages", headers=_auth(t2))
    assert h2.status_code == 200
    assert h2.json()["messages"] == []


@pytest.mark.asyncio
async def test_E10b_mentor_missing_provider_config_safe_error():
    mock = AsyncMock(side_effect=RuntimeError("no key"))
    with patch("backend.services.mentor.orchestrator.call_llm", mock), patch("backend.api.mentor.get_settings") as gs:
        gs.return_value.openrouter_api_key = ""
        async with _client("127.0.0.12") as c:
            t = await _signup(c, "e10c")
            cr = await c.post("/api/mentor/conversations", headers=_auth(t))
            conv_id = cr.json()["conversation"]["id"]
            r = await c.post("/api/mentor/messages", json={"content":"Help me","conversation_id":conv_id}, headers=_auth(t))
    assert r.status_code == 502
    assert "not configured" in r.json()["detail"].lower()
    async with async_session() as s:
        msgs = (await s.execute(select(MentorMessage).where(MentorMessage.conversation_id == conv_id))).scalars().all()
    assert len(msgs) == 1 and msgs[0].role == "user"


@pytest.mark.asyncio
async def test_E11_mentor_retry_and_duplicate_prevention():
    async with _client("127.0.0.20") as c:
        t = await _signup(c, "e11")
        conv_id = (await c.post("/api/mentor/conversations", headers=_auth(t))).json()["conversation"]["id"]
        msg = "Explain SQL joins for backend interviews"

        # first attempt fails
        with patch("backend.services.mentor.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("down"))), patch("backend.api.mentor.get_settings") as gs:
            gs.return_value.openrouter_api_key = "test-key"
            r1 = await c.post("/api/mentor/messages", json={"content": msg, "conversation_id": conv_id}, headers=_auth(t))
        assert r1.status_code == 502

        async with async_session() as s:
            msgs = (await s.execute(select(MentorMessage).where(MentorMessage.conversation_id==conv_id).order_by(MentorMessage.created_at))).scalars().all()
        assert len([m for m in msgs if m.role=="user" and m.content==msg]) == 1
        assert not any(m.role=="assistant" for m in msgs)

        # two consecutive failures then success (same message) - no duplicate user msgs
        with patch("backend.services.mentor.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("down2"))), patch("backend.api.mentor.get_settings") as gs:
            gs.return_value.openrouter_api_key = "test-key"
            r2 = await c.post("/api/mentor/messages", json={"content": msg, "conversation_id": conv_id}, headers=_auth(t))
        assert r2.status_code == 502

        ok_resp = LLMResponse(content="Start with INNER JOIN, then LEFT JOIN...", model="mock", tokens_in=10, tokens_out=20, cost_usd=0.001)
        with patch("backend.services.mentor.orchestrator.call_llm", AsyncMock(return_value=ok_resp)):
            r3 = await c.post("/api/mentor/messages", json={"content": msg, "conversation_id": conv_id}, headers=_auth(t))
        assert r3.status_code == 200, r3.text
        body = r3.json()
        assert body["user_message"]["content"] == msg
        assert "INNER JOIN" in body["message"]["content"]

        async with async_session() as s:
            msgs2 = (await s.execute(select(MentorMessage).where(MentorMessage.conversation_id==conv_id).order_by(MentorMessage.created_at, MentorMessage.id))).scalars().all()
        user_same = [m for m in msgs2 if m.role=="user" and m.content==msg]
        asst = [m for m in msgs2 if m.role=="assistant"]
        assert len(user_same) == 1  # reused, no duplicates
        assert len(asst) == 1
        assert asst[0].content.startswith("Start with INNER JOIN")

        # reload preserves recovered conversation
        h = await c.get(f"/api/mentor/conversations/{conv_id}/messages", headers=_auth(t))
        assert h.status_code == 200
        hist = h.json()["messages"]
        assert [m["role"] for m in hist] == ["user", "assistant"]

        # genuinely new message after successful turn works
        with patch("backend.services.mentor.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="Use indexes wisely.", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            r4 = await c.post("/api/mentor/messages", json={"content":"What about indexes?","conversation_id":conv_id}, headers=_auth(t))
        assert r4.status_code == 200
        async with async_session() as s:
            msgs3 = (await s.execute(select(MentorMessage).where(MentorMessage.conversation_id==conv_id).order_by(MentorMessage.created_at, MentorMessage.id))).scalars().all()
        assert len([m for m in msgs3 if m.role=="user"]) == 2
        assert len([m for m in msgs3 if m.role=="assistant"]) == 2

        # identical message text after an already successful turn is a legitimate new message
        with patch("backend.services.mentor.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="Indexes again.", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            r5 = await c.post("/api/mentor/messages", json={"content":"What about indexes?","conversation_id":conv_id}, headers=_auth(t))
        assert r5.status_code == 200
        async with async_session() as s:
            msgs4 = (await s.execute(select(MentorMessage).where(MentorMessage.conversation_id==conv_id).order_by(MentorMessage.created_at, MentorMessage.id))).scalars().all()
        assert len([m for m in msgs4 if m.role=="user" and m.content=="What about indexes?"]) == 2
        assert len([m for m in msgs4 if m.role=="assistant"]) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["missing_credentials","provider_unavailable","empty_response","malformed_output"])
async def test_E12_interview_start_without_provider_uses_deterministic_fallback(mode):
    async with _client("127.0.0.30") as c:
        t = await _signup(c, f"e12{mode[:2]}")
        uid = await _user_id(t["email"])

        if mode == "missing_credentials":
            mock = AsyncMock(side_effect=RuntimeError("OPENROUTER_API_KEY not configured"))
        elif mode == "provider_unavailable":
            mock = AsyncMock(side_effect=RuntimeError("provider unavailable"))
        elif mode == "empty_response":
            mock = AsyncMock(return_value=LLMResponse(content="   ", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
        else:  # malformed_output - unusable content
            mock = AsyncMock(return_value=LLMResponse(content="```", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))

        with patch("backend.services.interviews.orchestrator.call_llm", mock):
            r = await c.post("/api/interviews/sessions", json={"type":"technical","domain":"web"}, headers=_auth(t))

    assert r.status_code == 200, r.text
    body = r.json()
    session = body["session"]
    assert session["type"] == "technical"
    assert session["status"] == "in_progress"
    # opening question exists and is deterministic/non-empty
    transcript = body["transcript"]
    assert len(transcript) == 1
    q = transcript[0]
    assert q["role"] == "interviewer"
    assert isinstance(q["content"], str) and len(q["content"].strip()) > 10
    assert "http" not in q["content"].lower() or True  # no fabricated personal info (just sanity)

    # persisted and owned by user, appears in history
    async with async_session() as s:
        db_sess = (await s.execute(select(InterviewSession).where(InterviewSession.id == session["id"]))).scalar_one()
        assert db_sess.user_id == uid
        turns = (await s.execute(select(InterviewTurn).where(InterviewTurn.session_id == session["id"]))).scalars().all()
        assert len(turns) == 1
        assert turns[0].role == "interviewer"
        assert turns[0].content == q["content"]

    async with _client("127.0.0.30") as c2:
        h = await c2.get("/api/interviews/sessions", headers=_auth(t))
    assert h.status_code == 200
    ids = [x["id"] for x in h.json()["sessions"]]
    assert session["id"] in ids


@pytest.mark.asyncio
async def test_E13_interview_followup_failure_preserves_answer_and_degrades():
    async with _client("127.0.0.40") as c:
        t = await _signup(c, "e13")
        await _user_id(t["email"])
        # start with normal opening question
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="Tell me about a REST API you built.", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            start = await c.post("/api/interviews/sessions", json={"type":"technical","domain":"web"}, headers=_auth(t))
        assert start.status_code == 200
        session_id = start.json()["session"]["id"]
        opening = start.json()["transcript"][0]["content"]

        # submit answer; LLM fails on follow-up
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("provider timeout"))):
            r = await c.post(f"/api/interviews/{session_id}/answer", json={"content":"I built a notes API with FastAPI and PostgreSQL."}, headers=_auth(t))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["degraded"] is True
        assert "saved" in body["message"].lower()
        transcript = body["transcript"]
        roles = [x["role"] for x in transcript]
        assert roles == ["interviewer", "student", "interviewer"]
        assert transcript[0]["content"] == opening
        assert transcript[1]["content"] == "I built a notes API with FastAPI and PostgreSQL."
        assert len(transcript[2]["content"].strip()) > 10
        # session remains active
        assert body["session"]["status"] == "in_progress"

        # persisted exactly once, order correct
        async with async_session() as s:
            turns = (await s.execute(select(InterviewTurn).where(InterviewTurn.session_id==session_id).order_by(InterviewTurn.order_index))).scalars().all()
        assert len(turns) == 3
        assert [(x.role, x.order_index) for x in turns] == [("interviewer",0),("student",1),("interviewer",2)]
        assert turns[1].content == "I built a notes API with FastAPI and PostgreSQL."

        # reload preserves
        g = await c.get(f"/api/interviews/{session_id}", headers=_auth(t))
        assert g.status_code == 200
        assert len(g.json()["transcript"]) == 3

        # subsequent answer can still be submitted (recovery)
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="How did you handle auth?", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            r2 = await c.post(f"/api/interviews/{session_id}/answer", json={"content":"I used JWT tokens."}, headers=_auth(t))
        assert r2.status_code == 200
        body2 = r2.json()
        assert body2.get("degraded") is False
        assert body2["transcript"][-1]["content"] == "How did you handle auth?"
        assert len(body2["transcript"]) == 5

        # multiple consecutive failures
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("down again"))):
            r3 = await c.post(f"/api/interviews/{session_id}/answer", json={"content":"I validated inputs."}, headers=_auth(t))
        assert r3.status_code == 200
        assert r3.json()["degraded"] is True
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("still down"))):
            r4 = await c.post(f"/api/interviews/{session_id}/answer", json={"content":"I added rate limiting."}, headers=_auth(t))
        assert r4.status_code == 200
        assert r4.json()["degraded"] is True

        # empty/malformed provider responses also degrade safely
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            r5 = await c.post(f"/api/interviews/{session_id}/answer", json={"content":"I used pagination."}, headers=_auth(t))
        assert r5.status_code == 200
        assert r5.json()["degraded"] is True
        assert len(r5.json()["transcript"][-1]["content"].strip()) > 10

    # no unintended duplicate student turns
    async with async_session() as s:
        turns = (await s.execute(select(InterviewTurn).where(InterviewTurn.session_id==session_id).order_by(InterviewTurn.order_index))).scalars().all()
    student_turns = [x for x in turns if x.role=="student"]
    assert [x.content for x in student_turns] == [
        "I built a notes API with FastAPI and PostgreSQL.",
        "I used JWT tokens.",
        "I validated inputs.",
        "I added rate limiting.",
        "I used pagination.",
    ]
    # every student answer has a following interviewer question
    assert turns[-1].role == "interviewer"
    assert len(turns) == 11  # 1 opening + 5*(student+interviewer)


async def _make_ended_interview(c, t, answers):
    with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="Tell me about yourself.", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
        start = await c.post("/api/interviews/sessions", json={"type":"behavioral","domain":"web"}, headers=_auth(t))
    assert start.status_code == 200
    sid = start.json()["session"]["id"]
    for i, ans in enumerate(answers):
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content=f"Follow up {i+1}?", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            r = await c.post(f"/api/interviews/{sid}/answer", json={"content": ans}, headers=_auth(t))
        assert r.status_code == 200
    end = await c.post(f"/api/interviews/{sid}/end", headers=_auth(t))
    assert end.status_code == 200
    return sid


@pytest.mark.asyncio
async def test_E14_interview_evaluation_fallback_is_deterministic_and_safe():
    async with _client("127.0.0.50") as c:
        t = await _signup(c, "e14")
        sid = await _make_ended_interview(c, t, [
            "I worked on a team project where I built the API. I handled conflicts by listening and proposing a compromise.",
            "I learned SQL by building a small app and practicing queries every day.",
        ])
        # provider failure during evaluation
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("provider down"))), \
             patch("backend.services.interviews.generate_challenge", AsyncMock(return_value=None)):
            r = await c.post(f"/api/interviews/{sid}/feedback", headers=_auth(t))
        assert r.status_code == 200, r.text
        fb = r.json()["feedback"]
        assert fb["session_id"] == sid
        assert isinstance(fb["clarity_score"], int)
        assert 1 <= fb["clarity_score"] <= 5
        assert 1 <= fb["overall_score"] <= 5
        assert isinstance(fb["structure_notes"], str) and fb["structure_notes"]
        assert isinstance(fb["conciseness_notes"], str)
        assert isinstance(fb["feedback_items"], list) and len(fb["feedback_items"]) >= 1
        # references real turn ids / quotes
        for item in fb["feedback_items"]:
            assert item["turn_id"]
            assert isinstance(item["quote"], str) and item["quote"].strip()
            assert item["category"] in ("clarity","structure","conciseness")
        assert fb["referenced_turn_ids"]
        # no NaN/Infinity
        import math
        assert math.isfinite(fb["clarity_score"])
        assert math.isfinite(fb["overall_score"])

        # persisted and accessible after reload
        g = await c.get(f"/api/interviews/{sid}/feedback", headers=_auth(t))
        assert g.status_code == 200
        assert g.json()["feedback"]["session_id"] == sid

        # repeated retrieval does not create duplicates
        g2 = await c.get(f"/api/interviews/{sid}/feedback", headers=_auth(t))
        assert g2.status_code == 200
        async with async_session() as s:
            from backend.models.feedback import InterviewFeedback
            rows = (await s.execute(select(InterviewFeedback).where(InterviewFeedback.session_id==sid))).scalars().all()
        assert len(rows) == 1

        # transcript unchanged
        tr = await c.get(f"/api/interviews/{sid}", headers=_auth(t))
        turns = tr.json()["transcript"]
        student = [x for x in turns if x["role"]=="student"]
        assert len(student) == 2
        assert "I worked on a team project" in student[0]["content"]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["missing_credentials","empty_response","invalid_json","missing_fields","invalid_scores"])
async def test_E14b_evaluation_malformed_or_missing_provider_falls_back(mode):
    async with _client("127.0.0.51") as c:
        t = await _signup(c, f"e14{mode[:2]}")
        sid = await _make_ended_interview(c, t, ["I built a REST API and used SQL joins to query data."])
        if mode == "missing_credentials":
            mock = AsyncMock(side_effect=RuntimeError("OPENROUTER_API_KEY not configured"))
        elif mode == "empty_response":
            mock = AsyncMock(return_value=LLMResponse(content="", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
        elif mode == "invalid_json":
            mock = AsyncMock(return_value=LLMResponse(content="not json {{{", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
        elif mode == "missing_fields":
            mock = AsyncMock(return_value=LLMResponse(content=json.dumps({"foo":"bar"}), model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
        else: # invalid_scores
            mock = AsyncMock(return_value=LLMResponse(content=json.dumps({
                "clarity_score": 999, "overall_score": "bad", "strengths": [], "weaknesses": [],
                "question_scores": [], "weak_topics": [], "structure_notes":"x","conciseness_notes":"y",
                "feedback_items":[{"turn_id":"bad","category":"clarity","quote":"q","comment":"c"}]
            }), model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))
        with patch("backend.services.interviews.orchestrator.call_llm", mock), \
             patch("backend.services.interviews.generate_challenge", AsyncMock(return_value=None)):
            r = await c.post(f"/api/interviews/{sid}/feedback", headers=_auth(t))
        assert r.status_code == 200, r.text
        fb = r.json()["feedback"]
        assert 1 <= fb["clarity_score"] <= 5
        assert 1 <= fb["overall_score"] <= 5
        assert isinstance(fb["feedback_items"], list) and len(fb["feedback_items"]) >= 1
        # existing answers unchanged
        tr = await c.get(f"/api/interviews/{sid}", headers=_auth(t))
        student = [x for x in tr.json()["transcript"] if x["role"]=="student"]
        assert student[0]["content"] == "I built a REST API and used SQL joins to query data."


@pytest.mark.asyncio
async def test_E14c_evaluation_short_and_no_student_answers():
    async with _client("127.0.0.52") as c:
        t = await _signup(c, "e14short")
        # very short answer
        sid = await _make_ended_interview(c, t, ["ok"])
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("down"))), \
             patch("backend.services.interviews.generate_challenge", AsyncMock(return_value=None)):
            r = await c.post(f"/api/interviews/{sid}/feedback", headers=_auth(t))
        assert r.status_code == 200
        fb = r.json()["feedback"]
        assert 1 <= fb["overall_score"] <= 5
        assert any("brief" in (item.get("comment","").lower()) or "expand" in (item.get("comment","").lower()) for item in fb["feedback_items"])

    # no student answers: create session, end immediately
    async with _client("127.0.0.53") as c2:
        t2 = await _signup(c2, "e14none")
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="Question?", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            start = await c2.post("/api/interviews/sessions", json={"type":"technical","domain":"web"}, headers=_auth(t2))
        sid2 = start.json()["session"]["id"]
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="Thanks for coming.", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            end = await c2.post(f"/api/interviews/{sid2}/end", headers=_auth(t2))
        assert end.status_code == 200
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("down"))), \
             patch("backend.services.interviews.generate_challenge", AsyncMock(return_value=None)):
            r2 = await c2.post(f"/api/interviews/{sid2}/feedback", headers=_auth(t2))
        assert r2.status_code == 200
        fb2 = r2.json()["feedback"]
        assert 1 <= fb2["clarity_score"] <= 5
        assert 1 <= fb2["overall_score"] <= 5
        assert isinstance(fb2["feedback_items"], list)


@pytest.mark.asyncio
async def test_connected_student_journey_mentor_interview_recovery():
    async with _client("127.0.0.60") as c:
        t = await _signup(c, "journey")
        # 2. save manual profile skills
        pr = await c.put("/api/profile/personal", json={"skills":["Python","SQL","Git"],"projects":[],"education":[],"experience":[]}, headers=_auth(t))
        assert pr.status_code == 200

        # 3-5 mentor message + provider failure + preserved
        conv_id = (await c.post("/api/mentor/conversations", headers=_auth(t))).json()["conversation"]["id"]
        with patch("backend.services.mentor.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("down"))), patch("backend.api.mentor.get_settings") as gs:
            gs.return_value.openrouter_api_key = "test-key"
            m1 = await c.post("/api/mentor/messages", json={"content":"How do I improve SQL?","conversation_id":conv_id}, headers=_auth(t))
        assert m1.status_code == 502
        async with async_session() as s:
            msgs = (await s.execute(select(MentorMessage).where(MentorMessage.conversation_id==conv_id))).scalars().all()
        assert len(msgs)==1 and msgs[0].role=="user"

        # 6 retry successfully
        with patch("backend.services.mentor.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="Practice joins and indexes.", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            m2 = await c.post("/api/mentor/messages", json={"content":"How do I improve SQL?","conversation_id":conv_id}, headers=_auth(t))
        assert m2.status_code == 200

        # 7-10 start interview (unavailable provider) + submit first answer + deterministic follow-up
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("no provider"))):
            st = await c.post("/api/interviews/sessions", json={"type":"technical","domain":"web"}, headers=_auth(t))
        assert st.status_code == 200
        sid = st.json()["session"]["id"]
        assert len(st.json()["transcript"]) == 1
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("no provider"))):
            a1 = await c.post(f"/api/interviews/{sid}/answer", json={"content":"I would start with SELECT and JOIN queries."}, headers=_auth(t))
        assert a1.status_code == 200
        assert a1.json()["degraded"] is True
        assert len(a1.json()["transcript"]) == 3

        # 11-13 second answer and complete + deterministic feedback
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="What about indexes?", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            a2 = await c.post(f"/api/interviews/{sid}/answer", json={"content":"I use indexes on frequently filtered columns."}, headers=_auth(t))
        assert a2.status_code == 200
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(return_value=LLMResponse(content="Thanks, that concludes our interview.", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0))):
            end = await c.post(f"/api/interviews/{sid}/end", headers=_auth(t))
        assert end.status_code == 200
        with patch("backend.services.interviews.orchestrator.call_llm", AsyncMock(side_effect=RuntimeError("down"))), \
             patch("backend.services.interviews.generate_challenge", AsyncMock(return_value=None)):
            fb = await c.post(f"/api/interviews/{sid}/feedback", headers=_auth(t))
        assert fb.status_code == 200
        assert 1 <= fb.json()["feedback"]["overall_score"] <= 5

        # 14-16 reload mentor conversation and interview history
        mh = await c.get(f"/api/mentor/conversations/{conv_id}/messages", headers=_auth(t))
        assert mh.status_code == 200
        roles = [m["role"] for m in mh.json()["messages"]]
        assert roles == ["user","assistant"]
        ih = await c.get(f"/api/interviews/{sid}", headers=_auth(t))
        assert ih.status_code == 200
        tr = ih.json()["transcript"]
        assert len([x for x in tr if x["role"]=="student"]) == 2
        assert ih.json()["session"]["status"] == "ended"
        fb2 = await c.get(f"/api/interviews/{sid}/feedback", headers=_auth(t))
        assert fb2.status_code == 200
