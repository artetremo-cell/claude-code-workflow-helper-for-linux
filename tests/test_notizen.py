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
    # Automatiken: Wiederholung, fällig, verpasst
    assert nz.naechstes("2027-01-29", "09:00", "werktags", dt.datetime(2027, 1, 29, 10)) == "2027-02-01"
    assert nz.naechstes("2027-01-31", "09:00", "monatlich", dt.datetime(2027, 1, 31, 10), 31) == "2027-02-28"
    assert nz.naechstes("2027-02-28", "09:00", "monatlich", dt.datetime(2027, 2, 28, 10), 31) == "2027-03-31"
    assert nz.naechstes("2027-01-01", "09:00", "taeglich", dt.datetime(2027, 1, 5, 8)) == "2027-01-05"
    assert nz.naechstes("2027-01-01", "09:00", "", dt.datetime(2027, 1, 5)) is None
    try:
        n.neu("x", auto={}); raise AssertionError("ohne Uhrzeit")
    except ValueError:
        pass
    jetzt = dt.datetime.now().replace(second=0, microsecond=0)
    a1 = n.neu("Mach den Check", jetzt.date().isoformat(), jetzt.strftime("%H:%M"),
               auto={"wdh": "taeglich", "name": "Check"})
    a2 = n.neu("alt", (h - dt.timedelta(2)).isoformat(), "08:00", auto={})
    los, weg = n.auto_faellig(jetzt + dt.timedelta(seconds=30))
    assert los == [a1] and weg == [a2], (los, weg)
    n.auto_erledigt(a1, jetzt + dt.timedelta(seconds=30))
    assert a1["datum"] == (jetzt.date() + dt.timedelta(1)).isoformat() and not a1["erledigt"]
    n.auto_erledigt(a2, verpasst=True); assert a2["verpasst"] and n.auto_faellig() == ([], [])
    n.aendere(a2, datum=h.isoformat()); assert not a2["verpasst"]
    assert "⚙" in n.zeile(a1) and "täglich" in n.zeile(a1) and "„Check“" in n.zeile(a1)
    assert a1 in n.automatiken() and a1 not in n.offen()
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
    # Automatik über den Editor: Zeit gerade eben → neue Session mit der Bitte
    jetzt = dt.datetime.now()
    w.r_auto.set_active(True); assert w.auto_zeile.get_visible()
    w.text.get_buffer().set_text("Sag kurz hallo"); w.zeit.set_text("")
    w.sichere(); assert w.fehler.get_visible()                  # Uhrzeit fehlt
    w.zeit.set_text(jetzt.strftime("%H:%M")); w.a_name.set_text("Morgencheck")
    w.a_wdh.set_active_id("taeglich"); w.a_modell.set_active_id("haiku")
    w.setze_ed_datum(jetzt.date().isoformat()); e5 = time.time() + .4
    yield "auto editor", lambda: time.time() > e5
    bild(f, "auto-editor"); w.sichere()
    a = f.notizen.eintraege[-1]
    assert a["art"] == "auto" and a["name"] == "Morgencheck" and a["modell"] == "haiku", a
    assert w.a_name.get_text() == "" and w.a_wdh.get_active_id() == ""   # Felder wieder leer
    w.r_notiz.set_active(True); assert not w.auto_zeile.get_visible()
    w.springe(a["datum"]); e4 = time.time() + .4
    yield "auto zeile", lambda: time.time() > e4
    bild(f, "automatik")
    vorher = len(f.tabs()); f.takt_notizen()
    yield "auto tab", lambda: len(f.tabs()) == vorher + 1
    t = [x for x in f.tabs() if x.titel == "Morgencheck"][0]
    assert t.modell == "haiku" and t.cwd == c.STANDARD_ORDNER
    yield "auto gesendet", lambda: any("Sag kurz hallo" in x for x in ein())
    assert a["datum"] == (jetzt.date() + dt.timedelta(1)).isoformat() and a.get("zuletzt")
    f.takt_notizen(); assert len(f.tabs()) == vorher + 1           # nicht doppelt
    # Makro als Automatik vom Handy, einmalig, Ordner H
    f.makros.append({"name": "Aufräumen", "text": "Räum bitte auf"})
    r = f.befehl({"befehl": "notiz", "automatik": True, "makro": "aufr", "ordner": H,
                  "zeit": jetzt.strftime("%H:%M"), "datum": "heute"})
    assert "Makro „Aufräumen“" in r, r
    b2 = f.notizen.eintraege[-1]; f.takt_notizen()
    yield "makro gesendet", lambda: any("Räum bitte auf" in x for x in ein())
    assert b2["erledigt"] and any(x.titel == "Aufräumen" and x.cwd == H for x in f.tabs()), [(x.titel, x.cwd) for x in f.tabs()]
    # Verpasst (Cockpit war zu): nicht starten, Hinweis, „Jetzt ausführen“ holt nach
    f.notizen.neu("Verpasst", "2026-01-01", "08:00", auto={"name": "Alt"})
    v = f.notizen.eintraege[-1]; vorher = len(f.tabs()); f.takt_notizen()
    assert v["verpasst"] and len(f.tabs()) == vorher and "verpasst" in f.info_text.get_text()
    f.starte_automatik(v, sofort=True)
    yield "nachgeholt", lambda: any("Verpasst" in x for x in ein())
    assert v["erledigt"] and not v["verpasst"]
    try:
        f.befehl({"befehl": "notiz", "automatik": True, "text": "x", "datum": "heute"})
        raise AssertionError("ohne Zeit")
    except ValueError:
        pass
    f.notizen.loesche(a["id"])          # nicht morgen im Sprachtest auslösen
    for x in [x for x in f.tabs() if x.titel in ("Morgencheck", "Aufräumen", "Alt")]:
        yield "bereit " + x.titel, lambda x=x: x.kann_empfangen()
        f.tab_schliessen(x)
    # Sprache wechseln baut das Fenster neu
    f.wechsle_sprache(); yield "englisch", lambda: f.notiz_fenster and f.notiz_fenster.get_mapped()
    assert f.notiz_fenster.get_title() == "Notes & calendar" and f.b_notiz.text.get_text() == "Notes"
    e3 = time.time() + .5; yield "bild en", lambda: time.time() > e3
    bild(f, "notizen-en")
    f.wechsle_sprache()
    f.notiz_fenster.zu(); assert not f.notiz_fenster.get_visible()
    assert any(e["text"] == "Akku laden" for e in c.konten.lies(nz.DATEI)["eintraege"])
    f.beenden(); yield "ENDE", lambda: False


logik()
starte(ablauf)
