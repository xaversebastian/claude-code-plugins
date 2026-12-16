#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""Test für worktree_repo.py: Worker-Arbeitskopie im Repo der Sitzung, nicht im Repo nach einem `cd`."""
import json
import os
import subprocess
import sys
import tempfile

SKRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "worktree_repo.py")


def lauf(eingabe):
    r = subprocess.run([sys.executable, "-I", SKRIPT], input=eingabe, capture_output=True, text=True, timeout=30)
    return r.returncode, r.stderr


def git(*args):
    subprocess.run(["git", *args], check=True, capture_output=True)


def test():
    with tempfile.TemporaryDirectory() as t:
        t = os.path.realpath(t)
        a, b, ohne = os.path.join(t, "repo-a"), os.path.join(t, "repo-b"), os.path.join(t, "ohne-git")
        for r in (a, b):
            git("init", "-q", r)
            git("-C", r, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x")
        os.makedirs(os.path.join(a, "web"))
        os.makedirs(ohne)
        wt = os.path.join(t, "wt-a")
        git("-C", a, "worktree", "add", "-q", wt)
        mitschrift = os.path.join(t, "s.jsonl")
        with open(mitschrift, "w") as f:
            f.write(json.dumps({"type": "summary"}) + "\n")
            f.write(json.dumps({"type": "user", "cwd": os.path.join(a, "web"), "message": {"content": "x"}}) + "\n")
            f.write(json.dumps({"type": "user", "cwd": b, "message": {"content": "y"}}) + "\n")

        def agent(cwd, pfad=mitschrift, **felder):
            return lauf(json.dumps({"tool_name": "Agent", "cwd": cwd, "transcript_path": pfad,
                                    "tool_input": dict({"prompt": "P", "isolation": "worktree"}, **felder)}))
        # Fall vom 09.11.: nach `cd` ins andere Repo stoppt der Worker mit Weg zurück
        code, g = agent(b)
        assert code == 2 and b in g and a in g and "cd " in g and "Worktree-Repo: %s" % b in g, (code, g)
        # im Repo der Sitzung, auch im Unterordner oder in einem seiner Worktrees: durch
        assert agent(a)[0] == 0
        assert agent(os.path.join(a, "web"))[0] == 0
        assert agent(wt)[0] == 0
        # ohne Worktree, gewollt anderes Repo, außerhalb von Git, ohne Mitschrift: durch
        assert agent(b, isolation=None)[0] == 0
        assert lauf(json.dumps({"tool_name": "Agent", "cwd": b, "transcript_path": mitschrift,
                                "tool_input": {"prompt": "P"}}))[0] == 0
        assert agent(b, prompt="Bau X.\nWorktree-Repo: %s\n" % b)[0] == 0
        assert agent(b, prompt="Worktree-Repo: %s" % a)[0] == 2
        assert agent(ohne)[0] == 0
        assert agent(b, pfad=os.path.join(t, "fehlt.jsonl"))[0] == 0
    assert lauf("kein json")[0] == 0
    assert lauf("[]")[0] == 0
    assert lauf(json.dumps({"tool_input": "x"}))[0] == 0
    print("ok worktree_repo")


if __name__ == "__main__":
    test()
