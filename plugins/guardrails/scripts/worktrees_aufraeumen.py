#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""worktrees_aufraeumen.py: entfernt gemergte, saubere Claude-Worktrees in allen Repos unter GUARDRAILS_ROOT (oder --wurzel).

Aufruf: python3 worktrees_aufraeumen.py [--trocken] [--wurzel <ordner>] [--alter-h <stunden>] [--json] [--help]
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
Danach loescht der Lauf je Repo gemergte lokale Zweige ohne Worktree (nie main, nie sicherung/, verwaist/, pin/, nie ein Zweig, den ein
Worktree ausgecheckt hat), auch die Zweige der eben entfernten Worktrees. Gemergt heisst: in origin/main enthalten, Kopf eines
gemergten PRs (`gh pr list --state merged`, ein Aufruf je Repo; Squash-Merges stehen sonst nie in origin/main) oder inhaltlich drin
(`git merge-tree --write-tree origin/main <zweig>` ergibt genau den Baum von origin/main). Ein Worktree, dessen HEAD so gemergt ist, gilt
ebenso als auf origin. Vor dem Loeschen schreibt der Lauf je
Repo $GUARDRAILS_HOME/sicherung/zweige/<datum>/<repo>-<zeit>.refs (Commit und Name je Zweig) und ein `git bundle` mit allem, was origin/main nicht
kennt, prueft es mit `git bundle verify` und loescht nur danach, je Zweig mit `branch -D`, wenn er noch auf demselben Commit steht und
kein Worktree ihn ausgecheckt hat. Zweige, deren Reflog juenger als --alter-h ist, bleiben (frisch abgezweigt sieht gemergt aus).
Das Bundle traegt nur, was origin/main nicht kennt: es braucht zum Wiederherstellen ein Repo mit diesen origin-Commits. Kennt origin/main alles, reicht die .refs-Datei (Git verweigert ein leeres Bundle).
Ebenso schliesst er offene PRs nach main (`gh pr list --state open --base main`), deren Kopf seit --alter-h unbewegt ist und deren
Inhalt schon ganz in origin/main steht (merge-tree wie oben, Kopf kein Vorfahr): Kopf vorher holen nach refs/aufraeumen/pr/<n>, in
<repo>-prs-<zeit>.refs und Bundle sichern, dann `gh pr close` mit Kommentar; der Zweig auf GitHub bleibt (Reste 21.12.: von Hand
nachgebaute PRs und PRs von Agenten, deren Inhalt auf anderem Weg auf main landete, blieben offen).
Wiederherstellen: git fetch <bundle> 'refs/heads/*:refs/heads/*', bei reiner .refs-Datei git branch <name> <commit>.
Ignorierte Dateien eines entfernten Worktrees, die weder neu erzeugbar noch gleich im Hauptcheckout sind, liegen danach unter
$GUARDRAILS_HOME/sicherung/zweige/<datum>/<repo>-<worktree>-ignoriert/ (bis 500 MB, sonst bleibt der Worktree).
Stopp: touch $GUARDRAILS_HOME/worktrees-aufraeumen.off. Protokoll: eine Zeile je Lauf in $GUARDRAILS_HOME/run/worktrees-aufraeumen.jsonl. Ohne GUARDRAILS_ROOT oder --wurzel tut der Lauf nichts. Nur Standardbibliothek. Exit immer 0.
"""
import argparse
import calendar
import filecmp
import json
import os
import re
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
SICHERUNG = os.path.join(STAAT, "sicherung", "zweige")
GH = shutil.which("gh") or "/opt/homebrew/bin/gh"   # launchd kennt /opt/homebrew/bin nicht im PATH
ENTFERNEN_FRIST = 1800  # git worktree remove ohne Zeitabbruch nach 60 s: ein Abbruch laesst einen halb geloeschten Worktree stehen


def git_voll(repo, *args, frist=60):
    try:
        p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=frist,
                           env=dict(os.environ, LC_ALL="C"))   # Meldungen wie "empty bundle" auf Englisch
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
    return [z[1:] for z in p.stdout.splitlines() if z.startswith("n/")] or None   # leer heißt gescheitert, nie „niemand da“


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
BILD_MAIN = os.sep + "bild-main" + os.sep   # der Bildvergleich nutzt Bau samt node_modules wieder
GRUND_NUR_ORDNER = ("offene Aenderungen oder git status fehlgeschlagen", "HEAD nicht auf origin", FREMD)


def pruefe(repo, w, cwds, jetzt, alter_s, fremd=False, koepfe=frozenset()):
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
        if not gemergt(repo, git(wt, "rev-parse", "HEAD")[1].strip(), koepfe):   # Squash-Merge oder Inhalt schon drin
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


ERZEUGT_ORDNER = re.compile(r"(^|/)(node_modules|\.next[^/]*|\.turbo|__pycache__|\.temp|\.branches|\.build|\.swc|\.vercel|playwright-report|"
                            r"test-results|coverage|DerivedData|xcuserdata|swiftpm/configuration|\.husky/_|\.(pytest|ruff)_cache)/")
ERZEUGT_DATEI = re.compile(r"(^|/)(\.DS_Store|next-env\.d\.ts|[^/]*\.tsbuildinfo|tsconfig\.dist\.[^/]*\.json)$")
REST_GRENZE = 500 * 2 ** 20


def rest_sichern(repo, wt, ziel):
    """Ignorierte Dateien zeigt git status nicht, worktree remove löscht sie endgültig (Bildbelege weg). Was weder neu erzeugbar
    noch gleich im Hauptcheckout ist, geht vorher nach ziel. Gibt '' oder den Grund zurück, warum der Worktree stehen bleibt;
    eine eigene Datei mit Zugangsdaten wird weder gelesen noch kopiert."""
    rc, out = git(wt, "ls-files", "--others", "--ignored", "--exclude-standard", "-z", frist=120)
    if rc:
        return "ignorierte Dateien nicht lesbar"
    rest, groesse = [], 0
    for rel in out.split("\0"):
        pfad = os.path.join(wt, rel)
        if not rel or ERZEUGT_ORDNER.search(rel) or ERZEUGT_DATEI.search(rel) or os.path.islink(pfad):
            continue
        if rel.endswith("/") or MARKE in os.sep + rel:
            return "eigenes Repo oder Worktree darin: " + rel[:80]
        if os.path.basename(rel).startswith(".env"):
            return "eigene .env-Datei"
        haupt = os.path.join(repo, rel)
        try:
            if os.path.isfile(haupt) and filecmp.cmp(pfad, haupt, shallow=False):
                continue
            groesse += os.path.getsize(pfad)
        except OSError:
            return "ignorierte Datei nicht lesbar"
        rest.append(rel)
    if groesse > REST_GRENZE:
        return "ignorierte Dateien über %d MB" % (REST_GRENZE // 2 ** 20)
    try:
        for rel in rest:
            os.makedirs(os.path.dirname(os.path.join(ziel, rel)), exist_ok=True)
            shutil.copy2(os.path.join(wt, rel), os.path.join(ziel, rel))
    except OSError:
        return "ignorierte Dateien nicht gesichert"
    return ""


def pr_koepfe(repo):
    """Kopf-Commits gemergter PRs des Repos; leer ohne GitHub-Remote, ohne gh oder bei jedem Fehler (dann zaehlt nur origin/main)."""
    rc, url = git(repo, "remote", "get-url", "origin")
    if rc or "github.com" not in url:
        return set()
    try:
        p = subprocess.run([GH, "pr", "list", "--state", "merged", "--base", "main", "--limit", "1000", "--json", "headRefOid"], cwd=repo,
                           capture_output=True, text=True, timeout=90)
        return {x["headRefOid"] for x in json.loads(p.stdout) if x.get("headRefOid")} if p.returncode == 0 else set()
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        return set()


def gemergt(repo, sha, koepfe):
    """In origin/main enthalten, Kopf eines gemergten PRs oder inhaltlich schon in origin/main (Merge aendert nichts)."""
    if sha in koepfe or git(repo, "merge-base", "--is-ancestor", sha, "origin/main")[0] == 0:
        return True
    rc, basis = git(repo, "merge-base", "origin/main", sha)
    if rc or git(repo, "diff", "--quiet", basis.strip(), sha)[0] == 0:   # nur leere Commits: nichts, was inhaltlich drin sein koennte
        return False
    rc, baum = git(repo, "merge-tree", "--write-tree", "origin/main", sha)
    rc2, ziel = git(repo, "rev-parse", "origin/main^{tree}")
    return rc == 0 and rc2 == 0 and baum.split("\n")[0].strip() == ziel.strip()


def zuletzt_bewegt(repo, zweig):
    """Sekunden seit 1970 des juengsten Reflog-Eintrags des Zweigs, 0 ohne Reflog."""
    rc, out = git(repo, "reflog", "-1", "--date=unix", "--format=%gd", "refs/heads/" + zweig)
    m = re.search(r"@\{(\d+)\}\s*$", out)   # nur die Zeit: Ziffern im Zweignamen ergaben ein Datum weit in der Zukunft
    return int(m.group(1)) if rc == 0 and m else 0


def gemergte_zweige(repo, koepfe, ruhe_s=0, jetzt=None):
    """{zweig: commit} lokaler Zweige ohne Worktree, die gemergt sind und seit ruhe_s unbewegt (frisch abgezweigt sieht gemergt aus)."""
    jetzt = jetzt or time.time()
    rc, out = git(repo, "for-each-ref", "refs/heads", "--format=%(refname:lstrip=2)%09%(objectname)%09%(worktreepath)")
    if rc:
        return {}
    fertig = {}
    for zeile in out.splitlines():
        z, _, rest = zeile.partition("\t")
        sha, _, wt = rest.partition("\t")
        if not z or not sha or wt or z == "main" or z.startswith(GESCHUETZT_PRAEFIX):  # wt: in einem Worktree ausgecheckt
            continue
        # gegen origin/main, nicht gegen das Haupt-HEAD: das hinkt oft hinterher
        if gemergt(repo, sha, koepfe) and jetzt - zuletzt_bewegt(repo, z) >= ruhe_s:
            fertig[z] = sha
    return fertig


def sichern(repo, refs, ordner, art=""):
    """refs: {voller Ref-Name: commit}. Schreibt <ordner>/<repo>[-art]-<zeit>.refs und ein geprueftes Bundle mit allem, was
    origin/main nicht kennt. True, wenn gesichert."""
    try:
        os.makedirs(ordner, mode=0o700, exist_ok=True)
        basis = os.path.join(ordner, "%s%s-%s" % (os.path.basename(repo), "-" + art if art else "", time.strftime("%H%M%S")))
        with open(basis + ".refs", "w") as f:
            f.write("".join("%s %s\n" % (sha, r) for r, sha in sorted(refs.items())))
    except OSError:
        return False
    rc, _, fe = git_voll(repo, "bundle", "create", "-q", basis + ".bundle", *sorted(refs), "--not", "refs/remotes/origin/main", frist=600)
    if rc:
        return "empty bundle" in fe   # origin/main kennt alles: die .refs-Datei reicht
    return git(repo, "bundle", "verify", "-q", basis + ".bundle", frist=600)[0] == 0


def zweige_aufraeumen(repo, trocken, koepfe, ordner, ruhe_s=0):
    """Sichert und loescht gemergte lokale Zweige ohne Worktree; gibt die Namen zurueck (trocken: die Kandidaten)."""
    zweige = gemergte_zweige(repo, koepfe, ruhe_s)
    if trocken or not zweige:
        return sorted(zweige)
    if not sichern(repo, {"refs/heads/" + z: sha for z, sha in zweige.items()}, ordner):
        return []
    # direkt davor: hat eine parallele Sitzung seit der Liste committet, bleibt der Zweig; branch -D verweigert einen Zweig, den
    # inzwischen ein Worktree ausgecheckt hat (update-ref -d tat das nicht, Sicherheitspruefung 21.12.)
    return [z for z, sha in sorted(zweige.items())
            if git(repo, "rev-parse", "-q", "--verify", "refs/heads/" + z)[1].strip() == sha and git(repo, "branch", "-D", z)[0] == 0]


PR_REF = "refs/aufraeumen/pr/"   # lokale Sicherung des Kopfs jedes geschlossenen PRs
PR_KOMMENTAR = ("Geschlossen vom Worktree-Aufraeumer: der Inhalt dieses PRs steht schon vollstaendig auf main (git merge-tree gegen "
                "main %s ergibt genau dessen Baum). Der Kopf %s ist lokal gesichert (%s%d und Bundle). Fehlt doch etwas: wieder oeffnen.")


def offene_prs(repo):
    """[{number, headRefOid, updatedAt}] offener PRs nach main; leer ohne GitHub-Remote, ohne gh oder bei jedem Fehler."""
    rc, url = git(repo, "remote", "get-url", "origin")
    if rc or "github.com" not in url:
        return []
    try:
        p = subprocess.run([GH, "pr", "list", "--state", "open", "--base", "main", "--limit", "300", "--json",
                            "number,headRefOid,updatedAt"], cwd=repo, capture_output=True, text=True, timeout=90)
        return [x for x in json.loads(p.stdout) if isinstance(x.get("number"), int) and x.get("headRefOid")] if p.returncode == 0 else []
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError):
        return []


def pr_schliessen(repo, nummer, kommentar):
    try:
        return subprocess.run([GH, "pr", "close", str(nummer), "--comment", kommentar], cwd=repo, capture_output=True,
                              text=True, timeout=90).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def iso_sekunden(text):
    try:
        return calendar.timegm(time.strptime(text[:19], "%Y-%m-%dT%H:%M:%S"))   # GitHub liefert UTC mit Z
    except (TypeError, ValueError):
        return None


def prs_aufraeumen(repo, trocken, ordner, ruhe_s, prs=offene_prs, schliessen=pr_schliessen, jetzt=None):
    """Schliesst offene PRs nach main, deren Inhalt schon ganz in origin/main steht und die seit ruhe_s unbewegt sind (Fall:
    von Hand nachgebaute PRs und Agenten-PRs, deren Inhalt auf anderem Weg auf main landete). Kopf vorher als Ref und im Bundle gesichert.
    Gibt die Nummern zurueck (trocken: die Kandidaten)."""
    jetzt = jetzt or time.time()
    fertig = {}
    for pr in prs(repo):
        n, sha = pr["number"], pr["headRefOid"]
        geaendert = iso_sekunden(pr.get("updatedAt") or "")
        if geaendert is None or jetzt - geaendert < ruhe_s:
            continue
        if git(repo, "fetch", "-q", "origin", "+refs/pull/%d/head:%s%d" % (n, PR_REF, n), frist=120)[0] != 0:
            continue
        if git(repo, "rev-parse", "-q", "--verify", "%s%d" % (PR_REF, n))[1].strip() != sha:
            continue   # der PR hat sich seit der Liste bewegt
        if gemergt(repo, sha, frozenset()) and git(repo, "merge-base", "--is-ancestor", sha, "origin/main")[0] != 0:
            fertig[n] = sha   # Vorfahr hiesse: GitHub schliesst ihn selbst als gemergt
        else:
            git(repo, "update-ref", "-d", "%s%d" % (PR_REF, n))
    if trocken or not fertig:
        for n in fertig if trocken else ():
            git(repo, "update-ref", "-d", "%s%d" % (PR_REF, n))
        return sorted(fertig)
    if not sichern(repo, {"%s%d" % (PR_REF, n): sha for n, sha in fertig.items()}, ordner, "prs"):
        return []
    haupt = git(repo, "rev-parse", "--short", "origin/main")[1].strip()
    return [n for n, sha in sorted(fertig.items()) if schliessen(repo, n, PR_KOMMENTAR % (haupt, sha[:10], PR_REF, n))]


def lauf(wurzel, trocken, alter_h, koepfe=pr_koepfe, sicherung=SICHERUNG, prs=offene_prs, schliessen=pr_schliessen):
    jetzt = time.time()
    ordner = os.path.join(sicherung, time.strftime("%Y-%m-%d"))
    cwds = cwd_pfade()
    erg = {"zeit": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "trocken": trocken, "entfernt": [], "bleibt": {}, "fehler": [], "fehler_grund": {}, "ignoriert_entfernt": [], "zweige_entfernt": [], "prs_geschlossen": []}
    for name in sorted(os.listdir(wurzel)):
        repo = os.path.join(wurzel, name)
        if not os.path.isdir(os.path.join(repo, ".git")):
            continue
        liste = worktrees(repo)[1:]
        geholt = git(repo, "fetch", "origin", "--quiet", "--prune")[0] == 0
        k = koepfe(repo) if geholt else set()
        for w in liste:
            fremd = MARKE not in w["pfad"] + os.sep
            grund = pruefe(repo, w, cwds, jetzt, alter_h * 3600, fremd, k)
            if fremd and BILD_MAIN in w["pfad"]:
                erg["bleibt"][w["pfad"]] = grund or FREMD
                continue
            if not grund and not trocken:   # die Prozessliste vom Anfang ist nach fetch, gh und langem Löschen alt: direkt davor neu
                grund = pruefe(repo, w, cwd_pfade(), time.time(), alter_h * 3600, fremd, k)
            if grund in GRUND_NUR_ORDNER:  # nicht entfernbar, aber ohne Prozess und aelter als die Frist: Neu-Erzeugbares weg
                erg["ignoriert_entfernt"] += ignoriertes_loeschen(w["pfad"], trocken)
            if grund:
                erg["bleibt"][w["pfad"]] = grund
                continue
            if not trocken:
                ignoriertes_loeschen(w["pfad"], trocken)
                grund = rest_sichern(repo, w["pfad"], os.path.join(ordner, "%s-%s-ignoriert" % (name, os.path.basename(w["pfad"]))))
                if grund:
                    erg["bleibt"][w["pfad"]] = grund
                    continue
                rc, _, fe = git_voll(repo, "worktree", "remove", w["pfad"], frist=ENTFERNEN_FRIST)
                if rc:
                    erg["fehler"].append(w["pfad"])
                    erg["fehler_grund"][w["pfad"]] = (fe.strip().splitlines() or ["?"])[0][:200]
                    continue
            erg["entfernt"].append(w["pfad"])   # sein Zweig geht unten mit den gemergten Zweigen, gesichert
        if not trocken:   # ein verschobener Worktree behält drei Tage lang Index und losgelösten HEAD
            git(repo, "worktree", "prune", "--expire", "3.days.ago")
        if geholt:  # ohne frisches origin/main keine Zweige löschen (ein altes origin/main kann verlorene Commits tragen)
            erg["zweige_entfernt"] += ["%s: %s" % (name, z) for z in zweige_aufraeumen(repo, trocken, k, ordner, alter_h * 3600)]
            erg["prs_geschlossen"] += ["%s: #%d" % (name, n) for n in prs_aufraeumen(repo, trocken, ordner, alter_h * 3600, prs, schliessen)]
    return erg


def main(args):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    ap.add_argument("--trocken", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--wurzel", default=WURZEL)
    ap.add_argument("--alter-h", type=float, default=4.0)
    a = ap.parse_args(args)   # --help und jede unbekannte Option enden hier, ohne zu löschen
    trocken, js, wurzel, alter = a.trocken, a.json, a.wurzel, a.alter_h
    if os.path.exists(os.path.join(STAAT, "worktrees-aufraeumen.off")):
        print("aus (%s/worktrees-aufraeumen.off)" % STAAT)
        return 0
    if not wurzel:
        print("keine Wurzel: GUARDRAILS_ROOT oder --wurzel <ordner> setzen")
        return 0
    erg = lauf(wurzel, trocken, alter)
    if not trocken:
        try:
            os.makedirs(os.path.dirname(PROTOKOLL), exist_ok=True)
            with open(PROTOKOLL, "a") as f:
                f.write(json.dumps({**erg, "bleibt": len(erg["bleibt"]), "ignoriert_entfernt": len(erg["ignoriert_entfernt"]), "zweige_entfernt": len(erg["zweige_entfernt"])}) + "\n")   # prs_geschlossen bleibt als Liste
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
        for z in erg["prs_geschlossen"]:
            print("  PR %s: %s" % ("waere zu" if trocken else "geschlossen", z))
        for z in erg["zweige_entfernt"]:
            print("  Zweig weg: " + z)
        for p, g in erg["fehler_grund"].items():
            print("  Fehler: %s (%s)" % (p, g))
        for p, g in erg["bleibt"].items():
            print("  bleibt: %s (%s)" % (p, g))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
