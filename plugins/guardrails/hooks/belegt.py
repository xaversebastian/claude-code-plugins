#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""belegt.py: Ist der Ziel-Checkout belegt? Entscheidet, ob eine Sitzung hier schreiben darf oder in einen eigenen Worktree gehört.

Aufruf: python3 belegt.py <pfad> [--ich <session_id>] [--json]
        python3 belegt.py --abschluss <worktree-pfad> [--ich <session_id>] [--json]
<pfad> liegt irgendwo in einem Checkout (Hauptcheckout oder verknüpfter Worktree, beides gleich behandelt).
Belegt heißt: fremde Änderungen (git status --porcelain) mit jüngster Änderungszeit unter 24 Stunden; vor dem ersten eigenen
Schreibschritt ist jede offene Änderung fremd. Ältere heißen verwaist, nicht belegt. Eigene Sitzung ist --ich oder sonst
CLAUDE_CODE_SESSION_ID; eine offene Änderung gilt als eigen, wenn die Werkzeugeingaben dieses Verlaufs (~/.claude/projects,
samt Unteragenten) ihren Pfad nennen. Belegt ist der Checkout auch, wenn eine andere Claude-Sitzung in den letzten 30 Minuten
dort stand (Feld cwd im Verlauf, ohne .claude/worktrees). Scheitert git status oder reißt die Zeitgrenze von 2 s: "unbekannt"
mit der Empfehlung eigener Worktree.
Ausgabe: erste Zeile genau "frei", "belegt" oder "unbekannt", danach je Grund eine Zeile, bei belegt und unbekannt die
Befehle für einen eigenen Worktree (Basis: der im Hauptcheckout ausgecheckte Zweig, geprüft gegen origin/<zweig>).
--abschluss: prüft den Worktree erneut und nennt die Integrationsschritte (PR-Pflicht laut Rulesets und Branch Protection,
sonst direkter Push mit Readback und Rückweg), ohne den Hauptcheckout anzufassen.
Exit 0, ausser Aufruffehler oder kein Repo (2). Nur Standardbibliothek.
"""
import binascii
import glob
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

sys.dont_write_bytecode = True
KX = os.path.dirname(os.path.realpath(__file__))

JUNG_S = 24 * 3600
AKTIV_S = 30 * 60
SCHWANZ_B = 256 * 1024
IM_REPO = "\x1f"   # Endmarke einer Werkzeugeingabe, deren Aufruf im Checkout stand (nie in json.dumps-Text)
PROJEKTE = os.path.join("~", ".claude", "projects")
FRIST_S = float(os.environ.get("BELEGT_FRIST_S") or 8.0)   # git status unter Last (240) braucht mehr als 2 s
FRIST_BEFEHLE_S = FRIST_S   # eigene Frist fuer die Worktree-Befehle: der Rest der Statusfrist darf sie nicht aushungern
FRIST_ABSCHLUSS_S = 10.0
GH_RX = re.compile(r"github\.com[:/]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
AUFRUF = "Aufruf: belegt.py <pfad> [--ich <session_id>] [--json] | belegt.py --abschluss <worktree> [--ich ...]\n"
q = shlex.quote


SOFORT = ("Sofort: nicht warten, nicht nachfragen. Zeitgrenze heißt nur „nicht geprüft“, nicht „belegt“: "
          "eigenen Worktree anlegen (Befehle unten) und dort weiterarbeiten.")


class Unbekannt(Exception):
    pass


class Lauf:
    """Ein Lauf mit gemeinsamer Zeitgrenze fuer alle git-Aufrufe."""

    def __init__(self, frist):
        self.ende = time.time() + frist
        self.frist = frist

    def rest(self):
        r = self.ende - time.time()
        if r <= 0:
            raise Unbekannt("Zeitgrenze %g s überschritten" % self.frist)
        return r

    def git(self, ort, *args, pflicht=False):
        """stdout als Text; None bei Exit ungleich 0 (pflicht: Unbekannt). Zeitueberschreitung: Unbekannt."""
        code, aus, err = self.aufruf(["git", "-C", ort] + list(args), "git " + args[0])
        if code != 0:
            if pflicht:
                raise Unbekannt("git %s scheitert: %s" % (args[0], err.decode("utf-8", "replace").strip()[:160]))
            return None
        return aus.decode("utf-8", "replace")

    def aufruf(self, befehl, name):
        """(code, stdout, stderr) mit Restzeit; bei Ueberschreitung die ganze Prozessgruppe beenden."""
        try:
            p = subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 start_new_session=True)
        except OSError as e:
            raise Unbekannt("%s nicht ausführbar: %s" % (name, e))
        try:
            aus, err = p.communicate(timeout=self.rest())
        except (subprocess.TimeoutExpired, Unbekannt):
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            try:
                p.communicate(timeout=0.5)
            except (OSError, subprocess.SubprocessError):
                pass
            raise Unbekannt("Zeitgrenze %g s überschritten (%s)" % (self.frist, name))
        return p.returncode, aus, err


def dauer_text(s):
    s = int(s)
    if s < 3600:
        return "vor %d min" % (s // 60)
    if s < 2 * 86400:
        return "vor %d h" % (s // 3600)
    return "vor %d Tagen" % (s // 86400)


def lage(lauf, pfad):
    """dict checkout, haupt, verknuepft; None, wenn kein Repo. checkout: Wurzel des Arbeitsbaums (realpath)."""
    ort = pfad if os.path.isdir(pfad) else os.path.dirname(pfad)
    aus = lauf.git(ort, "rev-parse", "--show-toplevel", "--absolute-git-dir", "--path-format=absolute",
                   "--git-common-dir")
    if aus is None:
        return None
    z = aus.strip().split("\n")
    if len(z) < 3:
        return None
    top, gitdir, common = (os.path.realpath(x) for x in z[:3])
    haupt = os.path.dirname(common) if os.path.basename(common) == ".git" else top
    return {"checkout": top, "haupt": haupt, "verknuepft": gitdir != common}


def verlaeufe(sitzung="*"):
    """(sitzung, pfad) der Claude-Verlaeufe samt Unteragenten, nur die genannte Sitzung oder alle."""
    wurzel = os.path.expanduser(PROJEKTE)
    for p in glob.glob(os.path.join(wurzel, "*", sitzung + ".jsonl")):
        yield os.path.basename(p)[:-6], p
    for p in glob.glob(os.path.join(wurzel, "*", sitzung, "subagents", "*.jsonl")):
        yield os.path.basename(os.path.dirname(os.path.dirname(p))), p


def letzter_ort(pfad):
    """cwd der juengsten Zeile im Verlaufsende, leer, wenn keine."""
    try:
        with open(pfad, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - SCHWANZ_B))
            zeilen = f.read().decode("utf-8", "replace").split("\n")
    except OSError:
        return ""
    for z in reversed(zeilen):
        if '"cwd"' not in z:
            continue
        try:
            o = json.loads(z)
        except ValueError:
            continue
        if isinstance(o, dict) and isinstance(o.get("cwd"), str):
            return o["cwd"]
    return ""


def andere_sitzungen(checkout, ich, jetzt):
    """{sitzung: alter_s}: andere Claude-Sitzungen, deren Verlauf in den letzten 30 min wuchs und zuletzt im Checkout
    stand (nicht in dessen .claude/worktrees)."""
    treffer = {}
    innen = os.path.join(checkout, ".claude", "worktrees") + os.sep
    for sid, p in verlaeufe():
        if ich and sid == ich:
            continue
        try:
            alter = max(0.0, jetzt - os.stat(p).st_mtime)
        except OSError:
            continue
        if alter > AKTIV_S:
            continue
        ort = letzter_ort(p)
        if not ort:
            continue
        ort = os.path.realpath(ort)
        if (ort == checkout or ort.startswith(checkout + os.sep)) and not (ort + os.sep).startswith(innen):
            treffer[sid] = min(alter, treffer.get(sid, alter))
    return treffer


def eigene_spuren(ich, repo=""):
    """Werkzeugeingaben der eigenen Sitzung samt Unteragenten als ein Text, eine Eingabe je Zeile; leer ohne Kennung
    oder Verlauf. Stand der Sitzung beim Aufruf (Feld cwd) im Checkout repo: Zeile endet mit IM_REPO."""
    if not ich or not re.match(r"^[0-9A-Za-z-]+$", ich):
        return ""
    teile = []
    for _sid, p in verlaeufe(ich):
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                for z in f:
                    if '"tool_use"' not in z:
                        continue
                    try:
                        o = json.loads(z)
                        inhalt = (o.get("message") or {}).get("content")
                    except (ValueError, AttributeError):
                        continue
                    ort = os.path.realpath(o["cwd"]) if repo and isinstance(o.get("cwd"), str) else ""
                    im_repo = IM_REPO if ort == repo or ort.startswith(repo + os.sep) else ""
                    for b in inhalt if isinstance(inhalt, list) else []:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            teile.append(json.dumps(b.get("input"), ensure_ascii=False) + im_repo)
        except OSError:
            continue
    return "\n".join(teile)


def ist_eigen(repo, p, spuren):
    """True, wenn die eigenen Werkzeugeingaben den Pfad nennen oder einen Ordner darueber ab der zweiten Ebene.
    Eine Datei im Wurzelordner (Name ohne "/") zaehlt nur als Name mit Grenzen (kein Teil eines laengeren
    Pfads oder Namens) in einer Eingabe, die im Repo spielt: cwd im Checkout oder der Checkout-Pfad in der Eingabe
    (python-Skripte und sed mit relativem Pfad nach cd).
    shortcut: Name in einer Eingabe im Repo, auch lesend, gilt als eigen; Namen aus Variablen oder Globs sieht das
    nicht (bleibt fremd), nachbessern, wenn ein Fall wiederkommt."""
    if not spuren:
        return False
    if os.path.join(repo, p) in spuren or ("/" in p and p in spuren):
        return True
    if "/" not in p:
        name = re.compile(r"(?<![\w./-])(?:\./)?" + re.escape(p) + r"(?![\w./-])")
        return any(name.search(z) and (z.endswith(IM_REPO) or repo in z) for z in spuren.split("\n"))
    teile = p.rstrip("/").split("/")
    for k in range(2, len(teile)):
        ordner = "/".join(teile[:k])
        for o in (os.path.join(repo, ordner), ordner):
            if re.search(re.escape(o) + r"/?(?![\w./-])", spuren):
                return True
    return False


def aenderungen(lauf, repo, jetzt, spuren=""):
    """(anzahl, juengstes_alter_s oder None, eigene) der uncommitteten Dateien, ohne .claude/worktrees; eigene
    (laut spuren) zaehlen nicht mit."""
    aus = lauf.git(repo, "status", "--porcelain", "-z", "--untracked-files=all", pflicht=True)
    teile = aus.split("\0")
    pfade, eigene = [], 0
    i = 0
    while i < len(teile):
        e = teile[i]
        i += 1
        if len(e) < 4:
            continue
        xy, p = e[:2], e[3:]
        if "R" in xy or "C" in xy:
            i += 1  # Herkunftspfad folgt
        if p.startswith(".claude/worktrees/"):
            continue
        if ist_eigen(repo, p, spuren):
            eigene += 1
            continue
        pfade.append(p)
    juengst = None
    for p in pfade:
        voll = os.path.join(repo, p)
        try:
            mt = os.lstat(voll).st_mtime
        except OSError:
            try:  # geloescht: Aenderungszeit des Ordners
                mt = os.lstat(os.path.dirname(voll) or repo).st_mtime
            except OSError:
                continue
        alter = max(0.0, jetzt - mt)
        if juengst is None or alter < juengst:
            juengst = alter
    return len(pfade), juengst, eigene


def hat_origin(lauf, haupt, zweig):
    return bool(zweig) and lauf.git(haupt, "rev-parse", "--verify", "--quiet",
                                    "refs/remotes/origin/" + zweig) is not None


def basis_zweig(lauf, haupt):
    """(basis, hinweis). Basis = im Hauptcheckout ausgecheckter Zweig, geprueft gegen origin/<zweig>; sonst der
    Standardzweig, wenn origin/<standard> existiert. Ohne gepruefte Basis: (None, hinweis)."""
    zweig = (lauf.git(haupt, "symbolic-ref", "--quiet", "--short", "HEAD") or "").strip()
    if hat_origin(lauf, haupt, zweig):
        return zweig, ""
    std = (lauf.git(haupt, "symbolic-ref", "--short", "refs/remotes/origin/HEAD") or "").strip()
    std = std[len("origin/"):] if std.startswith("origin/") else "main"
    if not hat_origin(lauf, haupt, std):
        return None, "Hinweis: weder origin/%s noch origin/%s vorhanden." % (zweig or "HEAD", std)
    if zweig:
        return std, "Hinweis: origin/%s fehlt; Basis ist der Standardzweig %s." % (zweig, std)
    return std, "Hinweis: Hauptcheckout ohne Zweig (detached); Basis ist der Standardzweig %s." % std


def basis_unbekannt(haupt):
    return "Basis unbekannt: erst `git -C %s fetch origin` und Basiszweig klären" % q(haupt)


def neuer_zweig(lauf, haupt, jetzt):
    tag = time.strftime("%Y-%m-%d", time.localtime(jetzt))
    for _ in range(8):
        name = "%s-%s" % (tag, binascii.hexlify(os.urandom(4)).decode())
        wt = os.path.join(haupt, ".claude", "worktrees", name)
        if lauf.git(haupt, "show-ref", "--verify", "--quiet", "refs/heads/claude/" + name) is None \
                and not os.path.lexists(wt):
            return "claude/" + name, wt
    raise Unbekannt("kein freier Zweigname")


def worktree_befehle(lauf, erg, ich, jetzt):
    haupt = erg["haupt"]
    zeit = False
    try:
        basis, hinweis = basis_zweig(lauf, haupt)
        zweig, wt = neuer_zweig(lauf, haupt, jetzt) if basis else (None, None)
    except Unbekannt as e:  # ohne gepruefte Basis kein vorgeprueftes worktree add
        zeit = True
        basis, zweig, wt, hinweis = None, None, None, "Hinweis: Basis nicht geprüft (%s)." % e
    erg.update({"basis": basis, "zweig": zweig, "worktree": wt})
    if hinweis:
        erg["hinweise"].append(hinweis)
    if not basis and zeit:
        # Zeitgrenze, nicht fehlende Basis: Befehle ohne Vorpruefung, der Zweig der Basis wird beim Ausfuehren gelesen
        tag = time.strftime("%Y-%m-%d", time.localtime(jetzt))
        name = "%s-%s" % (tag, binascii.hexlify(os.urandom(4)).decode())
        zweig, wt = "claude/" + name, os.path.join(haupt, ".claude", "worktrees", name)
        erg.update({"zweig": zweig, "worktree": wt})
        erg["befehle"] = [
            "git -C %s fetch -q origin" % q(haupt),
            "B=$(git -C %s symbolic-ref --short HEAD) && git -C %s worktree add -b %s %s \"origin/$B\"  # Basis erst jetzt gelesen"
            % (q(haupt), q(haupt), q(zweig), q(wt)),
            "Claude: EnterWorktree mit path %s" % wt,
            "Am Ende: python3 %s --abschluss %s%s" % (q(os.path.join(KX, "belegt.py")), q(wt),
                                                              (" --ich " + q(ich)) if ich else ""),
        ]
        return
    if not basis:
        erg["befehle"] = [basis_unbekannt(haupt), "danach erneut: python3 %s %s%s" % (
            q(os.path.join(KX, "belegt.py")), q(erg["checkout"]), (" --ich " + q(ich)) if ich else "")]
        return
    erg["befehle"] = [
        "git -C %s fetch -q origin" % q(haupt),
        "git -C %s worktree add -b %s %s %s" % (q(haupt), q(zweig), q(wt), q("origin/" + basis)),
        "Claude: EnterWorktree mit path %s" % wt,
        "Am Ende: python3 %s --abschluss %s%s" % (q(os.path.join(KX, "belegt.py")), q(wt),
                                                          (" --ich " + q(ich)) if ich else ""),
    ]


def pruefe(pfad, ich="", env=None, jetzt=None, frist=FRIST_S):
    jetzt = time.time() if jetzt is None else jetzt
    lauf = Lauf(frist)
    try:
        lg = lage(lauf, pfad)
    except Unbekannt as e:
        h = os.path.realpath(pfad if os.path.isdir(pfad) else os.path.dirname(pfad))
        erg = {"pfad": pfad, "checkout": h, "haupt": h, "verknuepft": False, "status": "unbekannt",
               "gruende": [str(e)], "verwaist": None, "befehle": [basis_unbekannt(h)],
               "hinweise": []}
        erg["gruende"].append("Empfehlung: eigener Worktree")
        erg["tun"] = SOFORT
        worktree_befehle(Lauf(FRIST_BEFEHLE_S), erg, ich, jetzt)
        return erg
    if lg is None:
        return None
    erg = {"pfad": pfad, "checkout": lg["checkout"], "haupt": lg["haupt"], "verknuepft": lg["verknuepft"],
           "status": "frei", "gruende": [], "verwaist": None, "befehle": [], "hinweise": []}
    belegt, unbekannt = False, []
    ich = ich or (env if env is not None else os.environ).get("CLAUDE_CODE_SESSION_ID", "")
    try:
        n, juengst, eigene = aenderungen(lauf, lg["checkout"], jetzt, eigene_spuren(ich, lg["checkout"]))
        if eigene:
            erg["hinweise"].append("eigene Änderungen nicht gezählt: %d Dateien" % eigene)
        if n and juengst is not None and juengst < JUNG_S:
            belegt = True
            erg["gruende"].append("fremde Änderungen: %d Dateien, jüngste %s" % (n, dauer_text(juengst)))
        elif n:
            erg["verwaist"] = {"dateien": n, "juengst_s": int(juengst or 0)}
            erg["gruende"].append("verwaist: %d Dateien, jüngste %s; nach dem Secret-Scan mit „verwaist“ "
                                  "committen und pushen, bei Auto-Deploy nur mit grünen Checks" % (n, dauer_text(juengst or 0)))
    except Unbekannt as e:
        unbekannt.append(str(e))
    andere = andere_sitzungen(lg["checkout"], ich, jetzt)
    if andere:
        belegt = True
        erg["gruende"].append("andere Sitzung aktiv im Checkout: %s" % ", ".join(
            "%s (zuletzt %s)" % (sid[:8], dauer_text(a)) for sid, a in sorted(andere.items(), key=lambda x: x[1])))
    if not ich:
        erg["hinweise"].append("Hinweis: ohne --ich kann die eigene Sitzung mitgezählt sein.")
    if belegt:
        erg["status"] = "belegt"
    elif unbekannt:
        erg["status"] = "unbekannt"
        erg["gruende"] += unbekannt + ["Empfehlung: eigener Worktree"]
    if erg["status"] != "frei":
        erg["tun"] = SOFORT
        worktree_befehle(Lauf(FRIST_BEFEHLE_S), erg, ich, jetzt)
    return erg


def gh_repo(lauf, wt):
    url = (lauf.git(wt, "remote", "get-url", "origin") or "").strip()
    m = GH_RX.search(url)
    return (m.group(1), m.group(2)) if m else None


def gh_json(lauf, gh, pfad):
    """(code, wert oder None, stderr) fuer gh api <pfad>; Zeitgrenze: Unbekannt."""
    code, aus, err = lauf.aufruf([gh, "api", pfad], "gh api")
    try:
        wert = json.loads(aus.decode("utf-8", "replace")) if aus.strip() else None
    except ValueError:
        wert = None
    return code, wert, err.decode("utf-8", "replace")


def pr_pflicht(lauf, wt, basis):
    """True, False oder None (unbekannt). Rulesets (Regel pull_request) und klassische Branch Protection
    (required_pull_request_reviews, Pflicht-Checks, Push-Beschraenkung, Sperre): eine davon heisst PR-Weg.
    False nur bei Rulesets ohne PR-Regel und klarem 404 "Branch not protected"."""
    repo = gh_repo(lauf, wt)
    gh = shutil.which("gh")
    if not repo or not gh:
        return None
    try:
        code, regeln, _ = gh_json(lauf, gh, "repos/%s/%s/rules/branches/%s" % (repo[0], repo[1], basis))
        if code != 0 or not isinstance(regeln, list):
            return None
        if any(isinstance(x, dict) and x.get("type") == "pull_request" for x in regeln):
            return True
        code, schutz, err = gh_json(lauf, gh, "repos/%s/%s/branches/%s/protection" % (repo[0], repo[1], basis))
    except Unbekannt:
        return None
    if code != 0:
        klar_404 = ("HTTP 404" in err and isinstance(schutz, dict)
                    and schutz.get("message") == "Branch not protected")
        return False if klar_404 else None
    if not isinstance(schutz, dict):
        return None
    checks = schutz.get("required_status_checks")
    if isinstance(checks, dict) and (checks.get("contexts") or checks.get("checks")):
        return True
    sperre = schutz.get("lock_branch")
    return bool(schutz.get("required_pull_request_reviews") or schutz.get("restrictions")
                or (isinstance(sperre, dict) and sperre.get("enabled")))


def abschluss(wt, ich="", env=None, jetzt=None):
    jetzt = time.time() if jetzt is None else jetzt
    lauf = Lauf(FRIST_ABSCHLUSS_S)
    lg = lage(lauf, wt)
    if lg is None or not lg["verknuepft"]:
        return None
    wt, haupt = lg["checkout"], lg["haupt"]
    zweig = (lauf.git(wt, "symbolic-ref", "--quiet", "--short", "HEAD") or "").strip()
    hindernisse = [] if zweig else ["Worktree ohne Zweig (detached): erst einen Zweig anlegen"]
    try:
        basis, hinweis = basis_zweig(lauf, haupt)
    except Unbekannt as e:
        basis, hinweis = None, "Hinweis: Basis nicht geprüft (%s)." % e
    erg = {"worktree": wt, "haupt": haupt, "zweig": zweig, "basis": basis, "status": "", "pr_pflicht": None,
           "gruende": [], "befehle": [], "hinweise": [hinweis] if hinweis else []}
    if not basis:
        hindernisse.append(basis_unbekannt(haupt))
    try:
        n, _j, _e = aenderungen(lauf, wt, jetzt)
        if n:
            hindernisse.append("erst committen: %d Dateien uncommittet im Worktree" % n)
    except Unbekannt as e:
        hindernisse.append("Änderungen im Worktree unbekannt: %s" % e)
    if hindernisse:  # nur Hindernisse, keine Integrationsschritte
        erg["status"] = "abschluss: Hindernisse"
        erg["gruende"] = hindernisse
        erg["befehle"] = ["nach Behebung erneut --abschluss: python3 %s --abschluss %s%s" % (
            q(os.path.join(KX, "belegt.py")), q(wt), (" --ich " + q(ich)) if ich else "")]
        return erg
    vor = (lauf.git(wt, "rev-list", "--count", "refs/remotes/origin/%s..HEAD" % basis) or "").strip()
    if vor:
        erg["gruende"].append("Commits vor origin/%s: %s" % (basis, vor))
    pflicht = pr_pflicht(lauf, wt, basis)
    erg["pr_pflicht"] = pflicht
    g = "git -C %s " % q(wt)
    if pflicht is False:
        erg["status"] = "abschluss: direkt"
        erg["befehle"] = [
            g + "fetch origin",
            # Merge statt Rebase: der Push-Check prüft nach einem konfliktfreien Merge nur, was main dazubekam (Sekunden), nach
            # einem Rebase alles neu; main bewegt sich in der Zeit weiter (07. bis 21.12.: 133 abgewiesene Pushes, 5 h).
            g + "merge --no-edit %s" % q("origin/" + basis),
            "Tests und Checks im Worktree laufen lassen",
            g + "push origin %s" % q("HEAD:" + basis) + "  # kein Fast-Forward: erneut fetch und merge, dann push",
            'test "$(%sls-remote origin %s | cut -f1)" = "$(%srev-parse HEAD)" && echo Readback ok  # Readback' % (
                g, q("refs/heads/" + basis), g),
            "Rückweg: %srevert --no-edit <sha> (je Commit dieses Abschlusses, neuester zuerst), dann %spush "
            "origin %s" % (g, g, q("HEAD:" + basis)),
        ]
    else:
        erg["status"] = "abschluss: PR-Weg (%s)" % ("PR-Pflicht" if pflicht else
                                                    "PR-Pflicht unbekannt, PR-Weg nehmen")
        cd = "cd %s && " % q(wt)
        erg["befehle"] = [
            g + "push -u origin %s" % q(zweig),
            cd + "gh pr create --fill --base %s" % q(basis),
            cd + "gh pr checks  # Status der Checks; rot erst beheben, dann mergen",
            # Repo mit eigenem Merge-Skript: es prüft den Stand mit main und merged erst grün; gh pr merge landete ihn ungeprüft.
            (cd + "scripts/pr-mergen.sh <PR>  # zieht main nach, prüft voll, pusht, merged, liest zurück; danach "
                  "git push origin --delete %s" % q(zweig))
            if os.path.isfile(os.path.join(wt, "scripts", "pr-mergen.sh")) else
            cd + "gh pr merge --merge --delete-branch",
            g + "fetch origin && " + g + "merge-base --is-ancestor HEAD %s && echo Readback ok  # Readback" % q(
                "origin/" + basis),
            "Rückweg: Revert-PR (im PR auf GitHub „Revert“, oder git revert -m 1 <merge-sha> auf neuem Zweig und "
            "gh pr create)",
        ]
    h = "git -C %s " % q(haupt)
    erg["befehle"] += [
        "Claude: ExitWorktree mit keep",
        # remove löscht von Git ignorierte Dateien ohne Rückfrage (Bildbelege lagen nur dort)
        g + "status --porcelain --ignored | grep '^!!' | grep -v -e node_modules -e '[.]next/' -e '[.]turbo/'"
            "  # Ignoriertes, das mit remove verloren geht: erst sichern",
        h + "worktree remove %s  # Git verweigert bei offenen Änderungen" % q(wt),
        # Der Hauptcheckout hinkt oft hinter origin; -d prüft mit Upstream gegen origin/<basis> statt gegen sein HEAD
        h + "fetch origin && " + h + "branch -u %s %s && %sbranch -d %s" % (
            q("origin/" + basis), q(zweig), h, q(zweig)),
    ]
    erg["hinweise"].append("Hinweis: der Hauptcheckout bleibt unberührt. branch -d prüft gegen origin/%s; lehnt es "
                           "trotzdem ab, ist der Zweig nicht gemergt: nicht -D, erst klären." % basis)
    return erg


def text(erg):
    return "\n".join([erg["status"]] + ([erg["tun"]] if erg.get("tun") else []) + erg["gruende"] + erg["befehle"]
                     + erg["hinweise"])


def main(argv):
    args = argv[1:]
    pfad, ich, als_json, ab = None, "", False, False
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--ich", "--abschluss") and i + 1 < len(args):
            if a == "--ich":
                ich = args[i + 1]
            else:
                if pfad is not None:
                    sys.stderr.write(AUFRUF)
                    return 2
                ab, pfad = True, args[i + 1]
            i += 2
            continue
        if a == "--json":
            als_json = True
        elif a.startswith("-") or pfad is not None:
            sys.stderr.write(AUFRUF)
            return 2
        else:
            pfad = a
        i += 1
    if not pfad:
        sys.stderr.write(AUFRUF)
        return 2
    pfad = os.path.realpath(os.path.expanduser(pfad))
    if not os.path.exists(pfad):
        sys.stderr.write("belegt.py: Pfad fehlt: %s\n" % pfad)
        return 2
    try:
        erg = abschluss(pfad, ich) if ab else pruefe(pfad, ich)
    except Unbekannt as e:
        sys.stderr.write("belegt.py: %s\n" % e)
        return 2
    except (OSError, subprocess.SubprocessError) as e:
        sys.stderr.write("belegt.py: %s\n" % e)
        return 2
    if erg is None:
        sys.stderr.write("belegt.py: %s: %s\n" % ("kein verknüpfter Worktree" if ab else "kein Git-Repo", pfad))
        return 2
    if als_json:
        print(json.dumps(erg, ensure_ascii=False))
    else:
        print(text(erg))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
