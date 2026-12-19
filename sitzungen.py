"""Liest gespeicherte und laufende Claude-Sessions (nur lesend)."""
import json
import os
import re
import shutil

HOME = os.path.expanduser("~")
PROJEKTE = os.path.join(HOME, ".claude", "projects")
LAUFEND = os.path.join(HOME, ".claude", "sessions")
BLOCK = 256 * 1024
_cache = {}


def _zeilen(roh, erste_weg, letzte_weg=False):
    z = roh.split(b"\n")
    if erste_weg:
        z = z[1:]
    if letzte_weg:
        z = z[:-1]
    return z


def _kopiere(von, nach):
    """Atomar kopieren, nur wenn sich etwas geändert hat."""
    try:
        a, b = os.stat(von), os.stat(nach)
        if (a.st_size, a.st_mtime_ns) == (b.st_size, b.st_mtime_ns):
            return
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(nach), mode=0o700, exist_ok=True)
    tmp = nach + ".teil"
    shutil.copy2(von, tmp)
    os.replace(tmp, nach)


def _kopiere_baum(von, nach):
    for ordner, _, dateien in os.walk(von):
        for n in dateien:
            q = os.path.join(ordner, n)
            if os.path.isfile(q) and not os.path.islink(q) and not n.endswith(".teil"):
                try:
                    _kopiere(q, os.path.join(nach, os.path.relpath(q, von)))
                except FileNotFoundError:
                    continue    # gerade eben von Claude entfernt


def sichere(sid, ziel):
    """Session samt Beiwerk (Subagenten, Ausgaben) nach ziel/<sid>/ kopieren.
    Gibt den Projektordner-Namen zurück oder None, wenn es kein Transkript gibt."""
    pfad = transkript(sid)
    if not pfad or not os.path.getsize(pfad):
        return None
    _kopiere(pfad, os.path.join(ziel, sid, "verlauf.jsonl"))
    _kopiere_baum(pfad[:-6], os.path.join(ziel, sid, "beiwerk"))
    return os.path.basename(os.path.dirname(pfad))


def stelle_wieder_her(sid, projekt, ziel):
    """Von Claude gelöschte Session aus der Kopie zurückholen."""
    if transkript(sid):
        return True
    kopie = os.path.join(ziel, sid, "verlauf.jsonl")
    if not os.path.exists(kopie) or not projekt or "/" in projekt:
        return False
    pfad = os.path.join(PROJEKTE, projekt, sid + ".jsonl")
    _kopiere_baum(os.path.join(ziel, sid, "beiwerk"), pfad[:-6])
    _kopiere(kopie, pfad)
    # frisches Datum, sonst räumt Claude sie beim Start gleich wieder weg
    for ordner, _, dateien in os.walk(pfad[:-6]):
        for n in dateien:
            os.utime(os.path.join(ordner, n))
    os.utime(pfad)
    return True


def _prompt(d):
    """Text einer echten Nutzereingabe, sonst ''."""
    if d.get("isMeta") or d.get("isSidechain"):
        return ""
    c = (d.get("message") or {}).get("content")
    if isinstance(c, list):
        c = " ".join(t.get("text", "") for t in c
                     if isinstance(t, dict) and t.get("type") == "text")
    c = (c or "").strip() if isinstance(c, str) else ""
    return "" if c.startswith("<") else c


def lies_session(pfad):
    st = os.stat(pfad)
    alt = _cache.get(pfad)
    if alt and alt[0] == (st.st_mtime_ns, st.st_size):
        return alt[1]
    with open(pfad, "rb") as f:
        kopf = f.read(BLOCK)
        if st.st_size > BLOCK:
            f.seek(max(BLOCK, st.st_size - BLOCK))
            ende = f.read()
        else:
            ende = b""
    zeilen = (_zeilen(kopf, False, bool(ende))
              + (_zeilen(ende, st.st_size > 2 * BLOCK) if ende else []))
    ordner = os.path.basename(os.path.dirname(pfad))
    titel = eigener = erster = letzter = modell = ""
    cwds = []
    for z in zeilen:
        if not z.startswith(b"{"):
            continue
        try:
            d = json.loads(z)
        except ValueError:
            continue
        t = d.get("type")
        if d.get("cwd") and d["cwd"] not in cwds:
            cwds.append(d["cwd"])
        if t == "ai-title":
            titel = d.get("aiTitle") or titel
        elif t == "custom-title":
            eigener = d.get("customTitle") or eigener
        elif t == "last-prompt":
            letzter = d.get("lastPrompt") or letzter
        elif t == "user":
            p = _prompt(d)
            erster = erster or p
            letzter = p or letzter
        elif t == "assistant" and not d.get("isSidechain"):
            m = (d.get("message") or {}).get("model") or ""
            if m.startswith("claude"):
                modell = m
    erg = None
    if erster or letzter or titel or eigener:
        # --resume findet eine Session nur aus ihrem ursprünglichen Ordner
        cwd = next((c for c in cwds
                    if re.sub(r"[^A-Za-z0-9]", "-", c) == ordner),
                   cwds[0] if cwds else HOME)
        erg = {"id": os.path.basename(pfad)[:-6], "pfad": pfad, "cwd": cwd,
               "titel": " ".join((eigener or titel or erster or letzter).split())[:120],
               "letzter": " ".join((letzter or erster).split())[:200],
               "modell": modell, "zeit": st.st_mtime}
    _cache[pfad] = ((st.st_mtime_ns, st.st_size), erg)
    return erg


