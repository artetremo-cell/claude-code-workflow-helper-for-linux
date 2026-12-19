"""Plus-Karte, versteckte Zentrale, Aufräumen alter Zentrale-Sessions."""
import sys; sys.argv.append("--zentrale")
from gui_basis import *  # noqa
from gi.repository import Gdk
import signal
c.protokoll.RUHE = 1
def ablauf(f):
    bereit = lambda: all(t.kann_empfangen() for t in f.tabs())
    letzte = lambda: f.nb.page_num(f.plus) == f.nb.get_n_pages() - 1 and f.plus not in f.tabs()
    sichtbar = lambda: [t for t in f.tabs() if t.get_visible()]
    def klick(n):
        ev = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS); ev.button.button = n
        ev.button.window = f.get_window(); return f.nb.get_tab_label(f.plus).emit("button-press-event", ev)
    yield "start", bereit
    z, a = f.tabs(); assert letzte() and f.tab() is a
    bild(f, "tabs")
    # Plus öffnet hinter dem letzten Tab und bleibt selbst ganz hinten
    klick(1); assert len(f.tabs()) == 3 and f.tab() is f.tabs()[-1] and letzte()
    b = f.tab(); yield "bereit", bereit
    f.nb.reorder_child(a, -1); assert letzte() and f.tabs() == [z, b, a]
    # letzten Tab schließen: der Nachbar kommt nach vorn, nicht die Plus-Karte
    f.waehle_tab(a); f.tab_schliessen(a); yield "zu", lambda: a not in f.tabs()
    assert f.tab() is b and len(f.tabs()) == 2
    # verstecken: läuft weiter, bleibt versteckt, Tastatur überspringt sie
    f.waehle_tab(z); pid = z.pid; f.verstecke_zentrale(True)
    assert f.tab() is b and sichtbar() == [b] and z.pid == pid and c.konten.lies(c.ZUSTAND)["zentrale_versteckt"] is True
    ev = Gdk.Event.new(Gdk.EventType.KEY_PRESS); ev.key.keyval = Gdk.KEY_Page_Up; ev.key.state = Gdk.ModifierType.CONTROL_MASK
    f.kuerzel(f, ev.key); assert f.tab() is b
    # Gespräch in der versteckten Zentrale, dann frisch: Altes wird protokolliert und gelöscht
    alt = z.sid; z.sende("hallo zentrale"); yield "geschrieben", lambda: c.sitzungen.transkript(alt) and c.sitzungen.letzte_antwort(alt) == "ok"
    b.sende("hallo b"); yield "b geschrieben", lambda: c.sitzungen.transkript(b.sid)
    f.lade_liste(); yield "liste ohne zentrale", lambda: [s["id"] for s in f.gespeichert] == [b.sid]
    assert c.sitzungen.transkript(alt)           # läuft noch, also nicht anfassen
    z.beende(); yield "frisch", lambda: z.pid and z.pid != pid and z.kann_empfangen()
    assert not z.get_visible() and z.sid != alt
    ab = time.time(); yield "ruhe", lambda: time.time() > ab + 1
    f.lade_liste(); yield "aufgeräumt", lambda: not c.sitzungen.transkript(alt) and not f.lade
    o = c.protokoll.ORDNER; t = open(o + "/" + os.listdir(o)[0]).read()
    assert "hallo zentrale" in t and "Zentrale: ok" in t and "hallo b" not in t, t
    assert c.sitzungen.transkript(b.sid) and c.protokoll.gemerkte() == [z.sid]
    # alles Sichtbare zu: Seite mit Knopf statt leerem Fenster
    f.tab_schliessen(b); yield "b zu", lambda: b not in f.tabs()
    assert f.tab() is None and f.nb.get_current_page() == f.nb.page_num(f.plus)
    ab = time.time(); yield "gemalt", lambda: time.time() > ab + .5
    bild(f, "leer"); f.zeige_status(); f.zeige_modell()
    f.b_handy.get_popover().popup(); ab = time.time(); yield "popover", lambda: time.time() > ab + .7
    bild(f, "handy"); f.b_handy.get_popover().popdown()
    f.verstecke_zentrale(False); assert f.tab() is z and z.get_visible()
    # beim nächsten Start weiterhin versteckt
    f.verstecke_zentrale(True); f.schalte_zentrale(False); yield "aus", lambda: not f.tabs()
    f.schalte_zentrale(True); yield "an", lambda: f.tabs() and f.tabs()[0].kann_empfangen()
    assert not f.tabs()[0].get_visible() and f.tab() is None
    klick(1); yield "neu", bereit
    assert len(f.tabs()) == 2 and f.tab() is f.tabs()[1] and letzte()
    f.beenden(); yield "ENDE", lambda: False
starte(ablauf)
