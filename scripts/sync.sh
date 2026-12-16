#!/usr/bin/env bash
# Maintainer tool. Keeps the generated files of this marketplace equal to their sources.
#   scripts/sync.sh            check: regenerate in memory, fail on any difference, scan for private markers, run gitleaks
#   scripts/sync.sh --holen    write the regenerated files (refuses if a private marker survives the rewrite rules)
# The source map and the rewrite rules are private and live outside this repository. Point to them with
# PLUGINS_SYNC_MAP=/path/to/map.py or `git config plugins.syncmap /path/to/map.py` (local, not committed).
# Without a map nothing is checked and the script says so ("übersprungen") and exits 0.
set -u
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
exec python3 -I "$R/scripts/sync.py" "$@"
