# Pickle Bot (MatchBot)

Discord tournament bot for pickleball: registration, teams, matches, DUPR export.

## Commands

```bash
pip install -r requirements.txt
cd pickle_bot
python -m pytest tests/ -v
```

## Always-on agent rules

- `.cursor/rules/pr-merge-gate.mdc` — do not merge unless reviews, comments, and CI are all green on HEAD at the same time
- `.cursor/rules/unit-tests.mdc` — every change includes and runs unit tests

```bash
./scripts/pr-merge-gate.sh <pr-number>
python3 scripts/unit-test-gate.py
```
