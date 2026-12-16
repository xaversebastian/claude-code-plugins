#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""Test für export_nackt.py: gesperrt ist jedes `export` ohne Namen, das bash ausführt; frei sind Zuweisungen und
`export` als bloßer Text; was der Hook nicht lesen kann, sperrt er."""
import json
import os
import subprocess
import sys
import tempfile

SKRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "export_nackt.py")

GESPERRT = (
    "export", "export -p", "  export  ", "export --", "export | head", "cd x && export", "echo a; export",
    "echo ok\nexport", "(export)", "FOO=1 export", "builtin export", "command export", "if true; then export; fi",
    "export > env.txt", "export 2>&1 | head", "cat <(export)",
    # Zitate und Escapes löst bash auf
    "\"export\"", "'export'", "\\export", "e\\xport", "$'export'", "$'\\x65xport'",
    # Ersetzungen führt bash aus, auch in doppelten Zitaten und offenen Heredocs
    "echo $(export)", "x=$(builtin export -p)", "echo \"$(export)\"", "echo `export`",
    "git commit -m \"Sperre `export` weg\"", "cat > f.md <<EOF\n`export`\nEOF", "cat <<-EOF\n\t$(export)\n\tEOF",
    # Shell im Befehl
    "bash -c 'export'", "sh -c \"export | head\"", "bash -lc export", "eval export", "eval 'export -p'",
    "/bin/bash -c 'export'", "/bin/zsh -lc export", "env bash -c 'export'", "env -u X A=1 bash -c export",
    "timeout 5 bash -c 'export'", "ls | xargs -I{} sh -c 'export'", "bash <<< 'export'", "bash <<<export",
    "/bin/bash <<'EOF'\nexport\nEOF", "timeout 5 bash <<'EOF'\nexport\nEOF", "bash -c 'export'>f",
    # Gegenprüfung 30.11.: Option hinter `command`, Heredoc durch eine Pipe an eine Shell
    "command -p export", "command -p bash -c 'export'", "time -p export", "cat <<'EOF' | bash\nexport\nEOF",
    "cat <<'EOF' | tee f | /bin/sh\nexport\nEOF", "cat <<'EOF'|bash -s\nexport\nEOF",
    # Umleitung ohne Leerzeichen davor
    "bash <<<\"\" -c 'export'", "bash <<<'' -c 'export'", "bash <<<$'' -c 'export'", "export <<<''", "> '' export",
    ">'' export", ">\"\" export", "2>'' export", "<'' bash -c export", ">|f export", "export >|f", ">| f export", "export >| f",
    "bash >| f -c 'export'", "<> f export", ">& f export", "bash &>f -c 'export'", "bash&>> f -c 'export'", "export &>f", "export&>>f",
    "&>f export", "export &", "echo '>'&export",
    "export>f", "export>&1", "export 2>>f", "export <<<x", "export <<< x",
    "bash <<'EOF'\nexport\nEOF", "zsh -s <<EOF\necho a\nexport\nEOF",
)
FREI = (
    "export FOO=bar", "export FOO", "export -n FOO", "export PATH=\"$HOME/bin:$PATH\" && npm ci",
    "export FOO=\"a b\"; echo ok", "git log --format=export", "grep -rn export src", "npm run export", "echo export",
    "exporter", "command -v export", "for w in export import; do echo $w; done", "echo a # export", "# export",
    "git commit -m \"Sperre Bash(export) weg\"", "echo '(export)'", "echo '`export`'", "echo \"\\`export\\`\"",
    "python3 - <<'EOF'\nprint('Bash(export)')\nexport\nEOF\necho ok", "cat > f.md <<'EOF'\n`export`\nEOF",
    "export A=1>f", "echo 'a>export'", "echo a>export", "echo '>' export", "echo \\> export", "echo x >|export",
    "echo x >''export", "echo ''>export", "timeout 5 npm run export", "/bin/bash -c 'export X=1'",
    "cat <<<export", "env A=1 grep export src", "bash -c 'echo hi' <<< 'export'", "command -v -p export",
    "cat <<'EOF' | grep x\nexport\nEOF", "cat <<'EOF' || bash\nexport\nEOF", "cat <<'EOF' | bash -c 'cat'\nexport\nEOF",
    "python3 - <<'EOF' | bash\nexport\nEOF",
    "cat <<EOF\nexport\nEOF", "bash -c 'export X=1; echo $X'", "git commit -F /tmp/nachricht.txt",
)


def lauf(eingabe):
    r = subprocess.run([sys.executable, "-I", SKRIPT], input=eingabe, capture_output=True, text=True, timeout=20)
    return r.returncode


def test():
    for befehl in GESPERRT:
        assert lauf(json.dumps({"tool_input": {"command": befehl}})) == 2, befehl
    for befehl in FREI:
        assert lauf(json.dumps({"tool_input": {"command": befehl}})) == 0, befehl
    assert lauf("kein json") == 2
    assert lauf(json.dumps({"tool_input": {"command": "echo $(" * 20 + "export"}})) == 2
    print("ok export_nackt (%d gesperrt, %d frei)" % (len(GESPERRT), len(FREI)))


def test_gegen_bash():
    """Was bash wirklich ausführt, muss der Parser sehen (30.11.: zwei Rückschritte bei Umleitungen, die kein fester Fall
    zeigte). Anstelle von `export` läuft `marke`, ein Skript im Wegwerf-Ordner, das nur eine Zeile protokolliert."""
    sys.path.insert(0, os.path.dirname(SKRIPT))
    import export_nackt
    umleitungen = [o + z for o in (">", ">>", "2>", ">|", "<", "<<<", "&>", "<>") for z in ("f", " f", "''", " ''f")]
    vorlagen = ("C%s", "%s C", "bash %s -c 'C'", "bash -c 'C'%s", "echo a%s; C", "echo '>'%s\nC")
    lief = 0
    with tempfile.TemporaryDirectory() as d:
        log, marke = os.path.join(d, "log"), os.path.join(d, "marke")
        with open(marke, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n[ $# -eq 0 ] && echo x >> '%s'\nexit 0\n" % log)
        os.chmod(marke, 0o755)
        for befehl in (v % u for v in vorlagen for u in umleitungen):
            for pfad in (log, os.path.join(d, "f")):
                open(pfad, "w").close()
            subprocess.run(["/bin/bash", "-c", befehl.replace("C", "marke")], cwd=d, stdin=subprocess.DEVNULL,
                           env={"PATH": d + ":/usr/bin:/bin"}, capture_output=True, timeout=20)
            if os.path.getsize(log):
                lief += 1
                assert export_nackt.leckt(befehl.replace("C", "export")), befehl
    assert lief > 100, lief
    print("ok gegen bash (%d Schreibweisen)" % lief)


if __name__ == "__main__":
    test()
    test_gegen_bash()