def alle():
    erg = []
    try:
        ordner = os.listdir(PROJEKTE)
    except OSError:
        return erg
    for o in ordner:
        p = os.path.join(PROJEKTE, o)
        try:
            namen = os.listdir(p)
        except OSError:
            continue
        for n in namen:
            if n.endswith(".jsonl"):
                try:
                    s = lies_session(os.path.join(p, n))
                except (OSError, AttributeError, TypeError):
                    continue
                if s:
                    erg.append(s)
    erg.sort(key=lambda s: -s["zeit"])
    return erg


def transkript(sid):
    """Pfad zum Transkript oder None (z. B. frische Session ohne Nachricht)."""
    try:
        for o in os.listdir(PROJEKTE):
            p = os.path.join(PROJEKTE, o, sid + ".jsonl")
            if os.path.exists(p):
                return p
    except OSError:
        pass
    return None


def ende(sid):
    """Wie hat die Session zuletzt aufgehört?
    None = normal, sonst {"art": "limit"|"fehler"|"abbruch", "id", "reset", "text"}."""
    pfad = transkript(sid) if sid else None
    if not pfad:
        return None
    try:
        with open(pfad, "rb") as f:
            groesse = f.seek(0, 2)
            f.seek(max(0, groesse - BLOCK))
            zeilen = _zeilen(f.read(), groesse > BLOCK)
    except OSError:
        return None
    erg = None
    for z in zeilen:
        try:
            d = json.loads(z)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get("isSidechain"):
            continue
        if d.get("type") == "assistant":
            erg = None
            if d.get("isApiErrorMessage"):
                c = (d.get("message") or {}).get("content")
                text = c[0].get("text", "") if isinstance(c, list) and c else str(c)
                reset = (d.get("quotaLimits") or {}).get("resetsAt")
                limit = d.get("error") == "rate_limit" and reset
                erg = {"art": "limit" if limit else "fehler", "id": d.get("uuid"),
                       "reset": reset, "text": text[:150]}
        elif d.get("type") == "user":
            p = _prompt(d)
            if p.startswith("[Request interrupted"):
                erg = {"art": "abbruch", "id": d.get("uuid"), "reset": None,
                       "text": "mit Esc abgebrochen"}
            elif p:
                erg = None
    return erg


def letzte_antwort(sid):
    """Text der letzten Antwort von Claude oder ''."""
    pfad = transkript(sid) if sid else None
    if not pfad:
        return ""
    with open(pfad, "rb") as f:
        groesse = f.seek(0, 2)
        f.seek(max(0, groesse - 4 * BLOCK))
        zeilen = _zeilen(f.read(), groesse > 4 * BLOCK)
    for z in reversed(zeilen):
        try:
            d = json.loads(z)
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("type") == "assistant" and not d.get("isSidechain"):
            c = (d.get("message") or {}).get("content")
            text = "\n".join(t.get("text", "") for t in c if isinstance(t, dict)
                             and t.get("type") == "text") if isinstance(c, list) else str(c)
            if text.strip():
                return text.strip()
    return ""


def _lebt(pid, start):
    try:
        with open(f"/proc/{pid}/stat") as f:
            felder = f.read().rsplit(")", 1)[1].split()
    except (OSError, IndexError):
        return False
    return felder[0] != "Z" and (not start or felder[19] == str(start))


def laufende():
    """pid -> {sessionId, status, name, …} aller lebenden Claude-Prozesse."""
    erg = {}
    try:
        namen = os.listdir(LAUFEND)
    except OSError:
        return erg
    for n in namen:
        if not n.endswith(".json"):
            continue
        try:
            with open(os.path.join(LAUFEND, n), encoding="utf-8") as f:
                d = json.load(f)
            if _lebt(d["pid"], d.get("procStart")):
                erg[d["pid"]] = d
        except (OSError, ValueError, KeyError):
            continue
    return erg
