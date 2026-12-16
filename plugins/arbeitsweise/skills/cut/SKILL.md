---
name: cut
description: "Nur wenn eine Aufgabe nicht in eine Sitzung passt: Übergabedatei unter ~/.claude/handoff, Zeiger, Startzeile für die neue Sitzung. Use when: /cut, Aufgabe sprengt die Sitzung; nie nur zum Token-Sparen."
---
<!-- Generated from the maintainer's source by scripts/sync.sh; do not edit here. -->

Der Skill schreibt eine Übergabedatei, die allein reicht, und die Startzeile.

## Übernahme in der neuen Session
Datei lesen, Belegpfade prüfen (fehlender Beleg: `UNKNOWN`), im Kopf `status: uebernommen`, `uebernommen: <Zeit>`, `uebernommen_von: <eigene Kennung>` setzen, „übernommen“ melden, weiterarbeiten.

## Übergabeformat `handoff.v1`

Ablage `~/.claude/handoff/<datum>-<kurzname>.md` (Ordner 700), Kopf als YAML, Freitext in doppelten Anführungszeichen. Jeder Stand mit Belegpfad, sonst `UNKNOWN`. Laufende Subagenten, Workflows und Hintergrundbefehle stehen mit Kennung und Ausgabedatei darin; sie laufen weiter, die neue Session liest ihre Ausgabedateien.

~~~markdown
---
schema: handoff.v1
art: cut
status: offen
erstellt: <YYYY-MM-DDTHH:MM:SS+ZZZZ, lokale Zeitzone>
kurzname: <kurzname>
repo: <repo>
arbeitsort: <absoluter Pfad des Arbeitsorts der alten Session>
branch: <Branch im Arbeitsort, detached oder keiner>
auftrag: <absoluter Pfad der Auftragsdatei oder keiner>
stand_ordner: <absoluter Pfad oder keiner>
rolle: "<Rolle laut Auftrag>"
modelle: "<Modell und Denkstufe je Rolle>"
flaeche: <claude | manuell>
sitzung_alt: <Kennung oder UNKNOWN>
naechster_schritt: "<ein Satz>"
---

# Übergabe <kurzname>
## Übernahme
Diese Datei ist SoT der neuen Session; Ablauf im Skill cut. Auftrag: <Pfad oder keiner, dann das Ziel in einem Satz>. Arbeitsort: <arbeitsort>, Branch <branch>, dort mit git -C arbeiten.

## Auftrag
## Laufende Subagenten und Workflows
## Stand je Arbeitspaket
## Entscheidungen
## Geänderte Pfade
## Offene Klickpunkte
## Letzte Worte des Auftraggebers (wörtlich)
## Nächster Schritt
## Startzeile
~~~

Abschnitte: Auftrag mit Rolle, Modellen, Stand-Ordner in je einer Zeile; Subagenten als Tabelle Kennung, Art, Aufgabe, Ausgabedatei, Erwartet, sonst `keine`; Stand je Paket als Tabelle Paket, Stand (erledigt, läuft, offen, UNKNOWN), Beleg; Entscheidungen mit Grund und Beleg; Geänderte Pfade als Tabelle Pfad, Art, Commit (Kurzhash oder uncommittet); Klickpunkte oder `keine`; Worte des Auftraggebers höchstens die letzten drei, Secrets, Mailadressen, PII und Gesundheitsangaben als [entfernt].

## Zeigerformat `handoff_pointer.v1`

Datei `latest-<repo>.md` im selben Ordner, überschreibt den alten Zeiger. Kopf: `schema: handoff_pointer.v1`, `repo`, `ziel` (absoluter Pfad der Übergabedatei), `erstellt`, `status: offen`; darunter „Jüngste Übergabe für <repo>: <Pfad>“.

## Startzeile

Eine Zeile als Codeblock in der Schlussnachricht, höchstens 350 Zeichen:
```text
Lies zuerst <absoluter Pfad der Übergabedatei> und übernimm diese Session; Datei ist SoT. Rolle: <Rolle>, Modell: <Modell und Denkstufe der neuen Session>.
```
