"""Makroketten und Weitermachen nach einem Limit."""
from gui_basis import *  # noqa
c.KULANZ = 3
def ablauf(f):
    bereit = lambda: all(t.kann_empfangen() for t in f.tabs())
    an = lambda t: [x["eingabe"].strip("\x13\r") for x in log() if x.get("sid") == t.sid and "eingabe" in x]
    K = lambda *s: {"name": "K", "text": "x", "schritte": [{"text": x.lstrip("+"), "neu": x[0] == "+"} for x in s]}
    yield "start", bereit
    t1 = f.tab(); f.is_active = lambda: False
    # langsamer, sehr kurzer, /befehl, neue Session; nur eine Meldung am Ende
    f.makro_jetzt(K("arbeite eins", "kurz zwei", "/model haiku", "+arbeite drei", "kurz vier"))
    yield "schritt 1", lambda: an(t1) == ["arbeite eins"] and t1.status == "busy"
    f.plane({"name": "m", "text": "dazwischen"}, time.time(), 0, t1)
    yield "kette durch", lambda: len(f.tabs()) == 2 and not f.laeufe
    t2 = f.tabs()[1]
    assert an(t1)[:3] == ["arbeite eins", "kurz zwei", "/model haiku"], an(t1)
    assert an(t2) == ["arbeite drei", "kurz vier"], an(t2)
    assert [n.a for n in meld if "Kette" in n.a] == ["Kette „K“ ist fertig"], [n.a for n in meld]
    yield "makro danach", lambda: an(t1)[-1] == "dazwischen" and not f.zeitplan
    yield "bereit", bereit
    # Fehler und Esc halten an, statt weiterzulaufen; Auslöser feuert dabei nicht
    for wort in ("oberfehler", "esc"):
        f.neuer_ausloeser({"name": "a", "text": "kurz AUSGELOEST"}, t1, t1, 1)
        f.plane(K(wort, "kurz folge"), time.time(), 0, t1)
        yield wort + " hält an", lambda: f.laeufe and f.laeufe[0].get("pause")
        e = time.time() + 3; yield "bleibt", lambda: time.time() > e
        assert an(t1)[-1] == wort, an(t1)
        f.lauf_weiter(f.laeufe[0]); yield "fortgesetzt und durch", lambda: not f.laeufe and an(t1)[-1] == "kurz AUSGELOEST"
        assert an(t1)[-3:] == [c.WEITER, "kurz folge", "kurz AUSGELOEST"], an(t1)
        yield "bereit", bereit
    # Limit mitten in der Kette: warten, weitermachen, dann erst nächster Schritt
    f.plane(K("limit", "kurz danach"), time.time(), 0, t1)
    yield "limit erkannt", lambda: t1.limit and not f.laeufe[0].get("pause")
    reset = t1.limit["reset"]; assert c.konten.lies(c.ZUSTAND)["tabs"][0]["limit"]
    f.plane({"name": "m", "text": "kurz spaeter"}, time.time(), 0, t1)
    yield "noch gesperrt", lambda: time.time() > reset - 1
    assert an(t1)[-1] == "limit"
    for n, b in (("makro2", f.b_makro),):
        b.get_popover().popup(); e2 = time.time() + .6; yield "pop", lambda: time.time() > e2
        bild(f, n); b.get_popover().popdown()
    yield "nach limit", lambda: an(t1)[-1] == "kurz spaeter" and not f.laeufe
    assert an(t1)[-4:] == ["limit", c.WEITER, "kurz danach", "kurz spaeter"], an(t1)
    yield "bereit", bereit
    # abgeschaltet: nichts passiert. Neustart des Tabs: Limit bleibt gemerkt
    f.auto_weiter = False; t1.sende("limit"); yield "limit 2", lambda: t1.limit
    e3 = t1.limit["ab"] + 3; yield "aus heißt aus", lambda: time.time() > e3
    assert an(t1)[-1] == "limit"
    t1.geparkt = True; t1.beende(); yield "beendet", lambda: t1.pid is None
    t1.starte(); f.auto_weiter = True
    yield "weiter nach neustart", lambda: an(t1)[-1] == c.WEITER and not t1.limit
    yield "bereit", bereit
    # anderes Konto: nicht von selbst weitermachen
    t1.sende("limit"); yield "limit 3", lambda: t1.limit
    t1.limit["konto"] = "anderes"; e4 = t1.limit["ab"] + 3; yield "anderes konto", lambda: time.time() > e4
    assert an(t1)[-1] == "limit"; t1.limit = None
    # alte Session mit längst vergangenem Limit wird nicht angestoßen
    sid = t1.sid; f.tab_schliessen(t1); yield "zu", lambda: t1 not in f.tabs()
    f.gespeichert = []; f.lade_liste(); yield "liste", lambda: f.gespeichert
    alt = f.oeffne(next(s for s in f.gespeichert if s["id"] == sid)); yield "wieder auf", bereit
    e5 = time.time() + 3; yield "ruhe", lambda: time.time() > e5
    assert not alt.limit
    # --- Zeitversatz (1 "Minute" = 1 s)
    c.MINUTE = 1; t1 = alt
    Z = lambda *s: {"name": "Z", "text": "x", "schritte": list(s)}
    an0 = len(an(t1))
    f.plane(Z({"text": "kurz a"}, {"text": "kurz b", "wann": "pause", "min": 8}, {"text": "kurz c", "wann": "start", "min": 15}), time.time(), 0, t1)
    yield "a", lambda: len(an(t1)) == an0 + 1
    z0 = time.time(); yield "b nach pause", lambda: len(an(t1)) == an0 + 2
    assert 9 < time.time() - z0 < 18, time.time() - z0
    z1 = time.time(); yield "b schon fertig, wartet auf zeit", lambda: f.laeufe[0].get("fertig") and f.lauf_wartezeit(f.laeufe[0]) > 2
    yield "c nach start", lambda: len(an(t1)) == an0 + 3
    assert 13 < time.time() - z1 < 18, time.time() - z1
    yield "durch", lambda: not f.laeufe and bereit()
    # neue Session parallel, während der vorige noch arbeitet
    n0 = len(f.tabs()); f.plane(Z({"text": "arbeite lang"}, {"text": "arbeite parallel", "neu": True, "wann": "start", "min": 1}), time.time(), 0, t1)
    yield "parallel auf", lambda: len(f.tabs()) == n0 + 1 and t1.status == "busy"
    neu = f.tabs()[-1]; yield "durch", lambda: not f.laeufe and bereit() and an(neu) == ["arbeite parallel"]
    # dieselbe Session: wird trotz Arbeit abgeschickt
    f.plane(Z({"text": "arbeite lang"}, {"text": "kurz rein", "wann": "start", "min": 2}), time.time(), 0, t1)
    yield "mitten rein", lambda: f.laeufe and f.laeufe[0]["nr"] == 1 and f.laeufe[0]["phase"] == "läuft" and t1.status == "busy"
    yield "durch", lambda: not f.laeufe and bereit() and an(t1)[-1] == "kurz rein"
    # Fehler hält auch zeitversetzte Schritte an; Limit schiebt sie auf
    f.plane(Z({"text": "oberfehler"}, {"text": "kurz x", "wann": "start", "min": 12}), time.time(), 0, t1)
    yield "fehler hält an", lambda: f.laeufe and f.laeufe[0].get("pause")
    e6 = time.time() + 12; yield "bleibt stehen", lambda: time.time() > e6
    assert an(t1)[-1] == "oberfehler"; f.laeufe.clear()
    f.plane(Z({"text": "limit"}, {"text": "kurz y", "wann": "start", "min": 5}), time.time(), 0, t1)
    yield "limit", lambda: t1.limit
    yield "durch", lambda: not f.laeufe and bereit()
    assert an(t1)[-3:] == ["limit", c.WEITER, "kurz y"], an(t1)
    # Hintergrundbefehl: Kette und Auslöser warten, bis auch der fertig ist
    f.nb.set_current_page(0); meld.clear(); f.neuer_ausloeser({"name": "a", "text": "kurz AUSL"}, t1, t1, 1); t1.sende("hinten")
    yield "shell", lambda: t1.status == "shell"
    yield "zwischenmeldung", lambda: any("Zwischenstand" in n.a for n in meld)
    assert f.ausloeser; yield "ausgelöst", lambda: an(t1)[-1] == "kurz AUSL"
    yield "bereit", bereit
    f.plane(Z({"text": "hinten"}, {"text": "kurz h"}), time.time(), 0, t1); yield "shell", lambda: t1.status == "shell"
    e7 = time.time() + 4.5; yield "wartet auf hintergrund", lambda: time.time() > e7
    assert f.laeufe[0]["nr"] == 0; yield "durch", lambda: not f.laeufe and bereit() and an(t1)[-1] == "kurz h"
    # Ablageordner
    os.makedirs(c.NEUE_MAKROS); c.konten.schreibe(c.NEUE_MAKROS + "/a.json", [{"name": "Neu", "text": "x"}]); open(c.NEUE_MAKROS + "/b.json", "w").write("{kaputt")
    f.hole_neue_makros(); c.konten.schreibe(c.NEUE_MAKROS + "/a.json", [{"name": "Neu", "text": "y"}]); f.hole_neue_makros()
    assert f.makros == [{"name": "Neu", "text": "y"}] and os.listdir(c.NEUE_MAKROS) == ["b.json.fehler"], f.makros
    f.makros.clear()
    # Pause-Knopf: laufender Schritt wird fertig, der nächste wartet auf ▶
    f.plane(Z({"text": "arbeite p"}, {"text": "kurz q"}), time.time(), 0, t1); yield "läuft", lambda: t1.status == "busy"
    f.laeufe[0]["stopp"] = True; yield "angehalten", lambda: f.laeufe[0].get("pause") and f.laeufe[0]["nr"] == 1
    f.lauf_weiter(f.laeufe[0]); yield "durch", lambda: not f.laeufe and bereit()
    assert an(t1)[-2:] == ["arbeite p", "kurz q"], an(t1)
    # Dialoge
    def zu():
        w = [w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog) and w.get_visible()][0]
        bild(f, "kette"); w.response(1); return False
    f.makros.append(K("Bau Funktion X und schreib das Ergebnis nach PLAN.md", "Prüf deine Arbeit auf Fehler", "+Lies PLAN.md und schreib die Doku"))
    f.makros[0]["schritte"][1].update(wann="pause", min=10); f.makros[0]["schritte"][2].update(wann="start", min=30)
    vor = [dict(x) for x in f.makros[0]["schritte"]]
    GLib.timeout_add(700, zu); f.kette_dialog(f.makros[0]); assert f.makros[0]["schritte"] == vor and len(f.makros) == 1
    def plan():
        w = [w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog) and w.get_visible()][0]
        w.response(Gtk.ResponseType.OK); return False
    GLib.timeout_add(700, plan); f.makro_dialog(f.makros[0], True)
    assert len(f.zeitplan) == 1 and f.zeitplan[0]["schritte"] == vor and f.zeitplan[0]["faellig"] > time.time() + 1700
    f.zeitplan.clear(); f.beenden(); yield "ENDE", lambda: False
starte(ablauf)
