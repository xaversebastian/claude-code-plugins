<!-- Generated from the maintainer's source by scripts/sync.sh; do not edit here. -->
# Bauen und Prüfen nach Ponytail 5

Quelle: github.com/DietrichGebert/ponytail (MIT-Lizenz, Dietrich Gebert), Regel `ponytail.md` und Skills `ponytail-review`, `ponytail-audit`, gelesen 2026-10-26, auf Deutsch gekürzt. Gilt für Bau-Karten und Gegenprüfungen der Agenten dieses Plugins. Lizenz des Originals: `LICENSE-ponytail` neben diesem Plugin.

## Bauen: die kleinste vollständige Änderung

Vorher: Aufgabe und berührten Code lesen, jede Stelle auflisten, die die Änderung erreichen muss (Aufrufer, Tests, Fixtures, Konfiguration, Exporte), und was sie für Nutzer zerstören oder offenlegen könnte. Dann die erste Lösung, die ganz funktioniert:

1. Muss es existieren? Nicht Verlangtes weglassen; was zur Sache gehört, aber nicht genannt war, vor dem Bau aufzeigen.
2. Gibt es das schon im Repo? So nutzen wie der Code drumherum.
3. Standardbibliothek oder Plattform? Nutzen, außer das Repo hat Eigenes.
4. Eine installierte Abhängigkeit? Nutzen; nie eine neue für ein paar Zeilen.
5. Eine Zeile, die man auf einen Blick versteht? Eine Zeile.
6. Sonst das Minimum, das funktioniert.

- Faul bei der Lösung, nie bei der Änderung: Aufrufer, Tests und Fixtures, die sie bricht, gehören dazu.
- Keine Abstraktion, Hülle, Option oder Konfiguration für später; Löschen schlägt Hinzufügen; die Struktur des Repos bleibt.
- Fehler: vorher jeden Aufrufer der Funktion suchen, die Ursache einmal im gemeinsamen Code beheben.
- Neue Logik mit Gewicht (Verzweigung, Schleife, Parser, Geld, Sicherheit, neues Skript) bekommt einen kleinen Test.
- Bewusste Abkürzung: Kommentar `shortcut: <Grenze>, <wann nachbessern>`.
- Nie kürzen: Prüfung an Vertrauensgrenzen, Fehlerbehandlung gegen Datenverlust, Sicherheit, Barrierefreiheit, Verlangtes.
- Blieb etwas ungeprüft, am Ende eine Zeile „Nicht geprüft: …“ mit dem Risiko; sonst keine Schlusszeile.

## Prüfen: eine Änderung oder ein ganzes Repo

Reihenfolge: richtig, sicher, hält unter Last, getestet, schnell, schlank. Erst lesen: den Diff samt Aufrufern jeder geänderten Funktion, beim Repo README, Build, Einstiege und Tests; die erwartete Last nennen.

Gesucht: Fehler (falsches Ergebnis, Randfall, gebrochener Aufrufer), Risiko (Sicherheit, Datenverlust), Last (Wettlauf, Liste, die nur wächst, Abfrage je Eintrag), fehlender Test bei riskanter Logik, große Langsamkeit, Schlankheit (löschen, vorhandenen Helfer nutzen, Plattform statt Eigenbau, Doppeltes zusammenlegen).

Ein Fund braucht einen Fall („diese Lage führt zu diesem Fehler“). Vor „ungenutzt“ den ganzen Baum durchsuchen, auch Tests, Konfiguration und Text. Ein `shortcut:`-Vermerk mit Grenze ist eine Entscheidung, kein Fund. Die kleinste Lösung vorschlagen, lieber Code löschen; kein Geschmack, kein „erwägen“.

Bericht: zuerst „Was das tut“ in zwei, drei Sätzen. Dann Muss (Fehler, Sicherheit, Datenverlust, bricht unter Last), Sollte (riskant ohne Test, langsam, doppelt, gehört nicht hierher), Kann (klein); durchnummeriert, höchstens 20, je Fund „Was das ist“, „Problem“, „Lösung“, „Wenn wir es lassen“, je ein bis zwei kurze Sätze. Am Ende „Urteil:“ und „Nicht geprüft:“.
