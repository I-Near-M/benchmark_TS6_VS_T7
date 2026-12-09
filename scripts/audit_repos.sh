#!/bin/bash
REPOS=(type-fest kysely bluesky playwright tldraw sentry vscode)
TS6=~/benchmark_ts/compilers/ts6/node_modules/.bin/tsc
TS7=~/benchmark_ts/compilers/ts7/node_modules/.bin/tsgo

echo "REPO | TSCONFIGS | SCRIPTS (typecheck/tsc/build) | RC_TS6 | RC_TS7"
echo "--------------------------------------------------------------------------------"

for repo in "${REPOS[@]}"; do
  dir=~/benchmark_ts/repos/$repo
  if [ ! -d "$dir" ]; then
    echo "$repo | MISSING"
    continue
  fi

  cd "$dir"
  tsconfigs=$(find . -maxdepth 3 -name "tsconfig*.json" -not -path "*/node_modules/*" | tr '\n' ',' | sed 's/,$//')
  scripts=$(node -e '
    try {
      const p = require("./package.json");
      const s = p.scripts || {};
      const keys = Object.keys(s).filter(k => /typecheck|tsc|build|check/i.test(k));
      console.log(keys.slice(0, 5).map(k => k + ":" + s[k]).join(" | ") || "none");
    } catch (e) { console.log("err"); }
  ')

  timeout 120s env NODE_OPTIONS="--max-old-space-size=8192" "$TS6" --noEmit > /tmp/audit_${repo}_ts6.log 2>&1
  rc6=$?

  timeout 120s "$TS7" --noEmit --checkers 4 > /tmp/audit_${repo}_ts7.log 2>&1
  rc7=$?

  echo "$repo | [$tsconfigs] | $scripts | TS6=$rc6 | TS7=$rc7"
done
