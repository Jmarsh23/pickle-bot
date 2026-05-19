import pytest
from utils.validators import UserRegistration, ScoreInput


class TestUserRegistration:
    def test_valid_registration(self):
        reg = UserRegistration(
            first_name="John",
            last_name="Doe",
            dupr_id="12345",
            gender="male",
            birthday="01/15/90"
        )
        assert reg.first_name == "John"
        assert reg.gender == "male"

    def test_skip_dupr(self):
        reg = UserRegistration(
            first_name="Jane",
            last_name="Doe",
            gender="female",
            birthday="06/20/95"
        )
        assert reg.dupr_id is None

    def test_invalid_gender(self):
        with pytest.raises(ValueError):
            UserRegistration(
                first_name="Test",
                last_name="User",
                gender="invalid",
                birthday="01/01/00"
            )

    def test_invalid_birthday(self):
        with pytest.raises(ValueError):
            UserRegistration(
                first_name="Test",
                last_name="User",
                gender="male",
                birthday="not-a-date"
            )

    def test_empty_name(self):
        with pytest.raises(ValueError):
            UserRegistration(
                first_name="",
                last_name="User",
                gender="male",
                birthday="01/01/00"
            )


class TestScoreInput:
    def test_valid_score(self):
        score = ScoreInput(winner_team=1, score="11-8")
        assert score.winner_team == 1
        assert score.score == "11-8"

    def test_invalid_team(self):
        with pytest.raises(ValueError):
            ScoreInput(winner_team=3, score="11-8")

    def test_invalid_score_format(self):
        with pytest.raises(ValueError):
            ScoreInput(winner_team=1, score="11")

    def test_invalid_score_values(self):
        with pytest.raises(ValueError):
            ScoreInput(winner_team=1, score="abc-def")
