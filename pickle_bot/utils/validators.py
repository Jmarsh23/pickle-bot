from pydantic import BaseModel, field_validator
from datetime import datetime


class UserRegistration(BaseModel):
    first_name: str
    last_name: str
    dupr_id: str | None = None
    gender: str
    birthday: str

    @field_validator("first_name", "last_name")
    @classmethod
    def name_not_empty(cls, v):
        if not v or not v.strip():
            raise ValueError("Name cannot be empty")
        return v.strip()

    @field_validator("gender")
    @classmethod
    def validate_gender(cls, v):
        valid = {"male", "female", "non-binary", "other"}
        if v.lower() not in valid:
            raise ValueError(f"Gender must be one of: {', '.join(valid)}")
        return v.lower()

    @field_validator("birthday")
    @classmethod
    def validate_birthday(cls, v):
        try:
            datetime.strptime(v, "%m/%d/%y")
        except ValueError:
            raise ValueError("Birthday must be in MM/DD/YY format")
        return v


class ScoreInput(BaseModel):
    winner_team: int
    score: str

    @field_validator("winner_team")
    @classmethod
    def validate_team(cls, v):
        if v not in (1, 2):
            raise ValueError("Winner team must be 1 or 2")
        return v

    @field_validator("score")
    @classmethod
    def validate_score(cls, v):
        parts = v.split("-")
        if len(parts) != 2:
            raise ValueError("Score must be in format '11-8'")
        try:
            int(parts[0])
            int(parts[1])
        except ValueError:
            raise ValueError("Score values must be numbers")
        return v
