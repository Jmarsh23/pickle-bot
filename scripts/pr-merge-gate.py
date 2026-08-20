#!/usr/bin/env python3
"""Evaluate a PR merge-gate snapshot.

Merge is allowed only when every gate is accepted on the current HEAD in
the same snapshot. A check that was green on an older commit, or a review
that finished while CI is still running, does not count.
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

_COMMENTS_PATH = Path(__file__).with_name("pr-merge-gate-comments.py")
_COMMENTS_SPEC = importlib.util.spec_from_file_location(
    "pr_merge_gate_comments", _COMMENTS_PATH
)
_COMMENTS = importlib.util.module_from_spec(_COMMENTS_SPEC)
assert _COMMENTS_SPEC and _COMMENTS_SPEC.loader
_COMMENTS_SPEC.loader.exec_module(_COMMENTS)
comments_report = _COMMENTS.report

SELF_CHECK_RE = re.compile(
    r"(all gates green|review comments fulfilled|pr merge gate)",
    re.I,
)
VERCEL_RE = re.compile(r"vercel", re.I)
SUCCESS_CONCLUSIONS = {"success", "skipped", "neutral"}
PENDING_CHECK_STATUS = {"queued", "in_progress", "pending", "waiting", "requested"}
PENDING_STATUS_STATE = {"pending", "expected"}
FAILURE_CONCLUSIONS = {
    "failure",
    "cancelled",
    "canceled",
    "timed_out",
    "startup_failure",
    "stale",
    "action_required",
}
FAILURE_STATUS_STATE = {"failure", "error"}
# UNSTABLE/BLOCKED are computed from checks/reviews so we do not also
# treat GitHub's rollup as a hard fail (that deadlocks this gate's own check).
BLOCKING_MERGE_STATES = {"behind", "dirty", "draft", "unknown", "has_hooks"}
REVIEW_APPROVED = "approved"
REVIEW_CHANGES = "changes_requested"
REVIEW_NOT_ACCEPTED = {"review_required", "changes_requested"}


def _login(obj: Any) -> str:
    if not isinstance(obj, dict):
        return str(obj or "")
    if obj.get("login"):
        return str(obj.get("login") or "")
    for key in ("author", "user", "requestedReviewer", "reviewer"):
        nested = obj.get(key)
        if isinstance(nested, dict) and nested.get("login"):
            return str(nested.get("login"))
        if isinstance(nested, str) and nested:
            return nested
    return ""


def _is_bot(obj: Any) -> bool:
    if not isinstance(obj, dict):
        return False
    user = obj.get("user") or obj.get("author") or obj
    if not isinstance(user, dict):
        login = str(user or "").lower()
    else:
        if str(user.get("type") or "").lower() == "bot":
            return True
        if user.get("is_bot") or user.get("isBot"):
            return True
        login = str(user.get("login") or "").lower()
    return login.endswith("[bot]") or login in {"cursor", "kilo-code", "coderabbitai"}


def _commit_id(review: dict) -> str:
    commit = review.get("commit") or {}
    if isinstance(commit, dict):
        return str(commit.get("oid") or commit.get("sha") or "")
    return str(review.get("commit_id") or review.get("commitId") or "")


def _review_state(review: dict) -> str:
    return str(review.get("state") or review.get("reviewDecision") or "").lower()


def _check_name(item: dict) -> str:
    return str(item.get("name") or item.get("context") or item.get("targetUrl") or "")


def _is_self_check(item: dict) -> bool:
    return bool(SELF_CHECK_RE.search(_check_name(item)))


def _is_vercel(item: dict) -> bool:
    blob = " ".join(
        [
            _check_name(item),
            str(item.get("description") or ""),
            str(item.get("environment") or ""),
        ]
    )
    return bool(VERCEL_RE.search(blob))


def _latest_by_reviewer(reviews: list) -> list[dict]:
    best: dict[str, dict] = {}
    for review in reviews:
        if not isinstance(review, dict):
            continue
        login = _login(review)
        if not login:
            continue
        submitted = str(review.get("submittedAt") or review.get("submitted_at") or "")
        prev = best.get(login)
        prev_submitted = (
            str(prev.get("submittedAt") or prev.get("submitted_at") or "") if prev else ""
        )
        if not prev or submitted >= prev_submitted:
            best[login] = review
    return list(best.values())


def evaluate_snapshot(snapshot: dict) -> tuple[int, str]:
    """Return (exit_code, report). 0 only when every gate is green together."""
    blockers: list[str] = []
    notes: list[str] = []

    head_sha = str(snapshot.get("head_sha") or snapshot.get("headRefOid") or "")
    if not head_sha:
        blockers.append("HEAD sha missing — cannot take a simultaneous snapshot.")

    pr = snapshot.get("pr") if isinstance(snapshot.get("pr"), dict) else snapshot
    if pr.get("draft") or pr.get("isDraft") or str(pr.get("state") or "").lower() == "draft":
        blockers.append("PR is still a draft — reviews are not done.")
    if str(pr.get("state") or "open").lower() not in {"open", ""}:
        blockers.append(f"PR state is {pr.get('state')}, not open.")

    merge_state = str(
        snapshot.get("merge_state")
        or pr.get("mergeStateStatus")
        or pr.get("mergeable_state")
        or ""
    ).lower()
    if merge_state in BLOCKING_MERGE_STATES:
        blockers.append(
            f"Merge state is {merge_state.upper()} — something is still in action or not accepted."
        )

    requested = snapshot.get("requested_reviewers") or pr.get("reviewRequests") or []
    requested_logins: list[str] = []
    requested_teams: list[str] = []
    for item in requested:
        if not isinstance(item, dict):
            requested_logins.append(str(item))
            continue
        nested = item.get("requestedReviewer") or item.get("requestedTeam") or item
        if not isinstance(nested, dict):
            requested_logins.append(str(nested))
            continue
        typename = str(nested.get("__typename") or item.get("__typename") or "")
        if nested.get("slug") or typename == "Team":
            requested_teams.append(str(nested.get("slug") or nested.get("name") or nested))
            continue
        login = _login(item) or _login(nested)
        if login:
            requested_logins.append(login)

    extra_teams = snapshot.get("requested_teams") or []
    for team in extra_teams:
        if isinstance(team, dict):
            requested_teams.append(str(team.get("slug") or team.get("name") or team))
        else:
            requested_teams.append(str(team))

    if requested_logins:
        blockers.append(
            "Review requests still in action: " + ", ".join(sorted(set(requested_logins)))
        )
    if requested_teams:
        blockers.append(
            "Team review requests still in action: " + ", ".join(sorted(set(requested_teams)))
        )

    review_decision = str(
        snapshot.get("review_decision") or pr.get("reviewDecision") or ""
    ).lower()
    if review_decision in REVIEW_NOT_ACCEPTED:
        blockers.append(
            f"Review decision is {review_decision} — reviews are not fully accepted."
        )

    reviews = _latest_by_reviewer(
        snapshot.get("latest_reviews")
        or snapshot.get("reviews")
        or pr.get("latestReviews")
        or []
    )
    human_approved_on_head = []
    for review in reviews:
        if not isinstance(review, dict):
            continue
        state = _review_state(review)
        if state in {"commented", "pending", "dismissed"}:
            continue
        login = _login(review) or "?"
        commit_id = _commit_id(review)
        if state == REVIEW_CHANGES:
            blockers.append(
                f"Reviewer {login} requested changes (not accepted)."
            )
            continue
        if state == REVIEW_APPROVED:
            if _is_bot(review):
                notes.append(f"Ignoring bot approval from {login}.")
                continue
            if head_sha and commit_id and commit_id != head_sha:
                blockers.append(
                    f"Reviewer {login} approved {commit_id[:7]}, not current HEAD {head_sha[:7]} — not simultaneous."
                )
                continue
            human_approved_on_head.append(login)

    if not human_approved_on_head:
        blockers.append(
            "No human approval on current HEAD — waiting for reviews to get done."
        )

    comments_payload = snapshot.get("comments") or []
    comment_code, comment_text = comments_report(comments_payload)
    notes.append(comment_text)
    if comment_code != 0:
        blockers.append("Unfulfilled review comments — fix or reply on each thread.")

    checks = snapshot.get("checks") or snapshot.get("statusCheckRollup") or []
    vercel_items: list[dict] = []
    required_checks: list[dict] = []
    for item in checks:
        if not isinstance(item, dict):
            continue
        if _is_self_check(item):
            continue
        if _is_vercel(item):
            vercel_items.append(item)
        else:
            required_checks.append(item)

    def check_status(item: dict) -> str:
        return str(item.get("status") or "").lower()

    def check_conclusion(item: dict) -> str:
        return str(
            item.get("conclusion")
            or item.get("state")
            or item.get("status")
            or ""
        ).lower()

    for item in required_checks:
        name = _check_name(item) or "unnamed check"
        status = check_status(item)
        conclusion = check_conclusion(item)
        if status in PENDING_CHECK_STATUS or conclusion in PENDING_STATUS_STATE:
            blockers.append(f"Check still in action: {name} ({status or conclusion})")
            continue
        if conclusion in FAILURE_CONCLUSIONS or conclusion in FAILURE_STATUS_STATE:
            blockers.append(f"Check not accepted: {name} ({conclusion})")
            continue
        if status == "completed" and conclusion not in SUCCESS_CONCLUSIONS:
            blockers.append(f"Check not accepted: {name} ({conclusion or status})")
            continue
        if not status and conclusion not in SUCCESS_CONCLUSIONS:
            blockers.append(f"Check not accepted: {name} ({conclusion or 'unknown'})")

    if not required_checks:
        blockers.append("No CI checks on current HEAD — unit tests / CI are not green in this snapshot.")

    deployments = snapshot.get("deployments") or []
    vercel_items.extend([d for d in deployments if isinstance(d, dict)])
    require_deployment = snapshot.get("require_deployment")
    if require_deployment is None:
        require_deployment = True
    if not vercel_items:
        if require_deployment:
            blockers.append(
                "No Vercel deployment status on current HEAD — deployment is not accepted in this snapshot."
            )
        else:
            notes.append(
                "No deployment check on HEAD; CI is the deploy gate for this repo."
            )
    for item in vercel_items:
        name = _check_name(item) or "Vercel"
        status = check_status(item)
        conclusion = check_conclusion(item)
        if status in PENDING_CHECK_STATUS or conclusion in PENDING_STATUS_STATE:
            blockers.append(f"Deployment still in action: {name} ({status or conclusion})")
            continue
        if conclusion not in SUCCESS_CONCLUSIONS:
            blockers.append(f"Deployment not accepted: {name} ({conclusion or status or 'unknown'})")

    lines = [
        f"Merge-gate snapshot for HEAD {head_sha or '(unknown)'}",
        f"Human approvals on HEAD: {', '.join(human_approved_on_head) or '(none)'}",
    ]
    lines.extend(notes)
    if blockers:
        lines.append(f"BLOCKED ({len(blockers)}) — not everything is green at the same time:")
        lines.extend(f"  - {b}" for b in blockers)
        lines.append(
            "Do not merge. Wait until reviews, comments, CI, and deployments are all accepted on this HEAD together."
        )
        return 1, "\n".join(lines)

    lines.append(
        "All gates green together on this HEAD: reviews accepted, comments fulfilled, CI green, deployment Ready."
    )
    return 0, "\n".join(lines)


def _gh_json(args: list[str]) -> Any:
    proc = subprocess.run(
        ["gh", *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "gh failed")
    return json.loads(proc.stdout or "null")


def fetch_snapshot(pr: str) -> dict:
    view = _gh_json(
        [
            "pr",
            "view",
            pr,
            "--json",
            "number,isDraft,state,mergeStateStatus,reviewDecision,reviewRequests,latestReviews,reviews,statusCheckRollup,headRefOid",
        ]
    )
    comments = _gh_json(
        ["api", f"repos/{{owner}}/{{repo}}/pulls/{pr}/comments", "--paginate"]
    )
    rollup = view.get("statusCheckRollup") or []
    checks = []
    deployments = []
    for item in rollup:
        if not isinstance(item, dict):
            continue
        if _is_vercel(item):
            deployments.append(item)
        else:
            checks.append(item)
    requested = view.get("reviewRequests") or []
    require_deployment = True
    cfg = Path(__file__).resolve().parent.parent / ".cursor" / "merge-gate.json"
    if cfg.is_file():
        try:
            require_deployment = bool(json.loads(cfg.read_text()).get("require_deployment", True))
        except json.JSONDecodeError:
            require_deployment = True
    return {
        "head_sha": view.get("headRefOid") or "",
        "pr": view,
        "merge_state": view.get("mergeStateStatus") or "",
        "review_decision": view.get("reviewDecision") or "",
        "requested_reviewers": requested,
        "latest_reviews": view.get("latestReviews") or view.get("reviews") or [],
        "comments": comments if isinstance(comments, list) else [],
        "checks": checks,
        "deployments": deployments,
        "require_deployment": require_deployment,
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        print(
            "usage: pr-merge-gate.py <pr-number> | --snapshot <file.json>",
            file=sys.stderr,
        )
        return 2
    if args[0] == "--snapshot":
        if len(args) < 2:
            print("usage: pr-merge-gate.py --snapshot <file.json>", file=sys.stderr)
            return 2
        with open(args[1], encoding="utf-8") as fh:
            snapshot = json.load(fh)
    else:
        snapshot = fetch_snapshot(args[0])
    code, text = evaluate_snapshot(snapshot)
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
