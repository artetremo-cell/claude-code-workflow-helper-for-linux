#!/usr/bin/env python3
"""Bedient das laufende Claude-Cockpit von außen, gedacht für den Tab „Zentrale“ (Handy).

Tabs werden mit ihrer Nummer aus 'liste' oder einem eindeutigen Teil des Namens angegeben."""
import argparse
import json
import os
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import konten  # noqa: E402
import sprache  # noqa: E402
from sprache import tr  # noqa: E402

ORDNER = os.path.join(konten.BASIS, "steuerung")


def main():
    sprache.lade()
    ap = argparse.ArgumentParser(description=tr(__doc__),
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    u = ap.add_subparsers(dest="befehl", required=True, metavar=tr("BEFEHL"))

    def neu(name, hilfe, *felder):
        p = u.add_parser(name, help=hilfe, description=hilfe)
        for f, h in felder:
            kw = {"action": "store_true"} if f == "--trotzdem" else {}
            p.add_argument(f, help=h, **kw)
        return p
    tab = ("tab", tr("Nummer oder Teil des Namens"))
    neu("liste", tr("offene Tabs mit Zustand, geplante Makros, gespeicherte Makros"))
    neu("neu", tr("neue Session öffnen, erscheint von selbst auf dem Handy"),
        ("--name", tr("kurzer Name")), ("--ordner", tr("Arbeitsordner (sonst der Standardordner)")),
        ("--auftrag", tr("erster Auftrag; '-' liest ihn von der Standardeingabe")),
        ("--modell", tr("opus, sonnet, haiku oder fable, auch mit Version wie opus-5.5")))
    neu("zeige", tr("Zustand und letzte Antwort eines Tabs"), tab)
    p = neu("sende", tr("Nachricht an einen Tab schicken (wartet, bis er bereit ist)"), tab)
    p.add_argument("text", help=tr("Nachricht; '-' liest sie von der Standardeingabe"))
    neu("stopp", tr("laufende Arbeit eines Tabs unterbrechen (Esc)"), tab)
    neu("schliesse", tr("Tab schließen, der Verlauf bleibt"), tab,
        ("--trotzdem", tr("auch wenn noch gearbeitet wird")))
    neu("verlauf", tr("letzte Sessions, optional mit Suchwort")).add_argument(
        "suche", nargs="?", default="")
    neu("spaeter", tr("gemerkte Sessions, optional mit Suchwort")).add_argument(
        "suche", nargs="?", default="")
    neu("oeffne", tr("alte oder gemerkte Session fortsetzen"),
        ("session", tr("Kennung aus verlauf/spaeter oder eindeutiger Teil des Namens")))
    neu("merke", tr("Tab auf die Für-später-Liste setzen"), tab,
        ("--name", "Name"), ("--notiz", tr("wo es weitergeht")))
    neu("makro", tr("gespeichertes Makro oder Kette starten"),
        ("makro", tr("Teil des Namens")), ("--tab", tr("Ziel (sonst neue Session)")))
    neu("neustart", tr("Cockpit beenden und nach einer Minute neu starten; warnt, wenn noch "
        "etwas läuft"), ("--trotzdem", tr("Warnung übergehen")))
    p = neu("notiz", tr("Notiz, Zwischenstand oder Aufgabe in „Notizen & Kalender“ eintragen"),
            ("--projekt", tr("Projektname; gibt es ihn noch nicht, wird er angelegt")),
            ("--datum", tr("heute (Standard), morgen, +3, 24.12. oder 2026-12-24")),
            ("--zeit", tr("Uhrzeit HH:MM; bei Aufgaben erinnert das Cockpit dann")))
    p.add_argument("--aufgabe", action="store_true",
                   help=tr("zum Abhaken (Aufgabe/Termin) statt einfacher Notiz"))
    p.add_argument("--automatik", action="store_true",
                   help=tr("zur Uhrzeit eine neue Session öffnen und ihr den Text als Bitte "
                           "schicken (--zeit ist Pflicht)"))
    for f, h in (("--ordner", tr("Automatik: Arbeitsordner (sonst der Standardordner)")),
                 ("--modell", tr("Automatik: opus, sonnet, haiku oder fable, auch mit Version wie opus-5.5")),
                 ("--name", tr("Automatik: Name der Session")),
                 ("--makro", tr("Automatik: statt Text dieses gespeicherte Makro starten")),
                 ("--wiederholung", tr("Automatik: taeglich, werktags, woechentlich, monatlich"))):
        p.add_argument(f, help=h)
    p.add_argument("text", nargs="?", default="",
                   help=tr("Text; '-' liest ihn von der Standardeingabe"))
    neu("notizen", tr("offene Aufgaben und letzte Notizen zeigen, oder gefiltert"),
        ("--projekt", tr("nur dieses Projekt")), ("--tag", tr("nur dieser Tag (heute, morgen, 24.12.)")),
        ("--erledigt", tr("offene Aufgabe abhaken, die diesen Text enthält")))
    b = {k: v for k, v in vars(ap.parse_args()).items() if v not in (None, False)}
    for k in ("auftrag", "text"):
        if b.get(k) == "-":
            b[k] = sys.stdin.read()
    n = f"{time.time_ns()}-{uuid.uuid4().hex[:8]}.json"
    ein, aus = os.path.join(ORDNER, "ein", n), os.path.join(ORDNER, "aus", n)
    os.makedirs(ORDNER, mode=0o700, exist_ok=True)
    konten.schreibe(ein, b)
    ende = time.time() + 15
    while time.time() < ende:
        if os.path.exists(aus):
            with open(aus, encoding="utf-8") as f:
                d = json.load(f)
            os.unlink(aus)
            print(d["text"])
            return 0 if d["ok"] else 1
        time.sleep(0.1)
    try:
        os.unlink(ein)
    except FileNotFoundError:
        pass
    print(tr("Das Cockpit antwortet nicht. Läuft es, und ist es Version 0.7.0 oder neuer?"))
    return 2


if __name__ == "__main__":
    sys.exit(main())
