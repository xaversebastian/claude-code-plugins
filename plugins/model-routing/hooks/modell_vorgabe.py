#!/usr/bin/env python3
# Generated from the maintainer's source by scripts/sync.sh; do not edit here, change the source and run --holen.
"""modell_vorgabe.py: PreToolUse hook (matcher Agent). Blocks an agent call that sets `model` differently from the
head of the plugin's own agent definition (`model-routing:<name>`); the model belongs to the definition, the call leaves it out.
Built-in agents, agents of other plugins and calls without `model` pass. Errors never block: exit 0.
Agent folder: ../agents relative to this file, override with MODEL_ROUTING_AGENTS. Exit 2 with the reason on stderr, else 0.
"""
import json
import os
import re
import sys

AGENTEN = os.environ.get("MODEL_ROUTING_AGENTS") or os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "agents")
ROUTING = "docs/routing.md"
PREFIX = "model-routing:"


def modell_vorgabe(d):
    """Grund, wenn ein Agent-Aufruf `model` setzt und vom Kopf der Definition abweicht, sonst leer.
    Das Modell steht in der Definition; jede Zeile in docs/routing.md hat ihre eigene. Fork und Typen ohne Datei laufen durch."""
    e = d.get("tool_input")
    if not isinstance(e, dict):
        return ""
    wunsch, typ = e.get("model"), e.get("subagent_type") or ""
    if not isinstance(typ, str) or not typ.startswith(PREFIX):   # eingebaute Agenten und fremde Plugins: nicht unsere Sache
        return ""
    typ = typ[len(PREFIX):]
    if not isinstance(wunsch, str) or not wunsch or not isinstance(typ, str) or not re.fullmatch(r"[\w-]+", typ):
        return ""
    try:
        with open(os.path.join(AGENTEN, typ + ".md"), encoding="utf-8") as f:
            kopf = f.read().split("---")[1]
    except (OSError, IndexError):
        return ""
    m = re.search(r"(?m)^model: *(\S+)", kopf)
    if not m or wunsch in m.group(1):   # im Kopf steht die volle Kennung, der Aufruf nennt die Familie
        return ""
    return ("Agent-Aufruf mit model: %s, die Definition %s läuft auf %s. Das Modell steht im Kopf der Definition "
            "(%s); nimm den Unteragenten der Zeile und lass `model` weg: Plan und kritischer Teil worker-opus-high, "
            "Gegenprüfung worker-opus, Bau general-purpose, mit Urteil worker-sonnet-urteil, Textstapel worker-haiku, "
            "Suche Explore. Gestaltung bleibt in der Sitzung." % (wunsch, typ, m.group(1), ROUTING))


def main():
    try:
        d = json.load(sys.stdin)
        grund = modell_vorgabe(d) if isinstance(d, dict) else ""
    except Exception:  # noqa: BLE001 - ein Fehler im Hook darf nie einen Aufruf aufhalten
        return 0
    if grund:
        print(grund, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
