from sqlalchemy import Column, Integer, String, Boolean, BigInteger, Date, Time, TIMESTAMP, ForeignKey, CheckConstraint, UniqueConstraint
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime, timezone

Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("gender IN ('male', 'female', 'non-binary', 'other')", name="ck_user_gender"),
        CheckConstraint("role IN ('player', 'captain', 'admin', 'manager')", name="ck_user_role"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    discord_id = Column(BigInteger, unique=True, nullable=False, index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    dupr_id = Column(String(50), unique=True, nullable=True)
    gender = Column(String(20))
    birthday = Column(Date)
    waiver_path = Column(String(500))
    is_eligible = Column(Boolean, default=False)
    role = Column(String(20), default="player")
    created_at = Column(TIMESTAMP, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(TIMESTAMP, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    team_memberships = relationship("TeamMember", back_populates="user")
    match_players = relationship("MatchPlayer", back_populates="user")
    recorded_results = relationship("MatchResult", foreign_keys="MatchResult.recorded_by", back_populates="recorder")


class Team(Base):
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    role_name = Column(String(100))
    discord_role_id = Column(BigInteger, unique=True)
    created_at = Column(TIMESTAMP, default=lambda: datetime.now(timezone.utc))

    members = relationship("TeamMember", back_populates="team")
    home_matches = relationship("Match", foreign_keys="Match.team1_id", back_populates="team1")
    away_matches = relationship("Match", foreign_keys="Match.team2_id", back_populates="team2")


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = (
        UniqueConstraint("team_id", "user_id"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    is_captain = Column(Boolean, default=False)

    team = relationship("Team", back_populates="members")
    user = relationship("User", back_populates="team_memberships")


class TournamentSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'active', 'completed')", name="ck_session_status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    session_date = Column(Date, nullable=False)
    status = Column(String(20), default="pending")
    created_at = Column(TIMESTAMP, default=lambda: datetime.now(timezone.utc))

    matches = relationship("Match", back_populates="session")


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'checked_in', 'in_progress', 'completed', 'cancelled')", name="ck_match_status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    team1_id = Column(Integer, ForeignKey("teams.id"))
    team2_id = Column(Integer, ForeignKey("teams.id"))
    match_type = Column(String(50), nullable=False)
    slot_time = Column(Time)
    channel_id = Column(BigInteger)
    status = Column(String(20), default="pending")
    checked_in_team_id = Column(Integer, ForeignKey("teams.id"))
    created_at = Column(TIMESTAMP, default=lambda: datetime.now(timezone.utc))

    session = relationship("TournamentSession", back_populates="matches")
    team1 = relationship("Team", foreign_keys=[team1_id], back_populates="home_matches")
    team2 = relationship("Team", foreign_keys=[team2_id], back_populates="away_matches")
    checked_in_team = relationship("Team", foreign_keys=[checked_in_team_id])
    players = relationship("MatchPlayer", back_populates="match")
    results = relationship("MatchResult", back_populates="match")


class MatchPlayer(Base):
    __tablename__ = "match_players"
    __table_args__ = (
        CheckConstraint("team_side IN (1, 2)", name="ck_match_player_side"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(Integer, ForeignKey("matches.id", ondelete="CASCADE"))
    user_id = Column(Integer, ForeignKey("users.id"))
    team_side = Column(Integer)
    position_order = Column(Integer)

    match = relationship("Match", back_populates="players")
    user = relationship("User", back_populates="match_players")


class MatchResult(Base):
    __tablename__ = "match_results"
    __table_args__ = (
        CheckConstraint("winner_team_id IN (1, 2)", name="ck_match_result_winner"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(Integer, ForeignKey("matches.id", ondelete="CASCADE"))
    team1_player1_id = Column(Integer, ForeignKey("users.id"))
    team1_player2_id = Column(Integer, ForeignKey("users.id"))
    team2_player1_id = Column(Integer, ForeignKey("users.id"))
    team2_player2_id = Column(Integer, ForeignKey("users.id"))
    winner_team_id = Column(Integer)
    score = Column(String(20))
    match_type = Column(String(50))
    recorded_by = Column(Integer, ForeignKey("users.id"))
    recorded_at = Column(TIMESTAMP, default=lambda: datetime.now(timezone.utc))

    match = relationship("Match", back_populates="results")
    recorder = relationship("User", foreign_keys=[recorded_by], back_populates="recorded_results")
    team1_player1 = relationship("User", foreign_keys=[team1_player1_id])
    team1_player2 = relationship("User", foreign_keys=[team1_player2_id])
    team2_player1 = relationship("User", foreign_keys=[team2_player1_id])
    team2_player2 = relationship("User", foreign_keys=[team2_player2_id])
