#!/bin/bash
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
# pre-push: Secret-Scan fuer jeden gepushten Ref. Der Scanner (pre-push-secret-scan.sh) liegt neben dieser Datei.
# Einrichten in einem Repo: install-pre-push.sh (kopiert beide Dateien nach .git/hooks).
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
SCAN="$HIER/pre-push-secret-scan.sh"
[[ -x "$SCAN" ]] || { echo "[pre-push] Secret-Scanner fehlt: $SCAN" >&2; exit 1; }
extra=()
[[ -n "${1:-}" ]] && extra+=("$1")
[[ -n "${1:-}" && -n "${2:-}" ]] && extra+=("$2")
# Die Pushzeilen werden einmal gelesen
# (mit Bash-Mitteln, ohne cat: der Hook läuft auch mit schmalem PATH).
zeilen=""
while IFS= read -r z || [[ -n "$z" ]]; do zeilen+="$z"$'\n'; done
while read -r _lref lsha _rref rsha; do
  [[ -n "${lsha:-}" && -n "${rsha:-}" ]] || continue
  [[ "$lsha" =~ ^0+$ ]] && continue
  # Remote-Stand lokal unbekannt (Force-Push, fremder Push): wie einen neuen Branch
  # behandeln, der Scanner prüft dann alle Commits, die das Ziel noch nicht hat.
  if [[ ! "$rsha" =~ ^0+$ ]] && ! git cat-file -e "${rsha}^{commit}" 2>/dev/null; then
    rsha="${rsha//?/0}"
  fi
  # </dev/null: der Scanner darf die Pushliste auf stdin nicht verschlucken.
  "$SCAN" "$ROOT" "$rsha" "$lsha" ${extra[@]+"${extra[@]}"} </dev/null
done <<<"$zeilen"
exit 0
