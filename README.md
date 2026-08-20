# Pickle Bot - Discord Tournament Manager

A Discord bot for managing pickleball tournaments, including player registration, team management, match tracking, and DUPR export.

## Setup

1. Copy `.env.example` to `.env` and fill in your Discord token and guild ID.
2. Install dependencies: `pip install -r requirements.txt`
3. Run migrations: `alembic upgrade head`
4. Start the bot: `cd pickle_bot && python main.py`

## Tests

```bash
pip install -r requirements.txt
cd pickle_bot
python -m pytest tests/ -v
```

Every change must add or update unit tests. See `AGENTS.md` and `.cursor/rules/unit-tests.mdc`.

## Commands

### Player Commands
- `!connect` — Start registration via DM (7-step flow: name, DUPR, gender, birthday, waiver)
- `!checkin` — Check in for your match (captains only)
- `!lineup T1: A, B | T2: C, D` — Submit player lineup
- `!result Winner: T1 | Score: 11-8` — Submit match result

### Admin Commands
- `!approve <@user>` / `!reject <@user>` — Approve/reject registrations
- `!team create <name>` — Create a new team with Discord role
- `!team add <@user> <team>` — Add eligible user to team
- `!team remove <@user> <team>` — Remove user from team
- `!team captain <@user> <team>` — Set team captain
- `!team list` — Show all teams and rosters
- `!start [session_name]` — Start tournament from matchups.json
- `!status` — Show current session status
- `!report <session_name>` — End-of-day report with standings
- `!export <session_name>` — Export DUPR CSV
- `!correct <result_id> Winner: T1 | Score: 11-8` — Correct a recorded result
- `!cancel_session <session_name>` — Cancel all pending matches in a session
- `!ping` — Health check

## Match Flow

1. Admin runs `!start Day 1` → creates session + matches from `data/matchups.json`
2. Captains run `!checkin` in designated channel
3. On dual check-in → private match channel created with permissions for match players + admins
4. Captains submit lineups via `!lineup`
5. Play 4 sub-matches (Mixed Doubles → Men's → Women's → Mixed)
6. Submit each result via `!result`
7. If 2-2 → singles tiebreaker round
8. First to 3 wins → match complete
9. When all matches done → session auto-completes
10. Admin runs `!export` for DUPR CSV, `!report` for standings

## Project Structure

```
pickle_bot/
├── main.py                    # Bot entry point, cog loader, error handler
├── config.py                  # Environment-based settings
├── alembic.ini                # Alembic migration config
├── database/
│   ├── models.py              # 7 SQLAlchemy ORM models
│   ├── engine.py              # Async session factory
│   └── migrations/            # Alembic migrations
├── cogs/
│   ├── registration.py        # DM onboarding flow
│   ├── admin.py               # Approval commands
│   ├── teams.py               # Team CRUD, role sync
│   ├── tournament.py          # Session start, status, cancel
│   ├── match.py               # Check-in, channel, lineup, results, tiebreaker
│   └── export.py              # DUPR CSV, report, correction
├── utils/
│   ├── checks.py              # Admin role decorator
│   ├── validators.py          # Pydantic input validation
│   ├── formatting.py          # Embed builders, logging setup
│   └── onboarding.py          # DM state machine
├── data/
│   ├── matchups.json          # Predefined schedules
│   └── waivers/               # Uploaded waiver files
├── tests/                     # 17 passing tests
└── requirements.txt
```

## Docker

```bash
docker-compose up -d
```

## Testing

```bash
cd pickle_bot
python -m pytest tests/ -v
```

## CI

GitHub Actions runs lint + tests on push/PR to main (`.github/workflows/ci.yml`).
