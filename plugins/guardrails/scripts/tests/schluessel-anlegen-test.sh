#!/bin/bash
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
# schluessel-anlegen-test.sh: modellfreie Tests fuer schluessel-anlegen.sh: Dienst und Konto wie mit-schluesselbund.sh,
#   -w als letztes Argument ohne Wert, falscher Vorsatz und Name (Exit 64), Ablehnung (Exit 1).
# Aufruf: bash tests/schluessel-anlegen-test.sh   Exit 0 alles gruen, 1 mindestens ein FAIL. Schreibt nur unter mktemp.
set -u
S="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)/schluessel-anlegen.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
F=0
ok() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: ist [$2] soll [$3]"; F=1; fi; }
cat > "$T/security" <<'SEC'
#!/bin/bash
# Ersatz: schreibt jeden Aufruf mit; add merkt sich Konto und Dienst, find findet nur Gemerktes; ABLEHNEN lehnt add ab
d="$(dirname "$0")"; echo "$*" >> "$d/aufrufe"
art=$1; shift; konto=""; dienst=""
while [ $# -gt 0 ]; do case "$1" in -a) konto="$2"; shift 2 ;; -s) dienst="$2"; shift 2 ;; *) shift ;; esac; done
case "$art" in
  add-generic-password) case "$dienst" in *ABLEHNEN) exit 45 ;; esac; echo "$konto|$dienst" >> "$d/da" ;;
  find-generic-password) grep -qxF "$konto|$dienst" "$d/da" 2>/dev/null || exit 44 ;;
esac
SEC
chmod +x "$T/security"
export KEYCHAIN_SECURITY="$T/security"

AUS="$("$S" HEVY_API_KEY 2>/dev/null)"; RC=$?
ok "standard: Exit 0" "$RC" "0"
ok "standard: add mit Konto \$USER und Dienst dev/default, -w zuletzt ohne Wert" \
  "$(head -1 "$T/aufrufe")" "add-generic-password -a $USER -s dev/default/HEVY_API_KEY -U -w"
ok "standard: danach Prüfung ohne -w" "$(sed -n 2p "$T/aufrufe")" "find-generic-password -a $USER -s dev/default/HEVY_API_KEY"
ok "standard: Ausgabe nennt Dienst und Nutzung" "$AUS" "angelegt: dev/default/HEVY_API_KEY (Konto $USER); nutzen mit mit-schluesselbund.sh VAR=HEVY_API_KEY -- befehl"
: > "$T/aufrufe"
: > "$T/aufrufe"
"$S" xf/NAME >/dev/null 2>&1; RC=$?
ok "unbekannter Vorsatz: Exit 64 ohne security" "$RC $(wc -l < "$T/aufrufe" | tr -d ' ')" "64 0"
"$S" 'hevy key' >/dev/null 2>&1; RC=$?
ok "falscher Name: Exit 64" "$RC" "64"
"$S" >/dev/null 2>&1; RC=$?
ok "ohne Argument: Exit 64" "$RC" "64"
"$S" A B >/dev/null 2>&1; RC=$?
ok "zwei Argumente: Exit 64" "$RC" "64"
"$S" ABLEHNEN >/dev/null 2>&1; RC=$?
ok "security lehnt ab: Exit 1" "$RC" "1"
exit $F
