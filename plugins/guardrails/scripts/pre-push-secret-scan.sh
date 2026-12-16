#!/bin/bash
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
# Secret scanner for pre-push hooks.
# Usage: pre-push-secret-scan.sh REPO_ROOT REMOTE_SHA LOCAL_SHA [REMOTE_NAME [REMOTE_DESTINATION]]
#
# Zwei Scanner, jeder sperrt: gitleaks (wenn installiert) und danach immer das Zeilenmuster `pattern=` unten, das die
# Schluesselformate gaengiger Dienste kennt. Die Zeile `pattern='...'` bleibt einzeilig.
#
# Neuer Remote-Branch (REMOTE_SHA = 0...0): Basis sind die Refs, die das Push-Ziel per ls-remote bewirbt. Laesst sich dieser
# Stand nicht herstellen (Remote fehlt, ist mehrdeutig, nicht lesbar, leer oder beworbene Objekte fehlen lokal), bricht der
# Scan nicht ab, sondern scannt als Fallback alles aus `git rev-list LOCAL_SHA --not --remotes=REMOTE_NAME`. Gibt es kein
# eingerichtetes Remote dieses Namens (Push an eine URL, mehrere Remotes ohne Namen, keins), ist kein Ziel bekannt: dann wird
# alles ab LOCAL_SHA gescannt (fail closed).

set -euo pipefail

fail() {
  echo "[pre-push] FAIL: $1" >&2
  exit 1
}

[ "$#" -ge 3 ] && [ "$#" -le 5 ] \
  || fail "secret scanner requires REPO_ROOT REMOTE_SHA LOCAL_SHA [REMOTE_NAME [REMOTE_DESTINATION]]"
ROOT="$1"
REMOTE_SHA="$2"
LOCAL_SHA="$3"
REMOTE_NAME="${4:-}"
REMOTE_DESTINATION="${5:-}"
BASELINE_REASON=""

top="$(git -C "$ROOT" rev-parse --show-toplevel)" || fail "Git root unavailable during secret scan"
[ "$top" = "$ROOT" ] || fail "secret scanner root mismatch"
git -C "$ROOT" cat-file -e "${LOCAL_SHA}^{commit}" 2>/dev/null || fail "local push SHA is not a commit"

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/pre-push-secret-scan.XXXXXX")" || fail "temporary directory unavailable"
trap 'rm -rf "$TMP_DIR"' EXIT

is_zero_sha() {
  [[ "$1" =~ ^0+$ ]]
}

# Die drei Basis-Funktionen enden bei einem Problem mit Rückgabe 1 und BASELINE_REASON;
# der Aufrufer fällt dann auf die lokalen Remote-Refs zurück.
resolve_new_branch_remote() {
  local candidate remote_list
  local candidates=()

  if [ -n "$REMOTE_NAME" ]; then
    git check-ref-format "refs/remotes/$REMOTE_NAME/baseline" >/dev/null 2>&1 \
      || { BASELINE_REASON="named remote is invalid"; return 1; }
    git -C "$ROOT" remote get-url "$REMOTE_NAME" >/dev/null 2>&1 \
      || { BASELINE_REASON="named remote is unavailable"; return 1; }
    return 0
  fi

  remote_list="$(git -C "$ROOT" remote)" || { BASELINE_REASON="Git remote enumeration failed"; return 1; }
  while IFS= read -r candidate; do
    [ -n "$candidate" ] || continue
    candidates+=("$candidate")
  done <<<"$remote_list"

  case "${#candidates[@]}" in
    0) BASELINE_REASON="no safe existing remote baseline can be established"; return 1 ;;
    1) REMOTE_NAME="${candidates[0]}" ;;
    *) BASELINE_REASON="new-branch remote baseline is ambiguous"; return 1 ;;
  esac
  return 0
}

valid_remote_destination() {
  [ -n "$1" ] || { BASELINE_REASON="remote push destination is unavailable"; return 1; }
  case "$1" in
    *$'\n'*|*$'\r'*) BASELINE_REASON="remote push destination is invalid"; return 1 ;;
  esac
  return 0
}

