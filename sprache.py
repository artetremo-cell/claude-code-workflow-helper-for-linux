"""Deutsch und Englisch. Deutsch steht im Code und ist zugleich der Schlüssel in EN.

tr("Text {0}", wert) übersetzt und setzt Werte ein. Was nicht in EN steht (Namen,
Meldungen anderer Programme), bleibt unverändert."""
import json
import os

import konten_pfad

SPRACHEN = ("de", "en")
aktuell = "de"


def lade(zustand=None):
    """Gespeicherte Wahl, sonst die Systemsprache (alles außer Deutsch: Englisch)."""
    global aktuell
    if zustand is None:
        try:
            with open(os.path.join(konten_pfad.BASIS, "zustand.json"), encoding="utf-8") as f:
                zustand = json.load(f)
        except (OSError, ValueError):
            zustand = {}
    wahl = zustand.get("sprache") if isinstance(zustand, dict) else None
    if wahl not in SPRACHEN:
        system = next(filter(None, map(os.environ.get, ("LC_ALL", "LC_MESSAGES", "LANG"))), "")
        wahl = "de" if system.lower().startswith("de") else "en"
    aktuell = wahl


def setze(wahl):
    global aktuell
    aktuell = wahl


def tr(text, *werte):
    if aktuell == "en":
        text = EN.get(text, text)
    return text.format(*werte) if werte else text


def wechsle_text(text):
    """Fertigen Text der anderen Sprache in die aktuelle umsetzen (ohne Werte)."""
    return (EN if aktuell == "en" else DE).get(text, text)


