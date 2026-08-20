#!/usr/bin/env bash
# Snapshot merge gate: reviews, comments, CI, and deployments must all be
# accepted on the current HEAD at the same time. Anything still in action
# fails. See .cursor/rules/pr-merge-gate.mdc.
set -euo pipefail

PR="${1:-}"
if [[ -z "$PR" ]]; then
  echo "usage: $0 <pr-number>" >&2
  exit 2
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v gh >/dev/null 2>&1; then
  echo "gh is required" >&2
  exit 2
fi

python3 "$ROOT/scripts/pr-merge-gate.py" "$PR"
