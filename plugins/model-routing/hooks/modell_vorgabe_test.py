#!/usr/bin/env python3
"""Tests for modell_vorgabe.py: the hook blocks a call of `model-routing:<agent>` whose `model` differs from the agent head,
and lets everything else pass. Run: python3 -I hooks/modell_vorgabe_test.py"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.realpath(__file__))
HOOK = os.path.join(HIER, "modell_vorgabe.py")
AGENTEN = os.path.join(os.path.dirname(HIER), "agents")


def lauf(payload, env=None):
    e = dict(os.environ)
    e.pop("MODEL_ROUTING_AGENTS", None)
    e.update(env or {})
    text = payload if isinstance(payload, str) else json.dumps(payload)
    r = subprocess.run([sys.executable, "-I", HOOK], input=text, capture_output=True, text=True, env=e)
    return r.returncode, r.stderr


def modell(name):
    with open(os.path.join(AGENTEN, name + ".md"), encoding="utf-8") as f:
        return re.search(r"(?m)^model: *(\S+)", f.read().split("---")[1]).group(1)


def aufruf(typ, **extra):
    return {"tool_name": "Agent", "tool_input": dict({"subagent_type": typ, "prompt": "x"}, **extra)}


class Vorgabe(unittest.TestCase):
    def test_jede_definition_sperrt_ein_abweichendes_modell(self):
        namen = [f[:-3] for f in os.listdir(AGENTEN) if f.endswith(".md")]
        self.assertGreaterEqual(len(namen), 7)
        for n in namen:
            rc, err = lauf(aufruf("model-routing:" + n, model="bogus"))
            self.assertEqual(rc, 2, n)
            self.assertIn(modell(n), err)
            self.assertIn("docs/routing.md", err)

    def test_gleiches_modell_oder_keines_laeuft_durch(self):
        for f in os.listdir(AGENTEN):
            if f.endswith(".md"):
                n = f[:-3]
                self.assertEqual(lauf(aufruf("model-routing:" + n, model=modell(n)))[0], 0, n)
                self.assertEqual(lauf(aufruf("model-routing:" + n))[0], 0, n)

    def test_fremde_typen_laufen_durch(self):
        self.assertEqual(lauf(aufruf("Explore", model="opus"))[0], 0)            # built-in, no prefix
        self.assertEqual(lauf(aufruf("worker-haiku", model="opus"))[0], 0)       # no prefix: not ours
        self.assertEqual(lauf(aufruf("other-plugin:worker-haiku", model="opus"))[0], 0)
        self.assertEqual(lauf(aufruf("model-routing:gibt-es-nicht", model="opus"))[0], 0)
        self.assertEqual(lauf(aufruf("model-routing:../x", model="opus"))[0], 0)  # no path tricks

    def test_kaputte_eingabe_sperrt_nie(self):
        for roh in ("", "kein json", "[]", '{"tool_input": "x"}', '{"tool_input": {"model": 5, "subagent_type": 7}}'):
            self.assertEqual(lauf(roh)[0], 0, roh)

    def test_agentenordner_ueberschreibbar(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "x.md"), "w", encoding="utf-8") as f:
                f.write("---\nname: x\nmodel: sonnet\n---\nBody\n")
            self.assertEqual(lauf(aufruf("model-routing:x", model="opus"), {"MODEL_ROUTING_AGENTS": d})[0], 2)
            self.assertEqual(lauf(aufruf("model-routing:x", model="sonnet"), {"MODEL_ROUTING_AGENTS": d})[0], 0)


class Aufbau(unittest.TestCase):
    def test_hooks_json_ruft_den_hook_ueber_die_plugin_wurzel(self):
        with open(os.path.join(os.path.dirname(HIER), "hooks", "hooks.json"), encoding="utf-8") as f:
            h = json.load(f)["hooks"]["PreToolUse"][0]
        self.assertEqual(h["matcher"], "Agent|Task")
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/modell_vorgabe.py", h["hooks"][0]["command"])

    def test_jeder_agent_hat_modell_und_stufe(self):
        for f in os.listdir(AGENTEN):
            if f.endswith(".md"):
                with open(os.path.join(AGENTEN, f), encoding="utf-8") as fh:
                    kopf = fh.read().split("---")[1]
                self.assertRegex(kopf, r"(?m)^model: *(haiku|sonnet|opus)$", f)
                self.assertRegex(kopf, r"(?m)^effort: *(low|medium|high|xhigh)$", f)


if __name__ == "__main__":
    unittest.main()
