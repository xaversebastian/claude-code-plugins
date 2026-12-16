#!/bin/bash
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
# schluessel-anlegen.sh NAME
# Legt einen Schluessel so im macOS-Schluesselbund an, dass mit-schluesselbund.sh ihn findet: NAME wird
# "dev/$KEYCHAIN_DOMAIN/NAME" mit Konto $USER (Standard der Domain: default).
# Den Wert tippt der Mensch selbst ein (security fragt verdeckt nach, zweimal); er erscheint nie in Befehl, Verlauf oder Ausgabe.
# Ein vorhandener Eintrag wird ersetzt (-U). Danach prueft das Skript nur, ob der Eintrag da ist (ohne Wert).
# Exit 0 angelegt, 64 Aufruffehler, 1 security hat abgelehnt oder Eintrag danach nicht lesbar.
# Tests: bash tests/schluessel-anlegen-test.sh (Ersatz fuer security ueber KEYCHAIN_SECURITY)
set -u
SEC=${KEYCHAIN_SECURITY:-/usr/bin/security}
DOMAIN=${KEYCHAIN_DOMAIN:-default}
[ $# -eq 1 ] || { echo "Aufruf: schluessel-anlegen.sh NAME" >&2; exit 64; }
name=$1
case "$name" in
  */*) echo "schluessel-anlegen: unbekannter Vorsatz in $name (Namen ohne /)" >&2; exit 64 ;;
  *) kurz=$name; dienst="dev/$DOMAIN/$kurz"; konto="$USER" ;;
esac
case "$kurz" in
  ''|*[!A-Z0-9_]*) echo "schluessel-anlegen: NAME nur aus A-Z, 0-9 und _ (etwa HEVY_API_KEY)" >&2; exit 64 ;;
esac
echo "Wert für $dienst eintippen (verdeckt, zweimal):" >&2
# -w als letztes Argument ohne Wert: security fragt verdeckt nach, der Wert steht nie in der Befehlszeile
"$SEC" add-generic-password -a "$konto" -s "$dienst" -U -w || { echo "schluessel-anlegen: security hat abgelehnt" >&2; exit 1; }
"$SEC" find-generic-password -a "$konto" -s "$dienst" >/dev/null 2>&1 \
  || { echo "schluessel-anlegen: $dienst danach nicht lesbar" >&2; exit 1; }
echo "angelegt: $dienst (Konto $konto); nutzen mit mit-schluesselbund.sh VAR=$name -- befehl"
