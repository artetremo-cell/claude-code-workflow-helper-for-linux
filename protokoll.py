"""Alte Zentrale-Sessions: Kurzprotokoll schreiben, dann das Transkript löschen.

Gelöscht wird nur, was das Cockpit selbst als Zentrale gestartet und sich gemerkt hat."""
import datetime as dt
import json
import os
import re
import shutil
import time

import konten
import sitzungen
from sprache import tr

LISTE = os.path.join(konten.BASIS, "zentrale-sessions")   # eine Session-ID je Zeile
ORDNER = os.path.join(konten.BASIS, "zentrale-protokoll")
RUHE = 60       # so lange muss eine beendete Session unverändert sein
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def gemerkte():
    try:
        with open(LISTE, encoding="utf-8") as f:
            return [z for z in f.read().split() if UUID.fullmatch(z)]
    except OSError:
        return []


def merke(sid):
    if UUID.fullmatch(sid or "") and sid not in gemerkte():
        os.makedirs(konten.BASIS, mode=0o700, exist_ok=True)
        with open(LISTE, "a", encoding="utf-8") as f:
            f.write(sid + "\n")


def _zeit(d):
    try:
        return dt.datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).astimezone()
    except (KeyError, ValueError, AttributeError):
        return None


def lies(pfad):
    """(Beginn, Textzeilen) des Gesprächs; keine Zeilen = es wurde nie etwas geschrieben."""
    beginn, zeilen = None, []
    with open(pfad, encoding="utf-8", errors="replace") as f:
        for z in f:
            try:
                d = json.loads(z)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("isSidechain"):
                continue
            zeit = _zeit(d)
            beginn = beginn or zeit
            uhr = zeit.strftime("%H:%M") if zeit else "--:--"
            if d.get("type") == "user":
                text = sitzungen._prompt(d)
                if text:
                    zeilen.append(tr("[{0}] Du: {1}", uhr, text))
            elif d.get("type") == "assistant":
                c = (d.get("message") or {}).get("content")
                for t in c if isinstance(c, list) else []:
                    if not isinstance(t, dict):
                        continue
                    if t.get("type") == "text" and (t.get("text") or "").strip():
                        zeilen.append(tr("[{0}] Zentrale: {1}", uhr, t['text'].strip()))
                    elif t.get("type") == "tool_use":
                        e = t.get("input") if isinstance(t.get("input"), dict) else {}
                        was = str(e.get("command") or e.get("file_path") or "")
                        was = re.sub(r"^python3 \S*steuern\.py ", "Cockpit: ", was)
                        zeilen.append(f"[{uhr}]   → {was or t.get('name')}")
    return beginn or dt.datetime.fromtimestamp(os.path.getmtime(pfad)).astimezone(), zeilen


def schreibe(sid, pfad):
    beginn, zeilen = lies(pfad)
    if not zeilen:
        return
    os.makedirs(ORDNER, mode=0o700, exist_ok=True)
    datei = os.path.join(ORDNER, f"zentrale-{beginn:%Y-%m}.txt")
    kennung = f"(Session {sid})"
    try:
        with open(datei, encoding="utf-8") as f:
            if any(z.startswith("=== ") and kennung in z for z in f):
                return      # beim letzten Mal nur noch nicht gelöscht
    except FileNotFoundError:
        pass
    fd = os.open(datei, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with open(fd, "a", encoding="utf-8") as f:
        f.write(f"=== {beginn:%d.%m.%Y %H:%M} {kennung}\n" + "\n".join(zeilen) + "\n\n")
        f.flush()
        os.fsync(f.fileno())


def raeume_auf(behalten):
    """Beendete Zentrale-Sessions protokollieren und löschen. behalten: offene und
    gemerkte Session-IDs. Was nicht klappt, bleibt liegen und kommt später nochmal dran."""
    alle = gemerkte()
    if not alle:
        return
    weg = set()
    behalten = set(behalten) | {d.get("sessionId") for d in sitzungen.laufende().values()}
    for sid in alle:
        if sid in behalten:
            continue
        pfad = sitzungen.transkript(sid)
        try:
            if pfad:
                if time.time() - os.path.getmtime(pfad) < RUHE:
                    continue
                schreibe(sid, pfad)
                shutil.rmtree(pfad[:-6], ignore_errors=True)
                os.unlink(pfad)
            weg.add(sid)
        except OSError:
            continue
    if weg:
        # neu lesen: inzwischen kann eine dazugekommen sein
        rest = [s for s in gemerkte() if s not in weg]
        tmp = LISTE + ".teil"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("".join(s + "\n" for s in rest))
        os.replace(tmp, LISTE)
