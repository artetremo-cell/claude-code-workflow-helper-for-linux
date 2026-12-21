"""Notizen & Kalender: Daten, Fenster, Erinnerung, Befehle vom Handy."""
from gui_basis import *  # noqa
import datetime as dt
import notizen as nz


def logik():
    h = dt.date.today()
    assert nz.lies_datum("") == nz.lies_datum("heute") == h.isoformat()
    assert nz.lies_datum("morgen") == (h + dt.timedelta(1)).isoformat()
    assert nz.lies_datum("+3") == (h + dt.timedelta(3)).isoformat()
    assert nz.lies_datum("24.12.2027") == "2027-12-24" == nz.lies_datum("2027-12-24")
    assert nz.lies_datum("1.1.") > h.isoformat()          # ohne Jahr: nie in der Vergangenheit
    for x in ("32.1.", "bald", "2026-13-01"):
        try:
            nz.lies_datum(x); raise AssertionError(x)
        except ValueError:
            pass
    assert nz.lies_zeit("9") == "09:00" and nz.lies_zeit("14.30") == "14:30" and nz.lies_zeit("") == ""
    for x in ("25:00", "9:7", "x"):
        try:
            nz.lies_zeit(x); raise AssertionError(x)
        except ValueError:
            pass
    n = nz.Notizen(H + "/n.json")
    p = n.neues_projekt("  FloraSpec   Sensor ")
    assert p["name"] == "FloraSpec Sensor" and n.finde_projekt("sensor") is p
    try:
        n.neues_projekt("floraspec sensor"); raise AssertionError("doppelt")
    except ValueError:
        pass
    q = n.finde_projekt("Cockpit", neu=True)
    gestern = (h - dt.timedelta(1)).isoformat()
    a = n.neu("Kabel löten", gestern, "10:00", p["id"], aufgabe=True)
    b = n.neu("Zwischenstand: Sensor misst", projekt=p["id"])
    c_ = n.neu("später", (h + dt.timedelta(5)).isoformat(), "08:00", q["id"], aufgabe=True)
    assert n.offen() == [a, c_] and n.heute_offen() == [a] and n.faellig() == [a]
    assert n.von_projekt(p["id"]) == [b, a]
    assert n.tage_im_monat(h.year, h.month).get(h.day) == "notiz"
    n.aendere(a, gemeldet=True); assert n.faellig() == []
    n.aendere(a, zeit="11:00"); assert n.faellig() == [a]      # verschoben → wieder erinnern
    m = nz.Notizen(H + "/n.json")                               # gespeichert?
    assert [e["text"] for e in m.eintraege] == ["Kabel löten", "Zwischenstand: Sensor misst", "später"]
    n.loesche_projekt(p["id"]); assert a["projekt"] is None and len(n.eintraege) == 3
    assert "☐" in n.zeile(c_) and "[Cockpit]" in n.zeile(c_)
    print("ok  logik", flush=True)


def ablauf(f):
    bereit = lambda: all(t.kann_empfangen() for t in f.tabs())
    yield "start", bereit
    assert f.b_notiz.text.get_text() == "Notizen"
    f.zeige_notizen(); w = f.notiz_fenster
    yield "fenster", lambda: w.get_mapped()
    # Projekt anlegen über den Dialog
    def dialog():
        d = [x for x in Gtk.Window.list_toplevels() if isinstance(x, Gtk.Dialog) and x.get_visible()]
        if not d: return True
        e = d[0].get_content_area().get_children()[0]; e.set_text("Claude-Cockpit")
        d[0].response(Gtk.ResponseType.OK); return False
    GLib.timeout_add(300, dialog); w.projekt_dialog()
    assert [p["name"] for p in f.notizen.projekte] == ["Claude-Cockpit"] and w.ansicht == "projekt"
    pid = f.notizen.projekte[0]["id"]
    # Notiz über den Editor, Projekt ist vorgewählt
    w.leere_editor(); assert w.ed_projekt.get_active_id() == pid
    w.text.get_buffer().set_text("Notizen gebaut, Tests laufen"); w.sichere()
    assert f.notizen.eintraege[-1]["projekt"] == pid and f.notizen.eintraege[-1]["art"] == "notiz"
    # Aufgabe für heute mit Uhrzeit in der Vergangenheit → Erinnerung
    w.r_plan.set_active(True); w.text.get_buffer().set_text("Release vorbereiten")
    w.zeit.set_text("00:00"); w.sichere()
    e = f.notizen.eintraege[-1]; assert e["art"] == "plan" and e["zeit"] == "00:00"
    assert f.b_notiz.text.get_text() == "Notizen (1)"
    # kaputte Uhrzeit: Fehlermeldung, nichts gespeichert
    w.text.get_buffer().set_text("x"); w.zeit.set_text("99"); w.sichere()
    assert w.fehler.get_visible() and len(f.notizen.eintraege) == 2
    w.leere_editor(); w.r_notiz.set_active(True)
    meld.clear(); f.takt_notizen()
    assert len(meld) == 1 and "Release vorbereiten" in meld[0].a and e["gemeldet"], meld
    f.takt_notizen(); assert len(meld) == 1                   # nur einmal
    w.springe(nz.heute()); e2 = time.time() + .5
    yield "tag", lambda: time.time() > e2
    bild(f, "notizen")
    assert len([r for r in w.lb.get_children() if getattr(r, "e", None)]) == 2
    w.setze_ansicht("offen"); assert len([r for r in w.lb.get_children() if getattr(r, "e", None)]) == 1
    # Abhaken über die Liste
    w.abhaken(e, True); assert e["erledigt"] and f.b_notiz.text.get_text() == "Notizen"
    # Befehle vom Handy
    r = f.befehl({"befehl": "notiz", "text": "Akku laden", "datum": "morgen", "zeit": "9",
                  "aufgabe": True, "projekt": "Werkstatt"})
    assert "Notiert" in r and "09:00" in r and "[Werkstatt]" in r, r
    assert len(f.notizen.projekte) == 2
    r = f.befehl({"befehl": "notizen"}); assert "Akku laden" in r and "Werkstatt" in r, r
    r = f.befehl({"befehl": "notizen", "projekt": "cockpit"}); assert "Notizen gebaut" in r, r
    r = f.befehl({"befehl": "notizen", "erledigt": "akku"}); assert "Abgehakt" in r, r
    try:
        f.befehl({"befehl": "notiz", "text": "x", "datum": "irgendwann"}); raise AssertionError
    except ValueError:
        pass
    # Sprache wechseln baut das Fenster neu
    f.wechsle_sprache(); yield "englisch", lambda: f.notiz_fenster and f.notiz_fenster.get_mapped()
    assert f.notiz_fenster.get_title() == "Notes & calendar" and f.b_notiz.text.get_text() == "Notes"
    e3 = time.time() + .5; yield "bild en", lambda: time.time() > e3
    bild(f, "notizen-en")
    f.wechsle_sprache()
    f.notiz_fenster.zu(); assert not f.notiz_fenster.get_visible()
    assert c.konten.lies(nz.DATEI)["eintraege"][-1]["text"] == "Akku laden"
    f.beenden(); yield "ENDE", lambda: False


logik()
starte(ablauf)
