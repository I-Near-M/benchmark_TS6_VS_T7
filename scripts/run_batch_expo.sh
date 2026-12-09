#!/bin/bash
set -e

RUNNER=~/benchmark_ts/scripts/experiment_runner.py
RUNS=5

# Los 6 repos restantes (type-fest ya queda con N=30)
TARGETS=(
  "kysely|"
  "bluesky|tsconfig.check.json"
  "playwright|"
  "tldraw|packages/tldraw/tsconfig.json"
  "vscode|src/tsconfig.json"
  "sentry|tsconfig.json"
)

for entry in "${TARGETS[@]}"; do
  IFS="|" read -r repo proj <<< "$entry"
  PROJ_ARG=()
  [ -n "$proj" ] && PROJ_ARG=(--project "$proj")

  echo "=========================================="
  echo "INICIANDO REPO: $repo (N=$RUNS)"
  echo "=========================================="

  python3 -u "$RUNNER" --repo "$repo" --compiler ts6 "${PROJ_ARG[@]}" --runs "$RUNS" --heap-mb 8192
  python3 -u "$RUNNER" --repo "$repo" --compiler ts7 --single-threaded "${PROJ_ARG[@]}" --runs "$RUNS"
  python3 -u "$RUNNER" --repo "$repo" --compiler ts7 --checkers 4 "${PROJ_ARG[@]}" --runs "$RUNS"
done
