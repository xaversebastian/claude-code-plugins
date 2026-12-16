#!/usr/bin/env python3
"""Tests for the opt-in behaviour of the guardrails plugin: without GUARDRAILS_ROOT the write lock does nothing and the
worktree cleanup refuses to run; with it, a sub-agent writing into a main checkout directly below the root is blocked,
a linked worktree and anything outside the root stay free, and the off switch in GUARDRAILS_HOME works.
Run: python3 -I hooks/guardrails_optin_test.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.realpath(__file__))
HOOK = os.path.join(HIER, "checkout_sperre.py")
AUFRAEUMEN = os.path.join(os.path.dirname(HIER), "scripts", "worktrees_aufraeumen.py")
GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
               GIT_CONFIG_NOSYSTEM="1")


def git(*args, cwd):
    subprocess.run(["git"] + list(args), cwd=cwd, env=GIT_ENV, check=True, capture_output=True)


class OptIn(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="guardrails-optin-"))
        self.root = os.path.join(self.tmp, "work")
        self.home = os.path.join(self.tmp, "state")
        self.repo = os.path.join(self.root, "repo")
        os.makedirs(self.repo)
        git("init", "-q", "-b", "main", cwd=self.repo)
        with open(os.path.join(self.repo, "a.txt"), "w") as f:
            f.write("a\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "start", cwd=self.repo)
        self.wt = os.path.join(self.repo, ".claude", "worktrees", "w1")
        git("worktree", "add", "-q", "-b", "w1", self.wt, cwd=self.repo)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def env(self, **extra):
        e = {k: v for k, v in os.environ.items() if not k.startswith("GUARDRAILS_")}
        e["GUARDRAILS_HOME"] = self.home
        e.update(extra)
        return e

    def sperre(self, datei, agent=True, **env):
        eingabe = {"tool_name": "Write", "tool_input": {"file_path": datei}, "cwd": self.tmp, "session_id": "s1"}
        if agent:
            eingabe["agent_id"] = "a1"
        r = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(eingabe), capture_output=True, text=True,
                           env=self.env(**env))
        return r.returncode, r.stderr

    def test_ohne_wurzel_ist_der_hook_aus(self):
        rc, err = self.sperre(os.path.join(self.repo, "a.txt"))
        self.assertEqual((rc, err), (0, ""))

    def test_mit_wurzel_sperrt_ein_unteragent_im_hauptcheckout(self):
        rc, err = self.sperre(os.path.join(self.repo, "a.txt"), GUARDRAILS_ROOT=self.root)
        self.assertEqual(rc, 2)
        self.assertIn("Unteragenten schreiben nie in einen Hauptcheckout", err)
        self.assertIn("worktree add", err)

    def test_worktree_und_fremde_orte_bleiben_frei(self):
        self.assertEqual(self.sperre(os.path.join(self.wt, "a.txt"), GUARDRAILS_ROOT=self.root)[0], 0)
        self.assertEqual(self.sperre(os.path.join(self.tmp, "ausserhalb.txt"), GUARDRAILS_ROOT=self.root)[0], 0)

    def test_ausschalter_in_guardrails_home(self):
        os.makedirs(self.home)
        open(os.path.join(self.home, "checkout-sperre.off"), "w").close()
        self.assertEqual(self.sperre(os.path.join(self.repo, "a.txt"), GUARDRAILS_ROOT=self.root)[0], 0)

    def test_aufraeumen_ohne_wurzel_tut_nichts(self):
        r = subprocess.run([sys.executable, "-I", AUFRAEUMEN], capture_output=True, text=True, env=self.env())
        self.assertEqual(r.returncode, 0)
        self.assertIn("keine Wurzel", r.stdout)
        self.assertTrue(os.path.isdir(self.wt))

    def test_aufraeumen_trocken_mit_wurzel_entfernt_nichts(self):
        r = subprocess.run([sys.executable, "-I", AUFRAEUMEN, "--trocken"], capture_output=True, text=True,
                           env=self.env(GUARDRAILS_ROOT=self.root))
        self.assertEqual(r.returncode, 0)
        self.assertIn("trocken", r.stdout)
        self.assertTrue(os.path.isdir(self.wt))


class Aufbau(unittest.TestCase):
    def test_hooks_json_verdrahtet_beide_hooks_ueber_die_plugin_wurzel(self):
        with open(os.path.join(os.path.dirname(HIER), "hooks", "hooks.json"), encoding="utf-8") as f:
            pre = json.load(f)["hooks"]["PreToolUse"]
        befehle = " ".join(h["command"] for eintrag in pre for h in eintrag["hooks"])
        for name in ("checkout_sperre.py", "worktree_repo.py"):
            self.assertIn('"${CLAUDE_PLUGIN_ROOT}/hooks/%s"' % name, befehle)
            self.assertTrue(os.path.isfile(os.path.join(HIER, name)))


if __name__ == "__main__":
    unittest.main()
