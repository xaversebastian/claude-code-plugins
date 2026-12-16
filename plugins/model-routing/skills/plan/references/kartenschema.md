<!-- Generated from the maintainer's source by scripts/sync.sh; do not edit here. -->
# Kartenschema für Aufträge an Unteragenten

Eine Karte gibt dem Worker Ziel und Kontext, keine Vorschriften; Unteragenten arbeiten möglichst frei, Grenzen und Regeln kommen aus dem System. Aufbau nach Skill `auftrag` (Plugin arbeitsweise):

```
Karte <key>: <Ziel in ein bis zwei Sätzen, die Worte des Auftraggebers wörtlich, wofür das Ergebnis da ist>
Ort: <Worktree und Zweig; die Dateien dieser Karte, wenn andere Karten daneben schreiben>
Kontext: <nur was das System nicht liefert: Ist-Stand mit Datei:Zeile, wo er Suche spart, Vorbild, was andere Karten von dieser brauchen>
Abnahme: <woran die Sitzung das Ergebnis erkennt: Befehl mit erwartetem Ergebnis, Wert mit Grenze, Bild mit Seite und Breite>
```

Nicht in die Karte: Grenzen, Testpflicht, Prüfform, Ablauf. Schutzpfade und Sperren setzen Hooks durch, Bauen und Prüfen regelt Ponytail (`${CLAUDE_PLUGIN_ROOT}/docs/ponytail.md`), den Rest die Definition des Workers. Modell und Stufe wählt die Sitzung nach `${CLAUDE_PLUGIN_ROOT}/docs/routing.md` und gibt sie beim Start mit, nicht im Text.
