#!/bin/bash
set -e

RUNNER=~/benchmark_ts/scripts/experiment_runner.py
RUNS=30

# Formato: "repo|project_flag" (vacío si usa tsconfig.json de la raíz)
TARGETS=(
  "type-fest|"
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

  # Tratamiento A: TypeScript 6.0 (Node.js/V8, heap 8 GB)
  python3 "$RUNNER" --repo "$repo" --compiler ts6 "${PROJ_ARG[@]}" --runs "$RUNS" --heap-mb 8192

  # Tratamiento B1: TypeScript 7.0 (Go nativo, single-threaded)
  python3 "$RUNNER" --repo "$repo" --compiler ts7 --single-threaded "${PROJ_ARG[@]}" --runs "$RUNS"

  # Tratamiento B2: TypeScript 7.0 (Go nativo, 4 checkers)
  python3 "$RUNNER" --repo "$repo" --compiler ts7 --checkers 4 "${PROJ_ARG[@]}" --runs "$RUNS"
done
