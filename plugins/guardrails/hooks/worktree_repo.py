#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""worktree_repo.py: PreToolUse-Hook (Matcher Agent) für Claude Code.

Ein Worker mit `isolation: "worktree"` bekommt seine Arbeitskopie aus dem Repo des aktuellen Arbeitsordners der
Sitzung. Ein `cd` in ein anderes Repo, auch nur zum Lesen, verschiebt diesen Ordner; danach landeten Arbeitskopien im falschen Repo. Der Hook vergleicht das Repo des aktuellen Ordners (`cwd`)
mit dem Repo, in dem die Sitzung begonnen hat (erste Zeile mit `cwd` in `transcript_path`); verschieden heißt Exit 2,
der Grund geht an Claude. Gewollt in einem anderen Repo: die Zeile `Worktree-Repo: <Wurzel dieses Repos>` im Auftrag.
Ohne Worktree, ohne lesbare Mitschrift, außerhalb von Git und bei kaputter Eingabe läuft der Aufruf durch.
"""
import json
import os
import re
import subprocess
import sys

GEWOLLT = re.compile(r"^Worktree-Repo: *(\S.*?)\s*$", re.M)


def wurzel(ordner):
    """Wurzel des Haupt-Checkouts zum Ordner (gleich für alle seine Worktrees), sonst None."""
    if not ordner or not os.path.isdir(ordner):
        return None
    try:
        r = subprocess.run(["git", "-C", ordner, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    gemeinsam = os.path.realpath(r.stdout.strip())
    return os.path.dirname(gemeinsam) if os.path.basename(gemeinsam) == ".git" else gemeinsam


def start_ordner(pfad):
    """Arbeitsordner beim Start der Sitzung: erste Zeile der Mitschrift mit `cwd`, sonst leer."""
    try:
        with open(pfad, encoding="utf-8") as f:
            for zeile in f:
                try:
                    d = json.loads(zeile)
                except ValueError:
                    continue
                if isinstance(d, dict) and isinstance(d.get("cwd"), str) and d["cwd"]:
                    return d["cwd"]
    except (OSError, TypeError):
        pass
    return ""


def grund(d):
    """Grund, wenn die Arbeitskopie in einem anderen Repo entstünde als dem der Sitzung, sonst leer."""
    eingabe = d.get("tool_input")
    if not isinstance(eingabe, dict) or eingabe.get("isolation") != "worktree":
        return ""
    jetzt = wurzel(d.get("cwd"))
    start = start_ordner(d.get("transcript_path") or "")
    soll = wurzel(start)
    if not jetzt or not soll or jetzt == soll:
        return ""
    m = GEWOLLT.search(str(eingabe.get("prompt") or ""))
    if m and os.path.realpath(m.group(1)) == jetzt:
        return ""
    return ("Der Worker bekäme seine Arbeitskopie aus %s, die Sitzung arbeitet aber in %s (Start in %s). Meist hat "
            "ein `cd` zum Lesen den Arbeitsordner verschoben. Wechsle mit `cd %s` zurück und starte den Worker erneut; "
            "nie Arbeitskopien im falschen Repo. Gehört sie wirklich nach %s, nimm die "
            "Zeile `Worktree-Repo: %s` in den Auftrag." % (jetzt, soll, start, start, jetzt, jetzt))


def main():
    try:
        d = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(d, dict):
        return 0
    g = grund(d)
    if g:
        print(g, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
