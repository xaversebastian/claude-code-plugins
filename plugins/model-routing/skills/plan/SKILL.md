---
name: plan
description: "Für jeden PLAN.md mehrschrittiger Arbeit: Ziel und Abnahme genau, Weg offen, wo Urteil nötig ist. Komplex heißt: ein Urteil trägt die Abnahme oder Schritte lassen sich nicht in einem Zug prüfen; dann schreibt der Planer den Plan. Planer: Opus high (Agent `worker-opus-high`); Gerüst: references/skelett.md. Use when: Plan, PLAN.md, Karten schneiden, vor dem ersten Worker."
---
<!-- Generated from the maintainer's source by scripts/sync.sh; do not edit here. -->

Gerüst: `${CLAUDE_PLUGIN_ROOT}/skills/plan/references/skelett.md`; `PLAN.md` liegt im Stand-Ordner des Auftrags. Kartenschema: `${CLAUDE_PLUGIN_ROOT}/skills/plan/references/kartenschema.md`. Planer ist Opus high (Kopfzeile `Plan: Claude Opus high, <Sitzung oder Aufruf>`); Modell und Stufe je Karte stehen in `${CLAUDE_PLUGIN_ROOT}/docs/routing.md`. Abgenommen wird nur so weit, wie der Beleg reicht: Test, Commit, Deploy, Readback und Abnahme sind getrennte Schritte, Nichtgelaufenes wird genannt.
