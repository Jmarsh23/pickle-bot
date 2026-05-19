import pytest
import pytest_asyncio
from unittest.mock import AsyncMock
from database.models import Base, User, Team
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.mark.asyncio
async def test_create_user(db_session):
    user = User(discord_id=12345, first_name="Test", last_name="User", gender="male", is_eligible=False)
    db_session.add(user)
    await db_session.commit()
    assert user.id is not None
    assert user.is_eligible is False


@pytest.mark.asyncio
async def test_create_team(db_session):
    team = Team(name="Testers", role_name="Team Testers")
    db_session.add(team)
    await db_session.commit()
    assert team.id is not None
    assert team.name == "Testers"
