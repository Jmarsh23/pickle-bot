import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


comments = _load("pr_merge_gate_comments", "pr-merge-gate-comments.py")
merge_gate = _load("pr_merge_gate", "pr-merge-gate.py")
unit_test_gate = _load("unit_test_gate", "unit-test-gate.py")

HEAD = "a" * 40


def green_snapshot(**overrides):
    snap = {
        "head_sha": HEAD,
        "draft": False,
        "merge_state": "clean",
        "review_decision": "APPROVED",
        "require_deployment": False,
        "requested_reviewers": [],
        "latest_reviews": [
            {
                "author": {"login": "alice", "type": "User"},
                "state": "APPROVED",
                "commit": {"oid": HEAD},
                "submittedAt": "2026-08-20T20:00:00Z",
            }
        ],
        "comments": [],
        "checks": [
            {"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"},
        ],
        "deployments": [],
    }
    snap.update(overrides)
    return snap


def test_comments_fail_without_reply():
    code, text = comments.report(
        [
            {
                "id": 1,
                "body": "Please add a test.",
                "path": "pickle_bot/cogs/match.py",
                "line": 10,
                "user": {"login": "bob"},
            }
        ]
    )
    assert code == 1
    assert "UNFULFILLED" in text


def test_comments_pass_with_reply():
    code, _text = comments.report(
        [
            {"id": 1, "body": "Please add a test.", "user": {"login": "bob"}},
            {"id": 2, "in_reply_to_id": 1, "body": "Added.", "user": {"login": "agent"}},
        ]
    )
    assert code == 0


def test_snapshot_passes_when_all_green_without_vercel():
    code, text = merge_gate.evaluate_snapshot(green_snapshot())
    assert code == 0, text
    assert "All gates green together" in text


def test_snapshot_fails_while_review_is_in_action():
    code, text = merge_gate.evaluate_snapshot(
        green_snapshot(
            review_decision="REVIEW_REQUIRED",
            requested_reviewers=[{"login": "bob"}],
        )
    )
    assert code == 1
    assert "in action" in text.lower() or "waiting for reviews" in text.lower()


def test_snapshot_fails_when_ci_still_running():
    code, text = merge_gate.evaluate_snapshot(
        green_snapshot(
            checks=[{"name": "test", "status": "IN_PROGRESS", "conclusion": None}]
        )
    )
    assert code == 1
    assert "in action" in text


def test_snapshot_fails_on_stale_approval():
    code, text = merge_gate.evaluate_snapshot(
        green_snapshot(
            latest_reviews=[
                {
                    "author": {"login": "alice", "type": "User"},
                    "state": "APPROVED",
                    "commit": {"oid": "b" * 40},
                    "submittedAt": "2026-08-20T19:00:00Z",
                }
            ]
        )
    )
    assert code == 1
    assert "not simultaneous" in text


def test_merge_gate_rule_is_always_on():
    rule = (ROOT / ".cursor/rules/pr-merge-gate.mdc").read_text()
    assert "alwaysApply: true" in rule
    assert "must not merge" in rule.lower()


def test_unit_tests_rule_is_always_on():
    rule = (ROOT / ".cursor/rules/unit-tests.mdc").read_text()
    assert "alwaysApply: true" in rule
    assert "unit tests" in rule.lower()


def test_unit_test_gate_fails_without_tests():
    result = unit_test_gate.evaluate(["pickle_bot/cogs/match.py"])
    assert result["ok"] is False


def test_unit_test_gate_passes_with_tests():
    result = unit_test_gate.evaluate(
        ["pickle_bot/cogs/match.py", "pickle_bot/tests/test_match.py"]
    )
    assert result["ok"] is True


def test_unit_test_gate_ignores_docs_and_migrations():
    result = unit_test_gate.evaluate(
        [
            "README.md",
            "pickle_bot/database/migrations/versions/7242560caf07_initial_schema.py",
        ]
    )
    assert result["ok"] is True
    assert result["production"] == []
