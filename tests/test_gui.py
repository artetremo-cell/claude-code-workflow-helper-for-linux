"""Grundfunktionen der Oberfläche."""
from gui_basis import *  # noqa
import gui_basis
N = gui_basis.N
def ablauf(f):
    bereit = lambda: all(t.kann_empfangen() for t in f.tabs())
    yield "start", lambda: len(f.tabs()) == 1 and bereit()
    f.tab().sende("hallo"); yield "senden", lambda: ein() == ["\x13hallo\r"]
    t1 = f.tab(); t2 = f.neuer_tab(); yield "zweiter tab", bereit
    t2.sende("zeile1\nzeile2"); yield "mehrzeilig", lambda: "\x13\x1b[200~zeile1\nzeile2\x1b[201~\r" in ein()
    yield "bereit", bereit
    f.setze_modell("sonnet"); yield "modell", lambda: "\x13/model sonnet\r" in ein() and f.b_modell.text.get_text() == "Sonnet"
    yield "bereit", bereit
    assert [c.modell_name(x) for x in ("claude-opus-5-5", "claude-opus-5", "claude-haiku-4-5-20251001", "claude-opus-4-20250514", "opus", "", "claude-3-5-sonnet-20241022")] == ["Opus 5.5", "Opus 5", "Haiku 4.5", "Opus 4", "Opus", "", ""]
    assert [c.modell_lesen(x) for x in ("Opus 5.5", "opus-5.5", "claude-sonnet-5", "haiku", None)] == ["claude-opus-5-5", "claude-opus-5-5", "claude-sonnet-5", "haiku", ""]
    try: c.modell_lesen("opus 5.4"); assert 0, "5.4 angenommen"
    except ValueError: pass
    f.setze_modell("claude-opus-5-5"); yield "modellversion", lambda: "\x13/model claude-opus-5-5\r" in ein() and f.b_modell.text.get_text() == "Opus 5.5"
    f.b_modell.get_popover().popup(); ab = time.time(); yield "menü", lambda: time.time() - ab > 1
    bild(f, "modellversionen"); f.b_modell.get_popover().popdown(); yield "bereit", bereit
    f.lade_liste(); yield "liste", lambda: len(f.gespeichert) == 2
    n = f.nb.get_n_pages(); f.oeffne(next(s for s in f.gespeichert if s["id"] == t1.sid)); assert f.tab() is t1 and f.nb.get_n_pages() == n
    f.plane({"name": "m", "text": "makro1"}, time.time() + 2, 0, t1); yield "plan", lambda: "\x13makro1\r" in ein() and not f.zeitplan
    yield "bereit", bereit
    t1.sende("arbeite"); yield "busy", lambda: t1.status == "busy"
    f.plane({"name": "m", "text": "nachher"}, time.time(), 0, t1); yield "makro wartet auf fertig", lambda: "\x13nachher\r" in ein() and t1.status == "idle"
    f.plane({"name": "o", "text": "oft"}, time.time(), 5, t1); yield "wiederholt", lambda: "\x13oft\r" in ein() and f.zeitplan[0]["faellig"] > time.time() + 200
    f.zeitplan.clear(); f.plane({"name": "n", "text": "in neuer"}, time.time(), 0, None); yield "neue session", lambda: len(f.tabs()) == 3 and "\x13in neuer\r" in ein()
    yield "bereit", bereit
    f.screenshot(); assert len(os.listdir(c.BILDER)) == 1
    f.makros.append({"name": "Weiter", "text": "mach weiter"}); f.login_neu(); yield "login", lambda: len(konten.liste()) == 2 and not f.login_fenster
    assert konten.aktiv() == "aaa"; sids = [t.sid for t in f.tabs()]; vor = len(log())
    k = next(k for k in konten.liste() if k["uuid"] == "bbb"); f.wechsle_konto(k)
    yield "wechsel", lambda: not f.wechsel and konten.aktiv() == "bbb" and bereit()
    neu = [x for x in log()[vor:] if "start" in x]
    assert sorted(x["start"] for x in neu) == sorted(sids) and {x["konto"] for x in neu} == {"bbb"}, neu
    assert [t.sid for t in f.tabs()] == sids; assert max(i for i, x in enumerate(log()) if "ende" in x) < log().index(neu[0])
    t1.sende("arbeite"); yield "busy", lambda: t1.status == "busy"
    # Wächter: Aufgabe in einem anderen Tab
    yield "bereit", bereit
    f.is_active = lambda: True; f.nb.set_current_page(1); meld.clear(); t1.sende("arbeite")
    yield "wächter fertig", lambda: [n.a for n in meld] == ["Claude ist fertig"] and t1.neu
    meld[0].cb(); yield "klick zeigt tab", lambda: f.tab() is t1 and not t1.neu and meld[0].zu
    yield "bereit", bereit
    meld.clear(); t1.sende("arbeite"); yield "busy", lambda: t1.status == "busy"
    yield "angesehener tab bleibt still", lambda: bereit() and time.time() - t1.bereit_seit > 3
    assert not meld
    # Auslöser: t1 fertig -> t2, obwohl t1 gerade angesehen wird
    yield "bereit", bereit
    f.neuer_ausloeser({"name": "k", "text": "kette"}, t1, t2, 1); t1.sende("arbeite")
    yield "auslöser", lambda: any(x.get("sid") == t2.sid and "kette" in x.get("eingabe", "") for x in log())
    assert not f.ausloeser; yield "bereit", bereit
    # Selbstauslöser hört nach der Anzahl auf
    f.neuer_ausloeser({"name": "k", "text": "arbeite selbst"}, t1, t1, 2); t1.sende("arbeite")
    n = lambda: sum("arbeite selbst" in x for x in ein())
    yield "selbst 2x", lambda: n() == 2 and t1.status == "busy"
    yield "ruhe", lambda: bereit() and time.time() - t1.bereit_seit > 4
    assert n() == 2 and not f.ausloeser and not f.zeitplan
    # irgendeiner -> neue Session; die neue stößt sich nicht selbst an
    k0 = len(f.tabs()); f.neuer_ausloeser({"name": "k", "text": "arbeite neu"}, None, None, 3); t1.sende("arbeite")
    yield "neue durch auslöser", lambda: len(f.tabs()) == k0 + 1 and any("arbeite neu" in x for x in ein())
    yield "ruhe", lambda: bereit() and all(time.time() - t.bereit_seit > 4 for t in f.tabs())
    assert len(f.tabs()) == k0 + 1 and f.ausloeser[0]["mal"] == 2, f.ausloeser
    f.ausloeser.clear(); f.tab_schliessen(f.tabs()[-1]); yield "zu", lambda: len(f.tabs()) == k0
    # alter Verweis wandert bei neuer Session-ID mit
    f.neuer_ausloeser({"name": "k", "text": "x"}, t1, t1, 1); e = t1.sid; t1.sid = "neu"; f.sid_neu(t1, e)
    assert f.ausloeser[0]["sid"] == f.ausloeser[0]["quelle"] == "neu"; t1.sid = e; f.ausloeser.clear()
    f.nb.set_current_page(0); meld.clear()
    t1.sende("arbeite"); yield "busy", lambda: t1.status == "busy"
    f.vorgemerkt = next(k for k in konten.liste() if k["uuid"] == "aaa"); e0 = time.time() + 1.5; yield "noch nicht gewechselt", lambda: time.time() > e0
    assert konten.aktiv() == "bbb"; yield "vorgemerkter wechsel", lambda: konten.aktiv() == "aaa" and not f.wechsel and bereit()
    t2.sende("frage"); yield "waiting", lambda: t2.status == "waiting"
    assert [(n.a, n.u) for n in meld] == [("Claude wartet auf deine Antwort", N.Urgency.CRITICAL)], meld
    f.plane({"name": "m", "text": "NICHT"}, time.time(), 0, t2); f.plane({"name": "s", "text": "spaeter"}, time.time() + 1800, 0, t1)
    yield "wartet", lambda: any(p.get("wartet") for p in f.zeitplan)
    assert not any("NICHT" in x for x in ein())
    f.lade_liste(); yield "liste4", lambda: len(f.gespeichert) == 4
    for n, b in (("konto", f.b_konto), ("modell", f.b_modell), ("makro", f.b_makro), ("wache", f.b_wache)):
        b.get_popover().popup(); e = time.time() + .6; yield "pop " + n, lambda: time.time() > e
        bild(f, n); b.get_popover().popdown()
    def dialog():
        w = [w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog) and w.get_visible()]
        if w: bild(f, "dialog"); w[0].response(Gtk.ResponseType.CANCEL); return False
        return True
    def stelle():
        for w in Gtk.Window.list_toplevels():
            if isinstance(w, Gtk.Dialog) and w.get_visible():
                def lauf(x):
                    if isinstance(x, Gtk.ComboBoxText): x.set_active_id("fertig")
                    elif isinstance(x, Gtk.Container): x.forall(lauf)
                lauf(w)
        return False
    GLib.timeout_add(300, stelle); GLib.timeout_add(900, dialog); f.neuer_ausloeser({"name": "Review", "text": "x"}, t1, None, 2); f.makro_dialog(); f.ausloeser.clear(); z = f.zeitplan[:]; f.zeitplan.clear()
    f.tab_schliessen(t1); yield "tab zu", lambda: t1 not in f.tabs()
    f.zeitplan[:] = []; f.merke(); z = konten.lies(c.ZUSTAND); assert len(z["tabs"]) == 2, z["tabs"]
    f.beenden(); yield "ENDE", lambda: False
starte(ablauf)
