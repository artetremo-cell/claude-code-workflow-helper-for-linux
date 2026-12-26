#!/usr/bin/env python3
"""Claude-Cockpit: Claude Code in Tabs, mit Session-Liste, Modell- und
Kontowechsel, Makros und Screenshot."""
import datetime as dt
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")
gi.require_version("Notify", "0.7")
from gi.repository import Gdk, Gio, GLib, Gtk, Notify, Pango, Vte  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import konten  # noqa: E402
import leiste  # noqa: E402
import notizen  # noqa: E402
import protokoll  # noqa: E402
import sitzungen  # noqa: E402
import sprache  # noqa: E402
from sprache import tr  # noqa: E402

VERSION = "0.15.0"
HOME = os.path.expanduser("~")
CLAUDE = os.environ.get("COCKPIT_CLAUDE") or os.path.join(HOME, ".local/bin/claude")
if not os.path.exists(CLAUDE):
    CLAUDE = shutil.which("claude") or CLAUDE
# Ordner für neue Sessions: cockpit.py --ordner PFAD
STANDARD_ORDNER = HOME
if "--ordner" in sys.argv[:-1]:
    STANDARD_ORDNER = os.path.abspath(os.path.expanduser(
        sys.argv[sys.argv.index("--ordner") + 1]))
    if not os.path.isdir(STANDARD_ORDNER):
        STANDARD_ORDNER = HOME
# Fester erster Tab, der per Remote Control das ganze Cockpit bedient. Der Schalter im
# Programm hat Vorrang, --zentrale gilt nur, solange er nie benutzt wurde.
ZENTRALE = "--zentrale" in sys.argv
STEUERUNG = os.path.join(konten.BASIS, "steuerung")
STEUERN = os.path.join(os.path.dirname(os.path.realpath(__file__)), "steuern.py")
ZENTRALE_AUFTRAG = """Du bist die Zentrale des Claude-Cockpits, eines Programms, das auf diesem PC \
mehrere Claude-Code-Sessions in Tabs verwaltet. Der Nutzer schreibt dir meist vom Handy per Remote Control.
Deine Aufgabe ist, das Cockpit für ihn zu bedienen. Dafür gibt es genau ein Werkzeug, das du mit Bash aufrufst:
python3 {0} BEFEHL
Alle Befehle zeigt es mit --help; ruf das einmal auf, bevor du es zum ersten Mal benutzt.
- Größere Arbeit (programmieren, recherchieren, prüfen) machst du nicht selbst, sondern öffnest dafür eine neue
  Session mit 'neu' und gibst den Auftrag vollständig und möglichst wörtlich weiter. Sie erscheint von selbst auf dem
  Handy unter ihrem Namen. Gib ihr einen kurzen, klaren Namen.
- Kleine Fragen beantwortest du direkt.
- Schließe oder unterbrich Sessions nur, wenn der Nutzer es sagt.
- Neustart des Cockpits: nur mit 'neustart' und nur, wenn der Nutzer ihn will. Kommt eine Warnung zurück, gib sie
  weiter und frag nach; '--trotzdem' erst, wenn er danach zugestimmt hat oder die Warnung von vornherein egal war.
  Sag ihm, dass danach eine neue Session „Zentrale“ in der App erscheint und diese hier endet. Beende das Cockpit nie
  auf anderem Weg.
- Antworte kurz und gut lesbar fürs Handy, in der Sprache des Nutzers, ohne breite Tabellen."""
# Neustart vom Handy: wartet außerhalb des Cockpits, bis die Pause um und das alte zu ist.
# Hängt es (z. B. in einem offenen Dialog), wird es nach weiteren 30 s abgeschossen.
NEUSTART_PAUSE = int(os.environ.get("COCKPIT_PAUSE", 60))
NEUSTART = """sleep "$1"; n=0
while kill -0 "$2" 2>/dev/null && [ $n -lt 30 ]; do sleep 1; n=$((n+1)); done
kill -9 "$2" 2>/dev/null; shift 2; exec "$@\""""
# Hier abgelegte *.json (Liste von Makros/Ketten) übernimmt das Cockpit von selbst
NEUE_MAKROS = os.path.join(konten.BASIS, "makros-neu")
SPAETER = os.path.join(konten.BASIS, "spaeter")   # Kopien der gemerkten Sessions
ZUSTAND = os.path.join(konten.BASIS, "zustand.json")
BILDER = os.path.join(GLib.get_user_special_dir(
    GLib.UserDirectory.DIRECTORY_PICTURES) or HOME, "Claude-Screenshots")
MODELLE = [("opus", "Opus", "stark, Standard"),
           ("sonnet", "Sonnet", "flott, spart Limit"),
           ("haiku", "Haiku", "am schnellsten"),
           ("fable", "Fable", "größtes Modell")]
# Feste Versionen je Familie, neueste zuerst; die Familie allein ist immer die neueste.
# Kommt eine neue heraus oder wird eine abgeschaltet: nur hier ändern.
VERSIONEN = {"opus": ("5.6", "5.5", "5", "4.8", "4.7", "4.6"),
             "sonnet": ("5.6", "5.5", "5"),
             "haiku": ("5.5", "4.5"),
             "fable": ("5.2", "5.1", "5")}


def modell_id(familie, version):
    return f"claude-{familie}-{version.replace('.', '-')}"


def modell_name(modell):
    """„claude-opus-5-5“ → „Opus 5.5“, „opus“ → „Opus“, Unbekanntes → „“."""
    m = re.match(r"(?:claude-)?([a-z]+)(?:-(\d{1,2})(?:-(\d{1,2}))?)?(?!\d)", modell or "")
    name = next((n for a, n, _ in MODELLE if m and a == m[1]), "")
    return " ".join(filter(None, (name, ".".join(filter(None, m.groups()[1:]))))) if name else ""


def modell_lesen(text):
    """Eingabe wie „opus“, „Opus 5.5“ oder „claude-opus-5-5“ → Wert für --model."""
    t = re.sub(r"[\s.]+", "-", (text or "").strip().lower())
    if not t or t in VERSIONEN:
        return t
    t = t if t.startswith("claude-") else "claude-" + t
    if t not in [modell_id(f, v) for f in VERSIONEN for v in VERSIONEN[f]]:
        raise ValueError(tr("Unbekanntes Modell: {0}", text))
    return t


PUNKT = {"busy": ("#f0a030", "arbeitet"), "idle": ("#4ec06a", "bereit"),
         "shell": ("#5aa9e6", "bereit, Hintergrundaufgabe läuft"),
         "waiting": ("#ff5555", "wartet auf deine Antwort"),
         "start": ("#999999", "startet …"), "ende": ("#666666", "beendet")}
GRUND = {"permission prompt": "Claude braucht deine Erlaubnis",
         "input needed": "Claude hat eine Frage an dich"}
# So lange nach dem Reset darf Claude Code selbst weitermachen, erst dann wir
KULANZ = 180
MINUTE = 60      # Zeitversatz in Ketten (Tests drehen hier schneller)
WEITER = ("Mach bitte da weiter, wo du unterbrochen wurdest. Wiederhole nichts, "
          "was schon fertig ist.")
TON = "/usr/share/sounds/freedesktop/stereo/"
# Auswahl für den Wächter-Ton: (Datei, Name); eigene Dateien kommen dazu
TOENE = [("complete.oga", "Fertig-Klang"), ("window-question.oga", "Frage-Klang"),
         ("message.oga", "Nachricht"), ("message-new-instant.oga", "Sofortnachricht"),
         ("bell.oga", "Glocke"), ("dialog-information.oga", "Hinweis"),
         ("dialog-warning.oga", "Warnung"), ("window-attention.oga", "Aufmerksamkeit"),
         ("alarm-clock-elapsed.oga", "Wecker"), ("phone-incoming-call.oga", "Telefon"),
         ("service-login.oga", "Anmelden"), ("device-added.oga", "Gerät verbunden"),
         ("camera-shutter.oga", "Kamera"), ("trash-empty.oga", "Papierkorb")]
URL = r"https?://[^\s\"'<>`│]+[^\s\"'<>`│.,;:!?)\]]"
PALETTE = ["#1e1e1e", "#f2777a", "#8ac98a", "#e6c068", "#6ca9e8", "#c792ea",
           "#66c8c8", "#d8d8d8", "#777777", "#ff8f8f", "#a5e0a5", "#ffd98a",
           "#8ec3ff", "#dbb0ff", "#8ce0e0", "#ffffff"]
CSS = b"""
.titel { font-weight: bold; }
.klein { font-size: 85%; opacity: 0.65; }
.status { padding: 3px 10px; font-size: 90%; }
.offen { color: #3fae5a; }
.plus { padding: 0 6px; }
.warnung { color: #e0605a; }
#haupt > header tab:checked { background: #2d5480; box-shadow: inset 0 -3px #6ca9e8; }
#haupt > header tab:checked label, #haupt > header tab:checked button { color: #ffffff; }
list row.vorne { background: #2d5480; }
list row.vorne label { color: #ffffff; }
"""


def rgba(s):
    c = Gdk.RGBA()
    c.parse(s)
    return c


def wann(ts):
    t, h = dt.datetime.fromtimestamp(ts), dt.date.today()
    tage = (h - t.date()).days
    if tage == 0:
        return t.strftime(tr("heute %H:%M"))
    if tage == 1:
        return t.strftime(tr("gestern %H:%M"))
    return t.strftime(tr("%d.%m. %H:%M"))


