#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""Tests fuer belegt.py. Aufruf: python3 -m unittest belegt_test.py

Wegwerf-Repo unter einem Temp-Ordner (git init, Commit, verknuepfter Worktree, origin als GitHub-URL ohne Netz,
origin/main per update-ref). gh und langsames git als Attrappen vorn im PATH.
Es gilt nur git status: frische uncommittete Datei belegt, sauber frei, ueber 24 h verwaist.
"""
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest

KX = os.path.dirname(os.path.realpath(__file__))
SKRIPT = os.path.join(KX, "belegt.py")
PY = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else "python3"
GIT = shutil.which("git")

GH = r'''#!/bin/sh
echo "$*" >> "$GH_PROTOKOLL"
case "$*" in
  */protection)
    case "$GH_SCHUTZ" in
      pr) echo '{"url":"x","required_pull_request_reviews":{"required_approving_review_count":1}}' ;;
      checks) echo '{"url":"x","required_status_checks":{"strict":true,"contexts":["test"]}}' ;;
      leer) echo '{"url":"x","enforce_admins":{"enabled":false}}' ;;
      ohne) echo '{"message":"Branch not protected","status":"404"}'; echo "gh: Branch not protected (HTTP 404)" >&2
            exit 1 ;;
      *) echo '{"message":"Resource not accessible","status":"403"}'; echo "gh: (HTTP 403)" >&2; exit 1 ;;
    esac
    exit 0 ;;
esac
case "$GH_ART" in
  pr) echo '[{"type":"pull_request","ruleset_id":1},{"type":"deletion"}]' ;;
  ohne) echo '[]' ;;
  *) echo "HTTP 404" >&2; exit 1 ;;
esac
'''
LANGSAM = '''#!/bin/sh
sleep 20
exec %s "$@"
''' % GIT


def iso(alter_s=0):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - alter_s))


class Belegt(unittest.TestCase):
    ICH = "ich-0001-aaaa"

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="belegt-test-"))
        self.repo = self.neues_repo(os.path.join(self.tmp, "repo"))
        self.wt = os.path.join(self.repo, ".claude", "worktrees", "w1")
        self.git("worktree", "add", "-q", "-b", "claude/w1", self.wt, cwd=self.repo)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.gh_protokoll = os.path.join(self.tmp, "gh.txt")
        self.gh_art = "pr"
        self.gh_schutz = "ohne"
        self.mit_gh = True
        self.langsam = False
        self.zusatz_env = {}

    def tearDown(self):
        for w, ds, _fs in os.walk(self.tmp):
            for d in ds:
                try:
                    os.chmod(os.path.join(w, d), 0o700)
                except OSError:
                    pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args, cwd=None):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1", HOME=self.tmp)
        subprocess.run([GIT] + list(args), cwd=cwd, env=env, check=True, capture_output=True)

    def neues_repo(self, pfad):
        os.makedirs(pfad)
        self.git("init", "-q", "-b", "main", cwd=pfad)
        with open(os.path.join(pfad, "a.txt"), "w") as f:
            f.write("a\n")
        with open(os.path.join(pfad, ".gitignore"), "w") as f:
            f.write(".claude/worktrees/\n")
        self.git("add", "-A", cwd=pfad)
        self.git("commit", "-q", "-m", "start", cwd=pfad)
        self.git("remote", "add", "origin", "git@github.com:beispiel/repo-x.git", cwd=pfad)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD", cwd=pfad)
        return pfad

    def lauf(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GUARDRAILS_") and k != "CLAUDE_CODE_SESSION_ID"}
        env.update(self.zusatz_env)
        env.update({"GH_PROTOKOLL": self.gh_protokoll, "GH_ART": self.gh_art,
                    "GH_SCHUTZ": self.gh_schutz,
                    "HOME": self.tmp})
        for name, inhalt, an in (("gh", GH, self.mit_gh), ("git", LANGSAM, self.langsam)):
            p = os.path.join(self.bin, name)
            if an:
                with open(p, "w") as f:
                    f.write(inhalt)
                os.chmod(p, 0o755)
            elif os.path.exists(p):
                os.unlink(p)
        env["PATH"] = os.pathsep.join([self.bin, os.path.dirname(GIT), "/usr/bin", "/bin"])
        t0 = time.time()
        p = subprocess.run([PY, SKRIPT] + list(args), capture_output=True, env=env, timeout=30)
        self.dauer = time.time() - t0
        return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")

    def fremde_datei(self, repo, name="fremd.txt", alter_s=0):
        pfad = os.path.join(repo, name)
        with open(pfad, "w") as f:
            f.write("x\n")
        if alter_s:
            t = time.time() - alter_s
            os.utime(pfad, (t, t))
        return pfad

    def erste(self, aus):
        return aus.split("\n", 1)[0]

    def worktree_befehl(self, aus):
        zeilen = [z for z in aus.split("\n") if " worktree add " in z]
        self.assertEqual(len(zeilen), 1, aus)
        return shlex.split(zeilen[0])

    def verlauf(self, sitzung, zeilen, alter_s=0, unter=None):
        """Claude-Verlauf unter HOME/.claude/projects; unter: Unteragent dieser Sitzung."""
        ordner = os.path.join(self.tmp, ".claude", "projects", "-p")
        pfad = os.path.join(ordner, sitzung, "subagents", unter + ".jsonl") if unter else os.path.join(
            ordner, sitzung + ".jsonl")
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        with open(pfad, "w") as f:
            for z in zeilen:
                f.write(json.dumps(z) + "\n")
        if alter_s:
            t = time.time() - alter_s
            os.utime(pfad, (t, t))

    def bash(self, befehl):
        return {"type": "assistant", "cwd": "/anderswo", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": befehl}}]}}

    # Eigene Sitzung und andere aktive Sitzungen (21.11.)

    def test_eigene_dateien_per_bash_nicht_fremd(self):
        os.makedirs(os.path.join(self.repo, "berichte", "lauf"))
        self.fremde_datei(self.repo, "berichte/lauf/a.md")
        self.verlauf(self.ICH, [self.bash("python3 bau.py > %s/berichte/lauf/" % self.repo)])
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual((code, self.erste(aus)), (0, "frei"), aus)
        self.assertIn("eigene Änderungen nicht gezählt: 1 Dateien", aus)
        self.zusatz_env = {"CLAUDE_CODE_SESSION_ID": self.ICH}
        self.assertEqual(self.erste(self.lauf(self.repo)[1]), "frei")
        self.zusatz_env = {}
        self.assertEqual(self.erste(self.lauf(self.repo)[1]), "belegt")
        self.assertEqual(self.erste(self.lauf(self.repo, "--ich", "fremd-0002")[1]), "belegt")

    def test_eigene_spur_eng(self):
        os.makedirs(os.path.join(self.repo, "berichte", "lauf"))
        self.fremde_datei(self.repo, "berichte/lauf/a.md")
        self.verlauf(self.ICH, [self.bash("ls %s/berichte && cat %s/berichte/lauf/b.md" % (self.repo, self.repo))])
        self.assertEqual(self.erste(self.lauf(self.repo, "--ich", self.ICH)[1]), "belegt")
        self.verlauf(self.ICH, [], unter="agent-1")
        self.verlauf(self.ICH, [self.bash("echo x > berichte/lauf/a.md")], unter="agent-1")
        self.assertEqual(self.erste(self.lauf(self.repo, "--ich", self.ICH)[1]), "frei")

    def bash_in(self, befehl, cwd):
        return {"type": "assistant", "cwd": cwd, "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": befehl}}]}}

    def test_wurzeldatei_mit_relativem_pfad_eigen(self):  # PROJECT_STRUCTURE.md im Wurzelordner galt als fremd
        self.fremde_datei(self.repo, "PROJECT_STRUCTURE.md")
        self.verlauf(self.ICH, [self.bash_in("sed -i '' 's/a/b/' PROJECT_STRUCTURE.md", self.repo)])
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual((code, self.erste(aus)), (0, "frei"), aus)
        self.assertIn("eigene Änderungen nicht gezählt: 1 Dateien", aus)

    def test_bash_skript_aenderungen_eigen(self):  # python-Skript, sed und git rm der Sitzung d86c1a33
        for n in ("README.md", "AGENTS.md", "src/styles/global.css", "public/brands/x.svg", "public/fonts/xf/a.woff2"):
            os.makedirs(os.path.dirname(os.path.join(self.repo, n)), exist_ok=True)
            with open(os.path.join(self.repo, n), "w") as f:
                f.write("alt\n")
        self.git("add", "-A", cwd=self.repo)
        self.git("commit", "-q", "-m", "mehr", cwd=self.repo)
        self.git("rm", "-q", "-r", "public/brands", "public/fonts/xf", cwd=self.repo)
        for n in ("README.md", "AGENTS.md", "src/styles/global.css"):
            with open(os.path.join(self.repo, n), "w") as f:
                f.write("neu\n")
        os.makedirs(os.path.join(self.repo, "src", "scripts"))
        self.fremde_datei(self.repo, "src/scripts/neu.js")
        skript = ("cd %s && git rm -q -r public/brands public/fonts/xf && python3 - <<'EOF'\n"
                  "for p in ('README.md', 'AGENTS.md', 'src/styles/global.css'):\n    s = open(p).read()\n"
                  "    open(p, 'w').write(s.replace('alt', 'neu'))\nEOF\nsed -i '' 's/x/y/' src/scripts/neu.js" % self.repo)
        self.verlauf(self.ICH, [self.bash_in(skript, os.path.dirname(self.repo))])
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual((code, self.erste(aus)), (0, "frei"), aus)
        self.assertIn("eigene Änderungen nicht gezählt: 6 Dateien", aus)

    def test_fremde_wurzeldatei_sperrt_weiter(self):
        self.fremde_datei(self.repo, "NOTIZEN.md")
        self.fremde_datei(self.repo, "README.md")
        self.fremde_datei(self.repo, "TODO.md")
        for befehl, cwd in (
                ("cat OLDNOTIZEN.md notizen.md.bak", self.repo),          # nur Namensbruchstück
                ("cat docs/NOTIZEN.md ./x/NOTIZEN.md", self.repo),        # andere Datei gleichen Namens
                ("cd /anderswo/repo && sed -i '' s/a/b/ README.md", "/anderswo/repo"),   # anderes Repo
                ("cat TODO.md", "/anderswo")):                            # Name ohne Bezug zum Repo
            self.verlauf(self.ICH, [self.bash_in(befehl, cwd)])
            code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
            self.assertEqual(self.erste(aus), "belegt", (befehl, aus))
            self.assertIn("fremde Änderungen: 3 Dateien", aus)
        self.verlauf(self.ICH, [self.bash_in("sed -i '' s/a/b/ NOTIZEN.md", self.repo)])
        self.assertIn("fremde Änderungen: 2 Dateien", self.lauf(self.repo, "--ich", self.ICH)[1])

    def test_andere_sitzung_aktiv_belegt(self):
        self.verlauf("andere-0003", [{"type": "user", "cwd": os.path.join(self.repo, "web")}])
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual((code, self.erste(aus)), (0, "belegt"), aus)
        self.assertIn("andere Sitzung aktiv im Checkout: andere-0", aus)
        self.assertEqual(self.erste(self.lauf(self.wt, "--ich", self.ICH)[1]), "frei")
        self.assertEqual(self.erste(self.lauf(self.repo, "--ich", "andere-0003")[1]), "frei")
        self.verlauf("andere-0003", [{"type": "user", "cwd": self.repo}], alter_s=31 * 60)
        self.assertEqual(self.erste(self.lauf(self.repo, "--ich", self.ICH)[1]), "frei")
        self.verlauf("andere-0003", [{"type": "user", "cwd": self.wt}])
        self.assertEqual(self.erste(self.lauf(self.repo, "--ich", self.ICH)[1]), "frei")
        self.assertEqual(self.erste(self.lauf(self.wt, "--ich", self.ICH)[1]), "belegt")

    def test_frei(self):
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual(code, 0)
        self.assertEqual(self.erste(aus), "frei")
        self.assertNotIn("worktree add", aus)
        self.assertNotIn("\u2014", aus)
        self.assertLess(self.dauer, 2.0)

    def test_frische_datei_belegt_und_nach_commit_frei(self):
        self.fremde_datei(self.repo)
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual(self.erste(aus), "belegt")
        self.assertIn("fremde Änderungen: 1 Dateien", aus)
        self.git("add", "-A", cwd=self.repo)
        self.git("commit", "-q", "-m", "x", cwd=self.repo)
        self.assertEqual(self.erste(self.lauf(self.repo, "--ich", self.ICH)[1]), "frei")

    def test_datei_ueber_24_h_nicht_belegt(self):
        self.fremde_datei(self.repo, alter_s=25 * 3600)
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual(self.erste(aus), "frei")
        self.assertIn("verwaist", aus)
        # die Meldung trägt den ganzen nächsten Schritt, der Regelblock muss ihn nicht mehr erklären
        for teil in ("Secret-Scan", "mit „verwaist“ committen", "pushen", "Auto-Deploy nur mit grünen Checks"):
            self.assertIn(teil, aus)

    def test_aenderung_im_worktree_nur_dort(self):
        self.fremde_datei(self.wt)
        self.assertEqual(self.erste(self.lauf(self.wt, "--ich", self.ICH)[1]), "belegt")
        self.assertEqual(self.erste(self.lauf(self.repo, "--ich", self.ICH)[1]), "frei")
        w = self.worktree_befehl(self.lauf(self.wt, "--ich", self.ICH)[1])
        self.assertEqual(w[2], self.repo)  # neuer Worktree immer vom Hauptcheckout aus

    def test_ohne_ich_nur_hinweis(self):
        code, aus, _ = self.lauf(self.repo)
        self.assertEqual(self.erste(aus), "frei")
        self.assertIn("ohne --ich", aus)

    def test_abschluss_schalter_ohne_register_exit_0(self):
        code, aus, _ = self.lauf("--abschluss", self.wt, "--ich", self.ICH)
        self.assertEqual(code, 0)

    def test_worktree_frei(self):
        code, aus, _ = self.lauf(self.wt, "--ich", self.ICH)
        self.assertEqual(code, 0)
        self.assertEqual(self.erste(aus), "frei")
        self.assertNotIn("eigener Worktree)", aus)

    def test_fremde_aenderung_jung_belegt(self):
        with open(os.path.join(self.repo, "a.txt"), "a") as f:
            f.write("neu\n")
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual(self.erste(aus), "belegt")
        self.assertIn("fremde Änderungen: 1 Dateien", aus)

    def test_nur_alt_verwaist(self):
        pfad = os.path.join(self.repo, "a.txt")
        with open(pfad, "a") as f:
            f.write("alt\n")
        t = time.time() - 30 * 3600
        os.utime(pfad, (t, t))
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH, "--json")
        d = json.loads(aus)
        self.assertEqual(d["status"], "frei")
        self.assertEqual(d["verwaist"]["dateien"], 1)

    # unbekannt

    def test_git_fehler_unbekannt(self):
        with open(os.path.join(self.repo, ".git", "index"), "wb") as f:
            f.write(b"kaputt")
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual(code, 0)
        self.assertEqual(self.erste(aus), "unbekannt")
        self.assertIn("git status", aus)
        self.assertIn("Empfehlung: eigener Worktree", aus)
        self.worktree_befehl(aus)

    def test_zeitgrenze_unbekannt(self):
        self.langsam = True
        self.zusatz_env = {"BELEGT_FRIST_S": "1"}
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual(code, 0)
        self.assertEqual(self.erste(aus), "unbekannt")
        self.assertIn("Zeitgrenze", aus)
        self.assertLess(self.dauer, 10.0)  # Abstand zu sleep 20: unter Last (load 23) brauchte schon der Start ueber 3 s

    def test_zeitgrenze_sagt_sofort_weiter_mit_worktree(self):  # unbekannt hiess bei Sitzungen "warten"
        self.langsam = True
        self.zusatz_env = {"BELEGT_FRIST_S": "1"}
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH, "--json")
        d = json.loads(aus)
        self.assertEqual(d["status"], "unbekannt")
        self.assertTrue(d["tun"].startswith("Sofort: nicht warten"))
        self.assertTrue(d["worktree"].startswith(self.repo + "/.claude/worktrees/"))
        add = [b for b in d["befehle"] if "worktree add" in b]
        self.assertEqual(len(add), 1)  # ausfuehrbar trotz Zeitgrenze; Basis liest die Shell erst beim Ausfuehren
        self.assertIn("symbolic-ref --short HEAD", add[0])
        self.assertIn('"origin/$B"', add[0])
        code, text, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual(text.split("\n")[1][:6], "Sofort")  # gleich unter der Statuszeile

    def test_befehle_haben_eigene_frist(self):  # Status braucht fast die ganze Frist, Befehle bekommen trotzdem Zeit
        self.fremde_datei(self.repo)
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH, "--json")
        d = json.loads(aus)
        self.assertEqual(d["status"], "belegt")
        self.assertTrue(d["tun"].startswith("Sofort: nicht warten"))
        self.assertTrue(any("worktree add" in b for b in d["befehle"]))

    def test_ohne_origin_basis_unbekannt(self):  # Befund 3
        self.git("update-ref", "-d", "refs/remotes/origin/main", cwd=self.repo)
        self.fremde_datei(self.repo)
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH)
        self.assertEqual(self.erste(aus), "belegt")
        self.assertNotIn("worktree add", aus)
        self.assertIn("Basis unbekannt: erst `git -C %s fetch origin` und Basiszweig klären" % self.repo, aus)

    def test_quoting_leerzeichen(self):
        repo2 = self.neues_repo(os.path.join(self.tmp, "mein repo"))
        self.fremde_datei(repo2)
        code, aus, _ = self.lauf(repo2, "--ich", self.ICH)
        self.assertEqual(self.erste(aus), "belegt")
        self.assertIn("git -C '%s' fetch -q origin" % repo2, aus)
        w = self.worktree_befehl(aus)
        self.assertEqual(w[2], repo2)
        self.assertTrue(w[7].startswith(repo2 + "/.claude/worktrees/"))

    def test_kein_repo_exit_2(self):
        leer = os.path.join(self.tmp, "leer")
        os.makedirs(leer)
        self.assertEqual(self.lauf(leer)[0], 2)
        self.assertEqual(self.lauf(os.path.join(self.tmp, "gibt-es-nicht"))[0], 2)
        self.assertEqual(self.lauf()[0], 2)

    def test_json_belegt(self):
        self.fremde_datei(self.repo)
        code, aus, _ = self.lauf(self.repo, "--ich", self.ICH, "--json")
        d = json.loads(aus)
        self.assertEqual(d["status"], "belegt")
        self.assertNotIn("schreiber", d)
        self.assertEqual(d["basis"], "main")
        self.assertTrue(any("worktree add" in b for b in d["befehle"]))

    # Abschluss

    def test_abschluss_mit_pr_pflicht(self):
        code, aus, _ = self.lauf("--abschluss", self.wt, "--ich", self.ICH)
        self.assertEqual(code, 0, aus)
        self.assertEqual(self.erste(aus), "abschluss: PR-Weg (PR-Pflicht)")
        self.assertIn("git -C %s push -u origin claude/w1" % self.wt, aus)
        self.assertIn("gh pr create --fill --base main", aus)
        self.assertIn("gh pr merge --merge --delete-branch", aus)
        self.assertIn("ExitWorktree", aus)
        self.assertIn("git -C %s worktree remove %s" % (self.repo, self.wt), aus)
        self.assertNotIn("--force", aus)
        self.assertNotIn("wt-entfernen", aus)
        self.assertIn("git -C %s branch -u origin/main claude/w1 && git -C %s branch -d claude/w1" % (self.repo, self.repo),
                      aus)
        self.assertIn("status --porcelain --ignored", aus)
        self.assertNotIn("branch -D", aus)
        self.assertNotIn("HEAD:main", aus)
        with open(self.gh_protokoll) as f:
            self.assertIn("api repos/beispiel/repo-x/rules/branches/main", f.read())
        # Befund 6: Checks vor dem Merge, Readback ausfuehrbar, Rueckweg
        zeilen = aus.split("\n")
        i_checks = next(i for i, z in enumerate(zeilen) if "gh pr checks" in z)
        i_merge = next(i for i, z in enumerate(zeilen) if "gh pr merge" in z)
        self.assertLess(i_checks, i_merge)
        self.assertIn("Status der Checks", aus)
        rb = [z for z in zeilen if "merge-base --is-ancestor HEAD origin/main" in z]
        self.assertEqual(len(rb), 1, aus)
        self.assertIn("fetch", rb[0])
        self.assertEqual(subprocess.run(["/bin/sh", "-n", "-c", rb[0]]).returncode, 0)
        self.assertIn("Revert-PR", aus)

    def test_abschluss_mit_eigenem_merge_skript(self):  # Repo mit scripts/pr-mergen.sh
        os.makedirs(os.path.join(self.wt, "scripts"), exist_ok=True)
        with open(os.path.join(self.wt, "scripts", "pr-mergen.sh"), "w") as f:
            f.write("#!/bin/sh\n")
        for befehl in (["add", "scripts/pr-mergen.sh"], ["commit", "-qm", "merge-skript"]):
            subprocess.run(["git", "-C", self.wt] + befehl, check=True, capture_output=True)
        code, aus, _ = self.lauf("--abschluss", self.wt, "--ich", self.ICH)
        self.assertIn("scripts/pr-mergen.sh <PR>", aus)
        self.assertIn("git push origin --delete claude/w1", aus)
        self.assertNotIn("gh pr merge", aus)

    def test_abschluss_klassischer_schutz_pr(self):  # Befund 4
        self.gh_art = "ohne"
        for schutz in ("pr", "checks", "fehler"):
            self.gh_schutz = schutz
            code, aus, _ = self.lauf("--abschluss", self.wt, "--ich", self.ICH)
            self.assertTrue(self.erste(aus).startswith("abschluss: PR-Weg"), (schutz, aus))
            self.assertNotIn("HEAD:main", aus)
        with open(self.gh_protokoll) as f:
            self.assertIn("api repos/beispiel/repo-x/branches/main/protection", f.read())
        self.gh_schutz = "leer"
        code, aus, _ = self.lauf("--abschluss", self.wt, "--ich", self.ICH)
        self.assertEqual(self.erste(aus), "abschluss: direkt", aus)

    def keine_integration(self, aus):
        for verboten in ("push", "gh pr", "merge", "rebase", "worktree remove"):
            self.assertNotIn(verboten, aus)
        self.assertEqual(self.erste(aus), "abschluss: Hindernisse")
        self.assertIn("nach Behebung erneut --abschluss", aus)

    def test_abschluss_basis_unbekannt_hindernis(self):  # Befund 5
        self.git("update-ref", "-d", "refs/remotes/origin/main", cwd=self.repo)
        code, aus, _ = self.lauf("--abschluss", self.wt, "--ich", self.ICH)
        self.assertEqual(code, 0)
        self.keine_integration(aus)
        self.assertIn("Basis unbekannt", aus)

    def test_abschluss_ohne_pr_pflicht(self):
        self.gh_art = "ohne"
        code, aus, _ = self.lauf("--abschluss", self.wt)
        self.assertEqual(self.erste(aus), "abschluss: direkt")
        self.assertIn("git -C %s fetch origin" % self.wt, aus)
        self.assertIn("git -C %s merge --no-edit origin/main" % self.wt, aus)
        self.assertIn("git -C %s push origin HEAD:main" % self.wt, aus)
        rb = 'test "$(git -C %s ls-remote origin refs/heads/main | cut -f1)" = "$(git -C %s rev-parse HEAD)"' % (
            self.wt, self.wt)
        self.assertIn(rb, aus)  # Befund 6
        z = next(z for z in aus.split("\n") if z.startswith("test "))
        self.assertEqual(subprocess.run(["/bin/sh", "-n", "-c", z]).returncode, 0)
        self.assertIn("revert", aus)
        self.assertIn("Rückweg", aus)
        self.assertNotIn("gh pr create", aus)
        self.assertIn("git -C %s worktree remove %s" % (self.repo, self.wt), aus)
        self.assertNotIn("--force", aus)
        self.assertNotIn("wt-entfernen", aus)

    def test_abschluss_zweig_weg_obwohl_hauptcheckout_hinkt(self):
        """Wochenend-Lauf 06.12.: branch -d gegen das HEAD eines nicht nachgezogenen Hauptcheckouts lehnte ab, der Zweig
        blieb stehen. Der gedruckte Befehl prüft gegen origin/main: gemergt weg, ungemergt bleibt."""
        self.gh_art = "ohne"
        with open(os.path.join(self.wt, "b.txt"), "w") as f:
            f.write("b\n")
        self.git("add", "-A", cwd=self.wt)
        self.git("commit", "-q", "-m", "b", cwd=self.wt)
        _c, aus, _ = self.lauf("--abschluss", self.wt)
        zeile = next(z for z in aus.split("\n") if "branch -d" in z)
        ohne_fetch = zeile.split(" && ", 1)[1]   # origin ist eine Attrappe ohne Netz; origin/main setzt der Test
        env = dict(os.environ, HOME=self.tmp, GIT_CONFIG_NOSYSTEM="1")
        self.git("worktree", "remove", self.wt, cwd=self.repo)
        r = subprocess.run(["/bin/sh", "-c", ohne_fetch], env=env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0, "ungemergt: -d lehnt ab")
        self.git("rev-parse", "--verify", "refs/heads/claude/w1", cwd=self.repo)
        self.git("update-ref", "refs/remotes/origin/main", "claude/w1", cwd=self.repo)   # Merge auf origin, Haupt hinkt
        r = subprocess.run(["/bin/sh", "-c", ohne_fetch], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRaises(subprocess.CalledProcessError, self.git, "rev-parse", "--verify", "refs/heads/claude/w1",
                          cwd=self.repo)

    def test_abschluss_gh_fehler_pr_weg(self):
        self.gh_art = "fehler"
        code, aus, _ = self.lauf("--abschluss", self.wt)
        self.assertEqual(self.erste(aus), "abschluss: PR-Weg (PR-Pflicht unbekannt, PR-Weg nehmen)")
        self.assertIn("gh pr create --fill --base main", aus)
        self.mit_gh = False
        code, aus, _ = self.lauf("--abschluss", self.wt)
        self.assertEqual(self.erste(aus), "abschluss: PR-Weg (PR-Pflicht unbekannt, PR-Weg nehmen)")

    def test_abschluss_meldet_offene_aenderungen_und_fasst_haupt_nicht_an(self):
        with open(os.path.join(self.wt, "neu.txt"), "w") as f:
            f.write("x\n")
        vorher = subprocess.run([GIT, "-C", self.repo, "status", "--porcelain"], capture_output=True).stdout
        code, aus, _ = self.lauf("--abschluss", self.wt)
        self.assertIn("erst committen: 1 Dateien", aus)
        self.keine_integration(aus)  # Befund 5
        nachher = subprocess.run([GIT, "-C", self.repo, "status", "--porcelain"], capture_output=True).stdout
        self.assertEqual(vorher, nachher)

    def test_abschluss_kein_worktree_exit_2(self):
        code, _, err = self.lauf("--abschluss", self.repo)
        self.assertEqual(code, 2)
        self.assertIn("verknüpfter Worktree", err)


class Aufrufbar(unittest.TestCase):
    def test_direkt_ausfuehrbar(self):
        # Der Aufruf nennt belegt.py ohne python3 davor auf; ohne Ausführrecht endet das mit „permission denied“ (2026-11-09)
        self.assertTrue(os.access(SKRIPT, os.X_OK), "chmod +x scripts/kontext/belegt.py")
        with open(SKRIPT, encoding="utf-8") as f:
            self.assertTrue(f.readline().startswith("#!/usr/bin/env python3"))


if __name__ == "__main__":
    unittest.main()
