import pytest
import pytest_asyncio
from database.models import TournamentSession, Match, Team, User, TeamMember, MatchPlayer
from datetime import date, time


@pytest.mark.asyncio
async def test_create_tournament_session(db_session):
    session = TournamentSession(name="Day 1", session_date=date(2026, 6, 1), status="active")
    db_session.add(session)
    await db_session.commit()
    assert session.id is not None
    assert session.status == "active"


@pytest.mark.asyncio
async def test_create_match(db_session):
    team1 = Team(name="Falcons")
    team2 = Team(name="Vipers")
    db_session.add_all([team1, team2])
    await db_session.commit()

    session = TournamentSession(name="Day 1", session_date=date(2026, 6, 1), status="active")
    db_session.add(session)
    await db_session.commit()

    match = Match(
        session_id=session.id,
        team1_id=team1.id,
        team2_id=team2.id,
        match_type="Mixed Doubles",
        slot_time=time(18, 0),
        status="pending"
    )
    db_session.add(match)
    await db_session.commit()
    assert match.id is not None
    assert match.status == "pending"


@pytest.mark.asyncio
async def test_match_status_transitions(db_session):
    match = Match(
        session_id=1,
        team1_id=1,
        team2_id=2,
        match_type="Mixed Doubles",
        status="pending"
    )
    db_session.add(match)
    await db_session.commit()

    match.status = "checked_in"
    await db_session.commit()
    assert match.status == "checked_in"

    match.status = "in_progress"
    await db_session.commit()
    assert match.status == "in_progress"

    match.status = "completed"
    await db_session.commit()
    assert match.status == "completed"


@pytest.mark.asyncio
async def test_match_player_assignment(db_session):
    user = User(discord_id=123, first_name="Test", last_name="User", gender="male", is_eligible=True)
    db_session.add(user)
    await db_session.commit()

    match = Match(session_id=1, team1_id=1, team2_id=2, match_type="Mixed Doubles", status="in_progress")
    db_session.add(match)
    await db_session.commit()

    mp = MatchPlayer(match_id=match.id, user_id=user.id, team_side=1, position_order=0)
    db_session.add(mp)
    await db_session.commit()
    assert mp.match_id == match.id
    assert mp.team_side == 1