def dauer(s):
    s = max(int(s), 0)
    if s >= 3600:
        return tr("{0} Std {1} Min", s // 3600, s % 3600 // 60)
    return tr("{0}:{1:02d} Min", s // 60, s % 60)


def label(text, klasse=None, **kw):
    w = Gtk.Label(label=text, xalign=0, **kw)
    if klasse:
        w.get_style_context().add_class(klasse)
    return w


class Tab(Gtk.Box):
    """Ein Terminal mit einem Claude-Prozess."""

    def __init__(self, fenster, cwd, sid=None, titel=None, modell=None,
                 zentrale=False, fern=None, fest=None):
        super().__init__()
        self.zentrale = zentrale
        self.fern = fern          # Name fürs Handy: Remote Control sicher einschalten
        self.fest = fest          # Name, den Claude nicht selbst ändern soll
        self.ohne_rc_seit = None
        self.neustarts = 0
        self.f, self.cwd, self.sid, self.modell = fenster, cwd, sid, modell
        self.titel = titel or tr("Neue Session")
        self.pid, self.status, self.seit = None, "start", time.time()
        self.schliessen = False   # Tab nach Prozessende entfernen
        self.geparkt = False      # Prozess für den Kontowechsel beendet
        self.bereit_seit = None
        self.sende_bis = 0.0
        self.fertig_ab = None     # gerade fertig geworden, Meldung steht noch aus
        self.plan_ids = set()     # Makros, die an diesen Tab gehen
        self.quelle_ids = set()   # Auslöser, die auf diesen Tab warten
        self.limit = None         # Limit erreicht: {"reset", "ab", "konto"}
        self.stempel = 0          # letzter Statuswechsel laut Claude
        self.neu = False          # fertig/wartet, aber noch nicht angesehen
        self.hinweis = None       # offene Desktop-Meldung
        self.leiste = None        # Kennung des Textes in der Seitenleiste
        self.leiste_stand = 0     # zuletzt angesehene Fassung davon
        self.t = t = Vte.Terminal()
        t.set_scrollback_lines(20000)
        t.set_mouse_autohide(True)
        t.set_allow_hyperlink(True)
        t.set_font(Pango.FontDescription(fenster.schrift))
        t.set_font_scale(fenster.zoom)
        t.set_colors(rgba("#e2e2e2"), rgba("#1b1b1d"), [rgba(c) for c in PALETTE])
        try:
            rx = Vte.Regex.new_for_match(URL, -1, 0x00000400)  # PCRE2_MULTILINE
            t.match_set_cursor_name(t.match_add_regex(rx, 0), "pointer")
        except GLib.Error:
            pass
        t.connect("child-exited", self.zu_ende)
        t.connect("button-press-event", self.maus)
        t.connect("key-press-event", self.taste)
        t.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        t.drag_dest_add_uri_targets()
        t.drag_dest_add_text_targets()
        t.connect("drag-data-received", self.abgelegt)
        self.pack_start(t, True, True, 0)
        sb = Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL,
                           adjustment=t.get_vadjustment())
        self.pack_start(sb, False, False, 0)

        self.kopf = Gtk.EventBox(visible_window=False)
        self.kopf.connect("button-press-event", self.kopf_maus)
        kopf = Gtk.Box(spacing=6)
        self.kopf.add(kopf)
        self.punkt = Gtk.Label()
        self.name = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, width_chars=16,
                              max_width_chars=24, xalign=0)
        zu = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        zu.set_relief(Gtk.ReliefStyle.NONE)
        zu.set_tooltip_text(tr("Tab schließen (Session bleibt in der Liste)"))
        zu.connect("clicked", lambda *_: self.f.tab_schliessen(self))
        if zentrale:
            zu = Gtk.Button.new_from_icon_name("view-conceal-symbolic", Gtk.IconSize.MENU)
            zu.set_relief(Gtk.ReliefStyle.NONE)
            zu.set_tooltip_text(tr("Tab verstecken (läuft weiter, zurück über den "
                                   "Handy-Knopf)"))
            zu.connect("clicked", lambda *_: self.f.verstecke_zentrale(True))
        for w in (self.punkt, self.name, zu):
            kopf.pack_start(w, False, False, 0)
        self.kopf.show_all()
        self.zeige_kopf()
        self.show_all()

    def kopf_maus(self, _w, ev):
        if ev.button != 3:
            return False
        if self.zentrale:
            self.f.menue(ev, (
                (tr("Tab verstecken"), lambda: self.f.verstecke_zentrale(True)),
                (tr("Zurücksetzen (frisch anfangen)"), self.beende)))
            return True
        self.f.menue(ev, (
            (tr("Für später merken …"), lambda: self.f.merke_tab(self)),
            (tr("Zwischenstand notieren …"), lambda: self.f.zeige_notizen(self)),
            (tr("Tab schließen"), lambda: self.f.tab_schliessen(self))))
        return True

    def zeige_kopf(self):
        farbe, txt = PUNKT.get(self.status, PUNKT["idle"])
        self.punkt.set_markup(f'<span foreground="{farbe}">●</span>')
        name = GLib.markup_escape_text(self.titel)
        self.name.set_markup(f"<b>{name}</b>" if self.neu else name)
        self.kopf.set_tooltip_text(f"{self.titel}\n{tr(txt)}\n{self.cwd}")

    def starte(self):
        argv = [CLAUDE]
        if self.zentrale:       # fängt immer frisch an
            self.sid = self.limit = self.ohne_rc_seit = None
            argv += ["--remote-control", tr("Zentrale"), "--name", tr("Zentrale"),
                     "--append-system-prompt",
                     tr(ZENTRALE_AUFTRAG, shlex.quote(STEUERN)), "--allowedTools",
                     f"Bash(python3 {shlex.quote(STEUERN)} *)"]
        elif self.fern:
            # --name: sonst benennt Claude die Session nach kurzer Zeit selbst um
            argv += ["--remote-control", self.fern, "--name", self.fern]
        elif self.fest and not self.sid:
            argv += ["--name", self.fest]
        if self.sid and sitzungen.transkript(self.sid):
            argv += ["--resume", self.sid]
        if self.modell:
            argv += ["--model", self.modell]
        if not self.zentrale:
            if not self.leiste:
                self.leiste = self.f.leiste_fuer(self.sid)
                self.leiste_stand = leiste.stand(self.leiste)
            argv += ["--settings", leiste.einstellungen(self.leiste)]
        env = [f"{k}={v}" for k, v in os.environ.items()
               if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_PID"))
               and k not in ("TERM", "COLORTERM", "COLUMNS", "LINES")]
        env += ["TERM=xterm-256color", "COLORTERM=truecolor"]
        self.pid, self.status, self.seit = None, "start", time.time()
        self.fertig_ab = None
        self.f.lauf_anhalten(self, "Session wurde neu gestartet")
        self.gesehen()
        self.geparkt, self.bereit_seit = False, None
        cwd = self.cwd if os.path.isdir(self.cwd) else HOME
        self.t.spawn_async(Vte.PtyFlags.DEFAULT, cwd, argv, env,
                           GLib.SpawnFlags.DEFAULT, None, None, -1, None,
                           self.gestartet)
        self.zeige_kopf()

    def gestartet(self, _t, pid, fehler):
        if fehler or pid <= 0:
            self.status = "ende"
            self.t.feed(tr("\r\nClaude ließ sich nicht starten: {0}\r\n",
                           fehler.message if fehler else '?').encode())
            self.zeige_kopf()
            return
        self.pid = pid
        if self.schliessen or self.geparkt:
            self.beende()

    def beende(self, sig=signal.SIGTERM):
        if self.pid:
            try:
                os.kill(self.pid, sig)
            except ProcessLookupError:
                pass

    def zu_ende(self, _t, code):
        self.pid, self.status = None, "ende"
        self.gesehen()
        self.zeige_kopf()
        if self.geparkt:
            self.f.pruefe_wechsel()
        elif self.zentrale and not self.schliessen:
            # soll immer erreichbar sein; bei Dauerfehlern langsamer werden
            self.neustarts = self.neustarts + 1 if time.time() - self.seit < 60 else 0
            self.t.reset(True, True)
            GLib.timeout_add(min(1000 * 2 ** self.neustarts, 300000), self.neu_anlaufen)
        elif self.schliessen or (code == 0 and time.time() - self.seit > 3):
            self.f.tab_entfernen(self)
        else:
            self.t.feed(tr("\r\n\x1b[1m— Claude wurde beendet. Enter = diese Session "
                        "neu starten —\x1b[0m\r\n").encode())

    def neu_anlaufen(self):
        if not self.pid and self.status == "ende" and not self.schliessen \
                and not self.f.beendet \
                and not self.f.wechsel:
            self.starte()
        return False

    def pruefe_rc(self, d):
        """Zentrale ohne Remote Control ist nutzlos: nach 5 Minuten neu starten."""
        if d.get("bridgeSessionId") or self.status != "idle":
            self.ohne_rc_seit = None
        elif not self.ohne_rc_seit:
            self.ohne_rc_seit = time.time()
        elif time.time() - self.ohne_rc_seit > 300:
            self.ohne_rc_seit = time.time()
            self.beende()

    def aktualisiere(self, laufend):
        """Status, Session-ID und Namen aus Claudes eigener Statusdatei holen."""
        d = laufend.get(self.pid) if self.pid else None
        if not d:
            return
        alt = (self.status, self.titel, self.sid)
        if self.zentrale:
            self.pruefe_rc(d)
        self.sid = d.get("sessionId") or self.sid
        if self.zentrale and self.sid != alt[2]:
            with self.f.sperre_protokoll:
                protokoll.merke(self.sid)
        self.status = d.get("status") or "idle"
        self.stempel = (d.get("statusUpdatedAt") or 0) / 1000
        if self.status != alt[0]:
            self.fertig_ab = None
            if self.status == "busy" and self.limit:
                self.limit = None     # es geht weiter
                self.f.merke()
            if alt[0] == "start" and not self.limit:
                # Session wurde mitten in einer Limit-Pause geöffnet
                e = sitzungen.ende(self.sid)
                if e and e["art"] == "limit" and e["reset"] > time.time():
                    self.limit_merken(e)
            if self.status == "waiting":
                self.f.waechter(self, "frage", tr(GRUND.get(
                    d.get("waitingFor"), "Claude wartet auf deine Antwort")))
            else:
                if alt[0] == "waiting":
                    self.gesehen()
                # "shell": Antwort ist da, aber ein Hintergrundbefehl läuft noch
                if alt[0] in ("busy", "shell") and self.status in ("idle", "shell"):
                    self.fertig_ab = time.time()
        elif self.fertig_ab and time.time() - self.fertig_ab > 1.8:
            # erst melden, wenn es nicht sofort mit der nächsten Aufgabe weitergeht
            self.fertig_ab = None
            self.abgeschlossen()
        gemerkt = self.f.spaeter_von(self.sid)
        self.titel = ((self.zentrale and tr("Zentrale")) or (gemerkt and gemerkt["name"])
                      or d.get("name") or self.titel)
        if self.status in ("idle", "shell"):
            self.bereit_seit = self.bereit_seit or time.time()
        else:
            self.bereit_seit = None
        if alt != (self.status, self.titel, self.sid):
            self.zeige_kopf()
            if alt[2] != self.sid:
                self.f.sid_neu(self, alt[2])
                self.f.merke()

    def abgeschlossen(self):
        """Claude hat aufgehört zu arbeiten – aber ist er auch fertig?"""
        e = sitzungen.ende(self.sid)
        lauf = self.f.lauf_von(self)
        if e and e["art"] == "limit":
            self.limit_merken(e)
            uhr = dt.datetime.fromtimestamp(self.limit["reset"]).strftime("%H:%M")
            self.f.waechter(self, "frage", tr("Limit erreicht, wieder frei ab {0} Uhr", uhr))
        elif e:
            if lauf:
                self.f.lauf_anhalten(self, e["text"])
            if e["art"] == "fehler":
                self.f.waechter(self, "frage", tr("Mit Fehler abgebrochen"))
        elif self.status == "shell":
            if not lauf:
                self.f.waechter(self, "fertig",
                                tr("Zwischenstand da, im Hintergrund läuft noch etwas"))
        elif not lauf:      # Ketten melden sich selbst, wenn sie durch sind
            self.f.waechter(self, "fertig", tr("Claude ist fertig"))
            self.f.loese_aus(self)

    def limit_merken(self, e):
        jetzt = time.time()
        self.limit = {"reset": e["reset"], "konto": konten.aktiv(),
                      # Reset schon vorbei und trotzdem Limit: nicht dauernd anklopfen
                      "ab": e["reset"] + KULANZ if e["reset"] > jetzt else jetzt + 600}
        self.f.merke()

    def im_limit(self):
        """Gesperrt? Gilt nur, solange dasselbe Konto aktiv ist."""
        return bool(self.limit and time.time() < self.limit["ab"]
                    and self.limit["konto"] == self.f.konto)

    def gesehen(self):
        if self.hinweis:
            try:
                self.hinweis.close()
            except GLib.Error:
                pass
            self.hinweis = None
        if self.neu:
            self.neu = False
            self.zeige_kopf()

    def kann_empfangen(self):
        # fertig_ab: noch nicht geprüft, ob wirklich fertig oder Limit/Fehler
        return bool(self.pid and self.bereit_seit and not self.fertig_ab
                    and time.time() - self.bereit_seit > 1.5
                    and time.time() > self.sende_bis)

    def sende(self, text):
        """Text als Eingabe abschicken. Ein angefangener Entwurf im Eingabefeld
        wird vorher mit Strg+S beiseitegelegt; Claude holt ihn selbst zurück."""
        text = text.strip()
        if not text or not self.pid:
            return
        pid, self.sende_bis = self.pid, time.time() + 3

        def wenn_noch_da(daten):
            if self.pid == pid:
                self.t.feed_child(daten)
            return False
        self.t.feed_child(b"\x13")
        if "\n" in text:
            text = "\x1b[200~" + text + "\x1b[201~"
        GLib.timeout_add(250, wenn_noch_da, text.encode())
        GLib.timeout_add(900, wenn_noch_da, b"\r")

    def fuege_ein(self, text):
        self.t.feed_child(("\x1b[200~" + text + "\x1b[201~").encode())
        self.t.grab_focus()

    def abgelegt(self, _w, _ctx, _x, _y, daten, _info, _zeit):
        pfade = [Gio.File.new_for_uri(u).get_path() or u
                 for u in daten.get_uris() or []]
        if pfade:
            self.fuege_ein(" ".join(shlex.quote(p) for p in pfade) + " ")
        elif daten.get_text():
            self.fuege_ein(daten.get_text())

    def maus(self, _t, ev):
        if ev.button == 1 and ev.state & Gdk.ModifierType.CONTROL_MASK:
            ziel = self.t.hyperlink_check_event(ev) or self.t.match_check_event(ev)[0]
            if ziel and ziel.startswith(("http://", "https://")):
                Gtk.show_uri_on_window(self.f, ziel, ev.time)
                return True
        if ev.button == 3:
            m = Gtk.Menu()
            for txt, akt, an in (
                    (tr("Kopieren"), self.kopieren, self.t.get_has_selection()),
                    (tr("Einfügen"), self.t.paste_clipboard, True),
                    (tr("Alles markieren"), self.t.select_all, True)):
                i = Gtk.MenuItem(label=txt, sensitive=an)
                i.connect("activate", lambda _i, a=akt: a())
                m.append(i)
            m.show_all()
            m.attach_to_widget(self.t)
            m.popup_at_pointer(ev)
            return True
        return False

    def kopieren(self):
        self.t.copy_clipboard_format(Vte.Format.TEXT)

    def taste(self, _t, ev):
        if self.status == "ende" and not self.pid and ev.keyval in (
                Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if not self.f.wechsel:
                self.starte()
            return True
        return False


class Fenster(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Claude-Cockpit")
        try:
            z = konten.lies(ZUSTAND)
        except (OSError, ValueError):
            z = {}
        self.z = z if isinstance(z, dict) else {}
        sprache.lade(self.z)
        self.makros = self.z.get("makros", [])
        self.spaeter = self.z.get("spaeter", [])   # gemerkte Sessions
        self.wache = {"fertig": True, "frage": True, "ton": True,
                      "ton_fertig": "complete.oga", "ton_frage": "window-question.oga",
                      "laut_fertig": 100, "laut_frage": 100, "termin": True,
                      "ton_termin": "alarm-clock-elapsed.oga", "laut_termin": 100,
                      **self.z.get("wache", {})}
        Notify.init("Claude-Cockpit")
        self.zeitplan = self.z.get("zeitplan", [])
        self.ausloeser = self.z.get("ausloeser", [])
        self.laeufe = self.z.get("laeufe", [])    # gerade laufende Ketten
        for l in self.laeufe:
            l["pause"] = l.get("pause") or "Cockpit war geschlossen"
        self.auto_weiter = self.z.get("auto_weiter", True)
        os.makedirs(leiste.ORDNER, mode=0o700, exist_ok=True)
        # Session → Text in der Seitenleiste; ohne Text braucht es keinen Eintrag
        self.leisten = {s: k for s, k in self.z.get("leisten", {}).items() if leiste.stand(k)}
        self.notizen = notizen.Notizen()
        self.notiz_fenster = None
        self.notiz_tag = notizen.heute()
        self.konto = konten.aktiv()
        self.zoom = self.z.get("zoom", 1.0)
        self.schrift = Gio.Settings.new("org.gnome.desktop.interface").get_string(
            "monospace-font-name") or "Monospace 10"
        self.wechsel = None       # laufender Kontowechsel
        self.vorgemerkt = None    # Wechsel, sobald alle Tabs fertig sind
        self.login_fenster = None
        self.beendet = self.lade = False
        self.neustart_ab = None   # Neustart vom Handy angefordert
        self.sperre_spaeter = threading.Lock()
        self.sperre_protokoll = threading.Lock()
        self.gespeichert = []
        self.set_default_size(*self.z.get("groesse", [1280, 820]))
        self.set_icon_from_file(os.path.join(
            os.path.dirname(os.path.realpath(__file__)), "icon.svg"))
        self.baue()
        self.connect("delete-event", lambda *_: self.beenden())
        self.connect("key-press-event", self.kuerzel)
        self.connect("notify::is-active", lambda *_: self.angesehen())
        self.show_all()
        self.info.hide()
        self.seite.set_visible(self.z.get("seitenleiste", True))
        self.leiste.set_visible(self.z.get("textleiste", True))
        verpasst = [p for p in self.zeitplan if p["faellig"] < time.time()]
        for p in verpasst:
            p["verpasst"] = True
        self.stelle_zentrale_her()
        offen = self.z.get("tabs", [])
        if offen:
            laufend = {d["sessionId"] for d in sitzungen.laufende().values()}
            for t in offen:
                if (t.get("sid") and t["sid"] not in laufend
                        and sitzungen.transkript(t["sid"])):
                    neu = self.neuer_tab(t["cwd"], t["sid"], t.get("titel"),
                                         t.get("modell"), merken=False,
                                         fern=t.get("fern") and t.get("titel"))
                    neu.limit = t.get("limit")
                    if neu.limit and time.time() - neu.limit["reset"] > 86400:
                        neu.limit = None
        if not [t for t in self.tabs() if not t.zentrale]:
            self.neuer_tab()
        self.waehle_tab(self.tabs()[min(self.z.get("aktiv", 0), len(self.tabs()) - 1)])
        self.merke()
        self.takt_konto()
        self.hole_neue_makros()
        self.lade_liste()
        if verpasst:
            self.melde(tr("{0} geplante(s) Makro(s) verpasst, weil das Cockpit zu war – "
                          "siehe „Makros“.",
                          len(verpasst)), warnung=True)
        GLib.timeout_add(1000, self.takt)
        GLib.timeout_add_seconds(20, self.takt_konto)
        GLib.timeout_add_seconds(15, self.lade_liste)
        GLib.timeout_add_seconds(20, self.takt_notizen)
        GLib.idle_add(self.notizen_start)

    # ---------- Aufbau ----------
    def knopf(self, icon, text, tip, klick=None, menue=False):
        b = Gtk.MenuButton() if menue else Gtk.Button()
        box = Gtk.Box(spacing=6)
        box.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON),
                       False, False, 0)
        b.text = Gtk.Label(label=text, ellipsize=Pango.EllipsizeMode.END,
                           max_width_chars=22)
        if text:
            box.pack_start(b.text, False, False, 0)
        b.add(box)
        b.set_tooltip_text(tip)
        if klick:
            b.connect("clicked", klick)
        return b

    def baue(self):
        hb = Gtk.HeaderBar(show_close_button=True, title="Claude-Cockpit")
        self.set_titlebar(hb)
        hb.pack_start(self.knopf("sidebar-show-symbolic", "",
                                 tr("Session-Liste ein/aus (F9)"),
                                 lambda *_: self.leiste_umschalten()))
        hb.pack_start(self.knopf("tab-new-symbolic", tr("Neu"),
                                 tr("Neue Session im Standardordner (Strg+Umschalt+T)"),
                                 lambda *_: self.neuer_tab()))
        hb.pack_start(self.knopf("folder-open-symbolic", "",
                                 tr("Neue Session in einem anderen Ordner"),
                                 lambda *_: self.ordner_waehlen()))
        self.b_konto = self.knopf("avatar-default-symbolic", tr("Konto"),
                                  tr("Konto wechseln oder hinzufügen"), menue=True)
        self.b_konto.set_popover(self.popover(self.fuelle_konten))
        self.b_modell = self.knopf("applications-science-symbolic", tr("Modell"),
                                   tr("Modell der aktuellen Session wechseln"), menue=True)
        self.b_modell.set_popover(self.popover(self.fuelle_modelle))
        self.b_makro = self.knopf("alarm-symbolic", tr("Makros"),
                                  tr("Makros erstellen, starten und planen"), menue=True)
        self.b_makro.set_popover(self.popover(self.fuelle_makros))
        self.b_handy = self.knopf("phone-symbolic", "",
                                  tr("Zentrale: Cockpit vom Handy aus bedienen"), menue=True)
        self.b_handy.set_popover(self.popover(self.fuelle_zentrale))
        merk = self.knopf("bookmark-new-symbolic", "",
                          tr("Aktuelle Session für später merken"),
                          lambda *_: self.merke_tab(self.tab()))
        foto = self.knopf("camera-photo-symbolic", "",
                          tr("Screenshot der aktuellen Session (Strg+Umschalt+S)"),
                          lambda *_: self.screenshot())
        self.b_wache = self.knopf("preferences-system-notifications-symbolic", "",
                                  tr("Wächter: Bescheid sagen, wenn etwas fertig ist "
                                  "oder auf dich wartet"), menue=True)
        self.b_wache.set_popover(self.popover(self.fuelle_wache))
        self.b_notiz = self.knopf("x-office-calendar-symbolic", tr("Notizen"),
                                  tr("Notizen & Kalender: Zwischenstände festhalten, "
                                     "Projekte und Termine planen (Strg+Umschalt+N)"),
                                  lambda *_: self.zeige_notizen())
        self.b_sprache = self.knopf("preferences-desktop-locale-symbolic", "DE",
                                    tr("Switch to English"),
                                    lambda *_: self.wechsle_sprache())
        self.b_sprache.text.set_text(sprache.aktuell.upper())
        self.b_leiste = self.knopf("view-dual-symbolic", " ",
                                   tr("Seitenleiste mit Texten von Claude ein/aus (F8)"),
                                   lambda *_: self.textleiste_umschalten())
        self.b_leiste.text.set_text("")
        hb.pack_end(self.b_leiste)
        for b in (self.b_sprache, self.b_konto, self.b_modell, self.b_makro,
                  self.b_wache, self.b_handy, foto, merk, self.b_notiz):
            hb.pack_end(b)

        self.info = Gtk.InfoBar(show_close_button=True, no_show_all=True)
        self.info_text = Gtk.Label(xalign=0, wrap=True)
        self.info_text.show()
        self.info.get_content_area().add(self.info_text)
        self.info_knopf = self.info.add_button("", 1)
        self.info_aktion = None
        self.info.connect("response", self.info_antwort)

        self.suche = Gtk.SearchEntry(placeholder_text=tr("Sessions suchen …"))
        self.suche.connect("search-changed", lambda *_: (
            self.lb.invalidate_filter(), self.lb_s.invalidate_filter()))
        self.lb = Gtk.ListBox(activate_on_single_click=False)
        self.lb.set_filter_func(self.filter)
        self.lb.connect("row-activated", lambda _l, r: self.oeffne(r.s))
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.add(self.lb)
        self.lb.connect("button-press-event", self.zeile_maus)
        self.lb_s = Gtk.ListBox(activate_on_single_click=False)
        self.lb_s.set_filter_func(self.filter)
        self.lb_s.connect("row-activated", lambda _l, r: self.oeffne_spaeter(r.p))
        self.lb_s.connect("button-press-event", self.zeile_maus)
        leer = label(tr("Noch nichts gemerkt.\n\nRechtsklick auf eine Session oder einen Tab "
                     "→ „Für später merken“. Gemerkte Sessions werden nie automatisch "
                     "gelöscht."), "klein", wrap=True, margin=12)
        leer.show()
        self.lb_s.set_placeholder(leer)
        sw_s = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw_s.add(self.lb_s)
        self.stapel = Gtk.Stack()
        self.stapel.add_titled(sw, "verlauf", tr("Verlauf"))
        self.stapel.add_titled(sw_s, "spaeter", tr("Für später"))
        schalter = Gtk.StackSwitcher(stack=self.stapel, homogeneous=True, margin_top=6,
                                     margin_start=6, margin_end=6)
        self.seite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.seite.pack_start(schalter, False, False, 0)
        self.zeige_spaeter()
        self.suche.set_margin_start(6)
        self.suche.set_margin_end(6)
        self.seite.pack_start(self.suche, False, False, 0)
        self.seite.pack_start(self.stapel, True, True, 0)
        hinweis = label(tr("Doppelklick öffnet, Rechtsklick zeigt mehr"), "klein")
        hinweis.set_margin_start(8)
        hinweis.set_margin_bottom(4)
        self.seite.pack_start(hinweis, False, False, 0)
        self.seite.set_size_request(230, -1)

        self.nb = Gtk.Notebook(scrollable=True, name="haupt")
        self.baue_plus()
        self.nb.connect("switch-page", self.seite_gewechselt)
        self.nb.connect("page-reordered", lambda *_: self.umsortiert())
        paned = Gtk.Paned()
        paned.pack1(self.seite, False, False)
        self.leiste = leiste.Leiste(self)
        self.paned_r = Gtk.Paned()
        self.paned_r.pack1(self.nb, True, False)
        self.paned_r.pack2(self.leiste, False, False)
        self.leiste_breite = self.z.get("textleiste_breite", 400)
        self.leiste.connect("map", lambda *_: GLib.idle_add(self.leiste_einpassen))
        paned.pack2(self.paned_r, True, False)
        paned.set_position(self.z.get("breite", 290))
        self.paned = paned
        self.status = label("", "status", ellipsize=Pango.EllipsizeMode.END)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(self.info, False, False, 0)
        box.pack_start(paned, True, True, 0)
        box.pack_start(self.status, False, False, 0)
        self.add(box)

    def wechsle_sprache(self):
        """Läuft im Betrieb, keine Session wird angefasst. Das Claude der Zentrale
        bekommt die neue Sprache beim nächsten Start."""
        sprache.setze("en" if sprache.aktuell == "de" else "de")
        self.z["sprache"] = sprache.aktuell
        self.info.hide()

        def um(w):
            tip = w.get_tooltip_text()
            if tip:
                w.set_tooltip_text(sprache.wechsle_text(tip))
            if isinstance(w, Gtk.Label):
                w.set_text(sprache.wechsle_text(w.get_text()))
            elif isinstance(w, Gtk.Entry):
                w.set_placeholder_text(sprache.wechsle_text(w.get_placeholder_text() or ""))
            elif isinstance(w, (Gtk.ListBoxRow, Tab)):
                return          # Namen von Sessions, kommen unten neu
            if isinstance(w, Gtk.Container):
                w.forall(um)
        um(self.get_titlebar())
        um(self.get_child())
        self.b_sprache.text.set_text(sprache.aktuell.upper())
        self.stapel.child_set_property(self.stapel.get_child_by_name("verlauf"), "title",
                                       tr("Verlauf"))
        for t in self.tabs():
            if t.zentrale:
                t.titel = tr("Zentrale")
            t.zeige_kopf()
        liste, self.gespeichert = self.gespeichert, []
        self.zeige_liste(liste)
        self.zeige_spaeter()
        self.takt_konto()
        self.zeige_status()
        if self.notiz_fenster:      # einfach neu bauen, Inhalt liegt in der Datei
            offen = self.notiz_fenster.get_visible()
            self.notiz_fenster.zu()
            self.notiz_fenster.destroy()
            self.notiz_fenster = None
            if offen:
                self.zeige_notizen()
        self.notizen_geaendert()
        self.zeige_leiste(neu=True)
        self.merke()
        self.fokus()

    # ---------- Seitenleiste rechts ----------
    def leiste_fuer(self, sid):
        """Kennung des Textes: der gemerkte, außer ein anderer Tab benutzt ihn gerade."""
        k = self.leisten.get(sid)
        if not k or any(t.leiste == k for t in self.tabs()):
            k = uuid.uuid4().hex[:12]
            if sid:
                self.leisten[sid] = k
        return k

    def leiste_einpassen(self):
        b = self.paned_r.get_allocated_width()
        if b > 1:
            self.paned_r.set_position(max(b - self.leiste_breite, 300))
        return False

    def textleiste_umschalten(self):
        if self.leiste.get_visible():
            self.leiste_breite = self.leiste.get_allocated_width()
        self.leiste.set_visible(not self.leiste.get_visible())
        self.zeige_leiste()
        self.merke()
        self.fokus()

    def zeige_leiste(self, neu=False):
        t = self.tab()
        k = t.leiste if t else None
        if self.leiste.get_visible():
            self.leiste.zeige(k, neu)
            if t and k:
                t.leiste_stand = leiste.stand(k)
        punkt = bool(k and leiste.stand(k) not in (0, t.leiste_stand))
        if punkt != bool(self.b_leiste.text.get_text()):
            self.b_leiste.text.set_markup('<span foreground="#f0a030">●</span>' if punkt else "")

    def baue_plus(self):
        """Kleine Karte hinter dem letzten Tab. Ihre Seite sieht man nur, wenn sonst
        kein Tab sichtbar ist."""
        self.plus = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.plus.add(self.knopf("tab-new-symbolic", tr("Neue Session"), tr("Neue Session öffnen"),
                                 lambda *_: self.neuer_tab()))
        kopf = Gtk.EventBox(visible_window=False)
        kopf.get_style_context().add_class("plus")
        kopf.set_tooltip_text(tr("Neue Session (Strg+Umschalt+T)\n"
                              "Rechtsklick: in einem anderen Ordner"))
        kopf.add(Gtk.Image.new_from_icon_name("list-add-symbolic", Gtk.IconSize.MENU))
        kopf.connect("button-press-event", self.plus_maus)
        self.plus.show_all()
        kopf.show_all()
        self.nb.append_page(self.plus, kopf)

    def plus_maus(self, _w, ev):
        if ev.type == Gdk.EventType.BUTTON_PRESS and ev.button == 1:
            self.neuer_tab()
        elif ev.type == Gdk.EventType.BUTTON_PRESS and ev.button == 3:
            self.menue(ev, ((tr("Neue Session"), self.neuer_tab),
                            (tr("Neue Session in anderem Ordner …"), self.ordner_waehlen)))
        return True

    def seite_gewechselt(self, _nb, seite, _nr):
        ev = Gtk.get_current_event()
        if seite is self.plus and ev and ev.type == Gdk.EventType.BUTTON_PRESS:
            GLib.idle_add(lambda: self.neuer_tab() and False)   # Rand der Karte getroffen
        GLib.idle_add(self.tab_gewechselt)

    def popover(self, fuelle):
        p = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=10)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                propagate_natural_height=True,
                                propagate_natural_width=True, max_content_height=620)
        sw.add(box)
        sw.show_all()
        p.add(sw)

        def zeige(*_):
            for c in box.get_children():
                box.remove(c)
            fuelle(box, p)
            box.show_all()
        p.neu = zeige
        p.connect("show", zeige)
        p.connect("closed", lambda *_: self.fokus())
        box.show()
        return p

    def zeilenknopf(self, box, text, klick, unter=None, an=True):
        b = Gtk.Button(relief=Gtk.ReliefStyle.NONE, sensitive=an)
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        v.pack_start(label(text), False, False, 0)
        if unter:
            v.pack_start(label(unter, "klein"), False, False, 0)
        b.add(v)
        b.connect("clicked", klick)
        box.pack_start(b, True, True, 0)
        return b

    def iconknopf(self, box, icon, tip, klick):
        b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.MENU)
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_tooltip_text(tip)
        b.connect("clicked", klick)
        box.pack_start(b, False, False, 0)

    # ---------- Meldungen ----------
    def melde(self, text, knopf=None, aktion=None, warnung=False):
        self.info_text.set_text(text)
        self.info.set_message_type(Gtk.MessageType.WARNING if warnung
                                   else Gtk.MessageType.INFO)
        self.info_aktion = aktion
        self.info_knopf.set_label(knopf or "")
        self.info_knopf.set_visible(bool(knopf))
        self.info.show()
        self.info.get_content_area().show()

    def info_antwort(self, _i, antwort):
        self.info.hide()
        a, self.info_aktion = self.info_aktion, None
        if antwort == 1 and a:
            a()
        self.fokus()

    def frage(self, titel, text, *knoepfe):
        """Gibt den Index des gedrückten Knopfs zurück, -1 bei Abbruch."""
        d = Gtk.MessageDialog(transient_for=self, modal=True, text=titel,
                              secondary_text=text,
                              message_type=Gtk.MessageType.QUESTION)
        d.add_button(tr("Abbrechen"), Gtk.ResponseType.CANCEL)
        for i, k in enumerate(knoepfe):
            d.add_button(k, i)
        d.set_default_response(Gtk.ResponseType.CANCEL)
        a = d.run()
        d.destroy()
        return a if a >= 0 else -1

    # ---------- Tabs ----------
    def tabs(self):
        return [t for t in self.nb.get_children() if t is not self.plus]

    def tab(self):
        i = self.nb.get_current_page()
        t = self.nb.get_nth_page(i) if i >= 0 else None
        return None if t is self.plus else t

    def waehle_tab(self, t):
        """Nach vorn holen; ist er versteckt, den nächsten sichtbaren."""
        if not t.get_visible():
            t = next((x for x in self.tabs() if x.get_visible()), self.plus)
        self.nb.set_current_page(self.nb.page_num(t))

    def fokus(self):
        if self.tab():
            self.tab().t.grab_focus()
        return False

    def umsortiert(self):
        for t in self.tabs()[1:]:
            if t.zentrale:
                self.nb.reorder_child(t, 0)     # bleibt immer vorn
        if self.nb.page_num(self.plus) != self.nb.get_n_pages() - 1:
            self.nb.reorder_child(self.plus, -1)
        self.merke()

    def neuer_tab(self, cwd=None, sid=None, titel=None, modell=None, merken=True,
                  fern=None, vorn=True, fest=None):
        if self.wechsel:
            self.melde(tr("Kontowechsel läuft gerade – gleich nochmal."))
            return None
        t = Tab(self, cwd or STANDARD_ORDNER, sid, titel, modell, fern=fern, fest=fest)
        i = self.nb.insert_page(t, t.kopf, self.nb.page_num(self.plus))
        self.nb.set_tab_reorderable(t, True)
        if vorn:
            self.nb.set_current_page(i)
        t.starte()
        if merken:
            self.merke()
        if merken and vorn:
            GLib.idle_add(self.fokus)
        return t

    def ordner_waehlen(self):
        d = Gtk.FileChooserDialog(title=tr("Ordner für die neue Session"),
                                  transient_for=self,
                                  action=Gtk.FileChooserAction.SELECT_FOLDER)
        d.add_buttons(tr("Abbrechen"), Gtk.ResponseType.CANCEL,
                      tr("Öffnen"), Gtk.ResponseType.OK)
        d.set_current_folder(self.z.get("letzter_ordner") or STANDARD_ORDNER)
        ordner = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
        d.destroy()
        if ordner:
            self.z["letzter_ordner"] = os.path.dirname(ordner)
            self.neuer_tab(ordner)

    def oeffne(self, s):
        for t in self.tabs():
            if t.sid == s["id"]:
                self.nb.set_current_page(self.nb.page_num(t))
                self.fokus()
                return t
        if any(d["sessionId"] == s["id"] for d in sitzungen.laufende().values()):
            if self.frage(tr("Diese Session ist noch woanders offen"),
                          tr("Sie läuft gerade in einem anderen Fenster. Am besten dort "
                          "erst schließen – zwei Fenster in derselben Session bringen "
                          "den Verlauf durcheinander."), tr("Trotzdem öffnen")) != 0:
                return None
        return self.neuer_tab(s["cwd"], s["id"], s["titel"])

    def tab_schliessen(self, t):
        if t.zentrale and self.zentrale_an():
            return
        if not t.zentrale and t.status in ("busy", "shell") and self.frage(
                tr("Session arbeitet noch"),
                tr("„{0}“ ist noch nicht fertig. Beim Schließen wird die laufende "
                   "Aufgabe abgebrochen.", t.titel),
                tr("Trotzdem schließen")) != 0:
            return
        t.schliessen = True
        if not t.pid:
            if t.status != "start":
                self.tab_entfernen(t)
            return
        t.beende()
        GLib.timeout_add_seconds(5, lambda: t.beende(signal.SIGKILL))

    def tab_entfernen(self, t):
        i = self.nb.page_num(t)
        if i >= 0:
            if t is self.tab():     # sonst käme nach dem letzten Tab die Plus-Karte
                rest = [x for x in self.tabs() if x.get_visible()]
                n = rest.index(t)
                nah = rest[n + 1:n + 2] or rest[:n][-1:]
                if nah:
                    self.nb.set_current_page(self.nb.page_num(nah[0]))
            self.nb.remove_page(i)
            t.destroy()
            self.merke()
            self.lade_liste()
            if t.zentrale:
                self.stelle_zentrale_her()    # inzwischen wieder eingeschaltet?
        if self.beendet and not any(x.pid for x in self.tabs()):
            self.get_application().quit()

    # ---------- Notizen & Kalender ----------
    def zeige_notizen(self, tab=None):
        if not self.notiz_fenster:
            self.notiz_fenster = notizen.baue_fenster(self.notizen, self)
        w = self.notiz_fenster
        w.show_all()
        if tab:     # Zwischenstand zu einem Tab: passendes Projekt vorwählen
            w.leere_editor()
            name = tab.titel.lower()
            p = next((p for p in self.notizen.projekte if not p.get("archiv") and (
                p["name"].lower() in name or name in p["name"].lower())), None)
            if p:
                w.ed_projekt.set_active_id(p["id"])
            w.text.grab_focus()
        w.present_with_time(Gdk.CURRENT_TIME)

    def notizen_geaendert(self):
        n = len(self.notizen.heute_offen())
        self.b_notiz.text.set_text(tr("Notizen") + (f" ({n})" if n else ""))
        self.b_notiz.set_tooltip_text(
            (tr("{0} offene Aufgabe(n) für heute oder überfällig.", n) + "\n" if n else "")
            + tr("Notizen & Kalender: Zwischenstände festhalten, Projekte und Termine "
                 "planen (Strg+Umschalt+N)"))
        if self.notiz_fenster:
            self.notiz_fenster.neu_laden()

    def auto_vorgaben(self):
        """Für den Automatik-Editor: Standardordner, Modelle, gespeicherte Makros."""
        return STANDARD_ORDNER, [x for m, n, _ in MODELLE for x in (
            (m, n), *((modell_id(m, v), f"{n} {v}") for v in VERSIONEN[m]))], self.makros

    def starte_automatik(self, e, sofort=False):
        """Neue Session öffnen und Bitte/Makro einplanen. False = später nochmal versuchen."""
        if self.beendet or self.wechsel:
            return False
        name = e.get("name") or (e["makro"] if e.get("makro") else tr("Automatik"))
        if e.get("makro"):
            m = next((m for m in self.makros if m["name"] == e["makro"]), None)
            if not m:
                self.notizen.auto_erledigt(e, verpasst=True)
                self.melde(tr("Automatik „{0}“: das Makro „{1}“ gibt es nicht mehr.",
                              name, e["makro"]), warnung=True)
                self.notizen_geaendert()
                return True
        else:
            m = {"name": name, "text": e["text"]}
        ordner = e.get("ordner") or STANDARD_ORDNER
        if not os.path.isdir(ordner):
            self.notizen.auto_erledigt(e, verpasst=True)
            self.melde(tr("Automatik „{0}“: Ordner gibt es nicht: {1}", name, ordner),
                       warnung=True)
            self.notizen_geaendert()
            return True
        t = self.neuer_tab(ordner, None, name[:60], e.get("modell") or None,
                           fern=name[:60] if self.zentrale_an() else None, vorn=False,
                           fest=name[:60])
        if not t:
            return False
        self.plane(m, time.time(), 0, t)
        if sofort and e.get("wdh"):
            e["zuletzt"] = int(time.time())     # Plan bleibt, wie er ist
            self.notizen.speichere()
        else:
            self.notizen.auto_erledigt(e)
        self.notizen_geaendert()
        if self.wache["termin"] and not sofort:
            n = Notify.Notification.new(tr("Automatik gestartet: {0}", name),
                                        self.notizen.zeile(e), os.path.join(
                os.path.dirname(os.path.realpath(__file__)), "icon.svg"))
            n.add_action("default", tr("Anzeigen"), lambda *_: self.zeige_tab(t))
            self.auto_hinweis = n
            try:
                n.show()
            except GLib.Error:
                pass
        return True

    def takt_automatik(self):
        los, weg = self.notizen.auto_faellig()
        for e in los:
            self.starte_automatik(e)
        for e in weg:
            self.notizen.auto_erledigt(e, verpasst=True)
        if weg:
            self.notizen_geaendert()
            e = weg[-1]
            self.melde(tr("{0} Automatik(en) verpasst, weil das Cockpit zu war, z. B. „{1}“ "
                          "({2} {3}).", len(weg), e.get("name") or e.get("makro")
                          or e["text"].splitlines()[0][:40], notizen.zeige_datum(
                              e["datum"]) if not e.get("wdh") else tr("geplant war"),
                          e["zeit"]),
                       tr("Notizen öffnen"), lambda: (self.zeige_notizen(),
                                                      self.notiz_fenster.setze_ansicht("offen")),
                       warnung=True)

    def notizen_start(self):
        self.notizen_geaendert()
        n = self.notizen.heute_offen()
        if n and not self.info.get_visible():
            self.melde(tr("Heute in den Notizen: {0} offene Aufgabe(n), z. B. „{1}“.",
                          len(n), n[0]["text"].splitlines()[0][:60]),
                       tr("Anzeigen"), lambda: (self.zeige_notizen(),
                                                self.notiz_fenster.setze_ansicht("offen")))
        self.takt_notizen()
        return False

    def takt_notizen(self):
        if self.beendet:
            return False
        if notizen.heute() != self.notiz_tag:     # Mitternacht
            self.notiz_tag = notizen.heute()
            self.notizen_geaendert()
        self.takt_automatik()
        faellig = self.notizen.faellig()
        if not faellig:
            return True
        for e in faellig:
            e["gemeldet"] = True
        try:
            self.notizen.speichere()
        except OSError as x:
            print(tr("Notizen nicht gespeichert:"), x, file=sys.stderr)
        self.notizen_geaendert()
        if not self.wache["termin"]:
            return True
        titel = (tr("Termin: {0}", faellig[0]["text"].splitlines()[0][:80])
                 if len(faellig) == 1 else tr("{0} Termine sind dran", len(faellig)))
        text = "\n".join(self.notizen.zeile(e) for e in faellig[:5])
        n = Notify.Notification.new(titel, text, os.path.join(
            os.path.dirname(os.path.realpath(__file__)), "icon.svg"))
        n.set_urgency(Notify.Urgency.CRITICAL)
        n.add_action("default", tr("Anzeigen"), lambda *_: (
            self.zeige_notizen(), self.notiz_fenster.springe(faellig[0]["datum"])))
        self.termin_hinweis = n     # sonst räumt Python sie samt Knopf weg
        try:
            n.show()
        except GLib.Error as x:
            print(tr("Meldung nicht möglich:"), x.message, file=sys.stderr)
        if self.wache["ton"]:
            self.spiele_ton("termin")
        return True

    def befehl_notiz(self, b):
        n = self.notizen
        if b["befehl"] == "notiz":
            p = n.finde_projekt(b["projekt"], neu=True) if b.get("projekt") else None
            auto = None
            if b.get("automatik"):
                auto = {"ordner": os.path.realpath(os.path.expanduser(
                            b.get("ordner") or STANDARD_ORDNER)),
                        "modell": modell_lesen(b.get("modell")), "name": b.get("name") or "",
                        "makro": b.get("makro") or "", "wdh": b.get("wiederholung") or ""}
                if not os.path.isdir(auto["ordner"]):
                    raise ValueError(tr("Ordner gibt es nicht: {0}", auto["ordner"]))
                if auto["makro"]:
                    m = [m["name"] for m in self.makros
                         if auto["makro"].lower() in m["name"].lower()]
                    if len(m) != 1:
                        raise ValueError(tr("Makros: ") + (", ".join(m or [
                            x["name"] for x in self.makros]) or tr("keine gespeichert")))
                    auto["makro"] = m[0]
            e = n.neu(b.get("text") or "", notizen.lies_datum(b.get("datum")),
                      notizen.lies_zeit(b.get("zeit")), p and p["id"], bool(b.get("aufgabe")),
                      auto)
            self.notizen_geaendert()
            return tr("Notiert: ") + n.zeile(e)
        if b.get("erledigt"):
            treffer = [e for e in n.offen() if b["erledigt"].lower() in e["text"].lower()]
            if len(treffer) != 1:
                raise ValueError((tr("Mehrere Aufgaben passen:\n") if treffer
                                  else tr("Keine offene Aufgabe passt: ") + b["erledigt"])
                                 + "\n".join(n.zeile(e) for e in treffer))
            n.aendere(treffer[0], erledigt=True)
            self.notizen_geaendert()
            return tr("Abgehakt: ") + n.zeile(treffer[0])
        if b.get("projekt"):
            p = n.finde_projekt(b["projekt"])
            liste = n.von_projekt(p["id"])[:int(b.get("anzahl") or 15)]
            return (f"{p['name']}:\n" + "\n".join(n.zeile(e) for e in liste)
                    if liste else tr("Zu „{0}“ steht noch nichts drin.", p["name"]))
        if b.get("tag"):
            d = notizen.lies_datum(b["tag"])
            liste = n.am_tag(d)
            return (notizen.zeige_datum(d) + ":\n" + "\n".join(n.zeile(e) for e in liste)
                    if liste else tr("Am {0} steht nichts drin.", notizen.zeige_datum(d)))
        offen = n.sortiert(n.offen() + n.automatiken())
        neu = n.sortiert([e for e in n.eintraege if e["art"] == "notiz"], True)[:5]
        teile = [tr("Offene Aufgaben und Termine:") + "\n"
                 + ("\n".join(n.zeile(e) for e in offen[:20]) or tr("keine"))]
        if neu:
            teile.append(tr("Letzte Notizen:") + "\n" + "\n".join(n.zeile(e) for e in neu))
        if n.projekte:
            teile.append(tr("Projekte: ") + ", ".join(
                p["name"] for p in n.projekte if not p.get("archiv")))
        return "\n\n".join(teile)

    # ---------- Wächter ----------
    def fuelle_wache(self, box, _pop):
        box.pack_start(label(tr("Wächter: sag mir Bescheid, wenn …"), "titel"),
                       False, False, 2)
        for k, txt in (("fertig", tr("Claude fertig ist")),
                       ("frage", tr("Claude etwas von mir braucht")),
                       ("termin", tr("ein Termin aus den Notizen dran ist")),
                       ("ton", tr("… und zwar mit Ton"))):
            c = Gtk.CheckButton(label=txt, active=self.wache[k])
            c.connect("toggled", lambda c, k=k: (
                self.wache.update({k: c.get_active()}), self.merke()))
            box.pack_start(c, False, False, 0)
        box.pack_start(label(tr("Den Tab, den du gerade ansiehst, meldet er nicht."),
                             "klein"), False, False, 2)
        box.pack_start(Gtk.Separator(), False, False, 4)
        box.pack_start(label(tr("Töne"), "titel"), False, False, 2)
        g = Gtk.Grid(column_spacing=6, row_spacing=2)
        for i, (art, txt) in enumerate((("fertig", tr("Fertig")),
                                        ("frage", tr("Rückfrage")),
                                        ("termin", tr("Termin")))):
            g.attach(label(txt), 0, 2 * i, 1, 1)
            wahl = Gtk.ComboBoxText(hexpand=True)
            jetzt = self.wache["ton_" + art]
            for datei, name in TOENE:
                wahl.append(datei, tr(name))
            if jetzt not in dict(TOENE):
                wahl.append(jetzt, os.path.basename(jetzt))
            wahl.append("", tr("Eigene Datei …"))
            wahl.set_active_id(jetzt)
            wahl.connect("changed", self.ton_gewaehlt, art, _pop)
            g.attach(wahl, 1, 2 * i, 1, 1)
            hoer = Gtk.Button.new_from_icon_name("media-playback-start-symbolic",
                                                 Gtk.IconSize.MENU)
            hoer.set_tooltip_text(tr("Probehören"))
            hoer.connect("clicked", lambda _b, art=art: self.spiele_ton(art))
            g.attach(hoer, 2, 2 * i, 1, 1)
            laut = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 150, 5)
            laut.set_value(self.wache["laut_" + art])
            laut.set_value_pos(Gtk.PositionType.RIGHT)
            laut.connect("format-value", lambda _s, v: f"{int(v)} %")
            laut.set_tooltip_text(tr("Lautstärke"))
            laut.connect("value-changed", lambda s, art=art: (
                self.wache.update({"laut_" + art: int(s.get_value())}), self.merke()))
            # beim Loslassen zur Probe abspielen
            laut.connect("button-release-event",
                         lambda *_a, art=art: self.spiele_ton(art) and False)
            g.attach(laut, 1, 2 * i + 1, 2, 1)
        box.pack_start(g, False, False, 0)

    def ton_gewaehlt(self, wahl, art, pop):
        datei = wahl.get_active_id()
        if datei is None:
            return
        if datei == "":
            d = Gtk.FileChooserNative.new(tr("Eigenen Ton wählen"), self,
                                          Gtk.FileChooserAction.OPEN, None, None)
            f = Gtk.FileFilter()
            f.set_name(tr("Tondateien"))
            for m in ("*.oga", "*.ogg", "*.wav", "*.flac", "*.mp3", "*.opus"):
                f.add_pattern(m)
            d.add_filter(f)
            if d.run() != Gtk.ResponseType.ACCEPT:
                wahl.set_active_id(self.wache["ton_" + art])
                return
            datei = d.get_filename()
        self.wache["ton_" + art] = datei
        self.merke()
        self.spiele_ton(art)
        if wahl.get_active_id() != datei:
            GLib.idle_add(pop.neu)

    def spiele_ton(self, art):
        datei = self.wache.get("ton_" + art) or ""
        if not os.path.isabs(datei):
            datei = TON + datei
        if not os.path.isfile(datei):   # gelöscht/verschoben → Standard
            datei = TON + {"frage": "window-question.oga",
                           "termin": "alarm-clock-elapsed.oga"}.get(art, "complete.oga")
        laut = max(0, min(150, int(self.wache.get("laut_" + art, 100))))
        try:
            Gio.Subprocess.new(["paplay", f"--volume={65536 * laut // 100}", datei],
                               Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            pass

    def waechter(self, t, art, text):
        """art: 'fertig' oder 'frage'."""
        if self.beendet or t.zentrale or (self.is_active() and t is self.tab()):
            return
        t.gesehen()
        t.neu = True
        t.zeige_kopf()
        if not self.wache[art]:
            return
        self.set_urgency_hint(True)
        n = t.hinweis = Notify.Notification.new(text, t.titel, os.path.join(
            os.path.dirname(os.path.realpath(__file__)), "icon.svg"))
        # Rückfragen bleiben stehen, "fertig" verschwindet von selbst
        n.set_urgency(Notify.Urgency.CRITICAL if art == "frage"
                      else Notify.Urgency.NORMAL)
        n.add_action("default", tr("Anzeigen"), lambda *_: self.zeige_tab(t))
        try:
            n.show()
        except GLib.Error as e:
            print(tr("Meldung nicht möglich:"), e.message, file=sys.stderr)
        if self.wache["ton"]:
            self.spiele_ton(art)

    def zeige_tab(self, t):
        if t in self.tabs():
            self.nb.set_current_page(self.nb.page_num(t))
            self.present_with_time(Gdk.CURRENT_TIME)
            self.fokus()

    def angesehen(self):
        if self.is_active() and not self.beendet:
            self.set_urgency_hint(False)
            if self.tab():
                self.tab().gesehen()

    def tab_gewechselt(self):
        self.angesehen()
        self.zeige_modell()
        self.markiere_offene()
        self.zeige_leiste()
        self.fokus()
        return False

    def merke(self):
        """Zustand sichern, damit nach Neustart/Absturz alles wieder da ist."""
        if self.beendet:
            return
        b, h = self.get_size()
        self.z.update(
            tabs=[{"sid": t.sid, "cwd": t.cwd, "titel": t.titel, "modell": t.modell,
                   "limit": t.limit, "fern": bool(t.fern)}
                  for t in self.tabs() if t.sid and not t.zentrale],
            wache=self.wache,
            aktiv=max(self.nb.get_current_page(), 0), makros=self.makros, spaeter=self.spaeter,
            zeitplan=self.zeitplan, ausloeser=self.ausloeser,
            laeufe=self.laeufe, auto_weiter=self.auto_weiter, zoom=self.zoom, groesse=[b, h],
            breite=self.paned.get_position(),
            seitenleiste=self.seite.get_visible(),
            textleiste=self.leiste.get_visible(), leisten=self.leisten,
            textleiste_breite=self.leiste.get_allocated_width()
            if self.leiste.get_mapped() else self.leiste_breite)
        try:
            konten.schreibe(ZUSTAND, self.z, indent=1)
        except OSError as e:
            self.melde(tr("Zustand konnte nicht gespeichert werden: {0}", e), warnung=True)

    def beenden(self):
        if self.beendet:
            return True
        if self.wechsel:
            self.melde(tr("Kontowechsel läuft gerade – einen Moment noch."))
            return True
        arbeit = [t.titel for t in self.tabs() if t.status in ("busy", "shell")]
        plan = [p for p in self.zeitplan if not p.get("verpasst")]
        text = []
        if arbeit:
            text.append(tr("Arbeitet noch: ") + ", ".join(arbeit))
        if plan:
            text.append(tr("{0} geplante(s) Makro(s) starten nur, wenn das Cockpit offen ist.",
                           len(plan)))
        if any(not l.get("pause") for l in self.laeufe):
            text.append(tr("Eine Kette läuft noch; sie hält an und lässt sich beim "
                        "nächsten Start fortsetzen."))
        if any(t.limit for t in self.tabs()) and self.auto_weiter:
            text.append(tr("Nach dem Limit geht es nur weiter, wenn das Cockpit offen ist."))
        if self.ausloeser and arbeit:
            text.append(tr("Makros, die auf „fertig“ warten, lösen dann nicht aus."))
        if text and self.frage(tr("Wirklich beenden?"), "\n".join(text), tr("Beenden")) != 0:
            return True
        return self.schluss()

    def schluss(self):
        """Ohne Rückfrage sichern und beenden."""
        for p in self.spaeter:
            self.sichere_spaeter(p, sofort=True)
        self.merke()
        self.beendet = True
        self.hide()
        for t in self.tabs():
            t.schliessen = True
            t.beende()
        if not any(t.pid for t in self.tabs()):
            self.get_application().quit()
        GLib.timeout_add_seconds(6, self.get_application().quit)
        return True

    def leiste_umschalten(self):
        self.seite.set_visible(not self.seite.get_visible())
        self.merke()

    def kuerzel(self, _w, ev):
        strg = ev.state & Gdk.ModifierType.CONTROL_MASK
        um = ev.state & Gdk.ModifierType.SHIFT_MASK
        k = Gdk.keyval_to_lower(ev.keyval)
        t = self.tab()
        if k == Gdk.KEY_F9:
            self.leiste_umschalten()
        elif k == Gdk.KEY_F8:
            self.textleiste_umschalten()
        elif strg and k in (Gdk.KEY_Page_Up, Gdk.KEY_Page_Down) and t:
            da = [x for x in self.tabs() if x.get_visible()]
            self.waehle_tab(da[(da.index(t) + (1 if k == Gdk.KEY_Page_Down else -1))
                               % len(da)])
        elif strg and um and k == Gdk.KEY_t:
            self.neuer_tab()
        elif strg and um and k == Gdk.KEY_w and t:
            self.tab_schliessen(t)
        elif strg and um and k == Gdk.KEY_s:
            self.screenshot()
        elif strg and um and k == Gdk.KEY_n:
            self.zeige_notizen()
        elif strg and um and k == Gdk.KEY_c and t:
            t.kopieren()
        elif strg and um and k == Gdk.KEY_v and t:
            t.t.paste_clipboard()
        elif strg and k in (Gdk.KEY_plus, Gdk.KEY_KP_Add):
            self.setze_zoom(self.zoom * 1.1)
        elif strg and k in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            self.setze_zoom(self.zoom / 1.1)
        elif strg and k in (Gdk.KEY_0, Gdk.KEY_KP_0):
            self.setze_zoom(1.0)
        else:
            return False
        return True

    def setze_zoom(self, z):
        self.zoom = min(max(z, 0.5), 3.0)
        for t in self.tabs():
            t.t.set_font_scale(self.zoom)
        self.merke()

    # ---------- Session-Liste ----------
    def lade_liste(self):
        if not self.lade and not self.beendet:
            self.lade = True
            gemerkt = list(self.spaeter)
            behalten = {p["sid"] for p in gemerkt} | {t.sid for t in self.tabs()}

            def arbeit():
                liste = self.gespeichert
                try:
                    for p in gemerkt:
                        self.sichere_spaeter(p)
                    with self.sperre_protokoll:
                        try:
                            protokoll.raeume_auf(behalten)
                        except OSError as e:
                            print(tr("Zentrale-Protokoll:"), e, file=sys.stderr)
                        zentrale = set(protokoll.gemerkte())
                    liste = [s for s in sitzungen.alle() if s["id"] not in zentrale]
                finally:
                    GLib.idle_add(self.zeige_liste, liste)
            threading.Thread(target=arbeit, daemon=True).start()
        return True

    def zeige_liste(self, liste):
        self.lade = False
        if [(s["id"], s["zeit"], s["titel"]) for s in liste] != [
                (s["id"], s["zeit"], s["titel"]) for s in self.gespeichert]:
            self.gespeichert = liste
            gewaehlt = self.lb.get_selected_row()
            gewaehlt = gewaehlt.s["id"] if gewaehlt else None
            adj = self.lb.get_parent().get_vadjustment() if self.lb.get_parent() else None
            pos = adj.get_value() if adj else 0
            for r in self.lb.get_children():
                self.lb.remove(r)
            for s in liste:
                r = Gtk.ListBoxRow()
                r.s = s
                v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin=6, spacing=2)
                r.titel = label(s["titel"], "titel", ellipsize=Pango.EllipsizeMode.END)
                ort = os.path.basename(s["cwd"].rstrip("/")) or "/"
                modell = modell_name(s["modell"])
                v.pack_start(r.titel, False, False, 0)
                v.pack_start(label(" · ".join(filter(None, (
                    wann(s["zeit"]), ort, modell))), "klein"), False, False, 0)
                r.add(v)
                r.set_tooltip_text(tr("{0}\n\nZuletzt: {1}\n{2}",
                                      s['titel'], s['letzter'], s['cwd']))
                self.lb.add(r)
                if s["id"] == gewaehlt:
                    self.lb.select_row(r)
            self.lb.show_all()
            if adj:
                GLib.idle_add(adj.set_value, pos)
        self.markiere_offene()
        self.zeige_modell()
        return False

    def markiere_offene(self):
        offen = {t.sid for t in self.tabs()}
        vorn = self.tab().sid if self.tab() else None
        for r in self.lb.get_children() + self.lb_s.get_children():
            c = r.titel.get_style_context()
            (c.add_class if r.s["id"] in offen else c.remove_class)("offen")
            c = r.get_style_context()
            (c.add_class if vorn and r.s["id"] == vorn else c.remove_class)("vorne")

    def filter(self, r):
        q = self.suche.get_text().lower().split()
        heu = f"{r.s['titel']} {r.s['letzter']} {r.s['cwd']}".lower()
        p = self.spaeter_von(r.s["id"])
        if p:
            heu += f" {p['name']} {p['notiz']}".lower()
        return all(w in heu for w in q)

    # ---------- Für später ----------
    def spaeter_von(self, sid):
        return next((p for p in self.spaeter if sid and p["sid"] == sid), None)

    def sichere_spaeter(self, p, sofort=False):
        """Kopie auffrischen; läuft auch im Hintergrund-Thread. Gibt einen
        Fehlertext zurück oder None."""
        with self.sperre_spaeter:
            if p not in self.spaeter and not sofort:
                return None         # inzwischen erledigt
            kopie = os.path.join(SPAETER, p["sid"], "verlauf.jsonl")
            try:
                # arbeitende Sessions wachsen ständig: höchstens alle 5 Minuten
                if not sofort and time.time() - p.get("kopiert", 0) < 300 \
                        and os.path.exists(kopie):
                    return None
                projekt = sitzungen.sichere(p["sid"], SPAETER)
            except OSError as e:
                return str(e)
            if projekt:
                p.update(projekt=projekt, kopiert=time.time())
                return None
            return None if os.path.exists(kopie) else tr("Die Session ist noch leer.")

    def merke_tab(self, t):
        if not t:
            return
        if t.zentrale or not t.sid or not sitzungen.transkript(t.sid):
            self.melde(tr("Die Zentrale lässt sich nicht merken.") if t.zentrale else
                       tr("Diese Session ist noch leer, da gibt es nichts zu merken."))
            return
        self.spaeter_dialog({"id": t.sid, "cwd": t.cwd, "titel": t.titel}, t)

    def spaeter_dialog(self, s, tab=None):
        """Merken oder Eintrag bearbeiten."""
        p = self.spaeter_von(s["id"])
        tab = tab or next((t for t in self.tabs() if t.sid == s["id"]), None)
        d = Gtk.Dialog(title=tr("Gemerkte Session "
                                "bearbeiten") if p else tr("Für später merken"),
                       transient_for=self, modal=True)
        d.add_buttons(tr("Abbrechen"), Gtk.ResponseType.CANCEL,
                      tr("Speichern") if p else tr("Merken"), Gtk.ResponseType.OK)
        d.set_default_response(Gtk.ResponseType.OK)
        g = Gtk.Grid(row_spacing=10, column_spacing=10, margin=14)
        d.get_content_area().add(g)
        name = Gtk.Entry(text=p["name"] if p else s["titel"], hexpand=True,
                         activates_default=True, width_chars=44)
        tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False,
                          left_margin=6, right_margin=6, top_margin=6)
        tv.get_buffer().set_text(p["notiz"] if p else "")
        sw = Gtk.ScrolledWindow(shadow_type=Gtk.ShadowType.IN)
        sw.set_size_request(-1, 80)
        sw.add(tv)
        zu = Gtk.CheckButton(label=tr("Tab danach schließen"), active=True)
        for i, (l, w) in enumerate(((label("Name"), name), (label(tr("Notiz")), sw),
                                    (label(""), zu))):
            g.attach(l, 0, i, 1, 1)
            g.attach(w, 1, i, 1, 1)
        g.attach(label(tr("Notiz: z. B. wo es weitergehen soll. Darf leer bleiben."),
                       "klein"), 1, 3, 1, 1)
        d.show_all()
        zu.set_visible(bool(tab) and not p)
        b = tv.get_buffer()
        ok = d.run() == Gtk.ResponseType.OK
        neu = {"name": name.get_text().strip() or s["titel"],
               "notiz": b.get_text(*b.get_bounds(), False).strip()}
        schliessen = zu.get_active()
        d.destroy()
        if not ok:
            self.fokus()
            return
        if p:
            p.update(neu)
        elif not self.merke_session(s, **neu):
            return
        self.merke()
        self.zeige_spaeter()
        if tab and not p and schliessen:
            self.tab_schliessen(tab)
        self.fokus()

    def merke_session(self, s, name, notiz=""):
        p = {"sid": s["id"], "cwd": s["cwd"], "name": name, "notiz": notiz,
             "abgelegt": time.time()}
        fehler = self.sichere_spaeter(p, sofort=True)
        if fehler:
            self.melde(tr("Konnte die Session nicht merken: {0}", fehler), warnung=True)
            return None
        self.spaeter.append(p)
        self.merke()
        self.zeige_spaeter()
        self.melde(tr("„{0}“ liegt jetzt unter „Für später“.", name), tr("Anzeigen"),
                   lambda: (self.seite.show(),
                            self.stapel.set_visible_child_name("spaeter")))
        return p

    def zeige_spaeter(self):
        for r in self.lb_s.get_children():
            self.lb_s.remove(r)
        for p in sorted(self.spaeter, key=lambda p: -p["abgelegt"]):
            r = Gtk.ListBoxRow()
            r.p = p
            r.s = {"id": p["sid"], "cwd": p["cwd"], "titel": p["name"], "letzter": ""}
            h = Gtk.Box(margin=6, spacing=4)
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            r.titel = label(p["name"], "titel", ellipsize=Pango.EllipsizeMode.END)
            v.pack_start(r.titel, False, False, 0)
            if p["notiz"]:
                v.pack_start(label(p["notiz"], wrap=True, lines=3,
                                   ellipsize=Pango.EllipsizeMode.END), False, False, 0)
            tag = dt.datetime.fromtimestamp(p["abgelegt"]).strftime(tr("%d.%m.%Y %H:%M"))
            ort = os.path.basename(p["cwd"].rstrip("/")) or "/"
            v.pack_start(label(tr("abgelegt {0} · {1}", tag, ort), "klein",
                               ellipsize=Pango.EllipsizeMode.END), False, False, 0)
            h.pack_start(v, True, True, 0)
            self.iconknopf(h, "object-select-symbolic", tr("Erledigt, von der Liste nehmen"),
                           lambda _b, p=p: self.spaeter_erledigt(p))
            r.add(h)
            r.set_tooltip_text("\n".join(filter(None, (p["name"], p["notiz"], p["cwd"]))))
            self.lb_s.add(r)
        self.lb_s.show_all()
        n = len(self.spaeter)
        self.stapel.child_set_property(self.stapel.get_child_by_name("spaeter"), "title",
                                       tr("Für später ({0})", n) if n else tr("Für später"))
        if hasattr(self, "nb"):
            self.markiere_offene()

    def oeffne_spaeter(self, p):
        try:
            da = sitzungen.stelle_wieder_her(p["sid"], p.get("projekt"), SPAETER)
        except OSError as e:
            self.melde(tr("Session konnte nicht zurückgeholt werden: {0}", e), warnung=True)
            return None
        if not da:
            self.melde(tr("Von dieser Session gibt es weder Original noch Kopie."),
                       warnung=True)
            return None
        return self.oeffne({"id": p["sid"], "cwd": p["cwd"], "titel": p["name"]})

    def spaeter_erledigt(self, p):
        if not sitzungen.transkript(p["sid"]) and self.frage(
                tr("Endgültig löschen?"),
                tr("Claude hat das Original von „{0}“ schon gelöscht, hier liegt die "
                   "letzte Kopie.", p["name"]), tr("Löschen")) != 0:
            return
        with self.sperre_spaeter:
            if p in self.spaeter:
                self.spaeter.remove(p)
            shutil.rmtree(os.path.join(SPAETER, p["sid"]), ignore_errors=True)
        self.merke()
        self.zeige_spaeter()

        def zurueck():
            if self.spaeter_von(p["sid"]):
                return
            if self.sichere_spaeter(p, sofort=True) is None:
                self.spaeter.append(p)
                self.merke()
                self.zeige_spaeter()
        if sitzungen.transkript(p["sid"]):
            self.melde(tr("„{0}“ ist erledigt und steht nur noch im Verlauf.", p['name']),
                       tr("Rückgängig"), zurueck)

    def zeile_maus(self, lb, ev):
        if ev.button != 3:
            return False
        r = lb.get_row_at_y(int(ev.y))
        if not r:
            return False
        lb.select_row(r)
        p = self.spaeter_von(r.s["id"])
        oeffne = (lambda: self.oeffne_spaeter(p)) if p else (lambda: self.oeffne(r.s))
        self.menue(ev, ((tr("Öffnen"), oeffne),
                        (tr("Name und Notiz ändern …") if p else tr("Für später merken …"),
                         lambda: self.spaeter_dialog(r.s)),
                        *(((tr("Erledigt, von der Liste nehmen"),
                            lambda: self.spaeter_erledigt(p)),) if p else ())))
        return True

    def menue(self, ev, punkte):
        m = Gtk.Menu()
        for txt, akt in punkte:
            i = Gtk.MenuItem(label=txt)
            i.connect("activate", lambda _i, a=akt: a())
            m.append(i)
        m.show_all()
        m.attach_to_widget(self)
        m.popup_at_pointer(ev)

    # ---------- Modell ----------
    def modell_von(self, t):
        return (t.modell or next((s["modell"] for s in self.gespeichert
                                  if s["id"] == t.sid), "")) if t else ""

    def zeige_modell(self):
        self.b_modell.text.set_text(modell_name(self.modell_von(self.tab())) or tr("Modell"))

    def fuelle_modelle(self, box, pop):
        t = self.tab()
        jetzt = modell_name(self.modell_von(t))

        def wahl(wo, wert, name, info=None):
            return self.zeilenknopf(wo, name + ("  ✓" if name == jetzt else ""), lambda _b: (
                pop.popdown(), self.setze_modell(wert)), info, an=bool(t))
        for alias, name, info in MODELLE:
            z = Gtk.Box(spacing=4)
            wahl(z, alias, name, tr(info))
            liste = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=18)
            for v in VERSIONEN[alias]:
                wahl(liste, modell_id(alias, v), f"{name} {v}")
            # Kein Revealer: der ließe im Popover zugeklappt Platz stehen
            liste.show_all()
            liste.set_no_show_all(True)
            pfeil = Gtk.ToggleButton(relief=Gtk.ReliefStyle.NONE)
            pfeil.set_tooltip_text(tr("Bestimmte Version wählen"))
            pfeil.add(Gtk.Image())

            def klapp(p, l=liste):
                l.set_visible(p.get_active())
                p.get_child().set_from_icon_name(
                    "pan-down-symbolic" if p.get_active() else "pan-end-symbolic",
                    Gtk.IconSize.MENU)
            pfeil.connect("toggled", klapp)
            pfeil.set_active(jetzt.startswith(name + " "))
            klapp(pfeil)
            z.pack_end(pfeil, False, False, 0)
            box.pack_start(z, False, False, 0)
            box.pack_start(liste, False, False, 0)
        box.pack_start(label(tr("Gilt ab der nächsten Nachricht und\nals Standard für neue "
                                "Sessions."), "klein"), False, False, 4)

    def setze_modell(self, alias):
        t = self.tab()
        if not t:
            return
        if not t.kann_empfangen():
            self.melde(tr("Die Session ist gerade beschäftigt oder wartet auf eine "
                       "Antwort – Modellwechsel bitte danach."))
            return
        t.sende("/model " + alias)
        t.modell = alias
        self.merke()
        self.zeige_modell()

    # ---------- Konten ----------
    def takt_konto(self):
        if self.wechsel or self.beendet:
            return True
        if self.tabs():
            self.hole_neue_makros()
        try:
            konten.sichere_aktiven()
        except (OSError, konten.KontoFehler) as e:
            self.melde(tr("Login konnte nicht gesichert werden: {0}", e), warnung=True)
        a = self.konto = konten.aktiv()
        k = next((k for k in konten.liste() if k["uuid"] == a), None)
        self.b_konto.text.set_text(k["name"] if k else tr("kein Login"))
        return True

    def fuelle_konten(self, box, pop):
        a = konten.aktiv()
        liste = konten.liste()
        for k in liste:
            z = Gtk.Box()
            ist = k["uuid"] == a
            zusatz = [k["mail"] if k["mail"] != k["name"] else "", k["plan"].capitalize(),
                      tr("aktiv") if ist else "",
                      tr("Login abgelaufen") if k["abgelaufen"] else ""]
            self.zeilenknopf(z, ("● " if ist else "○ ") + k["name"],
                             lambda _b, k=k: (pop.popdown(), self.wechsle_konto(k)),
                             " · ".join(filter(None, zusatz)), an=not ist)
            self.iconknopf(z, "document-edit-symbolic", tr("Umbenennen"),
                           lambda _b, k=k: (pop.popdown(), self.konto_name(k)))
            if not ist:
                self.iconknopf(z, "user-trash-symbolic", tr("Gespeicherten Login entfernen"),
                               lambda _b, k=k: (pop.popdown(), self.konto_weg(k)))
            box.pack_start(z, False, False, 0)
        if not liste:
            box.pack_start(label(tr("Noch kein Login gespeichert.")), False, False, 0)
        box.pack_start(Gtk.Separator(), False, False, 4)
        self.zeilenknopf(box, tr("➕ Login hinzufügen / erneuern …"),
                         lambda *_: (pop.popdown(), self.login_neu()),
                         tr("Der aktuelle Login bleibt dabei bestehen"))

    def konto_name(self, k):
        t = self.eingabe(tr("Konto umbenennen"), k["name"])
        if t is not None:
            konten.umbenennen(k["uuid"], t)
            self.takt_konto()

    def konto_weg(self, k):
        if self.frage(tr("Login entfernen?"),
                      tr("„{0}“ wird nur hier im Cockpit vergessen. Sessions bleiben "
                         "erhalten.", k["name"]), tr("Entfernen")) == 0:
            try:
                konten.entfernen(k["uuid"])
            except (OSError, konten.KontoFehler) as e:
                self.melde(str(e), warnung=True)

    def eingabe(self, titel, wert=""):
        d = Gtk.Dialog(title=titel, transient_for=self, modal=True)
        d.add_buttons(tr("Abbrechen"), Gtk.ResponseType.CANCEL, "OK", Gtk.ResponseType.OK)
        d.set_default_response(Gtk.ResponseType.OK)
        e = Gtk.Entry(text=wert, activates_default=True, margin=12, width_chars=34)
        d.get_content_area().add(e)
        d.show_all()
        erg = e.get_text() if d.run() == Gtk.ResponseType.OK else None
        d.destroy()
        return erg

    def wechsle_konto(self, k):
        if self.wechsel:
            return
        if k["abgelaufen"]:
            self.melde(tr("Der Login „{0}“ ist abgelaufen.", k['name']), tr("Neu anmelden"),
                       self.login_neu, warnung=True)
            return
        arbeit = [t.titel for t in self.tabs() if t.status in ("busy", "shell", "waiting")]
        if arbeit:
            a = self.frage(tr("Es wird noch gearbeitet"),
                           tr("Nicht fertig: ") + ", ".join(arbeit) + tr("\n\nBeim sofortigen "
                           "Wechsel wird das abgebrochen. Der Verlauf bleibt erhalten."),
                           tr("Sofort wechseln"), tr("Wechseln, wenn alle fertig sind"))
            if a < 0:
                return
            if a == 1:
                self.vorgemerkt = k
                self.melde(tr("Wechsel zu „{0}“ ist vorgemerkt.", k['name']), tr("Doch nicht"),
                           lambda: setattr(self, "vorgemerkt", None))
                return
        self.starte_wechsel(k)

    def starte_wechsel(self, k):
        self.vorgemerkt = None
        self.wechsel = {"konto": k, "ab": time.time()}
        laufend = sitzungen.laufende()
        for t in self.tabs():
            t.aktualisiere(laufend)
            if t.pid or t.status == "start":
                t.geparkt = True
                t.beende()
        self.melde(tr("Wechsle zu „{0}“ …", k['name']))
        GLib.timeout_add(200, self.pruefe_wechsel)

    def pruefe_wechsel(self):
        """Erst wenn alle eigenen Prozesse beendet sind, den Login tauschen."""
        w = self.wechsel
        if not w or w.get("fertig"):
            return False
        offen = [t for t in self.tabs() if t.geparkt and (t.pid or t.status == "start")]
        if offen:
            if time.time() - w["ab"] > 8:
                for t in offen:
                    t.beende(signal.SIGKILL)
            return True
        w["fertig"] = True
        fehler = None
        try:
            konten.wechsle(w["konto"]["uuid"])
        except (OSError, konten.KontoFehler) as e:
            fehler = str(e)
        self.wechsel = None
        for t in self.tabs():
            if t.geparkt:
                t.t.reset(True, True)
                t.starte()
        self.takt_konto()
        if fehler:
            self.melde(tr("Wechsel hat nicht geklappt, du bist noch im alten Konto: ")
                       + fehler, warnung=True)
            return False
        eigene = {t.pid for t in self.tabs()}
        fremd = [d.get("name") or "?" for p, d in sitzungen.laufende().items()
                 if p not in eigene]
        text = tr("Jetzt aktiv: {0}. Die Tabs sind wieder da.", w['konto']['name'])
        if fremd:
            text += (tr("  Achtung, außerhalb vom Cockpit läuft noch: ") + ", ".join(fremd)
                     + tr(" – auch dort gilt jetzt das neue Konto."))
        self.melde(text, warnung=bool(fremd))
        self.fokus()
        return False

    def login_neu(self):
        if self.login_fenster:
            self.login_fenster.present()
            return
        ordner = konten.login_vorbereiten()
        d = self.login_fenster = Gtk.Window(title=tr("Login hinzufügen"), transient_for=self,
                                            default_width=860, default_height=520)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=10)
        box.pack_start(Gtk.Label(
            xalign=0, wrap=True,
            label=tr("Gleich öffnet sich der Browser. Wichtig: Dort muss das Konto "
                  "angemeldet sein, das du hinzufügen willst. Ist noch das andere "
                  "drin, erst auf claude.ai abmelden – oder den Link unten in ein "
                  "privates Fenster kopieren und den Code hier einfügen "
                  "(Strg+Umschalt+V).")), False, False, 0)
        t = Vte.Terminal()
        t.set_font(Pango.FontDescription(self.schrift))
        t.connect("key-press-event", lambda _t, ev: (
            ev.state & Gdk.ModifierType.CONTROL_MASK and
            ev.state & Gdk.ModifierType.SHIFT_MASK and
            {Gdk.KEY_v: lambda: (t.paste_clipboard(), True)[1],
             Gdk.KEY_c: lambda: (t.copy_clipboard_format(Vte.Format.TEXT), True)[1]}
            .get(Gdk.keyval_to_lower(ev.keyval), lambda: False)()) or False)
        box.pack_start(t, True, True, 0)
        d.add(box)
        prozess = {"pid": None, "zu": False}

        def zu(*_):
            prozess["zu"] = True
            self.login_fenster = None
            if prozess["pid"]:
                try:
                    os.kill(prozess["pid"], signal.SIGTERM)
                except ProcessLookupError:
                    pass
            konten.login_aufraeumen()
            return False

        def fertig(_t, _code):
            prozess["pid"] = None
            if prozess["zu"]:
                konten.login_aufraeumen()
                return
            try:
                uuid_neu, neu = konten.login_uebernehmen()
            except (OSError, konten.KontoFehler) as e:
                t.feed(tr("\r\n{0} Fenster schließen und nochmal versuchen.\r\n", e).encode())
                return
            d.destroy()
            self.login_fenster = None
            k = next(k for k in konten.liste() if k["uuid"] == uuid_neu)
            if uuid_neu == konten.aktiv():
                self.melde(tr("Das war nochmal das aktive Konto ({0}). Für das zweite im "
                              "Browser erst das Konto wechseln.", k['name']), tr("Nochmal"),
                           self.login_neu, warnung=True)
            else:
                self.melde(tr("Login „{0}“ ist gespeichert.", k['name'])
                           if neu else tr("Login „{0}“ ist erneuert.", k['name']),
                           tr("Jetzt dahin wechseln"), lambda: self.wechsle_konto(k))

        def da(_t, pid, fehler):
            if fehler:
                t.feed(fehler.message.encode())
            else:
                prozess["pid"] = pid
        d.connect("delete-event", zu)
        t.connect("child-exited", fertig)
        env = [f"{k}={v}" for k, v in os.environ.items()
               if not k.startswith("CLAUDE") and k != "TERM"]
        env += ["TERM=xterm-256color", f"CLAUDE_CONFIG_DIR={ordner}"]
        t.spawn_async(Vte.PtyFlags.DEFAULT, HOME, [CLAUDE, "auth", "login", "--claudeai"],
                      env, GLib.SpawnFlags.DEFAULT, None, None, -1, None, da)
        d.show_all()
        t.grab_focus()

    # ---------- Makros ----------
    def hole_neue_makros(self):
        try:
            dateien = sorted(n for n in os.listdir(NEUE_MAKROS) if n.endswith(".json"))
        except OSError:
            return
        namen = []
        for n in dateien:
            pfad = os.path.join(NEUE_MAKROS, n)
            try:
                neue = konten.lies(pfad)
                for m in neue:
                    if not (m["name"] and m["text"] and all(
                            x["text"] for x in m.get("schritte", []))):
                        raise ValueError(tr("Name oder Bitte fehlt"))
            except (OSError, ValueError, KeyError, TypeError) as e:
                self.melde(tr("Makro-Datei {0} ist nicht lesbar: {1}", n, e), warnung=True)
                os.replace(pfad, pfad + ".fehler")
                continue
            for m in neue:
                alt = next((x for x in self.makros if x["name"] == m["name"]), None)
                if alt:
                    alt.clear()
                    alt.update(m)
                else:
                    self.makros.append(m)
                namen.append(m["name"])
            self.merke()
            os.unlink(pfad)
        if namen:
            self.melde(tr("Neu im Makro-Menü: ") + ", ".join(namen))

    def fuelle_makros(self, box, pop):
        self.zeige_makros(box, pop)
        self.zeige_ausloeser(box, pop)
        self.zeige_laeufe(box, pop)
        self.zeige_limit(box, pop)

    def zeige_makros(self, box, pop):
        for m in self.makros:
            z = Gtk.Box()
            self.zeilenknopf(z, "▶ " + m["name"],
                             lambda _b, m=m: (pop.popdown(), self.makro_jetzt(m)),
                             tr("Kette, {0} Schritte", len(m['schritte'])) if m.get("schritte")
                             else " ".join(m["text"].split())[:60])
            self.iconknopf(z, "alarm-symbolic", tr("Planen"),
                           lambda _b, m=m: (pop.popdown(), self.makro_dialog(m, True)))
            self.iconknopf(z, "document-edit-symbolic", tr("Bearbeiten"),
                           lambda _b, m=m: (
                               pop.popdown(), self.kette_dialog(m) if m.get("schritte")
                               else self.makro_dialog(m)))
            self.iconknopf(z, "user-trash-symbolic", tr("Löschen"), lambda _b, m=m: (
                self.makros.remove(m), self.merke(), pop.neu()))
            box.pack_start(z, False, False, 0)
        self.zeilenknopf(box, tr("➕ Neues Makro …"),
                         lambda *_: (pop.popdown(), self.makro_dialog()),
                         tr("z. B. „in 30 Minuten: mach weiter“"))
        self.zeilenknopf(box, tr("🔗 Neue Makrokette …"),
                         lambda *_: (pop.popdown(), self.kette_dialog()),
                         tr("Mehrere Bitten nacheinander, für Workflows"))
        if self.zeitplan:
            box.pack_start(Gtk.Separator(), False, False, 4)
            box.pack_start(label(tr("Geplant"), "titel"), False, False, 0)
        for p in sorted(self.zeitplan, key=lambda p: p["faellig"]):
            z = Gtk.Box(spacing=6)
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            zeit = wann(p["faellig"]) if p["faellig"] - time.time() < 0 else (
                dt.datetime.fromtimestamp(p["faellig"]).strftime(tr("%H:%M Uhr"))
                + tr(" (in {0})", dauer(p['faellig'] - time.time())))
            if p.get("verpasst"):
                zeit = tr("VERPASST, ") + zeit
            if p.get("alle"):
                zeit += tr(", alle {0} Min", p['alle'])
            v.pack_start(label(p["name"]), False, False, 0)
            v.pack_start(label(f"{zeit} → {tr(p['titel'])}", "klein"), False, False, 0)
            z.pack_start(v, True, True, 0)
            self.iconknopf(z, "media-playback-start-symbolic", tr("Jetzt gleich ausführen"),
                           lambda _b, p=p: (p.update(faellig=time.time()),
                                            p.pop("verpasst", None), self.merke(),
                                            pop.popdown()))
            self.iconknopf(z, "window-close-symbolic", tr("Abbrechen"), lambda _b, p=p: (
                p in self.zeitplan and self.zeitplan.remove(p), self.merke(), pop.neu()))
            box.pack_start(z, False, False, 0)

    def zeige_ausloeser(self, box, pop):
        if self.ausloeser:
            box.pack_start(Gtk.Separator(), False, False, 4)
            box.pack_start(label(tr("Wenn fertig"), "titel"), False, False, 0)
        for a in self.ausloeser:
            z = Gtk.Box(spacing=6)
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            v.pack_start(label(tr("{0}  (noch {1}×)", a['name'], a['mal'])), False, False, 0)
            v.pack_start(label(tr("{0} fertig → {1}",
                                  tr(a['quelle_titel'])[:32], tr(a['titel'])[:32]),
                               "klein"), False, False, 0)
            z.pack_start(v, True, True, 0)
            self.iconknopf(z, "window-close-symbolic", tr("Abbrechen"), lambda _b, a=a: (
                a in self.ausloeser and self.ausloeser.remove(a), self.merke(), pop.neu()))
            box.pack_start(z, False, False, 0)

    # ---------- Ketten ----------
    def lauf_von(self, t, aktiv=True):
        return next((l for l in self.laeufe if (l["id"] in t.plan_ids
                     or (l["sid"] and l["sid"] == t.sid))
                     and not (aktiv and l.get("pause"))), None)

    def lauf_tab(self, l):
        return next((t for t in self.tabs() if l["id"] in t.plan_ids
                     or (l["sid"] and t.sid == l["sid"])), None)

    def starte_lauf(self, p, t):
        l = {"id": uuid.uuid4().hex, "name": p["name"], "schritte": p["schritte"],
             "nr": 0, "phase": "senden", "seit": time.time(), "lief": False,
             "sid": t.sid, "cwd": t.cwd, "titel": t.titel}
        self.laeufe.append(l)
        t.plan_ids.add(l["id"])
        self.merke()

    def lauf_anhalten(self, t, grund):
        l = self.lauf_von(t)
        if l and l["phase"] == "läuft" and not l.get("fertig"):
            self.pause(l, t, grund)

    def pause(self, l, t, grund):
        l["pause"] = grund
        self.merke()
        if t:
            self.waechter(t, "frage", tr("Kette „{0}“ angehalten: {1}", l['name'], tr(grund)))

    def lauf_weiter(self, l, naechster=False):
        """Angehaltene Kette fortsetzen; naechster: Schritt überspringen."""
        l.pop("pause", None)
        if naechster:
            self.lauf_naechster(l, self.lauf_tab(l))
        elif l["phase"] == "läuft" and not l.get("fertig"):
            l.update(phase="senden", fortsetzen=True)
        self.merke()

    def lauf_naechster(self, l, t):
        l["nr"] += 1
        l.update(phase="senden", lief=False)
        stopp = l.pop("stopp", None)
        for k in ("fortsetzen", "fertig", "ab"):
            l.pop(k, None)
        if l["nr"] >= len(l["schritte"]):
            self.laeufe.remove(l)
            if t:
                t.plan_ids.discard(l["id"])
                self.waechter(t, "fertig", tr("Kette „{0}“ ist fertig", l['name']))
                self.loese_aus(t)
        elif l["schritte"][l["nr"]].get("neu"):
            if t:
                t.plan_ids.discard(l["id"])
            l["sid"] = None
        if stopp and l in self.laeufe:
            l["pause"] = "von dir angehalten"
        self.merke()

    def lauf_wartezeit(self, l):
        """Sekunden bis zum nächsten zeitversetzten Schritt, sonst None."""
        if l["phase"] == "senden":
            rest = l.get("ab", 0) - time.time()
            return rest if rest > 0 else None
        n = l["schritte"][l["nr"] + 1] if l["nr"] + 1 < len(l["schritte"]) else {}
        if n.get("wann") == "start":
            return max(l["start"] + n["min"] * MINUTE - time.time(), 0)
        return None

    def takt_lauf(self, l):
        if l.get("pause"):
            return
        schritt = l["schritte"][l["nr"]]
        t = self.lauf_tab(l)
        if l["phase"] == "senden":
            if time.time() < l.get("ab", 0):
                return
            if not t:
                if l["sid"] and any(d["sessionId"] == l["sid"]
                                    for d in sitzungen.laufende().values()):
                    self.pause(l, None, "Session ist außerhalb vom Cockpit offen")
                    return
                t = self.neuer_tab(l["cwd"], l["sid"], l["titel"] if l["sid"] else None)
                if not t:
                    return
                t.plan_ids.add(l["id"])
            # zeitversetzt heißt auch: in eine arbeitende Session hinein, Claude
            # reiht die Nachricht dann selbst ein
            mitten_rein = (schritt.get("wann") == "start" and t.pid
                           and t.status == "busy" and time.time() > t.sende_bis)
            if (t.kann_empfangen() or mitten_rein) and not t.im_limit():
                weiter = l.pop("fortsetzen", None)
                t.sende(tr(WEITER) if weiter else schritt["text"])
                l.update(phase="läuft", seit=time.time(), lief=False)
                if not weiter or "start" not in l:
                    l["start"] = l["seit"]
                self.merke()
            return
        rest = self.lauf_wartezeit(l)
        if rest == 0 and not (t and (t.limit or t.fertig_ab or t.status in (
                "waiting", "start") or time.time() < t.sende_bis)):
            self.lauf_naechster(l, t)
            return
        if l.get("fertig"):
            return      # Schritt ist durch, es fehlt nur noch die Uhrzeit
        if not t:
            self.pause(l, None, "Tab wurde geschlossen")
            return
        if t.status in ("busy", "waiting", "shell"):
            l["lief"] = True
            return
        # erst nach abgeschlossen(), dort fallen Limit, Fehler und Esc auf
        if t.limit or t.fertig_ab or not t.kann_empfangen() \
                or time.time() - t.bereit_seit < 2.5:
            return
        seit = time.time() - l["seit"]
        if not l["lief"] and t.stempel > l["seit"] + 0.5:
            # so kurz gearbeitet, dass wir es zwischen zwei Blicken verpasst haben
            l["lief"] = True
            e = sitzungen.ende(t.sid)
            if e:
                t.abgeschlossen()
                return
        if l["lief"] or (schritt["text"].startswith("/") and seit > 6):
            if rest is not None:
                l["fertig"] = True
                self.merke()
                return
            self.lauf_naechster(l, t)
            if l in self.laeufe and l["schritte"][l["nr"]].get("wann") == "pause":
                l["ab"] = time.time() + l["schritte"][l["nr"]]["min"] * MINUTE
                self.merke()
        elif seit > 60:
            self.pause(l, t, "Bitte kam nicht an")

    def zeige_laeufe(self, box, pop):
        if self.laeufe:
            box.pack_start(Gtk.Separator(), False, False, 4)
            box.pack_start(label(tr("Laufende Ketten"), "titel"), False, False, 0)
        for l in self.laeufe:
            z = Gtk.Box(spacing=6)
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            v.pack_start(label(tr("{0}  (Schritt {1} von {2})",
                                  l['name'], l['nr'] + 1, len(l['schritte']))), False, False, 0)
            rest = self.lauf_wartezeit(l)
            t = self.lauf_tab(l)
            hinten = bool(t and t.status == "shell" and l["phase"] == "läuft")
            v.pack_start(label((tr("ANGEHALTEN: ") + tr(l["pause"]))[:60] if l.get("pause")
                               else tr("hält nach diesem Schritt an") if l.get("stopp")
                               else tr("nächste Bitte in {0}", dauer(rest)) if rest
                               else tr("wartet auf eine Hintergrundaufgabe") if hinten
                               else " ".join(l["schritte"][l["nr"]]["text"].split())[:50],
                               "klein"), False, False, 0)
            z.pack_start(v, True, True, 0)
            if l.get("pause"):
                self.iconknopf(z, "media-playback-start-symbolic",
                               tr("Diesen Schritt weitermachen"),
                               lambda _b, l=l: (pop.popdown(), self.lauf_weiter(l)))
            if l.get("pause") or hinten:
                self.iconknopf(z, "media-skip-forward-symbolic",
                               tr("Schritt ist erledigt, nächster"),
                               lambda _b, l=l: (pop.popdown(), self.lauf_weiter(l, True)))
            if not l.get("pause"):
                self.iconknopf(z, "media-playback-pause-symbolic",
                               tr("Nach diesem Schritt anhalten"),
                               lambda _b, l=l: (l.update(stopp=True),
                                                self.merke(), pop.neu()))
            self.iconknopf(z, "window-close-symbolic", tr("Kette beenden"), lambda _b, l=l: (
                l in self.laeufe and self.laeufe.remove(l), self.merke(), pop.neu()))
            box.pack_start(z, False, False, 0)

    def kette_dialog(self, m=None):
        d = Gtk.Dialog(title=tr("Makrokette bearbeiten") if m else tr("Neue Makrokette"),
                       transient_for=self, modal=True)
        d.add_buttons(tr("Abbrechen"), Gtk.ResponseType.CANCEL, tr("Speichern"), 1,
                      tr("Speichern und hier starten"), 2)
        d.set_default_size(800, 600)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=14)
        d.get_content_area().pack_start(box, True, True, 0)
        name = Gtk.Entry(text=m["name"] if m else "", placeholder_text=tr("Name der Kette"))
        box.pack_start(name, False, False, 0)
        box.pack_start(label(tr("„nach dem Start“ wartet nicht auf den vorigen Schritt: In "
                                "einer "
                             "neuen Session laufen dann beide gleichzeitig. Eine neue "
                             "Session kennt den Verlauf davor nicht."), "klein",
                             wrap=True), False, False, 0)
        liste = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.add(liste)
        box.pack_start(sw, True, True, 0)

        def nummern():
            for i, z in enumerate(liste.get_children()):
                z.nr.set_text(f"{i + 1}.")
                z.wo.set_visible(i > 0)
                z.wann.set_visible(i > 0)
                z.zeit.set_visible(i > 0 and z.wann.get_active_id() != "fertig")

        def schieben(z, um):
            i = liste.get_children().index(z) + um
            if 0 <= i < len(liste.get_children()):
                liste.reorder_child(z, i)
                nummern()

        def schritt(s=None):
            z = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            oben = Gtk.Box(spacing=6)
            z.nr = label("", "titel")
            z.wo = Gtk.ComboBoxText()
            z.wo.append("gleich", tr("in derselben Session"))
            z.wo.append("neu", tr("in einer neuen Session"))
            z.wo.set_active_id("neu" if s and s.get("neu") else "gleich")
            oben.pack_start(z.nr, False, False, 0)
            oben.pack_start(z.wo, False, False, 0)
            z.zeit = Gtk.SpinButton.new_with_range(1, 1440, 1)
            z.zeit.set_value(s.get("min", 5) if s else 5)
            z.wann = Gtk.ComboBoxText()
            for i, txt in (("fertig", tr("wenn der vorige fertig ist")),
                           ("pause", tr("Min nachdem der vorige fertig ist")),
                           ("start", tr("Min nach dem Start des vorigen"))):
                z.wann.append(i, txt)
            z.wann.set_active_id(s.get("wann", "fertig") if s else "fertig")
            z.wann.connect("changed", lambda *_: nummern())
            oben.pack_start(z.zeit, False, False, 0)
            oben.pack_start(z.wann, False, False, 0)
            knoepfe = Gtk.Box()
            self.iconknopf(knoepfe, "go-up-symbolic", tr("Nach oben"),
                           lambda *_: schieben(z, -1))
            self.iconknopf(knoepfe, "go-down-symbolic", tr("Nach unten"),
                           lambda *_: schieben(z, 1))
            self.iconknopf(knoepfe, "user-trash-symbolic", tr("Schritt löschen"),
                           lambda *_: (liste.remove(z), nummern()))
            oben.pack_end(knoepfe, False, False, 0)
            z.tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False,
                                left_margin=6, right_margin=6, top_margin=6)
            z.tv.get_buffer().set_text(s["text"] if s else "")
            f = Gtk.ScrolledWindow(shadow_type=Gtk.ShadowType.IN)
            f.set_size_request(-1, 70)
            f.add(z.tv)
            z.pack_start(oben, False, False, 0)
            z.pack_start(f, False, False, 0)
            liste.pack_start(z, False, False, 0)
            z.show_all()
            nummern()
            return z
        neu = Gtk.Button(label=tr("➕ Schritt"))
        neu.connect("clicked", lambda *_: schritt().tv.grab_focus())
        box.pack_start(neu, False, False, 0)
        d.show_all()
        for s in (m["schritte"] if m else (None, None)):
            schritt(s)
        while True:
            a = d.run()
            if a not in (1, 2):
                break
            schritte = []
            for z in liste.get_children():
                b = z.tv.get_buffer()
                text = b.get_text(*b.get_bounds(), False).strip()
                if text:
                    x = {"text": text, "neu": bool(schritte)
                         and z.wo.get_active_id() == "neu"}
                    if schritte and z.wann.get_active_id() != "fertig":
                        x.update(wann=z.wann.get_active_id(),
                                 min=z.zeit.get_value_as_int())
                    schritte.append(x)
            if not schritte:
                continue
            k = {"name": name.get_text().strip() or tr("Kette {0}", len(self.makros) + 1),
                 "text": schritte[0]["text"], "schritte": schritte}
            if m:
                m.update(k)
            else:
                self.makros.append(k)
            self.merke()
            if a == 2:
                self.makro_jetzt(k)
            break
        d.destroy()
        self.fokus()

    # ---------- Limit ----------
    def zeige_limit(self, box, pop):
        box.pack_start(Gtk.Separator(), False, False, 4)
        c = Gtk.CheckButton(label=tr("Nach einem Limit automatisch weitermachen"),
                            active=self.auto_weiter)
        c.connect("toggled", lambda c: (setattr(self, "auto_weiter", c.get_active()),
                                        self.merke()))
        box.pack_start(c, False, False, 0)
        for t in self.tabs():
            if t.limit:
                z = Gtk.Box(spacing=6)
                uhr = dt.datetime.fromtimestamp(t.limit["reset"]).strftime("%H:%M")
                z.pack_start(label(tr("⏳ {0}: Limit bis {1}", t.titel[:34], uhr), "klein"),
                             True, True, 0)
                self.iconknopf(z, "window-close-symbolic", tr("Hier nicht weitermachen"),
                               lambda _b, t=t: (setattr(t, "limit", None), self.merke(),
                                                pop.neu()))
                box.pack_start(z, False, False, 0)

    def takt_limit(self, t):
        """Limit wieder frei und Claude macht nicht von selbst weiter: anstupsen."""
        if not t.limit or not self.auto_weiter or t.limit["konto"] != self.konto \
                or time.time() < t.limit["ab"] or not t.kann_empfangen():
            return
        e = sitzungen.ende(t.sid)
        t.limit = None
        if e and e["art"] == "limit":
            t.sende(tr(WEITER))
            self.melde(tr("Limit ist wieder da: „{0}“ macht weiter.", t.titel))
        self.merke()

    def sid_neu(self, t, alt):
        """Nach /clear o. ä. hat der Tab eine neue Session-ID: Pläne mitziehen."""
        if t.leiste and t.sid:
            self.leisten.setdefault(t.sid, t.leiste)
        for p in self.zeitplan + self.ausloeser + self.laeufe:
            if p["id"] in t.plan_ids or (alt and p["sid"] == alt):
                p["sid"] = t.sid
                t.plan_ids.add(p["id"])
            if p["id"] in t.quelle_ids or (alt and p.get("quelle") == alt):
                p["quelle"] = t.sid
                t.quelle_ids.add(p["id"])

    def neuer_ausloeser(self, m, quelle, ziel, mal):
        """quelle=None: irgendein Tab, ziel=None: neue Session."""
        a = {"id": uuid.uuid4().hex, "name": m["name"], "text": m["text"], "mal": mal,
             "schritte": [dict(x) for x in m.get("schritte") or []],
             "egal": quelle is None, "quelle": quelle.sid if quelle else None,
             "quelle_titel": quelle.titel if quelle else "irgendein Tab",
             "neu": ziel is None, "sid": ziel.sid if ziel else None,
             "cwd": ziel.cwd if ziel else STANDARD_ORDNER,
             "titel": ziel.titel if ziel else "neue Session"}
        self.ausloeser.append(a)
        if quelle:
            quelle.quelle_ids.add(a["id"])
        if ziel:
            ziel.plan_ids.add(a["id"])
        self.merke()

    def loese_aus(self, t):
        """Tab t ist gerade fertig geworden."""
        if t.zentrale:
            return
        for a in list(self.ausloeser):
            ist_ziel = a["id"] in t.plan_ids or (a["sid"] and a["sid"] == t.sid)
            if a["egal"]:
                # das Ziel selbst zählt nicht, sonst stößt es sich selbst an; auch
                # nicht die Sessions, die dieser Auslöser aufgemacht hat
                if ist_ziel or a["id"] in t.quelle_ids:
                    continue
            elif not (a["id"] in t.quelle_ids
                      or (a["quelle"] and a["quelle"] == t.sid)):
                continue
            a["mal"] -= 1
            if a["mal"] <= 0:
                self.ausloeser.remove(a)
            ziel = None if a["neu"] else next(
                (x for x in self.tabs() if a["id"] in x.plan_ids
                 or (a["sid"] and x.sid == a["sid"])), None)
            self.plane(a, time.time(), 0, ziel)
            if not ziel and not a["neu"]:   # Ziel-Tab ist zu: wird wieder geöffnet
                self.zeitplan[-1].update(sid=a["sid"], cwd=a["cwd"], titel=a["titel"])
            if a["neu"]:
                self.zeitplan[-1]["von"] = a["id"]
            self.merke()

    def makro_jetzt(self, m):
        t = self.tab()
        self.plane(m, time.time(), 0, None if t and t.zentrale else t)

    def plane(self, m, faellig, alle, tab):
        """tab=None heißt: neue Session aufmachen."""
        self.zeitplan.append({
            "id": uuid.uuid4().hex, "name": m["name"], "text": m["text"],
            "schritte": [dict(x) for x in m.get("schritte") or []],
            "faellig": faellig, "alle": alle, "sid": tab.sid if tab else None,
            "cwd": tab.cwd if tab else STANDARD_ORDNER,
            "titel": tab.titel if tab else "neue Session"})
        if tab:
            tab.plan_ids = tab.plan_ids | {self.zeitplan[-1]["id"]}
        self.merke()

    def makro_dialog(self, m=None, planen=False):
        d = Gtk.Dialog(title=tr("Makro planen") if planen else
                       tr("Makro bearbeiten") if m else tr("Neues Makro"),
                       transient_for=self, modal=True)
        d.add_buttons(tr("Abbrechen"), Gtk.ResponseType.CANCEL, "OK", Gtk.ResponseType.OK)
        g = Gtk.Grid(row_spacing=10, column_spacing=10, margin=14)
        d.get_content_area().add(g)
        kette = m.get("schritte") if m else None
        name = Gtk.Entry(text=m["name"] if m else "", hexpand=True,
                         placeholder_text=tr("Name (darf leer bleiben)"))
        tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False,
                          left_margin=6, right_margin=6, top_margin=6)
        tv.get_buffer().set_text(m["text"] if m else "")
        sw = Gtk.ScrolledWindow(shadow_type=Gtk.ShadowType.IN)
        sw.set_size_request(440, 110)
        sw.add(tv)
        was = Gtk.ComboBoxText()
        for i, t in (("nur", tr("nur speichern")), ("jetzt", tr("sofort")),
                     ("in", tr("in … Minuten")), ("um", tr("um Uhrzeit")),
                     ("alle", tr("immer wieder, alle … Minuten")),
                     ("fertig", tr("wenn eine Session fertig ist"))):
            was.append(i, t)
        mins = Gtk.SpinButton.new_with_range(1, 10080, 5)
        mins.set_value(30)
        gleich = dt.datetime.now() + dt.timedelta(hours=1)
        std = Gtk.SpinButton.new_with_range(0, 23, 1)
        std.set_value(gleich.hour)
        mi = Gtk.SpinButton.new_with_range(0, 59, 5)
        mi.set_value(gleich.minute)
        zeit = Gtk.Box(spacing=6)
        for w in (was, mins, std, mi):
            zeit.pack_start(w, False, False, 0)
        ziel = Gtk.ComboBoxText()
        tabs = [t for t in self.tabs() if not t.zentrale]
        for i, t in enumerate(tabs):
            ziel.append(str(i), t.titel[:50])
        ziel.append("neu", tr("neue Session"))
        ziel.set_active_id(str(tabs.index(self.tab())) if self.tab() in tabs
                           else "0" if tabs else "neu")
        quelle = Gtk.ComboBoxText()
        for i, t in enumerate(tabs):
            quelle.append(str(i), t.titel[:50])
        quelle.append("egal", tr("irgendein Tab (außer dem Ziel)"))
        quelle.set_active_id(ziel.get_active_id() if tabs else "egal")
        mal = Gtk.SpinButton.new_with_range(1, 99, 1)
        malbox = Gtk.Box(spacing=6)
        malbox.pack_start(mal, False, False, 0)
        malbox.pack_start(label(tr("× auslösen, dann ist Schluss")), False, False, 0)
        lq, lm = label(tr("Fertig ist")), label(tr("Wie oft"))
        behalten = Gtk.CheckButton(label=tr("Makro speichern (als Knopf in der Liste)"),
                                   active=True)

        def passe_an(*_):
            a = was.get_active_id()
            mins.set_visible(a in ("in", "alle"))
            std.set_visible(a == "um")
            mi.set_visible(a == "um")
            for w in (quelle, lq, malbox, lm):
                w.set_visible(a == "fertig")
            lz.set_text(tr("Dann an") if a == "fertig" else tr("Wo"))
            for w in (ziel, lz):
                w.set_visible(a != "nur")
            behalten.set_visible(a != "nur" and not m)
        lz = label(tr("Wo"))
        for i, (l, w) in enumerate(((label("Name"), name), (label(tr("Bitte")), sw),
                                    (label(tr("Wann")), zeit), (lq, quelle),
                                    (lz, ziel), (lm, malbox),
                                    (label(""), behalten))):
            g.attach(l, 0, i, 1, 1)
            g.attach(w, 1, i, 1, 1)
        d.show_all()
        if kette:
            sw.hide()
            g.get_child_at(0, 1).set_text(tr("Kette"))
        was.connect("changed", passe_an)
        was.set_active_id("nur" if m and not planen else "in")
        tv.grab_focus()
        while d.run() == Gtk.ResponseType.OK:
            b = tv.get_buffer()
            text = b.get_text(*b.get_bounds(), False).strip()
            if not text:
                tv.grab_focus()
                continue
            neu = {"name": name.get_text().strip() or " ".join(text.split())[:30],
                   "text": text}
            if kette:
                neu["schritte"] = kette
            a = was.get_active_id()
            if m:
                m.update(neu)
            elif a == "nur" or behalten.get_active():
                self.makros.append(neu)
            if a == "fertig":
                q, i = quelle.get_active_id(), ziel.get_active_id()
                self.neuer_ausloeser(neu, None if q == "egal" else tabs[int(q)],
                                     None if i == "neu" else tabs[int(i)],
                                     mal.get_value_as_int())
                self.melde(tr("„{0}“ startet, sobald fertig ist: ", neu['name'])
                           + tr(self.ausloeser[-1]["quelle_titel"]))
            elif a != "nur":
                jetzt, alle = time.time(), 0
                if a in ("in", "alle"):
                    faellig = jetzt + mins.get_value_as_int() * 60
                    alle = mins.get_value_as_int() if a == "alle" else 0
                elif a == "um":
                    t = dt.datetime.now().replace(
                        hour=std.get_value_as_int(), minute=mi.get_value_as_int(),
                        second=0, microsecond=0)
                    if t.timestamp() <= jetzt:
                        t += dt.timedelta(days=1)
                    faellig = t.timestamp()
                else:
                    faellig = jetzt
                i = ziel.get_active_id()
                self.plane(neu, faellig, alle, None if i == "neu" else tabs[int(i)])
                if a != "jetzt":
                    self.melde(tr("„{0}“ startet um ", neu['name'])
                               + dt.datetime.fromtimestamp(faellig).strftime("%H:%M")
                               + tr(" Uhr – das Cockpit muss dafür offen sein."))
            self.merke()
            break
        d.destroy()
        self.fokus()

    def fuehre_aus(self, p):
        """True, wenn abgeschickt; False = Session ist noch nicht so weit."""
        t = next((t for t in self.tabs() if p["id"] in t.plan_ids
                  or (p["sid"] and t.sid == p["sid"])), None)
        if not t:
            if p["sid"] and any(d["sessionId"] == p["sid"]
                                for d in sitzungen.laufende().values()):
                p["wartet"] = "Session ist außerhalb vom Cockpit offen"
                return False
            t = self.neuer_tab(p["cwd"], p["sid"], p["titel"] if p["sid"] else None)
            if not t:
                return False
            t.plan_ids = {p["id"]}
            if p.get("von"):
                t.quelle_ids = {p["von"]}
        if not t.kann_empfangen():
            p["wartet"] = (tr("Session wartet auf deine Antwort") if t.status == "waiting"
                           else tr("wartet, bis die Session fertig ist"))
            return False
        if t.im_limit():
            p["wartet"] = tr("wartet, bis das Limit wieder frei ist")
            return False
        if self.lauf_von(t):
            p["wartet"] = tr("wartet, bis die Kette dort durch ist")
            return False
        if p.get("schritte"):
            self.starte_lauf(p, t)
            return True
        t.sende(p["text"])
        return True

    # ---------- Zentrale ----------
    def zentrale_an(self):
        return bool(self.z.get("zentrale", ZENTRALE))

    def stelle_zentrale_her(self):
        if self.beendet or not self.zentrale_an() or any(t.zentrale for t in self.tabs()):
            return
        z = Tab(self, STANDARD_ORDNER, titel=tr("Zentrale"), modell="sonnet", zentrale=True)
        self.nb.insert_page(z, z.kopf, 0)
        z.set_visible(not self.z.get("zentrale_versteckt"))
        z.starte()

    def verstecke_zentrale(self, weg):
        """Nur die Anzeige: die Zentrale läuft weiter und bleibt vom Handy erreichbar."""
        self.z["zentrale_versteckt"] = weg
        for t in self.tabs():
            if t.zentrale:
                if weg and t is self.tab():
                    andere = [x for x in self.tabs() if x is not t and x.get_visible()]
                    self.nb.set_current_page(self.nb.page_num((andere or [self.plus])[0]))
                t.set_visible(not weg)
                if not weg:
                    self.waehle_tab(t)
        self.merke()
        self.fokus()

    def zeige_protokoll(self):
        os.makedirs(protokoll.ORDNER, mode=0o700, exist_ok=True)
        try:
            Gtk.show_uri_on_window(self, Gio.File.new_for_path(
                protokoll.ORDNER).get_uri(), Gdk.CURRENT_TIME)
        except GLib.Error as e:
            self.melde(tr("Ließ sich nicht öffnen: {0}", e.message), warnung=True)

    def schalte_zentrale(self, an):
        if self.wechsel:
            self.melde(tr("Kontowechsel läuft gerade – gleich nochmal."))
            return False
        self.z["zentrale"] = an
        self.merke()
        if an:
            self.stelle_zentrale_her()
        else:
            for t in [t for t in self.tabs() if t.zentrale]:
                self.tab_schliessen(t)
        return True

    def fuelle_zentrale(self, box, pop):
        h = Gtk.Box(spacing=20)
        h.pack_start(label(tr("Zentrale fürs Handy"), "titel"), True, True, 0)
        s = Gtk.Switch(active=self.zentrale_an(), valign=Gtk.Align.CENTER)
        # True = Schalter bleibt, wo er war
        s.connect("state-set", lambda _s, an: an != self.zentrale_an()
                  and not self.schalte_zentrale(an))
        h.pack_start(s, False, False, 0)
        box.pack_start(h, False, False, 2)
        box.pack_start(label(
            tr("Fester erster Tab, den du in der Claude-App unter „Code“ findest. Von dort "
            "öffnest, steuerst und schließt du Sessions auf diesem PC. Beginnt bei jedem "
            "Start frisch.\n\nWer in dein Claude-Konto kommt, kann damit auch deinen PC "
            "bedienen."), "klein", wrap=True, max_width_chars=46), False, False, 2)
        if self.zentrale_an():
            weg = bool(self.z.get("zentrale_versteckt"))
            self.zeilenknopf(box, tr("Tab wieder anzeigen") if weg else tr("Tab verstecken"),
                             lambda *_: (pop.popdown(), self.verstecke_zentrale(not weg)),
                             tr("Die Zentrale läuft weiter, auch wenn man sie nicht sieht."))
        self.zeilenknopf(box, tr("Protokoll öffnen"),
                         lambda *_: (pop.popdown(), self.zeige_protokoll()),
                         tr("Alte Zentrale-Sessions landen dort als Text und werden "
                         "dann gelöscht."))

    # ---------- Fernsteuerung (steuern.py) ----------
    def lies_befehle(self):
        ein = os.path.join(STEUERUNG, "ein")
        try:
            namen = sorted(n for n in os.listdir(ein) if n.endswith(".json"))
        except OSError:
            return
        for n in namen:
            pfad = os.path.join(ein, n)
            try:
                alt = time.time() - os.stat(pfad).st_mtime > 30
                b = konten.lies(pfad)
                os.unlink(pfad)
                if alt:         # Absender wartet längst nicht mehr
                    continue
                if not self.zentrale_an():
                    raise ValueError(tr("Die Zentrale ist im Cockpit ausgeschaltet."))
                antwort = {"ok": True, "text": self.befehl(b)}
            except ValueError as e:
                antwort = {"ok": False, "text": str(e)}
            except (OSError, KeyError, TypeError, AttributeError) as e:
                antwort = {"ok": False, "text": f"{e.__class__.__name__}: {e}"}
            try:
                konten.schreibe(os.path.join(STEUERUNG, "aus", n), antwort)
            except OSError:
                pass

    def finde_tab(self, wort):
        """Tab nach Nummer oder Namensteil."""
        tabs = [t for t in self.tabs() if not t.zentrale]
        if wort.isdigit() and 1 <= int(wort) <= len(tabs):
            return tabs[int(wort) - 1]
        treffer = [t for t in tabs if wort.lower() in t.titel.lower()
                   or (len(wort) >= 6 and (t.sid or "").startswith(wort))]
        if len(treffer) != 1:
            raise ValueError((tr("Mehrere Tabs passen: ") if treffer else tr("Kein Tab passt: "))
                             + (", ".join(t.titel for t in treffer) or wort))
        return treffer[0]

    def befehl(self, b):
        """Führt einen Befehl aus und gibt Text zurück. Darf nie einen Dialog öffnen,
        am PC sitzt vielleicht niemand."""
        a = b["befehl"]
        if a == "liste":
            return self.befehl_liste()
        if a in ("verlauf", "spaeter"):
            return self.befehl_suche(b.get("suche") or "", a == "spaeter")
        if a == "neu":
            ordner = os.path.realpath(os.path.expanduser(b.get("ordner") or STANDARD_ORDNER))
            if not os.path.isdir(ordner):
                raise ValueError(tr("Ordner gibt es nicht: {0}", ordner))
            name = " ".join((b.get("name") or "").split())[:60] or (
                "Session " + dt.datetime.now().strftime("%H:%M"))
            t = self.neuer_tab(ordner, None, name, modell_lesen(b.get("modell")) or None,
                               fern=name, vorn=False)
            if not t:
                raise ValueError(tr("Gerade läuft ein Kontowechsel, bitte gleich nochmal."))
            if b.get("auftrag"):
                self.plane({"name": tr("Auftrag"), "text": b["auftrag"]}, time.time(), 0, t)
            return tr("Session „{0}“ startet in {1}.", name, ordner)
        if a == "oeffne":
            return self.befehl_oeffne(b["session"])
        if a == "makro":
            m = [m for m in self.makros if b["makro"].lower() in m["name"].lower()]
            if len(m) != 1:
                raise ValueError(tr("Makros: ") + (", ".join(
                    x["name"] for x in m or self.makros) or tr("keine gespeichert")))
            t = self.finde_tab(b["tab"]) if b.get("tab") else None
            self.plane(m[0], time.time(), 0, t)
            return tr("„{0}“ startet in: {1}",
                      m[0]['name'], t.titel if t else tr('neue Session'))
        if a == "neustart":
            return self.befehl_neustart(b.get("trotzdem"))
        if a in ("notiz", "notizen"):
            return self.befehl_notiz(b)
        t = self.finde_tab(b["tab"])
        if a == "sende":
            self.plane({"name": tr("Vom Handy"), "text": b["text"]}, time.time(), 0, t)
            return tr("An „{0}“: ", t.titel) + (
                tr("wird gleich abgeschickt.") if t.kann_empfangen() and not t.im_limit()
                and not self.lauf_von(t)
                else tr("wird abgeschickt, sobald die Session bereit ist."))
        if a == "zeige":
            text = sitzungen.letzte_antwort(t.sid) or tr("(noch keine Antwort)")
            return (f"{t.titel} – {self.zustand(t)}\n\n"
                    + ("… " + text[-6000:] if len(text) > 6000 else text))
        if a == "stopp":
            if t.status != "busy":
                raise ValueError(tr("„{0}“ arbeitet gerade nicht.", t.titel))
            t.t.feed_child(b"\x1b")
            return tr("„{0}“ wurde unterbrochen (Esc).", t.titel)
        if a == "schliesse":
            if t.status in ("busy", "shell", "waiting") and not b.get("trotzdem"):
                raise ValueError(tr("„{0}“ ist nicht fertig ({1}). Nur mit --trotzdem, wenn "
                                    "der Nutzer das will.",
                                    t.titel, self.zustand(t)))
            t.status = "idle" if t.pid else t.status
            self.tab_schliessen(t)
            return tr("„{0}“ wird geschlossen, der Verlauf bleibt erhalten.", t.titel)
        if a == "merke":
            if not t.sid or not sitzungen.transkript(t.sid):
                raise ValueError(tr("Die Session ist noch leer."))
            p = self.spaeter_von(t.sid)
            if p:
                p.update(name=b.get("name") or p["name"], notiz=b.get("notiz") or p["notiz"])
                self.merke()
                self.zeige_spaeter()
            elif not self.merke_session({"id": t.sid, "cwd": t.cwd},
                                        b.get("name") or t.titel, b.get("notiz") or ""):
                raise ValueError(tr("Konnte die Session nicht merken."))
            return tr("Liegt unter „Für später“.")
        raise ValueError(tr("Unbekannter Befehl: {0}", a))

    def befehl_neustart(self, trotzdem):
        if self.neustart_ab:
            return tr("Der Neustart läuft schon.")
        if self.wechsel:
            raise ValueError(tr("Gerade läuft ein Kontowechsel, bitte gleich nochmal."))
        warnung = [tr("- „{0}“: {1}, wird unterbrochen", t.titel, self.zustand(t))
                   for t in self.tabs() if not t.zentrale
                   and (t.status in ("busy", "shell", "waiting") or not t.sid and t.pid
                        and t.status == "start")]
        warnung += [tr("- Kette „{0}“ hält an und muss danach am PC fortgesetzt werden",
                       l['name'])
                    for l in self.laeufe if not l.get("pause")]
        warnung += [tr("- Geplant „{0}“ ist gleich dran und würde verpasst", p['name'])
                    for p in self.zeitplan if not p.get("verpasst")
                    and p["faellig"] < time.time() + NEUSTART_PAUSE + 60]
        if warnung and not trotzdem:
            raise ValueError(tr("NICHT neu gestartet, es läuft noch "
                                "etwas:\n") + "\n".join(warnung)
                             + tr("\nMit --trotzdem geht es ohne Rücksicht darauf."))
        self.neustart_ab = time.time()
        GLib.timeout_add(500, self.neustart)
        return (tr("Das Cockpit beendet sich gleich und ist in etwa {0} wieder da. Alle Tabs "
                   "kommen "
                   "zurück; die Zentrale erscheint als neue Session.",
                   dauer(NEUSTART_PAUSE))
                + (tr("\nUnterbrochen:\n") + "\n".join(warnung) if warnung else ""))

    def neustart(self):
        """Wartet, bis die Zentrale ihre Antwort zu Ende geschrieben hat."""
        weg = time.time() - self.neustart_ab
        if self.beendet:
            return False
        if weg < 3 or self.wechsel or weg < 30 and any(
                t.zentrale and (t.status == "busy" or t.fertig_ab) for t in self.tabs()):
            return True
        try:
            subprocess.Popen(
                ["/bin/sh", "-c", NEUSTART, "sh", str(NEUSTART_PAUSE), str(os.getpid()),
                 sys.executable, os.path.realpath(__file__), *sys.argv[1:]],
                cwd=HOME, start_new_session=True, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            self.neustart_ab = None
            self.melde(tr("Neustart ging nicht: {0}", e), warnung=True)
            return False
        self.schluss()
        return False

    def zustand(self, t):
        if t.im_limit():
            return tr("Limit bis ") + dt.datetime.fromtimestamp(t.limit["reset"]).strftime("%H:%M")
        return tr(PUNKT.get(t.status, PUNKT["idle"])[1])

    def befehl_liste(self):
        z = ["Tabs:"]
        tabs = [t for t in self.tabs() if not t.zentrale]
        for i, t in enumerate(tabs, 1):
            l = self.lauf_von(t, aktiv=False)
            z.append(f"{i}. {t.titel} – {self.zustand(t)} – {t.cwd.replace(HOME, '~', 1)}"
                     + (tr(" – Kette „{0}“ Schritt {1}/{2}",
                           l['name'], l['nr'] + 1, len(l['schritte']))
                        + (tr(", ANGEHALTEN: {0}", tr(l['pause'])) if l.get("pause") else "")
                        if l else ""))
        for p in self.zeitplan:
            rest = p["faellig"] - time.time()
            z.append(tr("Geplant: {0} → {1}, ", p['name'], tr(p['titel'])) + (
                tr("verpasst") if p.get("verpasst") else f"in {dauer(rest)}" if rest > 0
                else tr(p.get("wartet", "gleich"))))
        z.append(tr("Makros: ") + (", ".join(m["name"] for m in self.makros) or tr("keine")))
        z.append(tr("Für später: {0}", len(self.spaeter)))
        return "\n".join(z)

    def befehl_suche(self, suche, nur_spaeter):
        if nur_spaeter:
            alle = [(p["sid"], p["name"], p["abgelegt"], p["notiz"]) for p in
                    sorted(self.spaeter, key=lambda p: -p["abgelegt"])]
        else:
            alle = [(s["id"], s["titel"], s["zeit"], s["letzter"][:100])
                    for s in self.gespeichert]
        w = suche.lower().split()
        treffer = [x for x in alle if all(y in f"{x[1]} {x[3]}".lower() for y in w)]
        return "\n".join(f"{i[:8]}  {n} ({wann(z)})" + (f"\n    {t}" if t else "")
                         for i, n, z, t in treffer[:20]) or tr("Nichts gefunden.")

    def befehl_oeffne(self, wort):
        alle = [("spaeter", p["sid"], p["name"], p) for p in self.spaeter]
        alle += [("verlauf", s["id"], s["titel"], s) for s in self.gespeichert
                 if not self.spaeter_von(s["id"])]
        treffer = [x for x in alle if len(wort) >= 6 and x[1].startswith(wort)] or [
            x for x in alle if wort.lower() in x[2].lower()]
        if len(treffer) != 1:
            raise ValueError(tr("Mehrere passen, bitte mit Kennung: ") + "; ".join(
                f"{x[1][:8]} {x[2]}" for x in treffer[:10]) if treffer
                else tr("Keine Session passt: {0}", wort))
        art, sid, name, s = treffer[0]
        if any(t.sid == sid for t in self.tabs()):
            return tr("„{0}“ ist schon offen.", name)
        if any(d["sessionId"] == sid for d in sitzungen.laufende().values()):
            raise ValueError(tr("„{0}“ läuft gerade in einem Fenster außerhalb vom Cockpit.",
                                name))
        if art == "spaeter" and not sitzungen.stelle_wieder_her(
                sid, s.get("projekt"), SPAETER):
            raise ValueError(tr("Von dieser Session gibt es weder Original noch Kopie."))
        if not self.neuer_tab(s["cwd"], sid, name, fern=name[:60], vorn=False):
            raise ValueError(tr("Gerade läuft ein Kontowechsel, bitte gleich nochmal."))
        return tr("„{0}“ wird geöffnet und erscheint gleich auf dem Handy.", name)

    # ---------- Takt ----------
    def takt(self):
        if self.beendet:
            return False
        self.lies_befehle()
        laufend = sitzungen.laufende()
        for t in self.tabs():
            t.aktualisiere(laufend)
        self.zeige_leiste()
        if not self.wechsel:
            for l in list(self.laeufe):
                self.takt_lauf(l)
            for t in self.tabs():
                self.takt_limit(t)
        if self.vorgemerkt and not self.wechsel and not any(
                t.status in ("busy", "shell", "waiting", "start") or t.fertig_ab
                for t in self.tabs()) and not any(
                p["faellig"] <= time.time() and not p.get("verpasst")
                and not p.get("wartet") for p in self.zeitplan) and not any(
                l["phase"] == "läuft" and not l.get("pause") and not l.get("fertig")
                and not getattr(self.lauf_tab(l), "limit", None) for l in self.laeufe):
            self.starte_wechsel(self.vorgemerkt)
        jetzt = time.time()
        if not self.wechsel:
            for p in list(self.zeitplan):
                if p["faellig"] > jetzt or p.get("verpasst") or not self.fuehre_aus(p):
                    continue
                p.pop("wartet", None)
                if p.get("alle"):
                    p["faellig"] = jetzt + p["alle"] * 60
                    if not p["sid"]:
                        for t in self.tabs():
                            if p["id"] in t.plan_ids:
                                t.plan_ids = t.plan_ids - {p["id"]}
                else:
                    self.zeitplan.remove(p)
                self.merke()
        self.zeige_status()
        return True

    def zeige_status(self):
        t = self.tab()
        teile = [tr(PUNKT.get(t.status, PUNKT["idle"])[1]).capitalize(),
                 t.cwd.replace(HOME, "~", 1)] if t else [tr("Keine Session offen")]
        warten = sum(x.status == "waiting" for x in self.tabs() if x is not t)
        if warten:
            teile.append(tr("⚠ {0} anderer Tab wartet auf dich", warten))
        plan = [p for p in self.zeitplan if not p.get("verpasst")]
        if plan:
            p = min(plan, key=lambda p: p["faellig"])
            rest = p["faellig"] - time.time()
            teile.append(f"⏰ {p['name']}: " + (f"in {dauer(rest)}" if rest > 0
                                               else tr(p.get("wartet", "startet …"))))
        if t and t.limit:
            teile.append(tr("⏳ Limit bis ") + dt.datetime.fromtimestamp(
                t.limit["reset"]).strftime("%H:%M") + (
                tr(", macht dann weiter") if self.auto_weiter
                and t.limit["konto"] == self.konto else ""))
        for l in self.laeufe:
            teile.append(f"🔗 {l['name']} {l['nr'] + 1}/{len(l['schritte'])}"
                         + (tr(" ANGEHALTEN") if l.get("pause") else
                            tr(" (weiter in {0})", dauer(self.lauf_wartezeit(l)))
                            if self.lauf_wartezeit(l) else ""))
        if self.ausloeser:
            teile.append(tr("⚡ {0} Makro(s) warten auf „fertig“", len(self.ausloeser)))
        if self.vorgemerkt:
            teile.append(tr("Kontowechsel zu {0} vorgemerkt", self.vorgemerkt['name']))
        self.status.set_text("   ·   ".join(teile))

    # ---------- Screenshot ----------
    def screenshot(self):
        t = self.tab()
        if not t:
            return
        a = t.t.get_allocation()
        bild = Gdk.pixbuf_get_from_window(t.t.get_window(), 0, 0, a.width, a.height)
        if not bild:
            self.melde(tr("Screenshot hat nicht geklappt."), warnung=True)
            return
        name = re.sub(r"[^\w-]+", "-", t.titel).strip("-")[:50] or "session"
        pfad = os.path.join(BILDER, f"{dt.datetime.now():%Y-%m-%d_%H-%M-%S}_{name}.png")
        try:
            os.makedirs(BILDER, exist_ok=True)
            bild.savev(pfad, "png", [], [])
        except (OSError, GLib.Error) as e:
            self.melde(tr("Screenshot konnte nicht gespeichert werden: {0}", e), warnung=True)
            return
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_image(bild)
        self.melde(tr("Screenshot gespeichert und in der Zwischenablage: {0}",
                      pfad.replace(HOME, '~', 1)), tr("Claude zeigen"),
                   lambda: self.tab() and self.tab().fuege_ein(shlex.quote(pfad) + " "))


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=os.environ.get(
            "COCKPIT_ID", "io.github.yingasamo.ClaudeCockpit"))
        self.f = None

    def do_activate(self):
        if not self.f:
            Gtk.Settings.get_default().set_property(
                "gtk-application-prefer-dark-theme", True)
            p = Gtk.CssProvider()
            p.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_screen(
                Gdk.Screen.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            self.f = Fenster(self)
        self.f.present()


if __name__ == "__main__":
    GLib.set_prgname("claude-cockpit")
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    sys.exit(App().run(None))
