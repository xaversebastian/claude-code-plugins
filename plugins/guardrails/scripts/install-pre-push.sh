#!/bin/bash
# install-pre-push.sh [--force] [REPO]
# Installs the secret scan as pre-push hook of one repository: copies pre-push.githook.sh to <hooks dir>/pre-push and
# pre-push-secret-scan.sh next to it (the hook finds the scanner beside itself). REPO defaults to the repository of the
# current directory; the hooks dir is the one Git uses (core.hooksPath respected).
# An existing pre-push hook that differs is never overwritten without --force. Run it again after updating the plugin.
set -euo pipefail
force=0
if [ "${1:-}" = "--force" ]; then force=1; shift; fi
[ "$#" -le 1 ] || { echo "usage: install-pre-push.sh [--force] [REPO]" >&2; exit 64; }
HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
repo="${1:-.}"
git -C "$repo" rev-parse --show-toplevel >/dev/null 2>&1 || { echo "install-pre-push: not a git repository: $repo" >&2; exit 64; }
hooks="$(git -C "$repo" rev-parse --path-format=absolute --git-path hooks)"
mkdir -p "$hooks"
if [ -e "$hooks/pre-push" ] && ! cmp -s "$HIER/pre-push.githook.sh" "$hooks/pre-push" && [ "$force" != 1 ]; then
  echo "install-pre-push: $hooks/pre-push exists and differs; use --force to replace it" >&2
  exit 1
fi
cp "$HIER/pre-push.githook.sh" "$hooks/pre-push"
cp "$HIER/pre-push-secret-scan.sh" "$hooks/pre-push-secret-scan.sh"
chmod 755 "$hooks/pre-push" "$hooks/pre-push-secret-scan.sh"
echo "installed: $hooks/pre-push (+ pre-push-secret-scan.sh)"
