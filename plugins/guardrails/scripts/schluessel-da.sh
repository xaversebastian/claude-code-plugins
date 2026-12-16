#!/usr/bin/env bash
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
# schluessel-da.sh <name>
# Prueft nur, ob der Schluesselbund einen Eintrag mit dem Dienstnamen <name> (Muster dev/<domain>/<KEY>) fuehrt.
# Ohne -w: der Wert wird nie gelesen und nie ausgegeben; die Ausgabe ist nur "da" oder "fehlt", Exit 0 oder 1.
set -uo pipefail
[ "$#" -eq 1 ] || { echo "Aufruf: schluessel-da.sh <dev/<repo>/<KEY>>" >&2; exit 2; }
case "$1" in
  dev/*/*) ;;
  *) echo "Name folgt nicht dem Muster dev/<repo>/<KEY>" >&2; exit 2 ;;
esac
case "$1" in *[!A-Za-z0-9._/-]*) echo "Name mit unzulässigem Zeichen" >&2; exit 2 ;; esac
if "${KEYCHAIN_SECURITY:-/usr/bin/security}" find-generic-password -s "$1" >/dev/null 2>&1; then
  echo "da"; exit 0
fi
echo "fehlt"; exit 1
