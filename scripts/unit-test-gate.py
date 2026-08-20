#!/usr/bin/env python3
"""Fail when production source changed without a unit test file in the same diff."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

TEST_RE = re.compile(r"(^|/)tests/.*\.py$|(^|/)test_[^/]+\.py$|_test\.py$")
SOURCE_RE = re.compile(r"\.(py|mdc)$")
EXEMPT_RE = re.compile(
    r"(^|/)docs/|\.md$|(^|/)database/migrations/|(^|/)data/|\.json$|"
    r"(^|/)\.github/workflows/|(^|/)\.gitignore$"
)


def is_test_file(path: str) -> bool:
    return bool(TEST_RE.search(path))


def is_exempt_file(path: str) -> bool:
    return bool(EXEMPT_RE.search(path))


def is_production_file(path: str) -> bool:
    if is_test_file(path) or is_exempt_file(path):
        return False
    return bool(SOURCE_RE.search(path))


def evaluate(paths: list[str]) -> dict:
    production = sorted({p for p in paths if is_production_file(p)})
    tests = sorted({p for p in paths if is_test_file(p)})
    ok = not (production and not tests)
    blockers = []
    if not ok:
        blockers = [
            "Production source changed with no unit test file in the same diff.",
            *[f"  - {p}" for p in production],
            "Add or update pickle_bot/tests/test_*.py covering the change.",
        ]
    return {"ok": ok, "production": production, "tests": tests, "blockers": blockers}


def _git_files(base: str) -> list[str]:
    files: set[str] = set()
    commands = [
        ["diff", "--name-only", f"{base}...HEAD"],
        ["diff", "--name-only", base],
        ["diff", "--name-only", "--cached", base],
        ["ls-files", "--others", "--exclude-standard"],
    ]
    for args in commands:
        proc = subprocess.run(["git", *args], capture_output=True, text=True)
        if proc.returncode != 0:
            continue
        for line in proc.stdout.splitlines():
            if line.strip():
                files.add(line.strip())
    return sorted(files)


def _resolve_base() -> str | None:
    import os

    if os.environ.get("UNIT_TEST_GATE_BASE"):
        return os.environ["UNIT_TEST_GATE_BASE"]
    for candidate in ("origin/main", "main"):
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", candidate],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            return candidate
    return None


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--from-file"]:
        paths = json.loads(Path(args[1]).read_text())
    elif args[:1] == ["--files"]:
        paths = args[1:]
    else:
        base = _resolve_base()
        if not base:
            print("unit-test-gate: no main/origin/main ref; skipping.")
            return 0
        paths = _git_files(base)
    result = evaluate(paths)
    if result["ok"]:
        print(
            f"unit-test-gate: ok ({len(result['production'])} production, "
            f"{len(result['tests'])} test files)"
        )
        return 0
    print("unit-test-gate: BLOCKED")
    print("\n".join(result["blockers"]))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
