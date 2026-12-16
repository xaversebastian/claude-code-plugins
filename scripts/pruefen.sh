#!/usr/bin/env bash
# Checks the marketplace: claude plugin validate (marketplace and every plugin), all tests, the generated files against
# their sources and the private-marker scan (scripts/sync.sh; skipped when no source map is configured), no bin/ directory.
# Usage: scripts/pruefen.sh
set -u
R="$(cd "$(dirname "$0")/.." && pwd -P)"
fehler=0
rot() { echo "FAIL: $*"; fehler=1; }

echo "== claude plugin validate"
if command -v claude >/dev/null 2>&1; then
  claude plugin validate "$R" >/dev/null || rot "marketplace validate"
  for p in "$R"/plugins/*/; do claude plugin validate "$p" >/dev/null || rot "validate $p"; done
else
  echo "skipped: claude not found"
fi

echo "== tests"
for t in "$R"/plugins/*/hooks/*_test.py "$R"/plugins/*/scripts/*_test.py; do
  [ -f "$t" ] || continue
  python3 -I "$t" >/dev/null 2>&1 || rot "$t"
done
for t in "$R"/plugins/*/scripts/tests/*-test.sh; do
  [ -f "$t" ] || continue
  bash "$t" >/dev/null 2>&1 || rot "$t"
done

echo "== layout"
[ -z "$(find "$R/plugins" -maxdepth 2 -name bin -type d)" ] || rot "bin/ in a plugin (the org sync rejects it)"
if grep -rIn -e '/Use[r]s/' "$R/plugins" "$R/.claude-plugin" "$R/scripts"; then rot "absolute home path in the repository"; fi

echo "== sync (sources, markers, gitleaks)"
"$R/scripts/sync.sh" || fehler=1

[ "$fehler" = 0 ] && echo "OK" || { echo "RED"; exit 1; }
