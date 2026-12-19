"""Kontoverwaltung: mehrere Claude-Logins, EINE gemeinsame Grundbasis (~/.claude).

Ein Login besteht aus zwei Teilen:
  ~/.claude/.credentials.json -> "claudeAiOauth"  (Token)
  ~/.claude.json              -> "oauthAccount"   (Name, Mail, Organisation)
Beim Wechsel werden nur diese beiden Teile getauscht. Sessions, Memory,
Einstellungen, Skills usw. bleiben für alle Konten dieselben.

Claude erneuert Tokens im laufenden Betrieb. Darum wird der aktive Login vor
jedem Wechsel (und regelmäßig) zurück in sein Profil gesichert.
"""
import contextlib
import json
import os
import shutil
import tempfile
import time

HOME = os.path.expanduser("~")
CRED = os.path.join(HOME, ".claude", ".credentials.json")
CONF = os.path.join(HOME, ".claude.json")
BASIS = os.environ.get("COCKPIT_BASIS") or os.path.join(
    HOME, ".config", "claude-cockpit")
PROFILE = os.path.join(BASIS, "konten")
LOGIN_TMP = os.path.join(BASIS, "login-tmp")


class KontoFehler(Exception):
    pass


def lies(pfad):
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def schreibe(pfad, daten, mode=0o600, indent=None):
    """Atomar schreiben, nie eine halbe Datei hinterlassen."""
    ordner = os.path.dirname(pfad)
    os.makedirs(ordner, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ordner, prefix=".cockpit-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False, indent=indent)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, pfad)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


@contextlib.contextmanager
def sperre(pfad, warte=5.0, veraltet=15.0):
    """Gleiche Sperre wie Claude Code (Ordner <datei>.lock)."""
    lock = pfad + ".lock"
    ende = time.time() + warte
    while True:
        try:
            os.mkdir(lock)
            break
        except FileExistsError:
            with contextlib.suppress(OSError):
                if time.time() - os.stat(lock).st_mtime > veraltet:
                    os.rmdir(lock)
                    continue
            if time.time() > ende:
                raise KontoFehler("Claude schreibt gerade selbst in seine "
                                  "Einstellungen – bitte gleich nochmal.")
            time.sleep(0.05)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            os.rmdir(lock)


def _uuid(oauth, konto):
    return (oauth or {}).get("accountUuid") or (konto or {}).get("accountUuid")


def _lies_login(cred, conf):
    """(oauth, konto) oder None, wenn kein vollständiger, stimmiger Login da ist."""
    try:
        oauth = lies(cred).get("claudeAiOauth")
        konto = lies(conf).get("oauthAccount")
    except (OSError, ValueError):
        return None
    if not oauth or not oauth.get("refreshToken") or not konto:
        return None
    a, b = oauth.get("accountUuid"), konto.get("accountUuid")
    if not b or (a and a != b):
        return None  # Claude ist gerade mitten in einem Login
    return oauth, konto


def _profilpfad(uuid):
    if not uuid or not all(c.isalnum() or c == "-" for c in uuid):
        raise KontoFehler("Ungültige Konto-Kennung")
    return os.path.join(PROFILE, uuid + ".json")


def _speichere(oauth, konto):
    uuid = _uuid(oauth, konto)
    pfad = _profilpfad(uuid)
    try:
        alt = lies(pfad)
    except (OSError, ValueError):
        alt = {}
    neu = {"name": alt.get("name") or konto.get("emailAddress") or uuid[:8],
           "oauth": oauth, "konto": konto}
    if neu != alt:
        schreibe(pfad, neu)
        os.chmod(PROFILE, 0o700)
    return uuid


def sichere_aktiven():
    """Aktiven Login in sein Profil übernehmen. Gibt die uuid zurück oder None."""
    login = _lies_login(CRED, CONF)
    return _speichere(*login) if login else None


def aktiv():
    login = _lies_login(CRED, CONF)
    return _uuid(*login) if login else None


def liste():
    erg = []
    try:
        namen = sorted(os.listdir(PROFILE))
    except OSError:
        return erg
    for n in namen:
        if not n.endswith(".json") or n.startswith("."):
            continue
        try:
            d = lies(os.path.join(PROFILE, n))
            ablauf = d["oauth"].get("refreshTokenExpiresAt")
            erg.append({"uuid": n[:-5], "name": d["name"],
                        "mail": d["konto"].get("emailAddress", ""),
                        "plan": d["oauth"].get("subscriptionType") or "",
                        "abgelaufen": bool(ablauf and ablauf / 1000 < time.time())})
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return erg


def umbenennen(uuid, name):
    pfad = _profilpfad(uuid)
    d = lies(pfad)
    d["name"] = name.strip() or d["konto"].get("emailAddress") or uuid[:8]
    schreibe(pfad, d)


def entfernen(uuid):
    if uuid == aktiv():
        raise KontoFehler("Das aktive Konto kann nicht entfernt werden.")
    os.unlink(_profilpfad(uuid))


def wechsle(uuid):
    """Login tauschen. Bei einem Fehler bleibt der bisherige Login bestehen."""
    try:
        ziel = lies(_profilpfad(uuid))
        oauth, konto = ziel["oauth"], ziel["konto"]
    except (OSError, ValueError, KeyError) as e:
        raise KontoFehler("Gespeicherter Login ist nicht lesbar.") from e
    ablauf = oauth.get("refreshTokenExpiresAt")
    if ablauf and ablauf / 1000 < time.time():
        raise KontoFehler("Dieser Login ist abgelaufen – bitte neu anmelden.")
    sichere_aktiven()
    with sperre(CONF):
        try:
            conf = lies(CONF)
        except (OSError, ValueError) as e:
            raise KontoFehler("~/.claude.json ist nicht lesbar.") from e
        try:
            cred_alt = lies(CRED)
        except FileNotFoundError:
            cred_alt = {}
        except (OSError, ValueError) as e:
            raise KontoFehler(".credentials.json ist nicht lesbar.") from e
        schreibe(CRED, {**cred_alt, "claudeAiOauth": oauth})
        try:
            schreibe(CONF, {**conf, "oauthAccount": konto}, indent=2)
        except BaseException:
            schreibe(CRED, cred_alt)
            raise


def login_vorbereiten():
    """Leerer Extra-Ordner, damit der neue Login den laufenden nicht anfasst."""
    login_aufraeumen()
    os.makedirs(LOGIN_TMP, mode=0o700)
    return LOGIN_TMP


def login_uebernehmen():
    """Nach 'claude auth login' im Extra-Ordner: Login als Profil speichern."""
    login = _lies_login(os.path.join(LOGIN_TMP, ".credentials.json"),
                        os.path.join(LOGIN_TMP, ".claude.json"))
    if not login:
        raise KontoFehler("Anmeldung wurde nicht abgeschlossen.")
    bekannt = {k["uuid"] for k in liste()}
    uuid = _speichere(*login)
    login_aufraeumen()
    return uuid, uuid not in bekannt


def login_aufraeumen():
    shutil.rmtree(LOGIN_TMP, ignore_errors=True)
