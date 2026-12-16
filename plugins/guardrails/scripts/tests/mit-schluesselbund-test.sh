#!/bin/bash
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
# mit-schluesselbund-test.sh: modellfreie Tests fuer mit-schluesselbund.sh: Standard-Dienst dev/default mit Konto $USER,
#   fehlender Eintrag (Exit 78, kein Wert auf stderr), unbekannter Vorsatz (Exit 64), fehlender Befehl (Exit 64).
#   Ersatz fuer security ueber KEYCHAIN_SECURITY.
# Aufruf: bash tests/mit-schluesselbund-test.sh   Exit 0 alles gruen, 1 mindestens ein FAIL. Schreibt nur unter mktemp.
set -u
S="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)/mit-schluesselbund.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
F=0
ok() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: ist [$2] soll [$3]"; F=1; fi; }
cat > "$T/security" <<'SEC'
#!/bin/bash
# Ersatz: kennt genau zwei Eintraege, schreibt jeden Aufruf mit
echo "$*" >> "$(dirname "$0")/aufrufe"
konto=""; dienst=""
while [ $# -gt 0 ]; do case "$1" in -a) konto="$2"; shift 2 ;; -s) dienst="$2"; shift 2 ;; *) shift ;; esac; done
case "$konto|$dienst" in
  "$USER|dev/default/EINS") echo "wert-xf" ;;
  *) exit 44 ;;
esac
SEC
chmod +x "$T/security"
export KEYCHAIN_SECURITY="$T/security"

AUS="$("$S" A=EINS -- /bin/sh -c 'printf %s "$A"' 2>"$T/err")"; RC=$?
ok "standard: wert aus dev/default mit konto \$USER" "$AUS $RC" "wert-xf 0"
AUS="$("$S" C=FEHLT -- /bin/sh -c 'echo lief' 2>"$T/err")"; RC=$?
ok "fehlend standard: exit 78 und dienstname" "$RC $(grep -c 'dev/default/FEHLT' "$T/err")" "78 1"
AUS="$("$S" D=xx/EINS -- /bin/sh -c 'echo lief' 2>"$T/err")"; RC=$?
ok "unbekannter vorsatz: exit 64, befehl laeuft nicht" "$AUS|$RC" "|64"
"$S" A=EINS -- 2>"$T/err"; ok "kein befehl: exit 64" "$?" "64"
ok "kein wert auf stderr" "$(grep -c 'wert-' "$T/err")" "0"
ok "security nie ohne -w und nie mit fremdem konto" "$(grep -vc -- '-w' "$T/aufrufe")" "0"
[ "$F" = 0 ] && echo "ALLE GRUEN" || echo "MINDESTENS EIN FAIL"; exit $F
