"""Sprache im Betrieb umschalten: alles Sichtbare wechselt, Sessions laufen weiter."""
import sys; sys.argv.append("--zentrale")
from gui_basis import *  # noqa
import re, subprocess
DEUTSCH = re.compile("[äöüßÄÖÜ„]|\\b(und|der|die|das|nicht|wenn|fertig|Abbrechen|Sitzung|Neue|Wo|Wann|Bitte|Kette|bereit|heute|Min|Speichern|Verlauf|Zentrale|Konto|Modell|Makros?)\\b")
def texte(w, ab=None):
    """Alles, was man in diesem Fenster lesen kann, samt Tooltips."""
    ab = [] if ab is None else ab
    def geh(x):
        if x.get_tooltip_text(): ab.append(x.get_tooltip_text())
        if isinstance(x, Gtk.Label): ab.append(x.get_text())
        if isinstance(x, Gtk.Entry) and x.get_placeholder_text(): ab.append(x.get_placeholder_text())
        if isinstance(x, Gtk.ComboBoxText): ab.extend(z[0] for z in x.get_model())
        if isinstance(x, Gtk.Dialog): ab.append(x.get_title() or "")
        if isinstance(x, Gtk.Container): x.forall(geh)
    geh(w); return [t for t in ab if t]
def ablauf(f):
    bereit = lambda: all(t.kann_empfangen() for t in f.tabs())
    alles = lambda: sorted(texte(f.get_titlebar()) + texte(f.get_child()))
    def englisch(was, ts):
        assert ts, was
        schlecht = [t for t in ts if DEUTSCH.search(t) and t != "Auf Deutsch umschalten"]; assert not schlecht, (was, schlecht)
    yield "start", bereit
    z, t = f.tabs(); t.sende("hallo"); yield "geschrieben", lambda: c.sitzungen.transkript(t.sid) and bereit()
    f.lade_liste(); yield "liste", lambda: f.gespeichert and not f.lade
    f.zeige_status(); de = alles(); assert "Verlauf" in de and "Für später" in de and "Switch to English" in de, de
    pids = [x.pid for x in f.tabs()]
    # Laufende und angehaltene Dinge, deren Text gespeichert ist
    f.makros.append({"name": "M1", "text": "x y"}); f.makros.append({"name": "K1", "text": "a", "schritte": [{"text": "a"}, {"text": "b", "neu": True, "wann": "pause", "min": 3}]})
    f.plane(f.makros[0], time.time() + 900, 5, None); f.neuer_ausloeser(f.makros[0], None, None, 2)
    f.laeufe.append({"id": "q", "name": "K2", "schritte": [{"text": "a"}], "nr": 0, "phase": "läuft", "seit": 0, "lief": False, "sid": None, "cwd": H, "titel": "t", "pause": "Cockpit war geschlossen"})
    f.b_sprache.clicked(); f.zeige_status()
    assert [x.pid for x in f.tabs()] == pids and c.konten.lies(c.ZUSTAND)["sprache"] == "en"
    en = alles(); englisch("fenster", en); assert "History" in en and "Hub" in en and "Auf Deutsch umschalten" in en, en
    ab = time.time(); yield "gemalt", lambda: time.time() > ab + .5
    bild(f, "englisch")
    for n, b in (("konto", f.b_konto), ("modell", f.b_modell), ("makro", f.b_makro), ("wache", f.b_wache), ("handy", f.b_handy)):
        b.get_popover().popup(); ab = time.time(); yield "pop " + n, lambda: time.time() > ab + .6
        ts = texte(b.get_popover()); englisch(n, ts); bild(f, "en-" + n); b.get_popover().popdown()
        if n == "makro": assert "PAUSED: Cockpit was closed" in ts and "any tab done → new session" in ts, ts
    gesehen = []
    def dialog(n):
        w = [w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog) and w.get_visible()]
        if not w: return True
        gesehen.append((n, texte(w[0]))); bild(f, "en-" + n); w[0].response(Gtk.ResponseType.CANCEL); return False
    for n, auf in (("makrodialog", f.makro_dialog), ("planen", lambda: f.makro_dialog(f.makros[0], True)), ("kettendialog", lambda: f.kette_dialog(f.makros[1])),
                   ("merken", lambda: f.merke_tab(t)), ("frage", lambda: f.beenden() if False else f.frage(c.tr("Wirklich beenden?"), c.tr("Arbeitet noch: ") + "x", c.tr("Beenden")))):
        GLib.timeout_add(500, dialog, n); auf()
    assert len(gesehen) == 5
    for n, ts in gesehen: englisch(n, ts)
    assert any("Request" == x for x in gesehen[0][1]), gesehen[0]
    # Fernsteuerung: Hilfe und Antworten
    p = subprocess.run([sys.executable, c.STEUERN, "--help"], capture_output=True, text=True); englisch("hilfe", [p.stdout]); assert "open a new session" in p.stdout
    p = subprocess.Popen([sys.executable, c.STEUERN, "liste"], stdout=subprocess.PIPE, text=True); yield "liste fern", lambda: p.poll() is not None
    s = p.stdout.read(); englisch("fernliste", [s]); assert "ready" in s and "Scheduled: M1 → new session" in s, s
    # Zentrale startet mit englischem Auftrag
    pid = z.pid; z.beende(); yield "hub neu", lambda: z.pid and z.pid != pid and z.kann_empfangen()
    a = [x for x in log() if x.get("start") == z.sid][0]["args"]; assert a[:4] == ["--remote-control", "Hub", "--name", "Hub"], a
    auftrag = a[a.index("--append-system-prompt") + 1]; englisch("auftrag", [auftrag.replace("'neu'", "")]); assert c.STEUERN in auftrag and "{0}" not in auftrag
    # und zurück: genau wie vorher
    f.zeitplan.clear(); f.ausloeser.clear(); f.laeufe.clear(); f.makros.clear()
    f.b_sprache.clicked(); f.zeige_status(); jetzt = alles(); assert jetzt == de, (set(jetzt) ^ set(de))
    assert t.pid == pids[1]; f.beenden(); yield "ENDE", lambda: False
starte(ablauf)
