#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""Tests für checkout_sperre.py: Wegwerf-Repos unter einer Wegwerf-WURZEL; belegt.pruefe als Attrappe und einmal echt."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import checkout_sperre as cs  # noqa: E402

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
           GIT_CONFIG_NOSYSTEM="1")


def git(*args, cwd=None):
    subprocess.run(["git"] + list(args), cwd=cwd, env=ENV, check=True, capture_output=True)


class Fall(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="checkout-sperre-"))
        cs.WURZEL = os.path.join(self.tmp, "dev")
        cs.ZUSTAND = os.path.join(self.tmp, "zustand")
        cs.AUS = os.path.join(self.tmp, "aus.off")
        self.repo = os.path.join(cs.WURZEL, "repo")
        os.makedirs(self.repo)
        git("init", "-q", "-b", "main", cwd=self.repo)
        with open(os.path.join(self.repo, "a.txt"), "w") as f:
            f.write("a\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "start", cwd=self.repo)
        self.wt = os.path.join(self.repo, ".claude", "worktrees", "w1")
        git("worktree", "add", "-q", "-b", "w1", self.wt, cwd=self.repo)
        self.gefragt = []
        self.antwort = "belegt"
        cs.pruefe = self.attrappe

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def attrappe(self, pfad, ich):
        self.gefragt.append((pfad, ich))
        return {"status": self.antwort, "gruende": ["fremde Änderungen: 1 Dateien"],
                "befehle": ["git -C %s worktree add ..." % pfad]}

    def bash(self, kommando, cwd=None):
        return cs.entscheide({"tool_name": "Bash", "tool_input": {"command": kommando}, "cwd": cwd or self.tmp,
                              "session_id": "sid-1"})

    def datei(self, werkzeug, pfad):
        return cs.entscheide({"tool_name": werkzeug, "tool_input": {"file_path": pfad}, "cwd": self.tmp,
                              "session_id": "sid-1"})

    def test_absturz_des_hooks_sperrt_nie_steht_aber_im_log(self):
        alt = sys.stdin
        sys.stdin = open(os.devnull)   # kein JSON: json.load wirft
        try:
            self.assertEqual(cs.main(), 0)
        finally:
            sys.stdin = alt
        with open(os.path.join(cs.ZUSTAND, "checkout-sperre.log")) as f:
            zeile = f.read().strip().split("\n")[-1].split()
        self.assertEqual(zeile[3:], ["fehler", "JSONDecodeError"])

    def test_schreiben_im_belegten_hauptcheckout_gesperrt(self):
        g = self.datei("Edit", os.path.join(self.repo, "a.txt"))
        self.assertIn("belegt", g)
        self.assertIn("worktree add", g)
        self.assertEqual(self.gefragt, [(self.repo, "sid-1")])
        self.assertIn("belegt", self.datei("Write", os.path.join(self.repo, "neu", "tief", "b.txt")))

    def test_frei_und_unbekannt_lassen_durch(self):
        for antwort in ("frei", "unbekannt"):
            self.antwort = antwort
            self.assertIsNone(self.datei("Edit", os.path.join(self.repo, "a.txt")))
        with open(os.path.join(cs.ZUSTAND, "checkout-sperre.log")) as f:
            self.assertEqual([z.split()[3] for z in f], ["frei", "unbekannt"])

    def test_worktree_und_ausserhalb_ungeprueft(self):
        self.assertIsNone(self.datei("Edit", os.path.join(self.wt, "a.txt")))
        self.assertIsNone(self.datei("Write", os.path.join(self.tmp, "irgendwo.txt")))
        self.assertIsNone(self.bash("git commit -m x", cwd=self.wt))
        self.assertEqual(self.gefragt, [])

    def test_bash_git_schreibend_mit_cd_und_C(self):
        self.assertIn("belegt", self.bash("cd %s && git add a.txt && git commit -m 'x && y'" % self.repo))
        self.assertIn("belegt", self.bash("git -C %s merge --ff-only origin/main" % self.repo))
        self.assertIn("belegt", self.bash("git -c user.name=x checkout main", cwd=os.path.join(self.repo)))
        self.assertIn("belegt", self.bash("cd %s; cd web 2>/dev/null; git stash push -m t" % self.repo))
        self.assertEqual(len(self.gefragt), 4, "je Befehl einmal, auch bei zwei schreibenden git im selben")

    def test_bash_lesend_und_abschluss_befehle_laufen_durch(self):
        for k in ("git -C %s status --short" % self.repo, "git -C %s log -3" % self.repo,
                  "git -C %s fetch origin" % self.repo, "git -C %s worktree remove %s" % (self.repo, self.wt),
                  "git -C %s branch -u origin/main w1 && git -C %s branch -d w1" % (self.repo, self.repo),
                  "git -C %s push origin HEAD:main" % self.repo, "echo git commit", "ls %s" % self.repo):
            self.assertIsNone(self.bash(k), k)
        self.assertEqual(self.gefragt, [])

    def test_cd_in_worktree_dann_commit_ungeprueft(self):
        self.assertIsNone(self.bash("cd %s && git commit -m x" % self.wt, cwd=self.repo))
        self.assertEqual(self.gefragt, [])

    def test_unteragent_nie_im_hauptcheckout(self):
        """ein Unteragent legte Dateien in den Hauptcheckout; belegt.py zählt ihn als eigen."""
        self.antwort = "frei"
        e = {"tool_name": "Write", "tool_input": {"file_path": os.path.join(self.repo, "x.md")}, "cwd": self.tmp,
             "session_id": "sid-1", "agent_id": "a123"}
        self.assertIn("Unteragenten", cs.entscheide(e))
        e = {"tool_name": "Bash", "tool_input": {"command": "git -C %s merge --ff-only -q origin/main" % self.repo},
             "cwd": self.tmp, "session_id": "sid-1", "agent_id": "a123"}
        self.assertIsNone(cs.entscheide(e), "Nachziehen bleibt frei")
        e["tool_input"]["command"] = "git -C %s merge origin/main" % self.repo
        self.assertIn("Unteragenten", cs.entscheide(e))
        e = {"tool_name": "Write", "tool_input": {"file_path": os.path.join(self.wt, "x.md")}, "cwd": self.tmp,
             "session_id": "sid-1", "agent_id": "a123"}
        self.assertIsNone(cs.entscheide(e), "eigener Worktree frei")

    def test_abschalter_und_kaputte_eingabe(self):
        open(cs.AUS, "w").close()
        self.assertIsNone(self.datei("Edit", os.path.join(self.repo, "a.txt")))
        r = subprocess.run([sys.executable, "-I", os.path.join(HIER, "checkout_sperre.py")], input="kein json",
                           capture_output=True, text=True, env=dict(os.environ, HOME=self.tmp))   # Protokoll nicht ins echte Zustandsverzeichnis
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def test_fehler_in_belegt_laesst_durch(self):
        eingabe = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.repo, "a.txt")},
                              "session_id": "s"})
        r = subprocess.run([sys.executable, "-I", "-c",
                            "import sys; sys.path.insert(0, %r); import checkout_sperre as c; c.WURZEL = %r; "
                            "c.pruefe = lambda p, i: 1/0; sys.exit(c.main())" % (HIER, cs.WURZEL)],
                           input=eingabe, capture_output=True, text=True, env=dict(os.environ, HOME=self.tmp))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_echt_mit_belegt_py(self):
        """Ohne Attrappe: fremde Datei im Hauptcheckout heißt belegt (Exit 2), sauber heißt frei."""
        import importlib
        echt = importlib.reload(cs)   # setzt pruefe auf belegt.pruefe zurück; setUp setzt die Attrappe je Fall neu
        echt.WURZEL, echt.ZUSTAND, echt.AUS = os.path.join(self.tmp, "dev"), os.path.join(self.tmp, "z"), cs.AUS
        eingabe = {"tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.repo, "a.txt")},
                   "session_id": "keine-solche-sitzung"}
        self.assertIsNone(echt.entscheide(eingabe), "sauberer Checkout ist frei")
        with open(os.path.join(self.repo, "fremd.txt"), "w") as f:
            f.write("x\n")
        self.assertIn("ist belegt", echt.entscheide(eingabe))


    def test_echt_eigene_wurzeldatei_per_bash_sperrt_nicht_fremde_schon(self):
        """eigene Änderung an einer Wurzeldatei (relativer Pfad im Bash-Befehl) sperrt die eigene
        Sitzung nicht, eine fremde Wurzeldatei schon."""
        import importlib
        import belegt
        echt = importlib.reload(cs)
        echt.WURZEL, echt.ZUSTAND, echt.AUS = os.path.join(self.tmp, "dev"), os.path.join(self.tmp, "z"), cs.AUS
        alt = belegt.PROJEKTE
        self.addCleanup(setattr, belegt, "PROJEKTE", alt)
        belegt.PROJEKTE = os.path.join(self.tmp, "projekte")
        os.makedirs(os.path.join(belegt.PROJEKTE, "-p"))
        with open(os.path.join(belegt.PROJEKTE, "-p", "sid-1.jsonl"), "w") as f:
            f.write(json.dumps({"type": "assistant", "cwd": self.repo, "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": "sed -i '' s/a/b/ PROJECT_STRUCTURE.md"}}]}}) + "\n")
        eingabe = {"tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.repo, "a.txt")}, "session_id": "sid-1"}
        with open(os.path.join(self.repo, "PROJECT_STRUCTURE.md"), "w") as f:
            f.write("x\n")
        self.assertIsNone(echt.entscheide(eingabe), "eigene Wurzeldatei")
        with open(os.path.join(self.repo, "FREMD.md"), "w") as f:
            f.write("x\n")
        self.assertIn("ist belegt", echt.entscheide(eingabe))


if __name__ == "__main__":
    unittest.main()
