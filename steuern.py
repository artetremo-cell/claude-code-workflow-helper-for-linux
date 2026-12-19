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

ORDNER = os.path.join(konten.BASIS, "steuerung")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    u = ap.add_subparsers(dest="befehl", required=True, metavar="BEFEHL")

    def neu(name, hilfe, *felder):
        p = u.add_parser(name, help=hilfe, description=hilfe)
        for f, h in felder:
            kw = {"action": "store_true"} if f == "--trotzdem" else {}
            p.add_argument(f, help=h, **kw)
        return p
    tab = ("tab", "Nummer oder Teil des Namens")
    neu("liste", "offene Tabs mit Zustand, geplante Makros, gespeicherte Makros")
    neu("neu", "neue Session öffnen, erscheint von selbst auf dem Handy",
        ("--name", "kurzer Name"), ("--ordner", "Arbeitsordner (sonst der Standardordner)"),
        ("--auftrag", "erster Auftrag; '-' liest ihn von der Standardeingabe"),
        ("--modell", "opus, sonnet, haiku oder fable"))
    neu("zeige", "Zustand und letzte Antwort eines Tabs", tab)
    p = neu("sende", "Nachricht an einen Tab schicken (wartet, bis er bereit ist)", tab)
    p.add_argument("text", help="Nachricht; '-' liest sie von der Standardeingabe")
    neu("stopp", "laufende Arbeit eines Tabs unterbrechen (Esc)", tab)
    neu("schliesse", "Tab schließen, der Verlauf bleibt", tab,
        ("--trotzdem", "auch wenn noch gearbeitet wird"))
    neu("verlauf", "letzte Sessions, optional mit Suchwort").add_argument(
        "suche", nargs="?", default="")
    neu("spaeter", "gemerkte Sessions, optional mit Suchwort").add_argument(
        "suche", nargs="?", default="")
    neu("oeffne", "alte oder gemerkte Session fortsetzen",
        ("session", "Kennung aus verlauf/spaeter oder eindeutiger Teil des Namens"))
    neu("merke", "Tab auf die Für-später-Liste setzen", tab,
        ("--name", "Name"), ("--notiz", "wo es weitergeht"))
    neu("makro", "gespeichertes Makro oder Kette starten",
        ("makro", "Teil des Namens"), ("--tab", "Ziel (sonst neue Session)"))
    neu("neustart", "Cockpit beenden und nach einer Minute neu starten; warnt, wenn noch "
        "etwas läuft", ("--trotzdem", "Warnung übergehen"))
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
    print("Das Cockpit antwortet nicht. Läuft es, und ist es Version 0.7.0 oder neuer?")
    return 2


if __name__ == "__main__":
    sys.exit(main())
