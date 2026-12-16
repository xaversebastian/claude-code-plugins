#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""checkout_sperre.py: PreToolUse-Hook (Edit, Write, MultiEdit, NotebookEdit, Bash mit git). Kein Schreiben in einen
belegten Hauptcheckout.

Fall: Sitzungen schrieben in einen Hauptcheckout, obwohl belegt.py „belegt“ meldete oder bevor sie es fragten. Der Hook stellt die Frage selbst, genau dort, wo geschrieben wird:

- Edit, Write, MultiEdit, NotebookEdit: der Ordner der Zieldatei.
- Bash: jeder git-Befehl, der Arbeitsbaum, Index oder HEAD ändert (SCHREIBEND unten), im Ordner aus `git -C` oder
  dem letzten `cd` davor, sonst `cwd` der Eingabe. Lesendes (status, log, diff, fetch), `push`, `worktree` und
  `branch` (belegt.py --abschluss nennt sie für den Hauptcheckout) laufen durch.

Geprüft wird nur ein Hauptcheckout direkt unter WURZEL (Umgebungsvariable GUARDRAILS_ROOT, ohne sie ist der Hook aus; `.git` ist ein Ordner), nie ein verknüpfter Worktree; dann
belegt.pruefe mit der Sitzung der Eingabe als eigener. „belegt“ heißt Exit 2 mit Grund und den Befehlen für den eigenen
Worktree an Claude; „frei“, „unbekannt“, jeder Fehler und $GUARDRAILS_HOME/checkout-sperre.off lassen durch.
Unteragenten (Feld agent_id der Eingabe) laufen unter der Sitzung, die sie gestartet hat, und zählen für belegt.py als
eigen; geteilte Orte sah es darum nie. Ein Unteragent schreibt nie in einen Hauptcheckout; frei
bleibt nur das Nachziehen per `merge --ff-only` oder `pull --ff-only` (Hooks laufen aus dem Hauptcheckout). Je Prüfung eine
Zeile in $GUARDRAILS_HOME/hooks-state/checkout-sperre.log (Zeit, Sitzung, Ergebnis, Checkout), nie Inhalt.
Grenze: schützt vor dem Fehlgriff, nicht vor Absicht (Python, Skripte, Befehlsnamen aus Variablen sieht er nicht).
"""
import json
import os
import sys
import time

HIER = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HIER)

STAAT = os.path.expanduser(os.environ.get("GUARDRAILS_HOME") or "~/.claude-guardrails")
WURZEL = os.path.expanduser(os.environ.get("GUARDRAILS_ROOT") or "")   # leer: der Hook ist aus
AUS = os.path.join(STAAT, "checkout-sperre.off")
ZUSTAND = os.path.join(STAAT, "hooks-state")
SCHREIBEND = {"add", "am", "apply", "checkout", "cherry-pick", "clean", "commit", "merge", "mv", "pull", "rebase",
              "reset", "restore", "revert", "rm", "stash", "switch"}
DATEIWERKZEUGE = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
GIT_OPTION_MIT_WERT = {"-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}


def pruefe(pfad, ich):
    import belegt
    return belegt.pruefe(pfad, ich)


def befehle(text):
    import export_nackt
    return export_nackt.befehle(text)


def absolut(pfad, basis):
    return os.path.normpath(os.path.join(basis or "/", os.path.expanduser(pfad)))


def git_ziele(kommando, cwd):
    """(Ordner, nur Nachziehen) je schreibendem git-Befehl, in der Reihenfolge des Befehls."""
    ziele, hier = [], cwd
    for worte in befehle(kommando):
        if not worte:
            continue
        if worte[0] == "cd":
            arg = next((w for w in worte[1:] if not w.startswith("-")), "~")
            hier = absolut(arg, hier)
            continue
        if os.path.basename(worte[0]) != "git":
            continue
        ordner, i = hier, 1
        while i < len(worte) and worte[i].startswith("-"):
            w = worte[i]
            if w == "-C" and i + 1 < len(worte):
                ordner = absolut(worte[i + 1], ordner)
                i += 2
            elif w in GIT_OPTION_MIT_WERT and i + 1 < len(worte):
                i += 2
            else:
                i += 1
        if i < len(worte) and worte[i] in SCHREIBEND:
            ziele.append((ordner, worte[i] in ("merge", "pull") and "--ff-only" in worte[i + 1:]))
    return ziele


def hauptcheckout(ordner):
    """Wurzel des Hauptcheckouts unter WURZEL, in dem ordner liegt, sonst None (verknüpfter Worktree, außerhalb)."""
    if not WURZEL:
        return None
    p = os.path.realpath(ordner or "")
    w = os.path.realpath(WURZEL)
    while p.startswith(w + os.sep):
        g = os.path.join(p, ".git")
        if os.path.lexists(g):
            return p if os.path.isdir(g) and os.path.dirname(p) == w else None
        p = os.path.dirname(p)
    return None


def ziele(eingabe):
    werkzeug = eingabe.get("tool_name") or ""
    ti = eingabe.get("tool_input") or {}
    cwd = eingabe.get("cwd") or os.getcwd()
    if werkzeug in DATEIWERKZEUGE:
        datei = ti.get("file_path") or ti.get("notebook_path") or ""
        return [(os.path.dirname(absolut(datei, cwd)), False)] if datei else []
    if werkzeug == "Bash" and "git" in (ti.get("command") or ""):
        return git_ziele(ti["command"], cwd)
    return []


def protokoll(sid, art, checkout):
    try:
        os.makedirs(ZUSTAND, exist_ok=True)
        with open(os.path.join(ZUSTAND, "checkout-sperre.log"), "a") as fh:
            fh.write("%s %s %s %s\n" % (time.strftime("%Y-%m-%d %H:%M"), (sid or "-")[:8], art, checkout))
    except OSError:
        pass


def entscheide(eingabe):
    """Grund für die Sperre oder None."""
    if os.path.exists(AUS):
        return None
    sid = eingabe.get("session_id") or ""
    agent = eingabe.get("agent_id") or ""
    gesehen = set()
    for ordner, nachziehen in ziele(eingabe):
        h = hauptcheckout(ordner)
        if not h:
            continue
        if agent and not nachziehen:
            protokoll(sid, "agent", h)
            return ("Unteragenten schreiben nie in einen Hauptcheckout (%s): belegt.py zählt dich als Teil der startenden "
                    "Sitzung und sieht darum nicht, wer dort sonst schreibt. Eigener Worktree: "
                    "git -C %s worktree add %s/.claude/worktrees/<paket> -b claude/<datum>-<paket> origin/main, dort "
                    "arbeiten. Nachziehen per merge --ff-only bleibt frei." % (h, h, h))
        if h in gesehen:
            continue
        gesehen.add(h)
        erg = pruefe(h, sid)
        status = (erg or {}).get("status", "unbekannt")
        protokoll(sid, status, h)
        if status == "belegt":
            return ("Hauptcheckout %s ist belegt (belegt.py): %s. Hier nicht schreiben; im eigenen Worktree arbeiten:\n%s\n"
                    "(belegt.py gehört vor das Schreiben, dieser Hook fragt es "
                    "selbst. Abschalten: touch $GUARDRAILS_HOME/checkout-sperre.off)"
                    % (h, "; ".join(erg.get("gruende") or []), "\n".join(erg.get("befehle") or [])))
    return None


def main():
    try:
        grund = entscheide(json.load(sys.stdin))
    except Exception as e:  # noqa: BLE001 - ein Fehler im Hook darf nie Arbeit sperren, aber auch nicht still bleiben
        protokoll("-", "fehler", type(e).__name__)
        return 0
    if grund:
        sys.stderr.write(grund + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