EN = {
    'Diese Session läuft im Claude-Cockpit. Rechts neben dem Terminal gibt es eine Textleiste für den Nutzer. Sie zeigt die Markdown-Datei {0} und aktualisiert sich von selbst, sobald du die Datei mit Write oder Edit änderst.\nNutze sie von dir aus, wenn der Nutzer etwas beim Weiterarbeiten vor Augen haben oder in Ruhe lesen soll: Pläne, Anleitungen, Checklisten, Vergleiche, längere Texte und Entwürfe, Zwischenstände. Auch wenn er „Seitenleiste“ oder „Leiste“ sagt, ist sie gemeint. Kurze Antworten gehören weiter ins Terminal.\nSteht etwas in der Leiste, wiederhole es nicht im Terminal, sondern weise mit einem Satz darauf hin. Halte es aktuell (Checklisten abhaken) und ersetze Altes, statt endlos anzuhängen. Die Leiste ist schmal: kurze Zeilen, höchstens kleine Tabellen, keine Bilder, kein HTML. Der Nutzer kann sie ausblenden; dann zeigt ein Punkt am Knopf, dass etwas Neues darin steht. Verlangt eine andere Anweisung für einen Plan eine bestimmte Datei, gilt diese.':
        'This session runs in Claude-Cockpit. To the right of the terminal there is a text sidebar for the user. It shows the Markdown file {0} and refreshes by itself as soon as you change that file with Write or Edit.\nUse it on your own initiative when the user should keep something in view while working or read it at leisure: plans, instructions, checklists, comparisons, longer texts and drafts, progress notes. If they say “sidebar”, this is what they mean. Short answers still belong in the terminal.\nDo not repeat in the terminal what is in the sidebar, just point to it in one sentence. Keep it current (tick off checklists) and replace old content instead of appending forever. The sidebar is narrow: short lines, small tables at most, no images, no HTML. The user can hide it; a dot on the button then shows that there is something new in it. If another instruction requires a specific file for a plan, that one takes precedence.',
    'Seitenleiste':
        'Sidebar',
    'Seitenleiste ausblenden (F8)':
        'Hide sidebar (F8)',
    'Auswahl kopieren, sonst den ganzen Text':
        'Copy the selection, or the whole text',
    'Markierte Stelle ins Eingabefeld übernehmen, um etwas dazu zu schreiben':
        'Put the selected passage into the input field to comment on it',
    'Seitenleiste mit Texten von Claude ein/aus (F8)':
        'Show/hide the sidebar with texts from Claude (F8)',
    'Hier ist noch nichts.\n\nClaude legt hier Pläne, Listen und längere Texte ab. Du kannst auch einfach sagen: „Schreib das in die Seitenleiste.“':
        'Nothing here yet.\n\nClaude puts plans, lists and longer texts here. You can also just say: “Write that to the sidebar.”',
    'Erst in der Seitenleiste eine Stelle markieren.':
        'Select a passage in the sidebar first.',
    'Zu dieser Stelle in der Seitenleiste:':
        'About this passage in the sidebar:',
    # Knopf: steht immer in der Sprache, zu der er wechselt
    "Switch to English": "Auf Deutsch umschalten",
    # Zustände
    "arbeitet": "working",
    "bereit": "ready",
    "bereit, Hintergrundaufgabe läuft": "ready, background task running",
    "wartet auf deine Antwort": "waiting for your answer",
    "startet …": "starting …",
    "beendet": "ended",
    "Claude braucht deine Erlaubnis": "Claude needs your permission",
    "Claude hat eine Frage an dich": "Claude has a question for you",
    "Claude wartet auf deine Antwort": "Claude is waiting for your answer",
    "stark, Standard": "powerful, default",
    "flott, spart Limit": "quick, easy on your limit",
    "am schnellsten": "fastest",
    "größtes Modell": "largest model",
    "Mach bitte da weiter, wo du unterbrochen wurdest. Wiederhole nichts, was schon fertig ist.":
        "Please continue where you were interrupted. Do not repeat anything that is already done.",
    # Zeiten
    "heute %H:%M": "today %H:%M",
    "gestern %H:%M": "yesterday %H:%M",
    "%d.%m. %H:%M": "%Y-%m-%d %H:%M",
    "%d.%m.%Y %H:%M": "%Y-%m-%d %H:%M",
    "%H:%M Uhr": "%H:%M",
    "{0} Std {1} Min": "{0} h {1} min",
    "{0}:{1:02d} Min": "{0}:{1:02d} min",
    # Tabs
    "Neue Session": "New session",
    "neue Session": "new session",
    "Zentrale": "Hub",
    "Tab schließen (Session bleibt in der Liste)": "Close tab (the session stays in the list)",
    "Tab verstecken (läuft weiter, zurück über den Handy-Knopf)":
        "Hide tab (keeps running, bring it back with the phone button)",
    "Tab verstecken": "Hide tab",
    "Zurücksetzen (frisch anfangen)": "Reset (start fresh)",
    "Für später merken …": "Save for later …",
    "Tab schließen": "Close tab",
    "Session wurde neu gestartet": "Session was restarted",
    "\r\nClaude ließ sich nicht starten: {0}\r\n": "\r\nClaude could not be started: {0}\r\n",
    "\r\n\x1b[1m— Claude wurde beendet. Enter = diese Session neu starten —\x1b[0m\r\n":
        "\r\n\x1b[1m— Claude has ended. Press Enter to restart this session —\x1b[0m\r\n",
    "Limit erreicht, wieder frei ab {0} Uhr": "Limit reached, available again at {0}",
    "Mit Fehler abgebrochen": "Stopped with an error",
    "mit Esc abgebrochen": "interrupted with Esc",
    "Zwischenstand da, im Hintergrund läuft noch etwas":
        "Interim result ready, something is still running in the background",
    "Claude ist fertig": "Claude is done",
    "Kopieren": "Copy",
    "Einfügen": "Paste",
    "Alles markieren": "Select all",
    "Cockpit war geschlossen": "Cockpit was closed",
    "{0} geplante(s) Makro(s) verpasst, weil das Cockpit zu war – siehe „Makros“.":
        "Missed {0} scheduled macro(s) because the cockpit was closed – see “Macros”.",
    # Kopfleiste und Seitenleiste
    "Session-Liste ein/aus (F9)": "Show/hide session list (F9)",
    "Neu": "New",
    "Neue Session im Standardordner (Strg+Umschalt+T)":
        "New session in the default folder (Ctrl+Shift+T)",
    "Neue Session in einem anderen Ordner": "New session in another folder",
    "Konto": "Account",
    "Konto wechseln oder hinzufügen": "Switch or add account",
    "Modell": "Model",
    "Modell der aktuellen Session wechseln": "Change the model of the current session",
    "Makros": "Macros",
    "Makros erstellen, starten und planen": "Create, start and schedule macros",
    "Zentrale: Cockpit vom Handy aus bedienen": "Hub: control the cockpit from your phone",
    "Aktuelle Session für später merken": "Save the current session for later",
    "Screenshot der aktuellen Session (Strg+Umschalt+S)":
        "Screenshot of the current session (Ctrl+Shift+S)",
    "Wächter: Bescheid sagen, wenn etwas fertig ist oder auf dich wartet":
        "Watcher: tell me when something is done or waiting for me",
    "Sessions suchen …": "Search sessions …",
    "Noch nichts gemerkt.\n\nRechtsklick auf eine Session oder einen Tab → „Für später merken“. "
    "Gemerkte Sessions werden nie automatisch gelöscht.":
        "Nothing saved yet.\n\nRight-click a session or a tab → “Save for later”. "
        "Saved sessions are never deleted automatically.",
    "Verlauf": "History",
    "Für später": "For later",
    "Für später ({0})": "For later ({0})",
    "Doppelklick öffnet, Rechtsklick zeigt mehr": "Double-click opens, right-click shows more",
    "Neue Session öffnen": "Open a new session",
    "Neue Session (Strg+Umschalt+T)\nRechtsklick: in einem anderen Ordner":
        "New session (Ctrl+Shift+T)\nRight-click: in another folder",
    "Neue Session in anderem Ordner …": "New session in another folder …",
    "Abbrechen": "Cancel",
    "Kontowechsel läuft gerade – gleich nochmal.":
        "Switching accounts right now – try again in a moment.",
    "Ordner für die neue Session": "Folder for the new session",
    "Öffnen": "Open",
    "Diese Session ist noch woanders offen": "This session is still open elsewhere",
    "Sie läuft gerade in einem anderen Fenster. Am besten dort erst schließen – zwei Fenster in "
    "derselben Session bringen den Verlauf durcheinander.":
        "It is running in another window. Better close it there first – two windows in the same "
        "session will mix up its history.",
    "Trotzdem öffnen": "Open anyway",
    "Session arbeitet noch": "Session is still working",
    "„{0}“ ist noch nicht fertig. Beim Schließen wird die laufende Aufgabe abgebrochen.":
        "“{0}” is not done yet. Closing it stops the running task.",
    "Trotzdem schließen": "Close anyway",
    # Wächter
    "Wächter: sag mir Bescheid, wenn …": "Watcher: tell me when …",
    "Claude fertig ist": "Claude is finished",
    "Claude etwas von mir braucht": "Claude needs something from me",
    "… und zwar mit Ton": "… and play a sound",
    "Den Tab, den du gerade ansiehst, meldet er nicht.":
        "The tab you are looking at is never reported.",
    "Anzeigen": "Show",
    # Notizen & Kalender
    'Notizen': 'Notes',
    'Notizen & Kalender: Zwischenstände festhalten, Projekte und Termine planen (Strg+Umschalt+N)': 'Notes & calendar: keep track of progress, plan projects and dates (Ctrl+Shift+N)',
    'Termin: {0}': 'Due: {0}',
    '{0} Termine sind dran': '{0} items are due',
    'Heute in den Notizen: {0} offene Aufgabe(n), z. B. „{1}“.': 'In your notes today: {0} open task(s), e.g. “{1}”.',
    'Notiert: ': 'Noted: ',
    'Abgehakt: ': 'Checked off: ',
    'Zu „{0}“ steht noch nichts drin.': 'Nothing for “{0}” yet.',
    'Am {0} steht nichts drin.': 'Nothing on {0}.',
    'ein Termin aus den Notizen dran ist': 'a date from the notes is due',
    'Zwischenstand notieren …': 'Note progress …',
    'Notizen nicht gespeichert:': 'Notes not saved:',
    'Offene Aufgaben und Termine:': 'Open tasks and dates:',
    'Projekte: ': 'Projects: ',
    'Termin': 'Date',
    '{0} offene Aufgabe(n) für heute oder überfällig.': '{0} open task(s) for today or overdue.',
    'Letzte Notizen:': 'Latest notes:',
    'Mehrere Aufgaben passen:\n': 'Several tasks match:\n',
    'Keine offene Aufgabe passt: ': 'No open task matches: ',
    'Datum nicht verstanden: {0}': 'Could not read the date: {0}',
    'Uhrzeit nicht verstanden: {0}': 'Could not read the time: {0}',
    'heute': 'today',
    'morgen': 'tomorrow',
    'gestern': 'yesterday',
    'Mo': 'Mon',
    'Di': 'Tue',
    'Mi': 'Wed',
    'Do': 'Thu',
    'Fr': 'Fri',
    'Sa': 'Sat',
    'So': 'Sun',
    'Das Projekt braucht einen Namen.': 'The project needs a name.',
    'Ein Projekt „{0}“ gibt es schon.': 'A project “{0}” already exists.',
    'Die Notiz ist leer.': 'The note is empty.',
    'Neues Projekt': 'New project',
    'Zwischenstand, Gedanke, Ergebnis': 'Progress, thought, result',
    'Zum Abhaken; mit Uhrzeit erinnert der Wächter dich': 'To check off; with a time the watcher reminds you',
    'Datum': 'Date',
    'Optional, z. B. 14:30': 'Optional, e.g. 14:30',
    'Projekt': 'Project',
    'Strg+Enter': 'Ctrl+Enter',
    '(kein Projekt)': '(no project)',
    'Doppelklick bearbeitet, Rechtsklick zeigt mehr': 'Double-click edits, right-click shows more',
    'Neuer Eintrag': 'New entry',
    'Eintrag bearbeiten': 'Edit entry',
    'Übernehmen': 'Apply',
    'Mehrere Projekte passen: ': 'Several projects match: ',
    'Kein Projekt passt: ': 'No project matches: ',
    'Notizen & Kalender': 'Notes & calendar',
    'Heute': 'Today',
    'Offene Aufgaben': 'Open tasks',
    'Projekte': 'Projects',
    'Archivierte zeigen': 'Show archived',
    'Notizen suchen …': 'Search notes …',
    'Erledigte zeigen': 'Show done',
    'Aufgabe/Termin': 'Task/date',
    'Uhrzeit': 'Time',
    'Alle Projekte': 'All projects',
    'Anlegen': 'Create',
    'Name des Projekts': 'Project name',
    'Projekt „{0}“ löschen?': 'Delete project “{0}”?',
    'Die {0} Einträge bleiben erhalten, nur ohne Projekt. Wenn du es nur aus dem Weg haben willst: Archivieren.': 'The {0} entries stay, just without a project. If you only want it out of the way: archive it.',
    'Suche: {0}': 'Search: {0}',
    'Erledigt': 'Done',
    'Zum Tag springen': 'Go to day',
    'Text kopieren': 'Copy text',
    'Eintrag löschen?': 'Delete entry?',
    'offene Aufgaben': 'open tasks',
    'Umbenennen …': 'Rename …',
    'Löschen …': 'Delete …',
    'Projekt umbenennen': 'Rename project',
    'Noch nichts zu diesem Projekt.\n\nSchreib unten einen Zwischenstand und wähle das Projekt.': 'Nothing for this project yet.\n\nWrite a progress note below and pick the project.',
    'Auf morgen verschieben': 'Move to tomorrow',
    'In Aufgabe umwandeln': 'Turn into task',
    'In Notiz umwandeln': 'Turn into note',
    ' (Archiv)': ' (archived)',
    'Aus dem Archiv holen': 'Unarchive',
    'Archivieren': 'Archive',
    'Offene Aufgaben und Termine': 'Open tasks and dates',
    'Alles erledigt. 🎉': 'All done. 🎉',
    'Für diesen Tag steht nichts drin.\n\nUnten kannst du eine Notiz oder Aufgabe anlegen.': 'Nothing on this day.\n\nYou can add a note or task below.',
    ' – überfällig': ' – overdue',
    'Notiz, Zwischenstand oder Aufgabe in „Notizen & Kalender“ eintragen': 'add a note, progress note or task to “Notes & calendar”',
    'offene Aufgaben und letzte Notizen zeigen, oder gefiltert': 'show open tasks and latest notes, or filtered',
    'Projektname; gibt es ihn noch nicht, wird er angelegt': 'project name; created if it does not exist',
    'heute (Standard), morgen, +3, 24.12. oder 2026-12-24': 'today (default), tomorrow, +3, 24.12. or 2026-12-24',
    'Uhrzeit HH:MM; bei Aufgaben erinnert das Cockpit dann': 'time HH:MM; for tasks the cockpit then reminds you',
    'zum Abhaken (Aufgabe/Termin) statt einfacher Notiz': 'something to check off (task/date) instead of a plain note',
    "Text; '-' liest ihn von der Standardeingabe": "text; '-' reads it from standard input",
    'nur dieses Projekt': 'only this project',
    'nur dieser Tag (heute, morgen, 24.12.)': 'only this day (today, tomorrow, 24.12.)',
    'offene Aufgabe abhaken, die diesen Text enthält': 'check off the open task containing this text',
    # Automatiken
    'Automatik': 'Automation',
    'Automatik „{0}“: Ordner gibt es nicht: {1}': 'Automation “{0}”: folder does not exist: {1}',
    'Automatik gestartet: {0}': 'Automation started: {0}',
    '{0} Automatik(en) verpasst, weil das Cockpit zu war, z. B. „{1}“ ({2} {3}).': '{0} automation(s) missed because the cockpit was closed, e.g. “{1}” ({2} {3}).',
    'Notizen öffnen': 'Open notes',
    'Automatik „{0}“: das Makro „{1}“ gibt es nicht mehr.': 'Automation “{0}”: the macro “{1}” no longer exists.',
    'geplant war': 'was planned for',
    'Unbekanntes Modell: {0}': 'Unknown model: {0}',
    'Makro „{0}“': 'Macro “{0}”',
    'pausiert': 'paused',
    'Eine Automatik braucht eine Uhrzeit.': 'An automation needs a time.',
    'Unbekannte Wiederholung: {0}': 'Unknown repetition: {0}',
    'Zur Uhrzeit eine neue Session öffnen und ihr den Text unten als Bitte schicken (oder ein Makro starten)': 'At the given time open a new session and send it the text below as a request (or start a macro)',
    'Arbeitsordner der neuen Session': 'Working folder of the new session',
    'Standardmodell': 'Default model',
    'Statt des Textes ein gespeichertes Makro oder eine Kette starten': 'Start a saved macro or chain instead of the text',
    'Wiederholung': 'Repeat',
    '(eigene Bitte unten)': '(own request below)',
    'Name der Session': 'Session name',
    'Pflicht bei Automatiken, z. B. 09:00': 'Required for automations, e.g. 09:00',
    'Makro: {0}': 'Macro: {0}',
    'Makro: {0} (fehlt!)': 'Macro: {0} (missing!)',
    'Neue Automatik: unten die Bitte an Claude': 'New automation: the request to Claude below',
    'Jetzt ausführen': 'Run now',
    'Neue Automatik: startet das gewählte Makro': 'New automation: starts the chosen macro',
    'Offene Aufgaben, Termine und Automatiken': 'Open tasks, dates and automations',
    'zuletzt {0}': 'last {0}',
    'Fortsetzen': 'Resume',
    'Pausieren': 'Pause',
    'verpasst – Rechtsklick → Jetzt ausführen': 'missed – right-click → Run now',
    'zur Uhrzeit eine neue Session öffnen und ihr den Text als Bitte schicken (--zeit ist Pflicht)': 'at the given time open a new session and send it the text as a request (--zeit required)',
    'Automatik: Arbeitsordner (sonst der Standardordner)': 'automation: working folder (default folder otherwise)',
    'Automatik: opus, sonnet, haiku oder fable, auch mit Version wie opus-5.5': 'automation: opus, sonnet, haiku or fable, also with a version like opus-5.5',
    'Automatik: Name der Session': 'automation: session name',
    'Automatik: statt Text dieses gespeicherte Makro starten': 'automation: start this saved macro instead of text',
    'Automatik: taeglich, werktags, woechentlich, monatlich': 'automation: taeglich (daily), werktags (weekdays), woechentlich (weekly), monatlich (monthly)',
    'einmalig': 'once',
    'täglich': 'daily',
    'werktags (Mo–Fr)': 'weekdays (Mon–Fri)',
    'wöchentlich': 'weekly',
    'monatlich': 'monthly',
    "Töne": "Sounds", "Fertig": "Finished", "Rückfrage": "Question",
    "Eigene Datei …": "Own file …", "Probehören": "Preview", "Lautstärke": "Volume",
    "Eigenen Ton wählen": "Choose your own sound", "Tondateien": "Sound files",
    "Fertig-Klang": "Done chime", "Frage-Klang": "Question chime", "Nachricht": "Message",
    "Sofortnachricht": "Instant message", "Glocke": "Bell", "Hinweis": "Information",
    "Warnung": "Warning", "Aufmerksamkeit": "Attention", "Wecker": "Alarm clock",
    "Telefon": "Phone", "Anmelden": "Login", "Gerät verbunden": "Device added",
    "Kamera": "Camera", "Papierkorb": "Trash",
    "Meldung nicht möglich:": "Could not show notification:",
    # Beenden
    "Zustand konnte nicht gespeichert werden: {0}": "Could not save the state: {0}",
    "Kontowechsel läuft gerade – einen Moment noch.": "Switching accounts right now – one moment.",
    "Arbeitet noch: ": "Still working: ",
    "{0} geplante(s) Makro(s) starten nur, wenn das Cockpit offen ist.":
        "{0} scheduled macro(s) only start while the cockpit is open.",
    "Eine Kette läuft noch; sie hält an und lässt sich beim nächsten Start fortsetzen.":
        "A chain is still running; it will pause and can be continued after the next start.",
    "Nach dem Limit geht es nur weiter, wenn das Cockpit offen ist.":
        "Work only continues after the limit while the cockpit is open.",
    "Makros, die auf „fertig“ warten, lösen dann nicht aus.":
        "Macros waiting for “done” will not trigger then.",
    "Wirklich beenden?": "Really quit?",
    "Beenden": "Quit",
    "Zentrale-Protokoll:": "Hub log:",
    "{0}\n\nZuletzt: {1}\n{2}": "{0}\n\nLast: {1}\n{2}",
    # Für später
    "Die Session ist noch leer.": "The session is still empty.",
    "Die Zentrale lässt sich nicht merken.": "The hub cannot be saved for later.",
    "Diese Session ist noch leer, da gibt es nichts zu merken.":
        "This session is still empty, there is nothing to save.",
    "Gemerkte Session bearbeiten": "Edit saved session",
    "Für später merken": "Save for later",
    "Speichern": "Save",
    "Merken": "Keep",
    "Tab danach schließen": "Close the tab afterwards",
    "Notiz": "Note",
    "Notiz: z. B. wo es weitergehen soll. Darf leer bleiben.":
        "Note: e.g. where to pick up again. May stay empty.",
    "Konnte die Session nicht merken: {0}": "Could not save the session: {0}",
    "„{0}“ liegt jetzt unter „Für später“.": "“{0}” is now under “For later”.",
    "abgelegt {0} · {1}": "saved {0} · {1}",
    "Erledigt, von der Liste nehmen": "Done, take it off the list",
    "Session konnte nicht zurückgeholt werden: {0}": "Could not restore the session: {0}",
    "Von dieser Session gibt es weder Original noch Kopie.":
        "There is neither an original nor a copy of this session.",
    "Endgültig löschen?": "Delete for good?",
    "Claude hat das Original von „{0}“ schon gelöscht, hier liegt die letzte Kopie.":
        "Claude has already deleted the original of “{0}”, this is the last copy.",
    "Löschen": "Delete",
    "„{0}“ ist erledigt und steht nur noch im Verlauf.":
        "“{0}” is done and now only listed in the history.",
    "Rückgängig": "Undo",
    "Name und Notiz ändern …": "Change name and note …",
    # Modell
    "Bestimmte Version wählen": "Choose a specific version",
    "Gilt ab der nächsten Nachricht und\nals Standard für neue Sessions.":
        "Applies from the next message and\nas the default for new sessions.",
    "Die Session ist gerade beschäftigt oder wartet auf eine Antwort – Modellwechsel bitte danach.":
        "The session is busy or waiting for an answer – please change the model afterwards.",
    # Konten
    "Login konnte nicht gesichert werden: {0}": "Could not back up the login: {0}",
    "kein Login": "no login",
    "aktiv": "active",
    "Login abgelaufen": "login expired",
    "Umbenennen": "Rename",
    "Gespeicherten Login entfernen": "Remove saved login",
    "Noch kein Login gespeichert.": "No login saved yet.",
    "➕ Login hinzufügen / erneuern …": "➕ Add / renew login …",
    "Der aktuelle Login bleibt dabei bestehen": "Your current login is kept",
    "Konto umbenennen": "Rename account",
    "Login entfernen?": "Remove login?",
    "„{0}“ wird nur hier im Cockpit vergessen. Sessions bleiben erhalten.":
        "“{0}” is only forgotten here in the cockpit. Sessions are kept.",
    "Entfernen": "Remove",
    "Der Login „{0}“ ist abgelaufen.": "The login “{0}” has expired.",
    "Neu anmelden": "Log in again",
    "Es wird noch gearbeitet": "Work is still in progress",
    "Nicht fertig: ": "Not done: ",
    "\n\nBeim sofortigen Wechsel wird das abgebrochen. Der Verlauf bleibt erhalten.":
        "\n\nSwitching right away stops this. The history is kept.",
    "Sofort wechseln": "Switch now",
    "Wechseln, wenn alle fertig sind": "Switch when all are done",
    "Wechsel zu „{0}“ ist vorgemerkt.": "Switch to “{0}” is queued.",
    "Doch nicht": "Never mind",
    "Wechsle zu „{0}“ …": "Switching to “{0}” …",
    "Wechsel hat nicht geklappt, du bist noch im alten Konto: ":
        "Switching failed, you are still using the old account: ",
    "Jetzt aktiv: {0}. Die Tabs sind wieder da.": "Now active: {0}. Your tabs are back.",
    "  Achtung, außerhalb vom Cockpit läuft noch: ":
        "  Careful, still running outside the cockpit: ",
    " – auch dort gilt jetzt das neue Konto.": " – the new account applies there as well.",
    "Login hinzufügen": "Add login",
    "Gleich öffnet sich der Browser. Wichtig: Dort muss das Konto angemeldet sein, das du "
    "hinzufügen willst. Ist noch das andere drin, erst auf claude.ai abmelden – oder den Link "
    "unten in ein privates Fenster kopieren und den Code hier einfügen (Strg+Umschalt+V).":
        "Your browser is about to open. Important: it must be logged in to the account you want "
        "to add. If it still uses the other one, log out on claude.ai first – or copy the link "
        "below into a private window and paste the code here (Ctrl+Shift+V).",
    "\r\n{0} Fenster schließen und nochmal versuchen.\r\n":
        "\r\n{0} Close this window and try again.\r\n",
    "Das war nochmal das aktive Konto ({0}). Für das zweite im Browser erst das Konto wechseln.":
        "That was the active account again ({0}). For the second one, switch accounts in the "
        "browser first.",
    "Nochmal": "Try again",
    "Login „{0}“ ist gespeichert.": "Login “{0}” has been saved.",
    "Login „{0}“ ist erneuert.": "Login “{0}” has been renewed.",
    "Jetzt dahin wechseln": "Switch to it now",
    "Claude schreibt gerade selbst in seine Einstellungen – bitte gleich nochmal.":
        "Claude is writing its own settings right now – please try again in a moment.",
    "Ungültige Konto-Kennung": "Invalid account ID",
    "Das aktive Konto kann nicht entfernt werden.": "The active account cannot be removed.",
    "Gespeicherter Login ist nicht lesbar.": "The saved login cannot be read.",
    "Dieser Login ist abgelaufen – bitte neu anmelden.":
        "This login has expired – please log in again.",
    "~/.claude.json ist nicht lesbar.": "~/.claude.json cannot be read.",
    ".credentials.json ist nicht lesbar.": ".credentials.json cannot be read.",
    "Anmeldung wurde nicht abgeschlossen.": "The login was not completed.",
    # Makros und Ketten
    "Name oder Bitte fehlt": "name or request is missing",
    "Makro-Datei {0} ist nicht lesbar: {1}": "Macro file {0} cannot be read: {1}",
    "Neu im Makro-Menü: ": "New in the macro menu: ",
    "Kette, {0} Schritte": "Chain, {0} steps",
    "Planen": "Schedule",
    "Bearbeiten": "Edit",
    "➕ Neues Makro …": "➕ New macro …",
    "z. B. „in 30 Minuten: mach weiter“": "e.g. “in 30 minutes: carry on”",
    "🔗 Neue Makrokette …": "🔗 New macro chain …",
    "Mehrere Bitten nacheinander, für Workflows": "Several requests in a row, for workflows",
    "Geplant": "Scheduled",
    " (in {0})": " (in {0})",
    "VERPASST, ": "MISSED, ",
    ", alle {0} Min": ", every {0} min",
    "Jetzt gleich ausführen": "Run right now",
    "Wenn fertig": "When done",
    "{0}  (noch {1}×)": "{0}  ({1}× left)",
    "{0} fertig → {1}": "{0} done → {1}",
    "Kette „{0}“ angehalten: {1}": "Chain “{0}” paused: {1}",
    "Kette „{0}“ ist fertig": "Chain “{0}” is done",
    "von dir angehalten": "paused by you",
    "Session ist außerhalb vom Cockpit offen": "session is open outside the cockpit",
    "Tab wurde geschlossen": "tab was closed",
    "Bitte kam nicht an": "request did not get through",
    "Laufende Ketten": "Running chains",
    "{0}  (Schritt {1} von {2})": "{0}  (step {1} of {2})",
    "ANGEHALTEN: ": "PAUSED: ",
    "hält nach diesem Schritt an": "pauses after this step",
    "nächste Bitte in {0}": "next request in {0}",
    "wartet auf eine Hintergrundaufgabe": "waiting for a background task",
    "Diesen Schritt weitermachen": "Continue this step",
    "Schritt ist erledigt, nächster": "Step is done, go to the next",
    "Nach diesem Schritt anhalten": "Pause after this step",
    "Kette beenden": "End chain",
    "Makrokette bearbeiten": "Edit macro chain",
    "Neue Makrokette": "New macro chain",
    "Speichern und hier starten": "Save and start here",
    "Name der Kette": "Name of the chain",
    "„nach dem Start“ wartet nicht auf den vorigen Schritt: In einer neuen Session laufen dann "
    "beide gleichzeitig. Eine neue Session kennt den Verlauf davor nicht.":
        "“after the start” does not wait for the previous step: in a new session both then run at "
        "the same time. A new session does not know what happened before.",
    "in derselben Session": "in the same session",
    "in einer neuen Session": "in a new session",
    "wenn der vorige fertig ist": "when the previous one is done",
    "Min nachdem der vorige fertig ist": "min after the previous one is done",
    "Min nach dem Start des vorigen": "min after the start of the previous one",
    "Nach oben": "Move up",
    "Nach unten": "Move down",
    "Schritt löschen": "Delete step",
    "➕ Schritt": "➕ Step",
    "Kette {0}": "Chain {0}",
    "Nach einem Limit automatisch weitermachen": "Continue automatically after a limit",
    "⏳ {0}: Limit bis {1}": "⏳ {0}: limit until {1}",
    "Hier nicht weitermachen": "Do not continue here",
    "Limit ist wieder da: „{0}“ macht weiter.": "The limit is back: “{0}” continues.",
    "irgendein Tab": "any tab",
    "Makro planen": "Schedule macro",
    "Makro bearbeiten": "Edit macro",
    "Neues Makro": "New macro",
    "Name (darf leer bleiben)": "Name (may stay empty)",
    "nur speichern": "only save",
    "sofort": "now",
    "in … Minuten": "in … minutes",
    "um Uhrzeit": "at a time",
    "immer wieder, alle … Minuten": "again and again, every … minutes",
    "wenn eine Session fertig ist": "when a session is done",
    "irgendein Tab (außer dem Ziel)": "any tab (except the target)",
    "× auslösen, dann ist Schluss": "× trigger, then stop",
    "Fertig ist": "Done is",
    "Wie oft": "How often",
    "Makro speichern (als Knopf in der Liste)": "Save macro (as a button in the list)",
    "Dann an": "Then to",
    "Wo": "Where",
    "Bitte": "Request",
    "Wann": "When",
    "Kette": "Chain",
    "„{0}“ startet, sobald fertig ist: ": "“{0}” starts as soon as this is done: ",
    "„{0}“ startet um ": "“{0}” starts at ",
    " Uhr – das Cockpit muss dafür offen sein.": " – the cockpit must be open for that.",
    "Session wartet auf deine Antwort": "session is waiting for your answer",
    "wartet, bis die Session fertig ist": "waiting until the session is done",
    "wartet, bis das Limit wieder frei ist": "waiting until the limit resets",
    "wartet, bis die Kette dort durch ist": "waiting until the chain there is through",
    # Zentrale
    "Ließ sich nicht öffnen: {0}": "Could not open: {0}",
    "Zentrale fürs Handy": "Hub for your phone",
    "Fester erster Tab, den du in der Claude-App unter „Code“ findest. Von dort öffnest, "
    "steuerst und schließt du Sessions auf diesem PC. Beginnt bei jedem Start frisch.\n\n"
    "Wer in dein Claude-Konto kommt, kann damit auch deinen PC bedienen.":
        "Permanent first tab that you find in the Claude app under “Code”. From there you open, "
        "control and close sessions on this PC. Starts fresh every time.\n\n"
        "Anyone who gets into your Claude account can also control your PC with it.",
    "Tab wieder anzeigen": "Show tab again",
    "Die Zentrale läuft weiter, auch wenn man sie nicht sieht.":
        "The hub keeps running even when you cannot see it.",
    "Protokoll öffnen": "Open log",
    "Alte Zentrale-Sessions landen dort als Text und werden dann gelöscht.":
        "Old hub sessions are stored there as text and then deleted.",
    # Protokolldatei
    "[{0}] Du: {1}": "[{0}] You: {1}",
    "[{0}] Zentrale: {1}": "[{0}] Hub: {1}",
    # Antworten der Fernsteuerung
    "Die Zentrale ist im Cockpit ausgeschaltet.": "The hub is switched off in the cockpit.",
    "Mehrere Tabs passen: ": "Several tabs match: ",
    "Kein Tab passt: ": "No tab matches: ",
    "Ordner gibt es nicht: {0}": "Folder does not exist: {0}",
    "Gerade läuft ein Kontowechsel, bitte gleich nochmal.":
        "An account switch is in progress, please try again in a moment.",
    "Auftrag": "Task",
    "Session „{0}“ startet in {1}.": "Session “{0}” is starting in {1}.",
    "Makros: ": "Macros: ",
    "keine": "none",
    "keine gespeichert": "none saved",
    "„{0}“ startet in: {1}": "“{0}” starts in: {1}",
    "Vom Handy": "From the phone",
    "An „{0}“: ": "To “{0}”: ",
    "wird gleich abgeschickt.": "will be sent right away.",
    "wird abgeschickt, sobald die Session bereit ist.":
        "will be sent as soon as the session is ready.",
    "(noch keine Antwort)": "(no reply yet)",
    "„{0}“ arbeitet gerade nicht.": "“{0}” is not working right now.",
    "„{0}“ wurde unterbrochen (Esc).": "“{0}” was interrupted (Esc).",
    "„{0}“ ist nicht fertig ({1}). Nur mit --trotzdem, wenn der Nutzer das will.":
        "“{0}” is not done ({1}). Only use --trotzdem if the user wants that.",
    "„{0}“ wird geschlossen, der Verlauf bleibt erhalten.":
        "“{0}” is being closed, its history is kept.",
    "Konnte die Session nicht merken.": "Could not save the session.",
    "Liegt unter „Für später“.": "Saved under “For later”.",
    "Unbekannter Befehl: {0}": "Unknown command: {0}",
    "Der Neustart läuft schon.": "The restart is already under way.",
    "- „{0}“: {1}, wird unterbrochen": "- “{0}”: {1}, will be interrupted",
    "- Kette „{0}“ hält an und muss danach am PC fortgesetzt werden":
        "- Chain “{0}” will pause and must be continued on the PC afterwards",
    "- Geplant „{0}“ ist gleich dran und würde verpasst":
        "- Scheduled “{0}” is due shortly and would be missed",
    "NICHT neu gestartet, es läuft noch etwas:\n": "NOT restarted, something is still running:\n",
    "\nMit --trotzdem geht es ohne Rücksicht darauf.": "\nUse --trotzdem to go ahead regardless.",
    "Das Cockpit beendet sich gleich und ist in etwa {0} wieder da. Alle Tabs kommen zurück; "
    "die Zentrale erscheint als neue Session.":
        "The cockpit is about to quit and will be back in about {0}. All tabs come back; "
        "the hub appears as a new session.",
    "\nUnterbrochen:\n": "\nInterrupted:\n",
    "Neustart ging nicht: {0}": "Restart failed: {0}",
    "Limit bis ": "Limit until ",
    " – Kette „{0}“ Schritt {1}/{2}": " – chain “{0}” step {1}/{2}",
    ", ANGEHALTEN: {0}": ", PAUSED: {0}",
    "Geplant: {0} → {1}, ": "Scheduled: {0} → {1}, ",
    "verpasst": "missed",
    "gleich": "shortly",
    "Für später: {0}": "For later: {0}",
    "Nichts gefunden.": "Nothing found.",
    "Mehrere passen, bitte mit Kennung: ": "Several match, please use the ID: ",
    "Keine Session passt: {0}": "No session matches: {0}",
    "„{0}“ ist schon offen.": "“{0}” is already open.",
    "„{0}“ läuft gerade in einem Fenster außerhalb vom Cockpit.":
        "“{0}” is running in a window outside the cockpit.",
    "„{0}“ wird geöffnet und erscheint gleich auf dem Handy.":
        "“{0}” is being opened and will appear on the phone shortly.",
    # Statuszeile und Screenshot
    "Keine Session offen": "No session open",
    "⚠ {0} anderer Tab wartet auf dich": "⚠ {0} other tab(s) waiting for you",
    "⏳ Limit bis ": "⏳ Limit until ",
    ", macht dann weiter": ", then continues",
    " ANGEHALTEN": " PAUSED",
    " (weiter in {0})": " (continues in {0})",
    "⚡ {0} Makro(s) warten auf „fertig“": "⚡ {0} macro(s) waiting for “done”",
    "Kontowechsel zu {0} vorgemerkt": "Switch to account {0} queued",
    "Screenshot hat nicht geklappt.": "The screenshot did not work.",
    "Screenshot konnte nicht gespeichert werden: {0}": "Could not save the screenshot: {0}",
    "Screenshot gespeichert und in der Zwischenablage: {0}":
        "Screenshot saved and copied to the clipboard: {0}",
    "Claude zeigen": "Show to Claude",
    # steuern.py
    "Bedient das laufende Claude-Cockpit von außen, gedacht für den Tab „Zentrale“ (Handy).\n\n"
    "Tabs werden mit ihrer Nummer aus 'liste' oder einem eindeutigen Teil des Namens angegeben.":
        "Controls the running Claude-Cockpit from outside, meant for the “Hub” tab (phone).\n\n"
        "Tabs are given by their number from 'liste' or a unique part of their name.",
    "BEFEHL": "COMMAND",
    "Nummer oder Teil des Namens": "number or part of the name",
    "offene Tabs mit Zustand, geplante Makros, gespeicherte Makros":
        "open tabs with their state, scheduled macros, saved macros",
    "neue Session öffnen, erscheint von selbst auf dem Handy":
        "open a new session, appears on the phone by itself",
    "kurzer Name": "short name",
    "Arbeitsordner (sonst der Standardordner)": "working folder (default folder if omitted)",
    "erster Auftrag; '-' liest ihn von der Standardeingabe":
        "first task; '-' reads it from standard input",
    "opus, sonnet, haiku oder fable, auch mit Version wie opus-5.5": "opus, sonnet, haiku or fable, also with a version like opus-5.5",
    "Zustand und letzte Antwort eines Tabs": "state and last reply of a tab",
    "Nachricht an einen Tab schicken (wartet, bis er bereit ist)":
        "send a message to a tab (waits until it is ready)",
    "Nachricht; '-' liest sie von der Standardeingabe":
        "message; '-' reads it from standard input",
    "laufende Arbeit eines Tabs unterbrechen (Esc)": "interrupt the running work of a tab (Esc)",
    "Tab schließen, der Verlauf bleibt": "close a tab, its history is kept",
    "auch wenn noch gearbeitet wird": "even if it is still working",
    "letzte Sessions, optional mit Suchwort": "recent sessions, optionally with a search word",
    "gemerkte Sessions, optional mit Suchwort": "saved sessions, optionally with a search word",
    "alte oder gemerkte Session fortsetzen": "resume an old or saved session",
    "Kennung aus verlauf/spaeter oder eindeutiger Teil des Namens":
        "ID from verlauf/spaeter or a unique part of the name",
    "Tab auf die Für-später-Liste setzen": "put a tab on the for-later list",
    "wo es weitergeht": "where to pick up again",
    "gespeichertes Makro oder Kette starten": "start a saved macro or chain",
    "Teil des Namens": "part of the name",
    "Ziel (sonst neue Session)": "target (new session if omitted)",
    "Cockpit beenden und nach einer Minute neu starten; warnt, wenn noch etwas läuft":
        "quit the cockpit and start it again after a minute; warns if something is still running",
    "Warnung übergehen": "ignore the warning",
    "Das Cockpit antwortet nicht. Läuft es, und ist es Version 0.7.0 oder neuer?":
        "The cockpit does not answer. Is it running, and is it version 0.7.0 or newer?",
    # Auftrag der Zentrale
    "Du bist die Zentrale des Claude-Cockpits, eines Programms, das auf diesem PC "
    "mehrere Claude-Code-Sessions in Tabs verwaltet. Der Nutzer schreibt dir meist vom "
    "Handy per Remote Control.\n"
    "Deine Aufgabe ist, das Cockpit für ihn zu bedienen. Dafür gibt es genau ein "
    "Werkzeug, das du mit Bash aufrufst:\n"
    "python3 {0} BEFEHL\n"
    "Alle Befehle zeigt es mit --help; ruf das einmal auf, bevor du es zum ersten Mal "
    "benutzt.\n"
    "- Größere Arbeit (programmieren, recherchieren, prüfen) machst du nicht selbst, "
    "sondern öffnest dafür eine neue\n"
    "  Session mit 'neu' und gibst den Auftrag vollständig und möglichst wörtlich "
    "weiter. Sie erscheint von selbst auf dem\n"
    "  Handy unter ihrem Namen. Gib ihr einen kurzen, klaren Namen.\n"
    "- Kleine Fragen beantwortest du direkt.\n"
    "- Schließe oder unterbrich Sessions nur, wenn der Nutzer es sagt.\n"
    "- Neustart des Cockpits: nur mit 'neustart' und nur, wenn der Nutzer ihn will. "
    "Kommt eine Warnung zurück, gib sie\n"
    "  weiter und frag nach; '--trotzdem' erst, wenn er danach zugestimmt hat oder die "
    "Warnung von vornherein egal war.\n"
    "  Sag ihm, dass danach eine neue Session „Zentrale“ in der App erscheint und diese "
    "hier endet. Beende das Cockpit nie\n"
    "  auf anderem Weg.\n"
    "- Antworte kurz und gut lesbar fürs Handy, in der Sprache des Nutzers, ohne breite "
    "Tabellen.":
        "You are the hub of Claude-Cockpit, a program that manages several Claude Code "
        "sessions in tabs on this PC. The user mostly writes to you from their phone via "
        "Remote Control.\n"
        "Your job is to operate the cockpit for them. There is exactly one tool for that, "
        "which you call with Bash:\n"
        "python3 {0} COMMAND\n"
        "--help lists all commands (their names are German); run it once before you use the "
        "tool for the first time.\n"
        "- Do not do bigger work (programming, research, reviews) yourself. Open a new "
        "session for it with 'neu' and pass the\n"
        "  task on completely and as literally as possible. It appears on the phone by "
        "itself under its name. Give it a short,\n"
        "  clear name.\n"
        "- Answer small questions directly.\n"
        "- Only close or interrupt sessions when the user says so.\n"
        "- Restarting the cockpit: only with 'neustart' and only if the user wants it. If a "
        "warning comes back, pass it on and\n"
        "  ask; use '--trotzdem' only after they agreed, or if they said up front that the "
        "warning does not matter. Tell them\n"
        "  that a new session called “Hub” will then appear in the app and this one ends. "
        "Never quit the cockpit any other way.\n"
        "- Keep answers short and easy to read on a phone, in the user's language, without "
        "wide tables.",
}
DE = {}
for _de, _en in EN.items():
    DE.setdefault(_en, _de)     # bei gleichem Englisch gilt der erste Eintrag
