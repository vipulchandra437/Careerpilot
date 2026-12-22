import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base
from backend.models.user import User  # noqa: F401
from backend.models.mentor import MentorConversation, MentorMessage  # noqa: F401
from backend.ai.orchestrator import LLMResponse
from backend.services.mentor import send_message, get_messages, create_conversation


def _resp(content: str) -> LLMResponse:
    return LLMResponse(content=content, model='openai/gpt-4o', tokens_in=10, tokens_out=20, cost_usd=0.0001)


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine('sqlite+aiosqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_send_message_persists_user_message_on_provider_failure(db):
    conv = await create_conversation(db, '00000000-0000-0000-0000-000000000001')
    with patch('backend.services.mentor.orchestrator') as orch:
        orch.call_llm = AsyncMock(side_effect=RuntimeError('provider down'))
        with pytest.raises(RuntimeError):
            await send_message(db, '00000000-0000-0000-0000-000000000001', 'How do I learn SQL?', conv.id)
    # user message must be persisted even though LLM failed
    msgs = await get_messages(db, '00000000-0000-0000-0000-000000000001', conv.id)
    assert len(msgs) == 1
    assert msgs[0].role == 'user'
    assert msgs[0].content == 'How do I learn SQL?'


@pytest.mark.asyncio
async def test_retry_does_not_duplicate_saved_user_message(db):
    conv = await create_conversation(db, '00000000-0000-0000-0000-000000000001')
    # first attempt fails after persisting user message
    with patch('backend.services.mentor.orchestrator') as orch:
        orch.call_llm = AsyncMock(side_effect=RuntimeError('provider down'))
        with pytest.raises(RuntimeError):
            await send_message(db, '00000000-0000-0000-0000-000000000001', 'How do I learn SQL?', conv.id)
    # retry with same content should reuse the saved user message
    with patch('backend.services.mentor.orchestrator') as orch:
        orch.call_llm = AsyncMock(return_value=_resp('Start with SELECT and JOIN.'))
        conv2, user_msg, assistant_msg = await send_message(db, '00000000-0000-0000-0000-000000000001', 'How do I learn SQL?', conv.id)
    msgs = await get_messages(db, '00000000-0000-0000-0000-000000000001', conv.id)
    assert [m.role for m in msgs] == ['user', 'assistant']
    assert msgs[1].content == 'Start with SELECT and JOIN.'


@pytest.mark.asyncio
async def test_send_message_success(db):
    with patch('backend.services.mentor.orchestrator') as orch:
        orch.call_llm = AsyncMock(return_value=_resp('Practice daily.'))
        conv, user_msg, assistant_msg = await send_message(db, '00000000-0000-0000-0000-000000000001', 'Help me')
    assert user_msg.content == 'Help me'
    assert assistant_msg.role == 'assistant'
    assert assistant_msg.content == 'Practice daily.'
