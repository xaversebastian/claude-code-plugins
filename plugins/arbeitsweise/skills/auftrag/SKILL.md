---
name: auftrag
description: "Schreibt einen Auftrag für eine neue Sitzung: Worte, Ziel und Kontext statt Weg und Regeln, als Startzeile, wenn nötig mit Datei. Use when: /auftrag, Auftrag für eine neue Sitzung, Folgeauftrag, Startprompt, brief for a new session."
---
<!-- Generated from the maintainer's source by scripts/sync.sh; do not edit here. -->
# auftrag

Wer einer neuen Sitzung Arbeit übergibt, schreibt einen Auftrag mit Ziel und Kontext, nicht mit Weg oder Regeln; wie sie hinkommt, wählt die neue Sitzung. Der Skill fragt nichts.

## Inhalt

Ein Auftrag gibt Kontext, keine Vorschriften; Grenzen, Regeln, Prüfformen und Abläufe kommen aus dem System (Regeln, Skills, Agent-Definitionen), nicht aus dem Auftrag.

- **Worte:** was die Auftraggeberin oder der Auftraggeber dazu gesagt hat, wörtlich und mit Datum.
- **Ziel:** was am Ende wahr ist und woran man es merkt.
- **Kontext, den das System nicht liefert:** Vorgeschichte, Entscheidungen, Orte und Zugänge, die in keiner Datei stehen. Was Repo, Regeln oder Verlauf schon sagen, kommt nicht hinein.

Keine Schritte, keine Erklärung des Wegs, keine Annahmen; Offenes steht als `UNKNOWN` da. Zeiger statt Anleitung: Datei und Zeile, Fall mit Nummer, fertige Arbeit als Vorbild. Keine Schlüssel, keine Kundendaten, keine Mailadressen. Meist reichen drei Sätze.

## Ablage und Startzeile

1. In einem Repo mit Ort für Aufträge (steht in `AGENTS.md`, `CLAUDE.md` oder `README`): Datei dort anlegen, vorhandene nie überschreiben. Ohne Ort, im Chat oder in Cowork: den ganzen Auftrag als Codeblock ausgeben, nichts schreiben.
2. Startzeile als Codeblock: `Lies <Pfad> und bring das Ziel darin zustande.` Ohne Datei trägt die Startzeile selbst Worte, Ziel und Kontext.

Lokal fehlt: Sichern oder Committen der Auftragsdatei und die Wahl von Modell und Stufe regelt das jeweilige Repo, nicht dieser Skill. Nicht für Aufträge an Unteragenten, die eine Sitzung selbst startet.
