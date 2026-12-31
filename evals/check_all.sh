#!/usr/bin/env bash
# Run every local check. Use it on each platform, since there is no hosted CI.
set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

echo "== platform: $(uname -sr), $(python3 --version)"

export MISSION_REQUIRE_SHELLS=1
mkdir "$work/real"
ln -s "$work/real" "$work/link"
seeds() { MISSION_RANDOM_SEEDS=200 python3 evals/run_tests.py; }
linked() { TMPDIR="$work/link" python3 evals/run_tests.py; }
echo "== unit tests, with more random lifecycle seeds, and again with a symlinked temp directory, as on macOS"
# Each pass uses up to eight processes, and the two share no files.
if [ "$(getconf _NPROCESSORS_ONLN)" -ge 16 ]; then
  linked >"$work/linked.log" 2>&1 &
  second=$!
  code=0
  seeds || code=$?
  wait "$second" || code=$?
  cat "$work/linked.log"
  [ "$code" -eq 0 ] || exit "$code"
else
  seeds
  linked
fi

echo "== behavioral probes"
python3 evals/run_behavioral.py --baseline evals/baseline-control-plane.json >/dev/null
python3 -O evals/run_behavioral.py --baseline evals/baseline-control-plane.json >/dev/null

echo "== template and shell syntax"
python3 scripts/mission.py validate --contract templates/contract.json
bash -n scripts/verify.sh scripts/no_progress.sh evals/check_all.sh templates/pre-push-gate.sh
if command -v shellcheck >/dev/null; then
  shellcheck scripts/*.sh evals/check_all.sh templates/pre-push-gate.sh
else
  echo "shellcheck not installed; skipped"
fi

echo "== packaging"
python3 scripts/package_release.py --output "$work/mission-control.zip"

echo "== all checks passed"
