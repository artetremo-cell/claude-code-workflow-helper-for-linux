"""Fester Tab „Zentrale“ und Fernsteuerung über steuern.py."""
import sys; sys.argv.append("--zentrale")
from gui_basis import *  # noqa
import signal, subprocess
def ablauf(f):
    bereit = lambda: all(t.kann_empfangen() for t in f.tabs())
    an = lambda t: [x["eingabe"].strip("\x13\r") for x in log() if x.get("sid") == t.sid and "eingabe" in x]
    erg = {}
    def ruf(*a, ein=None):
        erg.clear(); p = subprocess.Popen([sys.executable, c.STEUERN, *a], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        if ein: p.stdin.write(ein)
        p.stdin.close()
        def da():
            if p.poll() is None: return False
            erg.update(code=p.returncode, text=p.stdout.read()); return True
        return da
    yield "start", bereit
    z = f.tabs()[0]; assert z.zentrale and len(f.tabs()) == 2 and z.titel == "Zentrale"
    st = [x for x in log() if "start" in x][0]["args"]; assert st[:2] == ["--remote-control", "Zentrale"] and "--append-system-prompt" in st and "--resume" not in st
    # bleibt: nicht schließbar, immer vorn, kommt nach Ende frisch zurück
    f.tab_schliessen(z); f.nb.reorder_child(z, 1); assert f.tabs()[0] is z and z.pid
    alt, pid = z.sid, z.pid; os.kill(pid, signal.SIGTERM)
    yield "kommt wieder", lambda: z.pid and z.pid != pid and z.kann_empfangen()
    assert z.sid != alt and f.tabs()[0] is z; f.merke(); assert all(t["sid"] != z.sid for t in c.konten.lies(c.ZUSTAND)["tabs"])
    # neue Session mit Auftrag, Tab am PC bleibt vorn
    vorn = f.tab(); os.makedirs(H + "/Projekt A")
    yield "neu", ruf("neu", "--name", "Doku schreiben", "--ordner", H + "/Projekt A", "--auftrag", "-", "--modell", "haiku", ein="Zeile \"1\"\nZeile $2")
    assert erg["code"] == 0, erg
    t = f.tabs()[-1]; assert f.tab() is vorn and t.cwd.endswith("Projekt A")
    yield "auftrag", lambda: any("Zeile $2" in x for x in an(t))
    st = [x for x in log() if x.get("start") == t.sid][0]["args"]; assert st[-2] == "--settings" and st[:-2] == ["--remote-control", "Doku schreiben", "--name", "Doku schreiben", "--model", "haiku"], st
    yield "bereit", bereit
    yield "liste", ruf("liste"); assert "2. Doku schreiben – bereit" in erg["text"] and "Zentrale" not in erg["text"], erg
    yield "sende", ruf("sende", "doku", "arbeite weiter"); yield "kam an", lambda: an(t)[-1] == "arbeite weiter" and t.status == "busy"
    yield "schliesse", ruf("schliesse", "2"); assert erg["code"] == 1 and "nicht fertig" in erg["text"] and t in f.tabs(), erg
    yield "bereit", bereit
    yield "zeige", ruf("zeige", "Doku"); assert erg["text"].strip().endswith("ok"), erg
    yield "merke", ruf("merke", "Doku", "--notiz", "Teil 2 fehlt"); assert f.spaeter[0]["notiz"] == "Teil 2 fehlt", erg
    sid = t.sid; yield "schliesse", ruf("schliesse", "Doku"); yield "weg", lambda: t not in f.tabs()
    yield "spaeter", ruf("spaeter", "teil"); assert sid[:8] in erg["text"], erg
    yield "oeffne", ruf("oeffne", sid[:8]); assert erg["code"] == 0, erg
    yield "bereit", bereit
    t = f.tabs()[-1]; assert t.sid == sid and f.tab() is vorn
    f.lade_liste(); yield "liste da", lambda: f.gespeichert
    yield "verlauf", ruf("verlauf", "zeile"); assert sid[:8] in erg["text"], erg
    f.makros.append({"name": "Kette X", "text": "a", "schritte": [{"text": "kurz eins"}, {"text": "kurz zwei"}]})
    yield "makro", ruf("makro", "kette", "--tab", "Doku"); yield "kette durch", lambda: an(t)[-1] == "kurz zwei" and not f.laeufe
    for falsch in (("zeige", "99"), ("oeffne", "gibtsnicht"), ("neu", "--ordner", "/gibts/nicht"), ("makro", "nix"), ("stopp", "Doku")):
        yield "fehler " + falsch[0], ruf(*falsch); assert erg["code"] == 1 and erg["text"], erg
    # Auslöser und Meldungen lassen die Zentrale aus; Makro von ihr aus geht in neue Session
    meld.clear(); f.neuer_ausloeser({"name": "e", "text": "x"}, None, t, 1); z.sende("arbeite"); yield "busy", lambda: z.status == "busy"
    yield "bereit", bereit
    assert f.ausloeser and not meld; f.ausloeser.clear()
    f.nb.set_current_page(0); n = len(f.tabs()); f.makro_jetzt({"name": "n", "text": "kurz"}); yield "eigene session", lambda: len(f.tabs()) == n + 1 and bereit() and not f.zeitplan
    # ohne RC: Neustart
    open(H + "/kein_rc", "w").close(); pid = z.pid; z.beende(); yield "ohne rc", lambda: z.pid and z.pid != pid and z.ohne_rc_seit
    pid = z.pid; os.unlink(H + "/kein_rc"); z.ohne_rc_seit -= 301; yield "neu verbunden", lambda: z.pid and z.pid != pid and z.kann_empfangen() and not z.ohne_rc_seit
    # Kontowechsel: Zentrale frisch, andere Tabs fortgesetzt
    f.login_neu(); yield "login", lambda: len(konten.liste()) == 2; alt = z.sid; f.wechsle_konto(next(k for k in konten.liste() if k["uuid"] == "bbb"))
    yield "wechsel", lambda: not f.wechsel and konten.aktiv() == "bbb" and bereit()
    assert z.sid != alt and any(x.sid == sid for x in f.tabs())
    # Schalter: aus = Tab weg und Werkzeug gesperrt, an = wieder vorn; überlebt als Einstellung
    f.b_handy.set_active(True); ab = time.time(); yield "popover", lambda: time.time() > ab + .7
    bild(f, "schalter")
    def schalter(x):
        if isinstance(x, Gtk.Switch): return x
        for k in x.get_children() if isinstance(x, Gtk.Container) else []:
            if schalter(k): return schalter(k)
    sw = schalter(f.b_handy.get_popover()); assert sw.get_active(); n = len(f.tabs())
    sw.set_active(False); yield "aus", lambda: not any(x.zentrale for x in f.tabs())
    assert len(f.tabs()) == n - 1 and not sw.get_state() and c.konten.lies(c.ZUSTAND)["zentrale"] is False
    yield "gesperrt", ruf("liste"); assert erg["code"] == 1 and "ausgeschaltet" in erg["text"], erg
    sw.set_active(True); yield "an", lambda: f.tabs()[0].zentrale and f.tabs()[0].kann_empfangen()
    sw.set_active(False); sw.set_active(True)      # schnell aus und an
    yield "wieder an", lambda: f.tabs()[0].zentrale and not f.tabs()[0].schliessen and f.tabs()[0].kann_empfangen()
    assert sum(x.zentrale for x in f.tabs()) == 1; f.b_handy.set_active(False)
    f.beenden(); yield "ENDE", lambda: False
starte(ablauf)
