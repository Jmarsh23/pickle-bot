#!/usr/bin/env python3
"""Classify GitHub PR review comments as fulfilled or unfulfilled.

A root inline comment is fulfilled when another comment has in_reply_to_id
equal to its id. Review-skipped / rate-limited placeholders are ignored.
A reply existing is not proof the answer is adequate — agents still read threads.
"""
from __future__ import annotations

import json
import sys

IGNORE_PHRASES = ("review skipped", "rate limited")


def normalize_comments(payload: object) -> list:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        data = payload.get("data", payload.get("comments", []))
        return data if isinstance(data, list) else []
    return []


def is_ignored(comment: dict) -> bool:
    body = (comment.get("body") or "").lower()
    return any(phrase in body for phrase in IGNORE_PHRASES)


def unreplied_root_comments(payload: object) -> list[dict]:
    comments = normalize_comments(payload)
    unreplied: list[dict] = []
    for comment in comments:
        if comment.get("in_reply_to_id"):
            continue
        if is_ignored(comment):
            continue
        cid = comment.get("id")
        has_reply = any(other.get("in_reply_to_id") == cid for other in comments)
        if not has_reply:
            unreplied.append(comment)
    return unreplied


def format_unreplied(comment: dict) -> str:
    user = (comment.get("user") or {}).get("login", "?")
    path = comment.get("path", "")
    line = comment.get("line") or comment.get("original_line") or ""
    return f"  - {user} {path}:{line} (comment {comment.get('id')})"


def report(payload: object) -> tuple[int, str]:
    comments = normalize_comments(payload)
    unreplied = unreplied_root_comments(comments)
    lines = [f"PR review comments: {len(comments)} total"]
    if unreplied:
        lines.append(f"UNFULFILLED threads ({len(unreplied)}):")
        lines.extend(format_unreplied(c) for c in unreplied)
        lines.append("Fix the finding or reply on the thread before merging.")
        return 1, "\n".join(lines)
    lines.append(
        "Every inline thread has at least one reply (still verify the answer is adequate)."
    )
    return 0, "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("usage: pr-merge-gate-comments.py <comments.json>", file=sys.stderr)
        return 2
    with open(args[0], encoding="utf-8") as fh:
        payload = json.load(fh)
    code, text = report(payload)
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
