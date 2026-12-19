"""Für-später-Liste: merken, Kopie, Wiederherstellen nach Claudes Aufräumen."""
from gui_basis import *  # noqa
import shutil
def ablauf(f):
    s = c.sitzungen; bereit = lambda: all(t.kann_empfangen() for t in f.tabs())
    def dialog(tun, n=None):
        def los():
            w = [w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog) and w.get_visible()][0]
            if n: bild(f, n)
            felder = []
            def suche(x):
                if isinstance(x, (Gtk.Entry, Gtk.TextView, Gtk.CheckButton)): felder.append(x)
                elif isinstance(x, Gtk.Container): x.forall(suche)
            suche(w.get_content_area()); w.response(tun({type(x).__name__: x for x in felder})); return False
        GLib.timeout_add(500, los)
    yield "start", bereit
    t1 = f.tab(); f.merke_tab(t1); assert not f.spaeter and "leer" in f.info_text.get_text()
    t1.sende("hallo"); yield "geschrieben", lambda: t1.sid and s.transkript(t1.sid)
    yield "bereit", bereit
    sid, orig = t1.sid, s.transkript(t1.sid)
    os.makedirs(orig[:-6] + "/subagents"); open(orig[:-6] + "/subagents/a.jsonl", "w").write("{}")
    f.neuer_tab(); yield "zweiter", bereit
    # Abbrechen merkt nichts; danach mit Name und Notiz, Tab geht zu
    dialog(lambda x: Gtk.ResponseType.CANCEL); f.merke_tab(t1); assert not f.spaeter
    def ausfuellen(x):
        x["Entry"].set_text("Sensor fertig bauen"); x["TextView"].get_buffer().set_text("Weiter bei Schritt 3"); return Gtk.ResponseType.OK
    dialog(ausfuellen, "merken"); f.merke_tab(t1)
    yield "tab zu", lambda: t1 not in f.tabs()
    p = f.spaeter[0]; assert (p["name"], p["notiz"], p["sid"]) == ("Sensor fertig bauen", "Weiter bei Schritt 3", sid)
    assert abs(p["abgelegt"] - time.time()) < 10 and c.konten.lies(c.ZUSTAND)["spaeter"][0]["name"] == p["name"]
    kopie = c.SPAETER + "/" + sid; assert open(kopie + "/verlauf.jsonl").read() == open(orig).read()
    assert os.path.exists(kopie + "/beiwerk/subagents/a.jsonl") and os.stat(kopie).st_mode & 0o77 == 0
    assert len(f.lb_s.get_children()) == 1 and "(1)" in f.stapel.child_get_property(f.stapel.get_child_by_name("spaeter"), "title")
    # Suche findet auch die Notiz
    f.suche.set_text("schritt 3"); assert f.filter(f.lb_s.get_children()[0]); f.suche.set_text("gibtsnicht"); assert not f.filter(f.lb_s.get_children()[0]); f.suche.set_text("")
    # Claude räumt auf: alles weg. Liste und Kopie bleiben, Öffnen holt die Session zurück
    inhalt = open(orig).read(); os.unlink(orig); shutil.rmtree(orig[:-6]); p["kopiert"] = 0
    f.lade_liste(); yield "liste neu", lambda: not f.lade
    assert f.spaeter and os.path.exists(kopie + "/verlauf.jsonl") and not s.transkript(sid)
    t = f.oeffne_spaeter(p); yield "zurück", bereit
    assert open(orig).read() == inhalt and os.path.exists(orig[:-6] + "/subagents/a.jsonl") and time.time() - os.stat(orig).st_mtime < 60
    assert [x for x in log() if "start" in x][-1]["args"][:2] == ["--resume", sid]
    yield "name am tab", lambda: t.titel == "Sensor fertig bauen"
    n = f.nb.get_n_pages(); assert f.oeffne_spaeter(p) is t and f.nb.get_n_pages() == n
    # weiterarbeiten: Kopie zieht nach
    t.sende("neues"); yield "neues", lambda: "neues" in open(orig).read()
    yield "bereit", bereit
    p["kopiert"] = 0; f.lade_liste(); yield "kopie frisch", lambda: "neues" in open(kopie + "/verlauf.jsonl").read()
    # bearbeiten
    def um(x): x["Entry"].set_text("Anders"); return Gtk.ResponseType.OK
    dialog(um); f.spaeter_dialog({"id": sid, "cwd": p["cwd"], "titel": "x"}); assert p["name"] == "Anders" and p["notiz"] and len(f.spaeter) == 1
    yield "tab folgt", lambda: t.titel == "Anders"
    f.stapel.set_visible_child_name("spaeter"); e = time.time() + .5; yield "bild", lambda: time.time() > e
    bild(f, "spaeter"); f.stapel.set_visible_child_name("verlauf")
    # erledigt, rückgängig, endgültig
    f.spaeter_erledigt(p); assert not f.spaeter and not os.path.exists(kopie) and os.path.exists(orig)
    f.info_antwort(None, 1); assert f.spaeter == [p] and os.path.exists(kopie + "/verlauf.jsonl")
    f.tab_schliessen(t); yield "zu", lambda: t not in f.tabs()
    os.unlink(orig); antwort = []; f.frage = lambda *a: antwort.append(a) or -1
    f.spaeter_erledigt(p); assert antwort and f.spaeter and os.path.exists(kopie)
    f.frage = lambda *a: 0; f.spaeter_erledigt(p); assert not f.spaeter and not os.path.exists(kopie)
    f.beenden(); yield "ENDE", lambda: False
starte(ablauf)
