#!/bin/bash
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
# mit-schluesselbund.sh VAR=NAME [VAR=NAME ...] -- befehl [argumente]
# Startet einen Befehl (etwa einen MCP-Server) mit Zugangswerten aus dem macOS-Schluesselbund statt aus env-Bloecken in
# Konfigurationsdateien. NAME ist der Eintrag "dev/$KEYCHAIN_DOMAIN/NAME" (Standard der Domain: default) mit Konto $USER.
# Fehlt ein Eintrag, endet der Start mit Exit 78 und einer Zeile auf stderr, ohne Wert. Anlegen: schluessel-anlegen.sh NAME
# Tests: bash tests/mit-schluesselbund-test.sh (Ersatz fuer security ueber KEYCHAIN_SECURITY)
set -u
SEC=${KEYCHAIN_SECURITY:-/usr/bin/security}
DOMAIN=${KEYCHAIN_DOMAIN:-default}
while [ $# -gt 0 ] && [ "$1" != "--" ]; do
  var=${1%%=*}; name=${1#*=}
  case "$name" in
    */*) echo "mit-schluesselbund: unbekannter Vorsatz in $name (Namen ohne /)" >&2; exit 64 ;;
    *) dienst="dev/$DOMAIN/$name"; konto="$USER" ;;
  esac
  wert=$("$SEC" find-generic-password -a "$konto" -s "$dienst" -w 2>/dev/null) || wert=""
  [ -n "$wert" ] || { echo "mit-schluesselbund: Eintrag $dienst fehlt im Schluesselbund" >&2; exit 78; }
  export "$var=$wert"; shift
done
[ "${1:-}" = "--" ] && shift
[ $# -gt 0 ] || { echo "mit-schluesselbund: kein Befehl" >&2; exit 64; }
exec "$@"
