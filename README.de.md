# Claude:Code Workflow Helper for Linux

*[English version](README.md)*

**Claude-Cockpit** ist ein kleines Programm für Linux, in dem [Claude Code](https://code.claude.com) in Tabs läuft –
mit Session-Liste, Wächter, Makros, Workflow-Ketten und Kontowechsel. Oberfläche auf Deutsch und Englisch.

![Makrokette bearbeiten](docs/kette.png)

> Inoffizielles Hobbyprojekt, nicht von Anthropic und nicht mit Anthropic verbunden. „Claude“ ist eine Marke von
> Anthropic. Gebaut mit Claude Code. Beta, Benutzung auf eigene Gefahr.

## Installation

Getestet mit Linux Mint 22 (Cinnamon, X11) und Claude Code 2.1.353. Claude Code muss installiert sein.

    sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91 gir1.2-notify-0.7
    git clone https://github.com/artetremo-cell/claude-code-workflow-helper-for-linux.git
    cd claude-code-workflow-helper-for-linux
    ./install.sh ~/mein-arbeitsordner --zentrale --autostart   # beides freiwillig

## Was es kann

- **Tabs:** grün = bereit, orange = arbeitet, rot = wartet auf dich, blau = Hintergrundaufgabe läuft.
  Beim nächsten Start sind die Tabs wieder da. Das + hinter dem letzten Tab öffnet eine neue Session.
- **Liste links:** alle gespeicherten Sessions (wie /resume), mit Suche. Doppelklick öffnet.
- **Zentrale** (Handy-Knopf oben, an- und ausschaltbar, normalerweise aus): fester erster Tab mit Remote Control. Vom Handy aus kannst du dort neue Sessions
  öffnen, alte fortsetzen, Nachrichten schicken, nachsehen, stoppen, Makros starten und das Cockpit neu
  starten (mit Warnung, wenn noch etwas läuft). Neue Sessions erscheinen von
  selbst einzeln auf dem Handy. Beginnt bei jedem Start frisch. Wer Zugriff auf dein Claude-Konto hat, kann damit
  deinen PC bedienen, also das Konto gut absichern.
  Der Tab lässt sich verstecken (Auge am Tab, zurück über den Handy-Knopf), die Zentrale läuft dann weiter.
  Beendete Zentrale-Sessions landen als Text in `~/.config/claude-cockpit/zentrale-protokoll` (eine Datei je Monat:
  Nachrichten, Antworten, Befehle), danach wird ihr Transkript **gelöscht**. Andere Sessions sind davon nie betroffen.
- **Für später:** Session merken (Lesezeichen-Knopf oder Rechtsklick auf Tab oder Verlauf), mit Name, Notiz und
  Datum. Das Cockpit hebt eine eigene Kopie auf und holt die Session zurück, falls Claude Code sie gelöscht hat
  (das macht es normalerweise nach 30 Tagen). Weg ist sie erst, wenn du sie abhakst.
- **Konto:** Logins speichern und wechseln. Beim Wechsel werden die Tabs beendet, der Login getauscht
  und dieselben Sessions wieder geöffnet. Alle Konten nutzen dasselbe ~/.claude.
- **Modell:** schickt `/model …` an die aktuelle Session (wird auch Standard für neue Sessions).
  Der Pfeil daneben klappt feste Versionen auf (z. B. Opus 5.5); ohne Version gilt immer die neueste.
- **Makros:** Bitten an Claude als Knopf speichern oder planen (in X Min, um Uhrzeit, alle X Min).
  Läuft nur, solange das Cockpit offen ist. Wartet, bis die Session bereit ist, und beantwortet nie Rückfragen.
  Auch „wenn eine Session fertig ist“: A fertig → Bitte an A, B oder eine neue Session, 1 bis 99 Mal.
  Limit, Fehler, Abbruch mit Esc und noch laufende Hintergrundbefehle zählen nicht als fertig.
  Fertige Makros/Ketten als `*.json` in ~/.config/claude-cockpit/makros-neu werden von selbst übernommen.
- **Makroketten:** mehrere Schritte nacheinander, jeweils in derselben oder einer neuen Session. Jeder Schritt startet
  wahlweise, wenn der vorige wirklich fertig ist, X Min danach oder X Min nach dessen Start (auch parallel). Bei Fehler, Esc oder Neustart hält die Kette an; im Makro-Menü
  lässt sie sich fortsetzen (▶), weiterschalten (⏭) oder beenden (✕). Ketten lassen sich planen wie Makros.
- **Limit:** Ist ein Limit erreicht, wartet das Cockpit bis zum Reset plus 3 Minuten. Macht Claude dann nicht von
  selbst weiter, schickt es „mach weiter“. Abschaltbar im Makro-Menü; gilt nur für das Konto, das im Limit war.
- **Glocke (Wächter):** Meldung und Ton, wenn ein Tab fertig ist oder etwas von dir braucht. Klick auf die
  Meldung springt zum Tab; ungesehene Tabs sind fett. Der Tab, den du gerade ansiehst, wird nicht gemeldet. Ton und Lautstärke
  lassen sich für „fertig“ und „Rückfrage“ getrennt wählen (auch eigene Tondatei), mit Probehören.
- **Notizen & Kalender** (Knopf oben, Strg+Umschalt+N): Zwischenstände, Notizen und Aufgaben/Termine nach
  Tag und Projekt, mit Kalender, Suche und Projekt-Archiv. Aufgaben mit Uhrzeit meldet der Wächter (eigener Ton);
  offene Aufgaben für heute stehen am Knopf. Rechtsklick auf einen Tab → „Zwischenstand notieren …“. Vom Handy
  über die Zentrale: `notiz` und `notizen`. Gespeichert in `~/.config/claude-cockpit/notizen.json`.
  **Automatiken:** Eintragsart „Automatik“ öffnet zur Uhrzeit eine neue Session (Ordner, Modell, Name wählbar)
  und schickt ihr die Bitte oder startet ein gespeichertes Makro/eine Kette, einmalig oder täglich, werktags,
  wöchentlich bzw. monatlich. War das Cockpit zu, gilt sie als verpasst und lässt sich per Rechtsklick
  nachholen; Pausieren geht dort auch. Vom Handy: `notiz --automatik --zeit 9:00 …`.
- **Sprache:** Knopf oben (DE/EN), wechselt sofort und lässt die Sessions in Ruhe. Beim ersten Start gilt die
  Systemsprache. Die Zentrale bekommt die neue Sprache beim nächsten Start.
- **Seitenleiste rechts** (Knopf oben oder F8): Hier legt Claude Pläne, Checklisten und längere Texte ab, je Session eine
  eigene. Claude wird bei jedem Start, Fortsetzen und `/clear` daran erinnert und darf nur diese eine Datei ohne Rückfrage
  schreiben. Ausgeblendet zeigt ein Punkt am Knopf, dass etwas Neues darin steht. Stelle markieren und Pfeil-Knopf:
  als Zitat ins Eingabefeld. Gespeichert in `~/.config/claude-cockpit/leiste`.
- **Kamera:** Bild der sichtbaren Session nach ~/Bilder/Claude-Screenshots und in die Zwischenablage.

Tasten: Strg+Umschalt+T neu, +W schließen, +S Screenshot, +C/+V kopieren/einfügen,
Strg+Bild auf/ab Tab wechseln, Strg +/-/0 Schriftgröße, F9 Liste, F8 Seitenleiste, Strg+Klick öffnet Links.

## Gut zu wissen

- Das Programm liest Claudes eigene Dateien unter `~/.claude` (Sessions, Status). Das ist keine offizielle
  Schnittstelle, ein Update von Claude Code kann etwas kaputt machen.
- Beim Kontowechsel tauscht es nur den Login in `~/.claude/.credentials.json` und `~/.claude.json`.
- Eigene Daten liegen in `~/.config/claude-cockpit`. Der Ordner `konten/` enthält die Logins **unverschlüsselt**
  (nur für dich lesbar, wie bei Claude Code selbst unter Linux): nie weitergeben oder hochladen.
  In `spaeter/` liegen Kopien der gemerkten Gespräche.
- Makros und Ketten schicken Bitten ohne Nachfrage ab und verbrauchen dein Limit. Es gelten die Nutzungsbedingungen
  von Anthropic.

## Makro-Dateien

Eine `*.json` in `~/.config/claude-cockpit/makros-neu` wird von selbst übernommen. Beispiel: [beispiel-makros.json](docs/beispiel-makros.json)

## Tests

Mit Fake-Home und Fake-Claude, ohne echte Logins:

    python3 tests/test_basis.py
    Xvfb :41 -screen 0 1300x900x24 & DISPLAY=:41 python3 tests/test_gui.py
    DISPLAY=:41 python3 tests/test_ketten.py
    DISPLAY=:41 python3 tests/test_spaeter.py
    DISPLAY=:41 python3 tests/test_zentrale.py
    DISPLAY=:41 python3 tests/test_neustart.py
    DISPLAY=:41 python3 tests/test_tabs.py
    DISPLAY=:41 python3 tests/test_sprache.py
    DISPLAY=:41 python3 tests/test_leiste.py

## Lizenz

[PolyForm Noncommercial 1.0.0](LICENSE.md): frei für nichtkommerzielle Nutzung.
