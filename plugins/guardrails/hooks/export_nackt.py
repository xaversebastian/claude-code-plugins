#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""export_nackt.py: PreToolUse-Hook auf Bash, nur für Befehle mit `export` (Bedingung `if` in ~/.claude/settings.json).

Ein nacktes `export` (auch `export -p`, `builtin export`) gibt alle exportierten Variablen samt Werten aus; stehen Token
in der Umgebung, landen sie im Verlauf (Secrets sollen nie gelesen werden). Die Sperrliste kann das nicht ausdrücken: Claude
Code verkürzt `export FOO=bar` beim Abgleich zu `export`, ein deny `Bash(export)` traf darum auch jede Zuweisung.

Der Hook liest den Befehl wie bash: Zitate und Escapes aufgelöst (`"export"`, `\\export`, `$'export'`), `$(…)` und
Backticks auch in doppelten Zitaten und in Heredocs ohne zitiertes Endwort (bash führt sie dort aus), `bash -c`, `eval`
und Heredocs an eine Shell. Gesperrt ist `export` ohne Namen. `env`, `printenv`, `set`, `declare` und `typeset` sperrt
schon die Sperrliste. Grenze: ein Befehlsname aus einer Variablen (`$X`) bleibt unsichtbar; der Hook schützt vor dem
Fehlgriff, nicht vor Absicht. Exit 2 mit Grund an Claude, sonst 0; was er nicht lesen kann, sperrt er.
"""
import json
import os
import re
import sys

SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
# Programme, die den Rest ihrer Zeile als Befehl starten; dahinter zählt jede Shell.
HUELLEN = {"env", "timeout", "gtimeout", "nice", "nohup", "xargs", "sudo", "stdbuf", "caffeinate", "find"}
VORSPANN = {"builtin", "command", "exec", "nohup", "time", "!", "{", "}", "if", "then", "else", "elif", "do", "while",
            "until"}
ZUWEISUNG = re.compile(r"^[A-Za-z_]\w*(?:\[[^]]*\])?\+?=")
UMLEITUNG = re.compile(r"^\d*(?:&>>?|>>|>&|>\||<<<|<>|<&|>|<)")  # längere zuerst: kern() vergleicht das Ende
TRENNER = set(";&|()\n")
GRUND = ("Nacktes `export` gibt die Umgebung samt Werten aus (Secrets). Eine Variable setzen geht mit "
         "`export NAME=wert`; ob eine gesetzt ist, prüft `[ -n \"$NAME\" ] && echo ja`. Auch `export` in Backticks "
         "oder `$(…)` innerhalb doppelter Zitate oder eines Heredocs ohne `<<'EOF'` führt bash aus: solchen Text in "
         "einfache Zitate setzen oder die Commit-Nachricht mit `-F datei` geben.")


def schliessende(t, i):
    """Index der `)`, die eine `$(`-Klammer schließt (i zeigt hinter `$(`), sonst len(t)."""
    tiefe, n = 1, len(t)
    while i < n:
        c = t[i]
        if c == "\\":
            i += 2
            continue
        if c in "'\"":
            j = i + 1
            while j < n and t[j] != c:
                j += 2 if (c == '"' and t[j] == "\\") else 1
            i = j + 1
            continue
        if c == "(":
            tiefe += 1
        elif c == ")":
            tiefe -= 1
            if tiefe == 0:
                return i
        i += 1
    return n


def backtick_ende(t, i):
    """Index des schließenden Backticks ab i, sonst len(t)."""
    while i < len(t) and t[i] != "`":
        i += 2 if t[i] == "\\" else 1
    return min(i, len(t))


def doppelt(t, i, aus, tiefe, ende='"'):
    """Liest doppelt zitierten Text ab i (ende=None: Heredoc-Text bis zum Schluss); Befehle aus `$(…)` und Backticks
    kommen nach aus. Gibt (Text, Index hinter dem Ende) zurück."""
    teil, n = [], len(t)
    while i < n:
        c = t[i]
        if ende and c == ende:
            return "".join(teil), i + 1
        if c == "\\" and i + 1 < n and t[i + 1] in '$`"\\\n':
            teil.append("" if t[i + 1] == "\n" else t[i + 1])
            i += 2
        elif t.startswith("$(", i):
            k = schliessende(t, i + 2)
            aus.extend(befehle(t[i + 2:k], tiefe + 1))
            teil.append("§")
            i = k + 1
        elif c == "`":
            k = backtick_ende(t, i + 1)
            aus.extend(befehle(t[i + 1:k], tiefe + 1))
            teil.append("§")
            i = k + 1
        else:
            teil.append(c)
            i += 1
    return "".join(teil), n


def heredoc(t, i, ende, minus):
    """Heredoc-Text ab i bis zur Zeile `ende`; gibt (Text, Index dahinter) zurück."""
    zeilen, n = [], len(t)
    while i < n:
        j = t.find("\n", i)
        j = n if j < 0 else j
        zeile, i = t[i:j], min(j + 1, n)
        if (zeile.lstrip("\t") if minus else zeile) == ende:
            break
        zeilen.append(zeile)
    return "\n".join(zeilen), i


def kern(worte):
    """Wortliste ohne Umleitungen, führende Zuweisungen und Vorspann (`builtin`, `command`, `if`, …)."""
    rest, ueberspringen = [], False
    for w in worte:
        if ueberspringen:
            ueberspringen = False
            continue
        m = UMLEITUNG.match(w)
        if m:
            ueberspringen = m.end() == len(w)
            continue
        rest.append(w)
    while rest and (ZUWEISUNG.match(rest[0]) or rest[0] in VORSPANN):
        if rest.pop(0) in ("command", "time"):
            while rest[:1] == ["-p"]:  # `command -p befehl` startet den Befehl, `command -v name` sucht ihn nur
                rest.pop(0)
    return rest


def skript(args):
    """Das Skript hinter `-c` (auch `-lc`, `-ec`) einer Shell, sonst None."""
    for j, a in enumerate(args):
        if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", a):
            return args[j + 1] if j + 1 < len(args) else ""
    return None


def shells(k):
    """Stellen in der Wortliste k, an denen eine Shell oder `eval` startet, auch mit Pfad und hinter einer Hülle."""
    bis = len(k) if k and os.path.basename(k[0]) in HUELLEN else 1
    return [j for j, w in enumerate(k[:bis]) if os.path.basename(w) in SHELLS or w == "eval"]


def liest_eingabe(worte):
    """True, wenn der Befehl eine Shell ohne `-c` startet; sie führt aus, was auf stdin ankommt."""
    k = kern(worte)
    return any(k[j] != "eval" and skript(k[j + 1:]) is None for j in shells(k))


def eingebettet(worte):
    """Skripte, die der Befehl an eine Shell oder `eval` gibt: `-c`, `eval` und `<<<`."""
    k, aus = kern(worte), []
    for j in shells(k):
        s = " ".join(k[j + 1:]) if k[j] == "eval" else skript(k[j + 1:])
        if s:
            aus.append(s)
    if liest_eingabe(worte):  # mit `-c` ist der Here-String nur Eingabe
        aus += [w[3:] or " ".join(worte[j + 1:j + 2]) for j, w in enumerate(worte) if w.startswith("<<<")]
    return aus


def befehle(t, tiefe=0):
    """Jeder Befehl, den bash aus t ausführt, als Wortliste, auch aus `$(…)`, Backticks und Heredocs an eine Shell."""
    if tiefe > 8:
        raise ValueError("zu tief verschachtelt")
    aus, worte, wort, offen = [], [], None, []
    rohr = {}  # id(Wortliste) -> Wortliste des Befehls hinter `|`
    zitiert = False  # ob das laufende Wort ein Zitat enthält: `>''` hat ein (leeres) Ziel, `'>'` ist keine Umleitung
    i, n = 0, len(t)

    def dazu(s):
        nonlocal wort
        wort = (wort or "") + s

    def umleitung():
        return bool(wort) and not zitiert and UMLEITUNG.fullmatch(wort) is not None

    def wortende():
        nonlocal wort, zitiert
        if wort is not None:
            # leeres Ziel sichtbar machen, sonst nähme kern() das nächste Wort als Ziel
            worte.append(wort + "§" if zitiert and UMLEITUNG.fullmatch(wort) else wort)
            wort = None
        zitiert = False

    def befehlsende():
        nonlocal worte
        wortende()
        if worte:
            aus.append(worte)
        worte = []

    while i < n:
        c = t[i]
        if c == "\\":
            if not t.startswith("\n", i + 1):
                dazu(t[i + 1:i + 2])
                zitiert = True
            i += 2
        elif c in " \t":
            wortende()
            i += 1
        elif c == "#" and wort is None:
            j = t.find("\n", i)
            i = n if j < 0 else j
        elif c == "\n":
            befehlsende()
            i += 1
            for ende, zitiert, minus, besitzer in offen:
                text, i = heredoc(t, i, ende, minus)
                if not zitiert:
                    doppelt(text, 0, aus, tiefe, ende=None)
                stufen = [besitzer]
                while kern(stufen[-1])[:1] in (["cat"], ["tee"]) and id(stufen[-1]) in rohr:  # `cat <<EOF | bash`
                    stufen.append(rohr[id(stufen[-1])])
                if liest_eingabe(stufen[-1]):
                    aus.extend(befehle(text, tiefe + 1))
            offen = []
        elif t.startswith("&>", i):  # `&>f` und `&>>f` sind eine Umleitung, kein Befehlsende
            wortende()
            dazu("&>")
            i += 2
        elif umleitung() and (c == "&" and wort[-1] in "<>" or c == "|" and wort[-1] == ">"):
            dazu(c)
            i += 1
        elif c in TRENNER:
            wortende()
            links = worte
            befehlsende()
            if c == "|" and links and not t.startswith("||", i):
                rohr[id(links)] = worte
            i += 1
        elif t.startswith("<<<", i):
            if wort and (zitiert or not wort.isdigit()):
                wortende()
            wort, zitiert = "<<<", False
            i += 3
        elif t.startswith("<<", i):
            wortende()
            i += 2
            minus = t.startswith("-", i)
            i += minus
            while i < n and t[i] in " \t":
                i += 1
            j = i
            while j < n and t[j] not in " \t\n;&|()<>":
                j += 1
            roh = t[i:j]
            offen.append((re.sub(r"[\"'\\]", "", roh), bool(re.search(r"[\"'\\]", roh)), minus, worte))
            i = j
        elif c in "<>":  # beendet das Wort davor (`env>f`), außer der Nummer oder dem Anfang der Umleitung (`2>>f`)
            if wort is not None and (zitiert or not (wort.isdigit() or umleitung())):
                wortende()
            dazu(c)
            i += 1
        elif t.startswith("$'", i):
            j = i + 2
            while j < n and t[j] != "'":
                j += 2 if t[j] == "\\" else 1
            roh = t[i + 2:j]
            try:
                roh = roh.encode("latin-1", "backslashreplace").decode("unicode_escape")
            except (UnicodeError, ValueError):
                pass
            dazu(roh)
            zitiert = True
            i = j + 1
        elif c == "'":
            j = t.find("'", i + 1)
            j = n if j < 0 else j
            dazu(t[i + 1:j])
            zitiert = True
            i = j + 1
        elif c == '"':
            s, i = doppelt(t, i + 1, aus, tiefe)
            dazu(s)
            zitiert = True
        elif t.startswith("$(", i):
            k = schliessende(t, i + 2)
            aus.extend(befehle(t[i + 2:k], tiefe + 1))
            dazu("§")
            i = k + 1
        elif c == "`":
            k = backtick_ende(t, i + 1)
            aus.extend(befehle(t[i + 1:k], tiefe + 1))
            dazu("§")
            i = k + 1
        else:
            dazu(c)
            i += 1
    befehlsende()
    return aus


def leckt(t, tiefe=0):
    """True, wenn bash aus t ein `export` ohne Namen ausführt."""
    for worte in befehle(t, tiefe):
        k = kern(worte)
        if not k:
            continue
        if k[0] == "export" and all(a.startswith("-") for a in k[1:]):
            return True
        if any(leckt(s, tiefe + 1) for s in eingebettet(worte)):
            return True
    return False


def main():
    try:
        befehl = json.loads(sys.stdin.read())["tool_input"]["command"]
        gesperrt = leckt(befehl)
    except Exception as fehler:  # nicht lesbar heißt gesperrt
        print("export_nackt: Befehl nicht lesbar (%s), darum gesperrt." % type(fehler).__name__, file=sys.stderr)
        return 2
    if gesperrt:
        print(GRUND, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
