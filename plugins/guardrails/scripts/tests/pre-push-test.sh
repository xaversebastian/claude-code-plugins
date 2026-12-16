#!/bin/bash
# pre-push-test.sh: tests the installer and the pre-push secret scan with real pushes into a throwaway bare remote.
# Cases: installer copies both files, refuses to overwrite a foreign hook, --force replaces it; a clean first push passes;
# a push with a secret-looking line is blocked (first push and follow-up push); a later clean commit after the bad one is
# still blocked as long as the bad commit is part of the push; the scanner rejects wrong arguments.
# Usage: bash scripts/tests/pre-push-test.sh    Exit 0 all green, 1 at least one FAIL. Writes only below mktemp.
set -u
D="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
F=0
ok() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: is [$2] want [$3]"; F=1; fi; }
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t GIT_CONFIG_NOSYSTEM=1
export HOME="$T/home"; mkdir -p "$HOME"
# secret-looking value built at run time so this file itself holds no key-shaped string
FAKE="$(printf '%s%s' 'sk_live_' 'ABCDEFGHIJKLMNOP1234')"

git init -q --bare "$T/remote.git"
git init -q -b main "$T/repo"
cd "$T/repo" || exit 1
git remote add origin "$T/remote.git"
echo one > a.txt; git add -A; git commit -q -m one

# installer
"$D/install-pre-push.sh" . >/dev/null; RC=$?
ok "installer: exit 0" "$RC" "0"
ok "installer: hook and scanner are executable" "$([ -x .git/hooks/pre-push ] && [ -x .git/hooks/pre-push-secret-scan.sh ] && echo yes)" "yes"
cp .git/hooks/pre-push "$T/hook.bak"; echo '#!/bin/sh' > .git/hooks/pre-push
"$D/install-pre-push.sh" . >/dev/null 2>&1; ok "installer: foreign hook is not overwritten" "$? $(head -1 .git/hooks/pre-push)" "1 #!/bin/sh"
"$D/install-pre-push.sh" --force . >/dev/null 2>&1; ok "installer --force replaces it" "$(cmp -s .git/hooks/pre-push "$D/pre-push.githook.sh" && echo same)" "same"
"$D/install-pre-push.sh" "$T/nope" >/dev/null 2>&1; ok "installer: not a repository: exit 64" "$?" "64"

# clean first push
git push -q origin main >/dev/null 2>&1; ok "clean first push passes" "$?" "0"
ok "remote has main" "$(git -C "$T/remote.git" rev-parse --verify -q refs/heads/main >/dev/null && echo yes)" "yes"

# secret in a follow-up push
echo "KEY=$FAKE" > b.txt; git add -A; git commit -q -m bad
git push origin main >"$T/out" 2>&1; ok "push with secret is blocked" "$?" "1"
ok "block message without the value" "$(grep -c 'probable secret' "$T/out") $(grep -c "$FAKE" "$T/out")" "1 0"
echo two > c.txt; git add -A; git commit -q -m after
git push origin main >/dev/null 2>&1; ok "clean commit on top of the bad one is still blocked" "$?" "1"
ok "remote unchanged" "$(git -C "$T/remote.git" rev-list --count main)" "1"

# secret on a new branch (first push of that branch)
git checkout -q -b neu main~2 2>/dev/null || git checkout -q -b neu "$(git rev-list --max-parents=0 HEAD)"
echo "x=$FAKE" > d.txt; git add -A; git commit -q -m badbranch
git push origin neu >/dev/null 2>&1; ok "new branch with secret is blocked" "$?" "1"
git reset -q --hard HEAD~1
echo fine > e.txt; git add -A; git commit -q -m fine
git push -q origin neu >/dev/null 2>&1; ok "new clean branch passes" "$?" "0"

# push to a URL (not a configured remote): tracking refs of other remotes must not hide a commit from the scan
git init -q --bare "$T/url.git"
first="$(git rev-list --max-parents=0 main)"
git checkout -q -b viaurl "$first"
echo "k=$FAKE" > g.txt; git add -A; git commit -q -m badurl
git update-ref refs/remotes/backup/main HEAD   # a secret commit that only "another remote" knows
echo ok > h.txt; git add -A; git commit -q -m cleanurl
git push "$T/url.git" viaurl >"$T/out3" 2>&1; ok "URL target: commit known only via another remote is still scanned" "$? $(git -C "$T/url.git" rev-parse --verify -q refs/heads/viaurl >/dev/null && echo pushed || echo not-pushed)" "1 not-pushed"
git update-ref -d refs/remotes/backup/main; git reset -q --hard "$first"; echo fine2 > i.txt; git add -A; git commit -q -m cleanonly
git push -q "$T/url.git" viaurl >/dev/null 2>&1; ok "URL target: clean history passes" "$?" "0"

# the line pattern alone (no gitleaks on PATH) must block as well
if [ -z "$(PATH=/usr/bin:/bin command -v gitleaks)" ]; then
  git checkout -q -b nur-muster main~2 2>/dev/null || git checkout -q -b nur-muster "$(git rev-list --max-parents=0 main)"
  printf '%s_%s=%s%s\n' OPENAI API_KEY abcdefghijklmnop 1234 > f.txt; git add -A; git commit -q -m badpattern
  PATH=/usr/bin:/bin git push origin nur-muster >"$T/out2" 2>&1; ok "pattern scanner alone blocks a named key" "$? $(grep -c 'deterministic fallback detected' "$T/out2")" "1 1"
  git reset -q --hard HEAD~1
else
  echo "skip pattern-only case: gitleaks sits in the system PATH"
fi

# scanner argument check
"$D/pre-push-secret-scan.sh" >/dev/null 2>&1; ok "scanner without arguments fails" "$?" "1"
[ "$F" = 0 ] && echo "ALL GREEN" || echo "AT LEAST ONE FAIL"; exit $F
