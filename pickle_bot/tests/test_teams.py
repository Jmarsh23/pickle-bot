import pytest
import pytest_asyncio
from database.models import Team, TeamMember, User


@pytest.mark.asyncio
async def test_add_eligible_user_to_team(db_session):
    team = Team(name="Falcons")
    db_session.add(team)
    await db_session.commit()

    user = User(discord_id=999, first_name="Player", last_name="One", gender="male", is_eligible=True)
    db_session.add(user)
    await db_session.commit()

    tm = TeamMember(team_id=team.id, user_id=user.id)
    db_session.add(tm)
    await db_session.commit()

    assert tm.team_id == team.id
    assert tm.user_id == user.id


@pytest.mark.asyncio
async def test_captain_designation(db_session):
    team = Team(name="Vipers")
    db_session.add(team)
    await db_session.commit()

    user = User(discord_id=888, first_name="Captain", last_name="Hook", gender="male", is_eligible=True)
    db_session.add(user)
    await db_session.commit()

    tm = TeamMember(team_id=team.id, user_id=user.id, is_captain=True)
    db_session.add(tm)
    await db_session.commit()

    assert tm.is_captain is True