resolve_remote_destination() {
  local destination target_file="$TMP_DIR/remote-push-targets"
  local targets=()

  if [ -n "$REMOTE_DESTINATION" ]; then
    valid_remote_destination "$REMOTE_DESTINATION" || return 1
    return 0
  fi

  git -C "$ROOT" remote get-url --push --all "$REMOTE_NAME" >"$target_file" 2>/dev/null \
    || { BASELINE_REASON="configured remote push destination is unavailable"; return 1; }
  while IFS= read -r destination; do
    valid_remote_destination "$destination" || return 1
    targets+=("$destination")
  done <"$target_file"

  case "${#targets[@]}" in
    0) BASELINE_REASON="configured remote push destination is unavailable"; return 1 ;;
    1) REMOTE_DESTINATION="${targets[0]}" ;;
    *) BASELINE_REASON="configured remote push destination is ambiguous"; return 1 ;;
  esac
  return 0
}

load_remote_exclusions() {
  local advertisement="$TMP_DIR/remote-advertisement"
  local advertised_ref advertised_sha extra object_format object_type hash_length
  local advertised_count=0

  git -C "$ROOT" ls-remote --refs --heads --tags -- "$REMOTE_DESTINATION" >"$advertisement" 2>"$TMP_DIR/remote-advertisement.err" \
    || { BASELINE_REASON="remote readback failed"; return 1; }
  [ -s "$advertisement" ] \
    || { BASELINE_REASON="no existing remote baseline was advertised"; return 1; }

  object_format="$(git -C "$ROOT" rev-parse --show-object-format)" \
    || { BASELINE_REASON="Git object format unavailable during remote readback"; return 1; }
  case "$object_format" in
    sha1) hash_length=40 ;;
    sha256) hash_length=64 ;;
    *) BASELINE_REASON="unsupported Git object format during remote readback"; return 1 ;;
  esac

  REMOTE_EXCLUSIONS=()
  while IFS=$'\t' read -r advertised_sha advertised_ref extra; do
    [ -n "$advertised_sha" ] && [ -n "$advertised_ref" ] && [ -z "${extra:-}" ] \
      || { BASELINE_REASON="remote advertisement contained a malformed ref"; return 1; }
    [[ "$advertised_sha" =~ ^[0-9a-fA-F]+$ ]] && [ "${#advertised_sha}" -eq "$hash_length" ] \
      || { BASELINE_REASON="remote advertisement contained an invalid object id"; return 1; }
    case "$advertised_ref" in
      refs/heads/*|refs/tags/*) ;;
      *) BASELINE_REASON="remote advertisement contained an unsupported ref"; return 1 ;;
    esac
    git check-ref-format "$advertised_ref" >/dev/null 2>&1 \
      || { BASELINE_REASON="remote advertisement contained an invalid ref"; return 1; }
    object_type="$(git -C "$ROOT" cat-file -t "$advertised_sha" 2>/dev/null)" \
      || { BASELINE_REASON="advertised remote object is unavailable locally"; return 1; }
    case "$object_type" in
      commit|tag) ;;
      *) BASELINE_REASON="advertised remote ref does not target a commit or tag"; return 1 ;;
    esac
    git -C "$ROOT" cat-file -e "${advertised_sha}^{commit}" 2>/dev/null \
      || { BASELINE_REASON="advertised remote tag does not resolve to a local commit"; return 1; }
    REMOTE_EXCLUSIONS+=("^$advertised_sha")
    advertised_count=$((advertised_count + 1))
  done <"$advertisement"

  [ "$advertised_count" -gt 0 ] \
    || { BASELINE_REASON="no existing remote baseline was advertised"; return 1; }
  return 0
}

if ! is_zero_sha "$REMOTE_SHA"; then
  git -C "$ROOT" cat-file -e "${REMOTE_SHA}^{commit}" 2>/dev/null || fail "remote push base is not a local commit"
fi

scan_rev_args=()
if is_zero_sha "$REMOTE_SHA"; then
  if resolve_new_branch_remote && resolve_remote_destination && load_remote_exclusions; then
    scan_log_opts="$LOCAL_SHA"
    scan_rev_args=("$LOCAL_SHA")
    for exclusion in "${REMOTE_EXCLUSIONS[@]}"; do
      scan_log_opts="$scan_log_opts $exclusion"
      scan_rev_args+=("$exclusion")
    done
  else
    # Fallback statt Abbruch: nur Commits scannen, die kein lokaler Remote-Ref des Ziels schon kennt. Ausgeschlossen werden nur
    # die Refs des eingerichteten Remotes dieses Namens. Steht kein solches Remote fest (Push an eine URL, mehrere Remotes ohne
    # Namen, keins), wird alles ab LOCAL_SHA gescannt (fail closed): Refs fremder Remotes sagen nichts darueber, was das Ziel hat.
    if [ -n "$REMOTE_NAME" ] && git -C "$ROOT" remote get-url "$REMOTE_NAME" >/dev/null 2>&1; then
      fallback_refs="--remotes=$REMOTE_NAME"
      echo "[pre-push] Hinweis: Remote-Basis nicht nutzbar (${BASELINE_REASON:-unbekannt}); Fallback: git rev-list <sha> --not $fallback_refs" >&2
      scan_log_opts="$LOCAL_SHA --not $fallback_refs"
      scan_rev_args=("$LOCAL_SHA" --not "$fallback_refs")
    else
      echo "[pre-push] Hinweis: Remote-Basis nicht nutzbar (${BASELINE_REASON:-unbekannt}); Fallback: kein eingerichtetes Remote als Ziel, git rev-list <sha> ohne Ausschluss" >&2
      scan_log_opts="$LOCAL_SHA"
      scan_rev_args=("$LOCAL_SHA")
    fi
  fi
else
  scan_log_opts="$REMOTE_SHA..$LOCAL_SHA"
  scan_rev_args=("$scan_log_opts")
fi

if command -v gitleaks >/dev/null 2>&1; then
  set +e
  gitleaks git --log-opts="$scan_log_opts" --redact --no-banner "$ROOT" >"$TMP_DIR/gitleaks.out" 2>&1
  status="$?"
  set -e
  case "$status" in
    0) ;;
    1) fail "gitleaks detected a probable secret (value redacted)" ;;
    *) fail "gitleaks execution failed with status $status" ;;
  esac
else
  echo "[pre-push] gitleaks unavailable; only the deterministic added-line scanner runs." >&2
fi

git -C "$ROOT" rev-list --reverse "${scan_rev_args[@]}" >"$TMP_DIR/commits" \
  || fail "Git secret commit enumeration failed"

: >"$TMP_DIR/diff"
while IFS= read -r commit; do
  [ -n "$commit" ] || continue
  git -C "$ROOT" diff-tree --root --no-commit-id --no-ext-diff -m -p --unified=0 "$commit" >>"$TMP_DIR/diff" \
    || fail "Git secret commit diff failed"
done <"$TMP_DIR/commits"

# Nur Kopfzeilen zwischen "diff " und dem ersten "@@" entfallen; Inhaltszeilen mit Praefix "++" werden geprueft.
awk '/^diff / { h = 1; next } /^@@/ { h = 0; next } !h && /^\+/ { print substr($0, 2) }' "$TMP_DIR/diff" >"$TMP_DIR/added" \
  || fail "fallback secret extraction failed"

# Werte benannter Schlüssel dürfen "+" und "=" enthalten (Base64).
pattern='sk_live_[A-Za-z0-9]{16,}|rk_live_[A-Za-z0-9]{16,}|whsec_[A-Za-z0-9]{32,}|sk-(proj|ant|live)-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{40,}|-----BEGIN ([A-Z]+ )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|(^|[^A-Za-z0-9_])re_[A-Za-z0-9_-]{20,}|(^|[^A-Za-z0-9_])(secret|ntn)_[A-Za-z0-9]{40,}|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sb_(secret|publishable)_[A-Za-z0-9_-]{20,}|(SERVICE_ROLE_KEY|SUPABASE_SERVICE_ROLE_KEY|RESEND_API_KEY|ANTHROPIC_API_KEY|OPENAI_API_KEY|NOTION_TOKEN|GRAPH_CLIENT_SECRET|GRAPH_PUBLISH_CLIENT_SECRET|AZURE_OPENAI_KEY|PIPEDRIVE_API_TOKEN|SEVDESK_API_KEY|BREVO_API_KEY|TWILIO_AUTH_TOKEN|CAL_WEBHOOK_SECRET|NEWSLETTER_TOKEN_SECRET|AGENT_API_SECRET|N8N_ENCRYPTION_KEY|POSTGRES_PASSWORD)[[:space:]]*[:=][[:space:]]*["'\'']?[A-Za-z0-9._~/+=-]{16,}'
set +e
grep -Eq -- "$pattern" "$TMP_DIR/added"
status="$?"
set -e
case "$status" in
  0) fail "deterministic fallback detected a probable secret (value redacted)" ;;
  1) exit 0 ;;
  *) fail "deterministic fallback scanner failed" ;;
esac
