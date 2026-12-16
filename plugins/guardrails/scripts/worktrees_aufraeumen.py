#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""worktrees_aufraeumen.py: entfernt gemergte, saubere Claude-Worktrees in allen Repos unter GUARDRAILS_ROOT (oder --wurzel).

Aufruf: python3 worktrees_aufraeumen.py [--trocken] [--wurzel <ordner>] [--alter-h <stunden>] [--json]
Ein Worktree unter <repo>/.claude/worktrees/ wird entfernt (git worktree remove ohne --force, danach git branch -d),
wenn alle Punkte stimmen: nicht gesperrt, git status --porcelain leer, HEAD in einem origin-Zweig enthalten
(origin/main oder jeder andere Remote-Zweig, nach git fetch), juengste Aenderung (Ordner, HEAD, index) aelter als
--alter-h (Standard 4), kein Prozess hat dort sein Arbeitsverzeichnis (lsof -d cwd). Alles andere bleibt stehen,
mit Grund in der Ausgabe. Hauptcheckouts werden nie angefasst; Worktrees ausserhalb von .claude/worktrees (registrierte) werden nie
entfernt, verlieren aber unter denselben Bedingungen (nicht gesperrt, kein Prozess, aelter als --alter-h) ihre neu erzeugbaren Ordner.
Bei Worktrees, die so nicht entfernt werden duerfen, weil sie offene Aenderungen haben oder ihr HEAD nicht auf origin liegt
(und die weder gesperrt noch belegt noch juenger als --alter-h sind), loescht der Lauf nur die von Git ignorierten, unversionierten
und neu erzeugbaren Ordner node_modules, .next und .turbo (nie Symlinks, nie etwas mit versionierten Dateien darin); alle anderen
Dateien bleiben. Vor einem Entfernen geschieht dasselbe, damit git worktree remove nicht in die Zeitgrenze laeuft (Befund 2026-11-30:
60 s reichten bei grossen node_modules nicht, der Abbruch liess halb geloeschte Worktrees zurueck, die danach nie mehr sauber waren).
Danach loescht der Lauf je Repo gemergte lokale Zweige ohne Worktree (git branch --merged origin/main, danach branch -D; nie main, nie
sicherung/, verwaist/, pin/, nie ein Zweig, den ein Worktree ausgecheckt hat).
Stopp: touch $GUARDRAILS_HOME/worktrees-aufraeumen.off. Protokoll: eine Zeile je Lauf in $GUARDRAILS_HOME/run/worktrees-aufraeumen.jsonl. Ohne GUARDRAILS_ROOT oder --wurzel tut der Lauf nichts. Nur Standardbibliothek. Exit immer 0.
"""
import json
import os
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HOME = os.path.expanduser("~")
STAAT = os.path.expanduser(os.environ.get("GUARDRAILS_HOME") or "~/.claude-guardrails")
WURZEL = os.path.expanduser(os.environ.get("GUARDRAILS_ROOT") or "")
PROTOKOLL = os.path.join(STAAT, "run", "worktrees-aufraeumen.jsonl")
MARKE = os.sep + os.path.join(".claude", "worktrees") + os.sep
NEU_ERZEUGBAR = ("node_modules", ".next", ".turbo")
GESCHUETZT_PRAEFIX = ("sicherung/", "verwaist/", "pin/")
ENTFERNEN_FRIST = 1800  # git worktree remove ohne Zeitabbruch nach 60 s: ein Abbruch laesst einen halb geloeschten Worktree stehen


def git_voll(repo, *args, frist=60):
    try:
        p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=frist)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 1, "", "Zeitgrenze %d s" % frist
    except OSError as e:
        return 1, "", str(e)


def git(repo, *args, frist=60):
    rc, out, _ = git_voll(repo, *args, frist=frist)
    return rc, out


def worktrees(repo):
    rc, out = git(repo, "worktree", "list", "--porcelain")
    if rc:
        return []
    liste, akt = [], None
    for z in out.splitlines() + [""]:
        if not z:
            if akt:
                liste.append(akt)
            akt = None
        elif z.startswith("worktree "):
            akt = {"pfad": z[9:], "gesperrt": False}
        elif akt is not None and z.startswith("branch "):
            akt["zweig"] = z[7:].replace("refs/heads/", "", 1)
        elif akt is not None and z.startswith("locked"):
            akt["gesperrt"] = True
    return liste


def cwd_pfade():
    try:
        # -b -w: keine blockierenden Kernaufrufe; unter Last (06.12. 07:49, Last über 300) lief lsof in die Zeitgrenze
        # und jeder Worktree blieb mit "lsof nicht lesbar" stehen
        p = subprocess.run(["lsof", "-b", "-w", "-d", "cwd", "-Fn"], capture_output=True, text=True, timeout=60)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return [z[1:] for z in p.stdout.splitlines() if z.startswith("n/")]


def juengste_aenderung(repo, wt):
    zeiten = []
    rc, gd = git(wt, "rev-parse", "--absolute-git-dir")
    kandidaten = [wt] + ([os.path.join(gd.strip(), n) for n in ("HEAD", "index")] if not rc else [])
    for k in kandidaten:
        try:
            zeiten.append(os.stat(k).st_mtime)
        except OSError:
            pass
    return max(zeiten) if zeiten else time.time()


FREMD = "fremder Worktree, nur Ordner"
GRUND_NUR_ORDNER = ("offene Aenderungen oder git status fehlgeschlagen", "HEAD nicht auf origin", FREMD)


def pruefe(repo, w, cwds, jetzt, alter_s, fremd=False):
    """None = entfernen, sonst der Grund, warum der Worktree stehen bleibt."""
    wt = w["pfad"]
    if (MARKE not in wt + os.sep and not fremd) or not os.path.isdir(wt):
        return "kein Claude-Worktree oder fehlt"
    if w["gesperrt"]:
        return "gesperrt"
    if cwds is None:
        return "lsof nicht lesbar"
    if any(c == wt or c.startswith(wt + os.sep) for c in cwds):
        return "von einem Prozess belegt"
    if jetzt - juengste_aenderung(repo, wt) < alter_s:  # vor git status, das den index neu schreiben kann
        return "zu jung"
    if fremd:  # registrierter Worktree ausserhalb von .claude/worktrees: nie entfernt, nur die neu erzeugbaren Ordner
        return FREMD
    # --no-optional-locks: status schreibt den Index sonst neu, und der Worktree galt beim nächsten Lauf als „zu jung“
    rc, out = git(wt, "--no-optional-locks", "status", "--porcelain")
    if rc or out.strip():
        return "offene Aenderungen oder git status fehlgeschlagen"
    rc, out = git(wt, "branch", "-r", "--contains", "HEAD")
    if rc or not any(l.strip().startswith("origin/") and "->" not in l for l in out.splitlines()):
        return "HEAD nicht auf origin"
    return None


def ignoriertes_loeschen(wt, trocken):
    """Loescht in wt die von Git ignorierten Ordner NEU_ERZEUGBAR (aeusserster Treffer, kein Symlink, keine versionierte Datei
    darin, kein eigenes .git). Gibt die Liste der (zu) loeschenden Pfade zurueck; mit trocken wird nichts geloescht."""
    rc, out = git(wt, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", frist=120)
    if rc:
        return []
    wurzel = os.path.realpath(wt)
    weg = []
    for rel in out.splitlines():
        rel = rel.rstrip("/")
        if not rel or os.path.basename(rel) not in NEU_ERZEUGBAR:
            continue
        if any(rel.startswith(w + "/") for w in weg):
            continue
        pfad = os.path.join(wurzel, rel)
        try:
            if os.path.islink(pfad) or not os.path.isdir(pfad) or os.path.realpath(pfad) != pfad:
                continue
            if os.path.lexists(os.path.join(pfad, ".git")):
                continue
        except OSError:
            continue
        rc, tr = git(wt, "ls-files", "--", rel)
        if rc or tr.strip():
            continue
        weg.append(rel)
    echt = []
    for rel in weg:
        pfad = os.path.join(wurzel, rel)
        if not trocken:
            # Das Löschen ändert den Zeitstempel des Elternordners; beim obersten node_modules ist das der Worktree selbst,
            # der danach 4 Stunden als „zu jung“ galt. Der eigene Aufräumschritt zählt nicht als Arbeit: zurücksetzen.
            eltern = os.path.dirname(pfad)
            try:
                vorher = os.stat(eltern)
            except OSError:
                vorher = None
            shutil.rmtree(pfad, ignore_errors=True)
            if vorher is not None:
                try:
                    os.utime(eltern, ns=(vorher.st_atime_ns, vorher.st_mtime_ns))
                except OSError:
                    pass
            if os.path.exists(pfad):
                continue
        echt.append(pfad)
    return echt


def zweige_aufraeumen(repo, trocken):
    """Loescht gemergte lokale Zweige (in origin/main enthalten, nichts geht verloren); gibt die Namen zurueck."""
    rc, out = git(repo, "branch", "--merged", "origin/main", "--format=%(refname:short)%09%(worktreepath)")
    if rc:
        return []
    weg = []
    for zeile in out.splitlines():
        z, _, wt = zeile.partition("\t")
        if not z or wt or z == "main" or z.startswith(GESCHUETZT_PRAEFIX):  # wt: in einem Worktree ausgecheckt
            continue
        # -D statt -d: Das Haupt-HEAD hinkt oft hinter origin/main, dann hielte -d gemergte Zweige fuer ungemergt; --merged oben
        # hat das gegen origin/main schon geprueft.
        # direkt vor dem Löschen noch einmal: eine parallele Sitzung kann seit der Liste committet haben
        if trocken or (git(repo, "merge-base", "--is-ancestor", "refs/heads/" + z, "origin/main")[0] == 0
                       and git(repo, "branch", "-D", z)[0] == 0):
            weg.append(z)
    return weg


def lauf(wurzel, trocken, alter_h):
    jetzt = time.time()
    cwds = cwd_pfade()
    erg = {"zeit": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "trocken": trocken, "entfernt": [], "bleibt": {}, "fehler": [], "fehler_grund": {}, "ignoriert_entfernt": [], "zweige_entfernt": []}
    for name in sorted(os.listdir(wurzel)):
        repo = os.path.join(wurzel, name)
        if not os.path.isdir(os.path.join(repo, ".git")):
            continue
        liste = worktrees(repo)[1:]
        geholt = git(repo, "fetch", "origin", "--quiet", "--prune")[0] == 0
        for w in liste:
            fremd = MARKE not in w["pfad"] + os.sep
            grund = pruefe(repo, w, cwds, jetzt, alter_h * 3600, fremd)
            if grund in GRUND_NUR_ORDNER:  # nicht entfernbar, aber ohne Prozess und aelter als die Frist: Neu-Erzeugbares weg
                erg["ignoriert_entfernt"] += ignoriertes_loeschen(w["pfad"], trocken)
            if grund:
                erg["bleibt"][w["pfad"]] = grund
                continue
            if not trocken:
                ignoriertes_loeschen(w["pfad"], trocken)
                rc, _, fe = git_voll(repo, "worktree", "remove", w["pfad"], frist=ENTFERNEN_FRIST)
                if rc:
                    erg["fehler"].append(w["pfad"])
                    erg["fehler_grund"][w["pfad"]] = (fe.strip().splitlines() or ["?"])[0][:200]
                    continue
                if w.get("zweig"):
                    git(repo, "branch", "-d", w["zweig"])  # -d: Git verweigert, was nicht gemergt ist
            erg["entfernt"].append(w["pfad"])
        git(repo, "worktree", "prune")
        if geholt:  # ohne frisches origin/main keine Zweige löschen (ein altes origin/main kann verlorene Commits tragen)
            erg["zweige_entfernt"] += ["%s: %s" % (name, z) for z in zweige_aufraeumen(repo, trocken)]
    return erg


def main(args):
    if os.path.exists(os.path.join(STAAT, "worktrees-aufraeumen.off")):
        print("aus (%s/worktrees-aufraeumen.off)" % STAAT)
        return 0
    trocken, js, wurzel, alter = "--trocken" in args, "--json" in args, WURZEL, 4.0
    if "--wurzel" in args:
        wurzel = args[args.index("--wurzel") + 1]
    if "--alter-h" in args:
        alter = float(args[args.index("--alter-h") + 1])
    if not wurzel:
        print("keine Wurzel: GUARDRAILS_ROOT oder --wurzel <ordner> setzen")
        return 0
    erg = lauf(wurzel, trocken, alter)
    if not trocken:
        try:
            os.makedirs(os.path.dirname(PROTOKOLL), exist_ok=True)
            with open(PROTOKOLL, "a") as f:
                f.write(json.dumps({**erg, "bleibt": len(erg["bleibt"]), "ignoriert_entfernt": len(erg["ignoriert_entfernt"]), "zweige_entfernt": len(erg["zweige_entfernt"])}) + "\n")
        except OSError:
            pass
    if js:
        print(json.dumps(erg, ensure_ascii=False, indent=1))
    else:
        print("%s: %d entfernt, %d bleiben, %d Fehler, %d Zweige" % ("trocken" if trocken else "Lauf", len(erg["entfernt"]),
                                                                  len(erg["bleibt"]), len(erg["fehler"]), len(erg["zweige_entfernt"])))
        for p in erg["entfernt"]:
            print("  weg: " + p)
        for p in erg["ignoriert_entfernt"]:
            print("  nur Ordner weg: " + p)
        for z in erg["zweige_entfernt"]:
            print("  Zweig weg: " + z)
        for p, g in erg["fehler_grund"].items():
            print("  Fehler: %s (%s)" % (p, g))
        for p, g in erg["bleibt"].items():
            print("  bleibt: %s (%s)" % (p, g))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
