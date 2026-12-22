<!-- Generated from the maintainer's source by scripts/sync.sh; do not edit here. -->
# Routing: welche Arbeit auf welches Modell und welche Stufe

Modell und Stufe stehen im Kopf der Agent-Definition (`agents/<name>.md`). Der Hook `modell_vorgabe` sperrt einen Agent-Aufruf, dessen `model` vom Kopf abweicht; der Aufruf lässt `model` weg und wählt den Agenten der Zeile. Diese Tabelle wird aus den Köpfen erzeugt.

| Agent (`model-routing:<name>`) | Modell | Stufe | Wofür |
|---|---|---|---|
| `Explore` | claude-haiku-5-5 | high | Suchagent ohne Schreibwerkzeuge (Write, Edit, NotebookEdit gesperrt; Bash und MCP bleiben offen, gelesen wird nach dem Auftrag). |
| `worker-haiku` | claude-haiku-5-5 | high | Fuer Textstapel, die die Sitzung sonst mit Lesen fuellen wuerden: Lesen, Inventur, Extraktion, Klassifikation und Zusammenfassung ueber viele Dateien, Logs, Mitschriften oder Postfaecher; ein, zwei Dateien liest die Sitzung selbst. |
| `general-purpose` | claude-sonnet-5-6 | medium | Erster Writer fuer jeden Bau mit Abnahme, sobald er mehr als eine Datei oder einen Pruefbefehl braucht: Bugfix, Verhalten, mehrere Dateien, Messung mit Skripten, Tests und Doku dazu. |
| `worker-sonnet-urteil` | claude-sonnet-5-6 | high | Worker fuer Bau mit Urteil: Ursachenanalyse ausserhalb von Migration, Sicherheit, RLS, Auth und Zahlung, Abwaegung, den Rest einer Karte nach ihrem kritischen Teil, Recherche Belegen (Quellenurteil, Zahlentreue) und Bestaetigen roter Funde. |
| `worker-opus` | claude-opus-5-6 | medium | Worker fuer die Gegenpruefung der Arbeit eines anderen Modells oder Werkzeugs (Auftrag: lesen und berichten, nicht aendern) und den einmaligen Fehlschlag-Lauf einer an der Abnahme gescheiterten Karte (schreibt). |
| `worker-opus-high` | claude-opus-5-6 | high | Worker fuer einen Plan, den die Sitzung abgibt, und den kritischen Teil einer Karte samt Test und Ursachenanalyse dort (Migration, Sicherheit, RLS, Auth, Zahlung). |

Medium ist die Regel und findet so viel wie high und xhigh, rund 30 % schneller und 20 bis 40 % billiger. high, wo ein Fehler teuer ist (Geld, Sicherheit, Migration, Plan) und bei Gestaltung; xhigh für lange selbständige Arbeit über 30 Minuten und Texte an Kundinnen und Öffentlichkeit. Reicht medium nicht, erst eine bessere Karte, dann die nächste Stufe.

Fehlschlag: Eine Karte, die an der Abnahme scheitert, läuft einmal eine Stufe höher (Haiku, dann Sonnet medium, dann Sonnet high, dann Opus medium mit worker-opus), danach zurück an die Sitzung.
