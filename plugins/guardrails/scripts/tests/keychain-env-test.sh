#!/bin/bash
# keychain-env-test.sh: tests KEYCHAIN_DOMAIN (service name dev/<domain>/NAME) for mit-schluesselbund.sh and
# schluessel-anlegen.sh, and schluessel-da.sh (present or missing, never a value, bad names rejected).
# security is replaced through KEYCHAIN_SECURITY. Usage: bash scripts/tests/keychain-env-test.sh   Exit 0 all green, 1 at least one FAIL.
set -u
D="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
F=0
ok() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: is [$2] want [$3]"; F=1; fi; }
cat > "$T/security" <<'SEC'
#!/bin/bash
# stand-in: knows one entry (dev/work/TOKEN, any account), logs every call
echo "$*" >> "$(dirname "$0")/calls"
cmd="$1"; shift
dienst=""
while [ $# -gt 0 ]; do case "$1" in -s) dienst="$2"; shift 2 ;; *) shift ;; esac; done
case "$cmd|$dienst" in
  "find-generic-password|dev/work/TOKEN") echo "geheim-wert" ;;
  "add-generic-password|"*) exit 0 ;;
  *) exit 44 ;;
esac
SEC
chmod +x "$T/security"
export KEYCHAIN_SECURITY="$T/security"

OUT="$(KEYCHAIN_DOMAIN=work "$D/mit-schluesselbund.sh" V=TOKEN -- /bin/sh -c 'printf %s "$V"' 2>/dev/null)"; RC=$?
ok "mit-schluesselbund: KEYCHAIN_DOMAIN=work reads dev/work/TOKEN" "$OUT $RC" "geheim-wert 0"
OUT="$("$D/mit-schluesselbund.sh" V=TOKEN -- /bin/sh -c 'echo lief' 2>"$T/err")"; RC=$?
ok "mit-schluesselbund: default domain does not see it (exit 78, no value)" "$OUT|$RC|$(grep -c 'dev/default/TOKEN' "$T/err")|$(grep -c geheim "$T/err")" "|78|1|0"

: > "$T/calls"
KEYCHAIN_DOMAIN=work "$D/schluessel-anlegen.sh" TOKEN >/dev/null 2>&1; RC=$?
ok "schluessel-anlegen: exit 0 with domain work" "$RC" "0"
ok "schluessel-anlegen: service is dev/work/TOKEN, -w last without a value" "$(grep -c '^add-generic-password .*-s dev/work/TOKEN -U -w$' "$T/calls")" "1"

KEYCHAIN_DOMAIN=work "$D/schluessel-da.sh" dev/work/TOKEN >"$T/o" 2>&1; RC=$?
ok "schluessel-da: present -> 'da', exit 0" "$(cat "$T/o") $RC" "da 0"
"$D/schluessel-da.sh" dev/work/ANDERS >"$T/o" 2>&1; RC=$?
ok "schluessel-da: missing -> 'fehlt', exit 1" "$(cat "$T/o") $RC" "fehlt 1"
ok "schluessel-da: never asks for the value" "$(grep -c -- ' -w' "$T/calls")" "1"   # only the one -w from schluessel-anlegen
"$D/schluessel-da.sh" TOKEN >/dev/null 2>&1; ok "schluessel-da: name without dev/<x>/ pattern -> exit 2" "$?" "2"
"$D/schluessel-da.sh" 'dev/work/A B' >/dev/null 2>&1; ok "schluessel-da: bad character -> exit 2" "$?" "2"
"$D/schluessel-da.sh" >/dev/null 2>&1; ok "schluessel-da: no argument -> exit 2" "$?" "2"
[ "$F" = 0 ] && echo "ALL GREEN" || echo "AT LEAST ONE FAIL"; exit $F
