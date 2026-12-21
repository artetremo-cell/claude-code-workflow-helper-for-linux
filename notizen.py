"""Notizen und Kalender: Zwischenstände festhalten, Projekte und Termine planen.

Daten liegen in ~/.config/claude-cockpit/notizen.json. Geschrieben wird nur vom Cockpit
selbst (steuern.py geht auch über das Cockpit), deshalb braucht es keine Sperre."""
import calendar
import datetime as dt
import os
import re
import time
import uuid

import konten
from sprache import tr

DATEI = os.path.join(konten.BASIS, "notizen.json")
FARBEN = ["#6ca9e8", "#8ac98a", "#e6c068", "#f2777a", "#c792ea", "#66c8c8", "#f0a030",
          "#d88ac0"]
WOCHENTAG = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
# Automatiken: so lange nach der geplanten Zeit laufen sie noch an, sonst gelten sie als
# verpasst (Cockpit war zu) und warten auf „Jetzt ausführen“
NACHFRIST = 15 * 60
WIEDERHOLUNG = [("", "einmalig"), ("taeglich", "täglich"), ("werktags", "werktags (Mo–Fr)"),
                ("woechentlich", "wöchentlich"), ("monatlich", "monatlich")]


def naechstes(datum, zeit, wdh, nach, monatstag=None):
    """Nächster Termin der Wiederholung, der nach `nach` liegt (datetime)."""
    d = dt.date.fromisoformat(datum)
    while True:
        if wdh == "taeglich":
            d += dt.timedelta(1)
        elif wdh == "werktags":
            d += dt.timedelta(1)
            while d.weekday() > 4:
                d += dt.timedelta(1)
        elif wdh == "woechentlich":
            d += dt.timedelta(7)
        elif wdh == "monatlich":
            j, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
            d = dt.date(j, m, min(monatstag or d.day, calendar.monthrange(j, m)[1]))
        else:
            return None
        if dt.datetime.fromisoformat(f"{d.isoformat()}T{zeit}") > nach:
            return d.isoformat()


def heute():
    return dt.date.today().isoformat()


def lies_datum(text):
    """'heute', 'morgen', 'übermorgen', '+3', '24.12.', '24.12.2026', '2026-12-24'."""
    t = (text or "").strip().lower()
    d = dt.date.today()
    if t in ("", "heute", "today"):
        return d.isoformat()
    if t in ("morgen", "tomorrow"):
        return (d + dt.timedelta(1)).isoformat()
    if t in ("übermorgen", "uebermorgen"):
        return (d + dt.timedelta(2)).isoformat()
    m = re.fullmatch(r"\+(\d{1,3})", t)
    if m:
        return (d + dt.timedelta(int(m.group(1)))).isoformat()
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})?", t)
    try:
        if m:
            j = int(m.group(3)) if m.group(3) else d.year
            j += 2000 if j < 100 else 0
            x = dt.date(j, int(m.group(2)), int(m.group(1)))
            if not m.group(3) and x < d:        # "3.1." im Dezember = nächstes Jahr
                x = x.replace(year=j + 1)
            return x.isoformat()
        return dt.date.fromisoformat(t).isoformat()
    except ValueError:
        pass
    raise ValueError(tr("Datum nicht verstanden: {0}", text))


def lies_zeit(text):
    t = (text or "").strip().replace(".", ":")
    if not t:
        return ""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?", t)
    if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
        raise ValueError(tr("Uhrzeit nicht verstanden: {0}", text))
    return f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}"


def zeige_datum(iso):
    d = dt.date.fromisoformat(iso)
    diff = (d - dt.date.today()).days
    name = {0: tr("heute"), 1: tr("morgen"), -1: tr("gestern")}.get(diff)
    return f"{tr(WOCHENTAG[d.weekday()])} {d.day:02d}.{d.month:02d}.{d.year}" + (
        f" ({name})" if name else "")


class Notizen:
    def __init__(self, datei=DATEI):
        self.datei = datei
        try:
            d = konten.lies(datei)
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        self.projekte = [p for p in d.get("projekte", []) if isinstance(p, dict)]
        self.eintraege = [e for e in d.get("eintraege", []) if isinstance(e, dict)]

    def speichere(self):
        konten.schreibe(self.datei, {"projekte": self.projekte, "eintraege": self.eintraege},
                        indent=1)

    # --- Projekte ---
    def projekt(self, pid):
        return next((p for p in self.projekte if p["id"] == pid), None)

    def finde_projekt(self, wort, neu=False):
        """Nach Namen (ganz oder eindeutiger Teil). Mit neu=True wird es sonst angelegt."""
        w = wort.strip().lower()
        genau = [p for p in self.projekte if p["name"].lower() == w]
        teil = [p for p in self.projekte if w in p["name"].lower()]
        if genau or len(teil) == 1:
            return (genau or teil)[0]
        if neu:
            return self.neues_projekt(wort.strip())
        raise ValueError((tr("Mehrere Projekte passen: ") if teil else tr("Kein Projekt passt: "))
                         + (", ".join(p["name"] for p in teil) or wort))

    def neues_projekt(self, name):
        name = " ".join(name.split())[:60]
        if not name:
            raise ValueError(tr("Das Projekt braucht einen Namen."))
        if any(p["name"].lower() == name.lower() for p in self.projekte):
            raise ValueError(tr("Ein Projekt „{0}“ gibt es schon.", name))
        p = {"id": uuid.uuid4().hex[:12], "name": name,
             "farbe": FARBEN[len(self.projekte) % len(FARBEN)], "archiv": False}
        self.projekte.append(p)
        self.speichere()
        return p

    def loesche_projekt(self, pid):
        """Einträge bleiben, nur ohne Projekt."""
        self.projekte = [p for p in self.projekte if p["id"] != pid]
        for e in self.eintraege:
            if e.get("projekt") == pid:
                e["projekt"] = None
        self.speichere()

    # --- Einträge ---
    def neu(self, text, datum=None, zeit="", projekt=None, aufgabe=False, auto=None):
        """auto: dict mit ordner, modell, name, makro, wdh → Automatik statt Notiz."""
        text = text.strip()
        if not text and not (auto and auto.get("makro")):
            raise ValueError(tr("Die Notiz ist leer."))
        e = {"id": uuid.uuid4().hex[:12], "text": text, "datum": datum or heute(),
             "zeit": zeit or "", "projekt": projekt, "art": "plan" if aufgabe else "notiz",
             "erledigt": False, "gemeldet": False, "erstellt": int(time.time())}
        if auto is not None:
            e.update(self.pruefe_auto(e["datum"], e["zeit"], auto), art="auto")
        self.eintraege.append(e)
        self.speichere()
        return e

    @staticmethod
    def pruefe_auto(datum, zeit, auto):
        if not zeit:
            raise ValueError(tr("Eine Automatik braucht eine Uhrzeit."))
        wdh = auto.get("wdh") or ""
        if wdh not in dict(WIEDERHOLUNG):
            raise ValueError(tr("Unbekannte Wiederholung: {0}", wdh))
        return {"ordner": auto.get("ordner") or "", "modell": auto.get("modell") or "",
                "name": " ".join((auto.get("name") or "").split())[:60],
                "makro": auto.get("makro") or "", "wdh": wdh,
                "monatstag": int(datum[-2:]), "verpasst": False, "pause": False}

    def automatiken(self):
        """Alle noch anstehenden Automatiken, nächste zuerst."""
        return self.sortiert([e for e in self.eintraege if e["art"] == "auto"
                              and not e["erledigt"]])

    def auto_faellig(self, jetzt=None):
        """(jetzt starten, verpasst) – Automatiken, deren Zeit da ist."""
        jetzt = jetzt or dt.datetime.now()
        los, weg = [], []
        for e in self.automatiken():
            if e.get("pause") or e.get("verpasst"):
                continue
            wann = dt.datetime.fromisoformat(f"{e['datum']}T{e['zeit']}")
            if wann <= jetzt:
                (los if (jetzt - wann).total_seconds() <= NACHFRIST else weg).append(e)
        return los, weg

    def auto_erledigt(self, e, jetzt=None, verpasst=False):
        """Nach dem Start (oder wenn verpasst): Wiederholung weiterschieben, sonst abhaken
        bzw. als verpasst stehen lassen."""
        jetzt = jetzt or dt.datetime.now()
        if not verpasst:
            e["zuletzt"] = int(jetzt.timestamp())
        if e.get("wdh"):
            e["datum"] = naechstes(e["datum"], e["zeit"], e["wdh"], jetzt, e.get("monatstag"))
            e["verpasst"] = False
        elif verpasst:
            e["verpasst"] = True
        else:
            e["erledigt"], e["verpasst"] = True, False
        self.speichere()

    def eintrag(self, eid):
        return next((e for e in self.eintraege if e["id"] == eid), None)

    def aendere(self, e, **neu):
        if "text" in neu and not neu["text"].strip() and not (
                neu.get("art", e["art"]) == "auto" and neu.get("makro", e.get("makro"))):
            raise ValueError(tr("Die Notiz ist leer."))
        if {"datum", "zeit"} & neu.keys() and (neu.get("datum", e["datum"]), neu.get(
                "zeit", e["zeit"])) != (e["datum"], e["zeit"]):
            neu["gemeldet"] = False     # verschoben: wieder erinnern
            if neu.get("art", e["art"]) == "auto":
                neu.update(verpasst=False, monatstag=int(neu.get("datum", e["datum"])[-2:]))
        e.update(neu)
        self.speichere()

    def loesche(self, eid):
        self.eintraege = [e for e in self.eintraege if e["id"] != eid]
        self.speichere()

    @staticmethod
    def sortiert(liste, neueste_zuerst=False):
        return sorted(liste, key=lambda e: (e["datum"], e["zeit"] or "99", e.get("erstellt", 0)),
                      reverse=neueste_zuerst)

    def am_tag(self, iso):
        return self.sortiert([e for e in self.eintraege if e["datum"] == iso])

    def von_projekt(self, pid):
        return self.sortiert([e for e in self.eintraege if e.get("projekt") == pid], True)

    def offen(self):
        """Offene Aufgaben/Termine: überfällige und künftige, älteste zuerst."""
        return self.sortiert([e for e in self.eintraege if e["art"] == "plan"
                              and not e["erledigt"]])

    def tage_im_monat(self, jahr, monat):
        """{tag: 'plan'|'notiz'} für die Markierung im Kalender."""
        vorne = f"{jahr:04d}-{monat:02d}-"
        tage = {}
        for e in self.eintraege:
            if e["datum"].startswith(vorne):
                t = int(e["datum"][-2:])
                if e["art"] in ("plan", "auto") and not e["erledigt"]:
                    tage[t] = "plan"
                else:
                    tage.setdefault(t, "notiz")
        return tage

    def faellig(self, jetzt=None):
        """Termine mit Uhrzeit, deren Zeit da ist und an die noch nicht erinnert wurde."""
        jetzt = jetzt or dt.datetime.now()
        aus = []
        for e in self.eintraege:
            if e["art"] != "plan" or e["erledigt"] or e.get("gemeldet") or not e["zeit"]:
                continue
            if dt.datetime.fromisoformat(f"{e['datum']}T{e['zeit']}") <= jetzt:
                aus.append(e)
        return self.sortiert(aus)

    def heute_offen(self):
        """Offene Aufgaben für heute oder überfällig."""
        h = heute()
        return [e for e in self.offen() if e["datum"] <= h]

    def zeile(self, e):
        """Eine Zeile Text, fürs Handy und für Meldungen."""
        p = self.projekt(e.get("projekt"))
        vorne = (("☑ " if e["erledigt"] else "☐ ") if e["art"] == "plan" else
                 "⚙ " if e["art"] == "auto" else "• ")
        zeit = f" {e['zeit']}" if e["zeit"] else ""
        text = e["text"]
        if e["art"] == "auto":
            text = auto_beschreibung(e) + (": " + text if text else "")
        return (f"{vorne}{zeige_datum(e['datum'])}{zeit}"
                + (f" [{p['name']}]" if p else "") + f": {text}")


def auto_beschreibung(e):
    """Kurz: was die Automatik tut, wie oft, Zustand."""
    teile = [tr("Makro „{0}“", e["makro"]) if e.get("makro") else tr("neue Session")]
    if e.get("name"):
        teile.append(f"„{e['name']}“")
    if e.get("wdh"):
        teile.append(tr(dict(WIEDERHOLUNG)[e["wdh"]]))
    if e.get("pause"):
        teile.append(tr("pausiert"))
    if e.get("verpasst"):
        teile.append(tr("verpasst"))
    return ", ".join(teile)


# ---------------------------------------------------------------- Oberfläche
def baue_fenster(notizen, haupt):
    """Erst hier GTK laden, damit steuern-Befehle und Tests ohne Anzeige gehen."""
    from gi.repository import Gdk, GLib, Gtk, Pango

    def label(text, klasse=None, **kw):
        w = Gtk.Label(label=text, **{"xalign": 0, **kw})
        if klasse:
            w.get_style_context().add_class(klasse)
        return w

    class Fenster(Gtk.Window):
        def __init__(self):
            super().__init__(title=tr("Notizen & Kalender"))
            self.n = notizen
            self.haupt = haupt
            self.set_default_size(*haupt.z.get("notiz_groesse", (980, 640)))
            self.set_icon_name("x-office-calendar")
            self.tag = heute()
            self.pid = None             # gewähltes Projekt, None = alle
            self.ansicht = "tag"        # tag | projekt | offen
            self.bearbeite = None       # Eintrag im Editor
            self.connect("delete-event", self.zu)
            self.weg = False
            self.connect("destroy", lambda *_: setattr(self, "weg", True))
            self.connect("key-press-event", self.taste)
            self.baue()
            self.zeige_alles()

        def baue(self):
            # links: Kalender + Projekte
            links = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=8)
            self.kal = Gtk.Calendar(show_week_numbers=True)
            self.kal.connect("day-selected", self.tag_gewaehlt)
            self.kal.connect("month-changed", lambda *_: self.markiere())
            links.pack_start(self.kal, False, False, 0)
            k = Gtk.Box(spacing=6)
            h = Gtk.Button(label=tr("Heute"))
            h.connect("clicked", lambda *_: self.springe(heute()))
            k.pack_start(h, True, True, 0)
            o = Gtk.Button(label=tr("Offene Aufgaben"))
            o.connect("clicked", lambda *_: self.setze_ansicht("offen"))
            k.pack_start(o, True, True, 0)
            links.pack_start(k, False, False, 0)
            kopf = Gtk.Box(spacing=6, margin_top=8)
            kopf.pack_start(label(tr("Projekte"), "titel"), True, True, 0)
            plus = Gtk.Button.new_from_icon_name("list-add-symbolic", Gtk.IconSize.MENU)
            plus.set_tooltip_text(tr("Neues Projekt"))
            plus.connect("clicked", lambda *_: self.projekt_dialog())
            kopf.pack_start(plus, False, False, 0)
            links.pack_start(kopf, False, False, 0)
            self.lb_p = Gtk.ListBox()
            self.lb_p.connect("row-activated", self.projekt_gewaehlt)
            self.lb_p.connect("button-press-event", self.projekt_maus)
            sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            sw.add(self.lb_p)
            links.pack_start(sw, True, True, 0)
            self.archiv = Gtk.CheckButton(label=tr("Archivierte zeigen"))
            self.archiv.connect("toggled", lambda *_: self.zeige_projekte())
            links.pack_start(self.archiv, False, False, 0)

            # rechts: Liste + Editor
            rechts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=8)
            k = Gtk.Box(spacing=6)
            self.titel = label("", "titel", ellipsize=Pango.EllipsizeMode.END)
            k.pack_start(self.titel, True, True, 0)
            self.suche = Gtk.SearchEntry(placeholder_text=tr("Notizen suchen …"))
            self.suche.connect("search-changed", lambda *_: self.zeige_liste())
            k.pack_start(self.suche, False, False, 0)
            self.erledigt = Gtk.CheckButton(label=tr("Erledigte zeigen"),
                                            active=haupt.z.get("notiz_erledigte", True))
            self.erledigt.connect("toggled", lambda *_: self.zeige_liste())
            k.pack_start(self.erledigt, False, False, 0)
            rechts.pack_start(k, False, False, 0)
            self.lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
            self.lb.connect("row-activated", lambda _l, r: self.bearbeiten(r.e))
            self.lb.connect("button-press-event", self.eintrag_maus)
            leer = label("", "klein", wrap=True, margin=16, justify=Gtk.Justification.CENTER,
                         xalign=0.5)
            self.leer = leer
            leer.show()
            self.lb.set_placeholder(leer)
            sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            sw.add(self.lb)
            rechts.pack_start(sw, True, True, 0)

            ed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            ed.pack_start(Gtk.Separator(), False, False, 2)
            self.ed_titel = label("", "klein")
            ed.pack_start(self.ed_titel, False, False, 0)
            self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=4,
                                     bottom_margin=4, left_margin=6, right_margin=6)
            sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_height=70,
                                    shadow_type=Gtk.ShadowType.IN)
            sw.add(self.text)
            ed.pack_start(sw, False, False, 0)
            z = Gtk.Box(spacing=6)
            self.r_notiz = Gtk.RadioButton(label=tr("Notiz"))
            self.r_plan = Gtk.RadioButton(label=tr("Aufgabe/Termin"), group=self.r_notiz)
            self.r_notiz.set_tooltip_text(tr("Zwischenstand, Gedanke, Ergebnis"))
            self.r_plan.set_tooltip_text(tr("Zum Abhaken; mit Uhrzeit erinnert der Wächter dich"))
            self.r_auto = Gtk.RadioButton(label=tr("Automatik"), group=self.r_notiz)
            self.r_auto.set_tooltip_text(tr("Zur Uhrzeit eine neue Session öffnen und ihr den Text "
                                             "unten als Bitte schicken (oder ein Makro starten)"))
            self.r_auto.connect("toggled", lambda *_: self.auto_umschalten())
            z.pack_start(self.r_notiz, False, False, 0)
            z.pack_start(self.r_plan, False, False, 0)
            z.pack_start(self.r_auto, False, False, 0)
            self.b_datum = Gtk.MenuButton()
            self.b_datum.set_tooltip_text(tr("Datum"))
            pop = Gtk.Popover()
            self.ed_kal = Gtk.Calendar()
            self.ed_kal.connect("day-selected-double-click", lambda *_: pop.popdown())
            self.ed_kal.connect("day-selected", lambda *_: self.b_datum.set_label(
                zeige_datum(self.ed_datum())))
            self.ed_kal.set_margin_top(6)
            self.ed_kal.set_margin_bottom(6)
            pop.add(self.ed_kal)
            self.ed_kal.show()
            self.b_datum.set_popover(pop)
            z.pack_start(self.b_datum, False, False, 0)
            self.zeit = Gtk.Entry(placeholder_text=tr("Uhrzeit"), width_chars=7, max_length=5)
            self.zeit.set_tooltip_text(tr("Optional, z. B. 14:30"))
            z.pack_start(self.zeit, False, False, 0)
            self.ed_projekt = Gtk.ComboBoxText()
            self.ed_projekt.set_tooltip_text(tr("Projekt"))
            z.pack_start(self.ed_projekt, False, False, 0)
            self.speichern = Gtk.Button(label=tr("Speichern"))
            self.speichern.get_style_context().add_class("suggested-action")
            self.speichern.set_tooltip_text(tr("Strg+Enter"))
            self.speichern.connect("clicked", lambda *_: self.sichere())
            z.pack_end(self.speichern, False, False, 0)
            self.abbruch = Gtk.Button(label=tr("Abbrechen"), no_show_all=True)
            self.abbruch.connect("clicked", lambda *_: self.leere_editor())
            z.pack_end(self.abbruch, False, False, 0)
            ed.pack_start(z, False, False, 0)
            # Zusatz für Automatiken
            self.auto_zeile = a = Gtk.Box(spacing=6, no_show_all=True)
            ordner, modelle, _ = haupt.auto_vorgaben()
            self.a_ordner = Gtk.FileChooserButton(title=tr("Ordner für die neue Session"),
                                                  action=Gtk.FileChooserAction.SELECT_FOLDER)
            self.a_ordner.set_tooltip_text(tr("Arbeitsordner der neuen Session"))
            self.a_ordner.set_width_chars(14)
            self.a_ordner_std = ordner
            self.a_modell = Gtk.ComboBoxText()
            self.a_modell.set_tooltip_text(tr("Modell"))
            self.a_modell.append("", tr("Standardmodell"))
            for mid, name in modelle:
                self.a_modell.append(mid, name)
            self.a_name = Gtk.Entry(placeholder_text=tr("Name der Session"), width_chars=16)
            self.a_makro = Gtk.ComboBoxText()
            self.a_makro.set_tooltip_text(tr("Statt des Textes ein gespeichertes Makro oder eine "
                                             "Kette starten"))
            self.a_makro.connect("changed", lambda *_: self.auto_umschalten())
            self.a_wdh = Gtk.ComboBoxText()
            self.a_wdh.set_tooltip_text(tr("Wiederholung"))
            for wid, name in WIEDERHOLUNG:
                self.a_wdh.append(wid, tr(name))
            for w in (self.a_ordner, self.a_modell, self.a_name, self.a_makro, self.a_wdh):
                a.pack_start(w, w is self.a_name, True, 0)
                w.show()
            ed.pack_start(a, False, False, 0)
            self.fehler = label("", "warnung", no_show_all=True)
            self.text.get_buffer().connect("changed", lambda *_: self.fehler.hide())
            self.zeit.connect("changed", lambda *_: self.fehler.hide())
            ed.pack_start(self.fehler, False, False, 0)
            rechts.pack_start(ed, False, False, 0)

            p = Gtk.Paned()
            p.pack1(links, False, False)
            p.pack2(rechts, True, False)
            self.add(p)
            self.leere_editor()

        # --- Hilfen ---
        def auto_umschalten(self):
            an = self.r_auto.get_active()
            self.auto_zeile.set_visible(an)
            makro = an and bool(self.a_makro.get_active_id())
            self.text.set_sensitive(not makro)
            if not self.bearbeite:
                self.ed_titel.set_text(
                    tr("Neue Automatik: unten die Bitte an Claude") if an and not makro else
                    tr("Neue Automatik: startet das gewählte Makro") if makro else
                    tr("Neuer Eintrag"))
            self.zeit.set_tooltip_text(tr("Pflicht bei Automatiken, z. B. 09:00") if an
                                       else tr("Optional, z. B. 14:30"))

        def fuelle_makros(self, jetzt=""):
            self.a_makro.remove_all()
            self.a_makro.append("", tr("(eigene Bitte unten)"))
            namen = [m["name"] for m in haupt.auto_vorgaben()[2]]
            for n in namen:
                self.a_makro.append(n, tr("Makro: {0}", n))
            if jetzt and jetzt not in namen:
                self.a_makro.append(jetzt, tr("Makro: {0} (fehlt!)", jetzt))
            self.a_makro.set_active_id(jetzt or "")

        def setze_auto(self, e=None):
            e = e or {}
            ordner = e.get("ordner") or self.a_ordner_std
            if os.path.isdir(ordner):
                self.a_ordner.set_filename(ordner)
            self.a_modell.set_active_id(e.get("modell") or "")
            self.a_name.set_text(e.get("name") or "")
            self.fuelle_makros(e.get("makro") or "")
            self.a_wdh.set_active_id(e.get("wdh") or "")

        def lies_auto(self):
            return {"ordner": self.a_ordner.get_filename() or self.a_ordner_std,
                    "modell": self.a_modell.get_active_id() or "",
                    "name": self.a_name.get_text(), "makro": self.a_makro.get_active_id() or "",
                    "wdh": self.a_wdh.get_active_id() or ""}

        def ed_datum(self):
            j, m, t = self.ed_kal.get_date()
            return dt.date(j, m + 1, t).isoformat()

        def setze_ed_datum(self, iso):
            d = dt.date.fromisoformat(iso)
            self.ed_kal.select_month(d.month - 1, d.year)
            self.ed_kal.select_day(d.day)
            self.b_datum.set_label(zeige_datum(iso))

        def springe(self, iso):
            d = dt.date.fromisoformat(iso)
            self.kal.select_month(d.month - 1, d.year)
            self.kal.select_day(d.day)      # löst tag_gewaehlt aus

        def markiere(self):
            self.kal.clear_marks()
            j, m, _t = self.kal.get_date()
            for t in self.n.tage_im_monat(j, m + 1):
                self.kal.mark_day(t)

        def frage(self, titel, text, knopf):
            d = Gtk.MessageDialog(transient_for=self, modal=True, text=titel,
                                  secondary_text=text, message_type=Gtk.MessageType.QUESTION)
            d.add_button(tr("Abbrechen"), Gtk.ResponseType.CANCEL)
            d.add_button(knopf, 0)
            d.set_default_response(Gtk.ResponseType.CANCEL)
            a = d.run()
            d.destroy()
            return a

        def zeige_alles(self):
            self.markiere()
            self.zeige_projekte()
            self.zeige_liste()

        def neu_laden(self):
            """Von außen geändert (z. B. vom Handy)."""
            if not self.weg and self.get_visible():
                self.zeige_alles()

        # --- Projekte ---
        def zeige_projekte(self):
            for r in self.lb_p.get_children():
                self.lb_p.remove(r)
            offen = {}
            for e in self.n.offen():
                offen[e.get("projekt")] = offen.get(e.get("projekt"), 0) + 1
            zeilen = [(None, tr("Alle Projekte"), "#999999", sum(offen.values()))]
            zeilen += [(p["id"], p["name"] + (tr(" (Archiv)") if p.get("archiv") else ""),
                        p["farbe"], offen.get(p["id"], 0))
                       for p in self.n.projekte
                       if not p.get("archiv") or self.archiv.get_active() or p["id"] == self.pid]
            for pid, name, farbe, zahl in zeilen:
                r = Gtk.ListBoxRow()
                r.pid = pid
                b = Gtk.Box(spacing=6, margin=4)
                b.pack_start(label(""), False, False, 0)
                b.get_children()[0].set_markup(f'<span foreground="{farbe}">●</span>')
                b.pack_start(label(name, ellipsize=Pango.EllipsizeMode.END), True, True, 0)
                if zahl:
                    z = label(str(zahl), "klein")
                    z.set_tooltip_text(tr("offene Aufgaben"))
                    b.pack_start(z, False, False, 0)
                r.add(b)
                self.lb_p.add(r)
                if pid == self.pid and self.ansicht == "projekt":
                    self.lb_p.select_row(r)
            if self.ansicht != "projekt":
                self.lb_p.unselect_all()
            self.lb_p.show_all()
            self.fuelle_ed_projekte()

        def fuelle_ed_projekte(self):
            jetzt = self.ed_projekt.get_active_id()
            self.ed_projekt.remove_all()
            self.ed_projekt.append("", tr("(kein Projekt)"))
            for p in self.n.projekte:
                if not p.get("archiv") or p["id"] == jetzt:
                    self.ed_projekt.append(p["id"], p["name"])
            self.ed_projekt.set_active_id(jetzt or "")

        def projekt_gewaehlt(self, _lb, r):
            self.pid = r.pid
            self.setze_ansicht("projekt")

        def projekt_maus(self, lb, ev):
            if ev.button != 3:
                return False
            r = lb.get_row_at_y(int(ev.y))
            if not r or not r.pid:
                return True
            p = self.n.projekt(r.pid)
            self.haupt.menue(ev, (
                (tr("Umbenennen …"), lambda: self.projekt_dialog(p)),
                (tr("Aus dem Archiv holen") if p.get("archiv") else tr("Archivieren"),
                 lambda: (self.n.aendere(p, archiv=not p.get("archiv")),
                          self.zeige_projekte())),
                (tr("Löschen …"), lambda: self.projekt_loeschen(p))))
            return True

        def projekt_dialog(self, p=None):
            d = Gtk.Dialog(title=tr("Projekt umbenennen") if p else tr("Neues Projekt"),
                           transient_for=self, modal=True)
            d.add_button(tr("Abbrechen"), Gtk.ResponseType.CANCEL)
            d.add_button(tr("Speichern") if p else tr("Anlegen"), Gtk.ResponseType.OK)
            d.set_default_response(Gtk.ResponseType.OK)
            e = Gtk.Entry(text=p["name"] if p else "", activates_default=True, margin=10,
                          width_chars=30, placeholder_text=tr("Name des Projekts"))
            d.get_content_area().add(e)
            d.show_all()
            while d.run() == Gtk.ResponseType.OK:
                name = " ".join(e.get_text().split())
                try:
                    if p:
                        if not name:
                            raise ValueError(tr("Das Projekt braucht einen Namen."))
                        if any(x is not p and x["name"].lower() == name.lower()
                               for x in self.n.projekte):
                            raise ValueError(tr("Ein Projekt „{0}“ gibt es schon.", name))
                        self.n.aendere(p, name=name)
                    else:
                        p = self.n.neues_projekt(name)
                        self.pid, self.ansicht = p["id"], "projekt"
                    break
                except ValueError as x:
                    e.set_placeholder_text(str(x))
                    e.set_text("")
            d.destroy()
            self.zeige_alles()

        def projekt_loeschen(self, p):
            zahl = len(self.n.von_projekt(p["id"]))
            if self.frage(tr("Projekt „{0}“ löschen?", p["name"]),
                                tr("Die {0} Einträge bleiben erhalten, nur ohne Projekt. "
                                   "Wenn du es nur aus dem Weg haben willst: Archivieren.",
                                   zahl), tr("Löschen")) != 0:
                return
            self.n.loesche_projekt(p["id"])
            if self.pid == p["id"]:
                self.pid, self.ansicht = None, "tag"
            self.zeige_alles()

        # --- Ansicht ---
        def tag_gewaehlt(self, _k):
            j, m, t = self.kal.get_date()
            self.tag = dt.date(j, m + 1, t).isoformat()
            self.setze_ansicht("tag")
            if not self.bearbeite:
                self.setze_ed_datum(self.tag)

        def setze_ansicht(self, a):
            self.ansicht = a
            self.zeige_projekte()
            self.zeige_liste()

        def zeige_liste(self):
            for r in self.lb.get_children():
                self.lb.remove(r)
            such = self.suche.get_text().strip().lower()
            if such:
                liste = self.n.sortiert([e for e in self.n.eintraege
                                         if such in e["text"].lower()], True)
                self.titel.set_text(tr("Suche: {0}", such))
                self.leer.set_text(tr("Nichts gefunden."))
            elif self.ansicht == "projekt":
                p = self.n.projekt(self.pid)
                liste = (self.n.von_projekt(self.pid) if p else
                         self.n.sortiert(self.n.eintraege, True))
                self.titel.set_text(p["name"] if p else tr("Alle Projekte"))
                self.leer.set_text(tr("Noch nichts zu diesem Projekt.\n\nSchreib unten "
                                      "einen Zwischenstand und wähle das Projekt."))
            elif self.ansicht == "offen":
                liste = self.n.sortiert(self.n.offen() + self.n.automatiken())
                self.titel.set_text(tr("Offene Aufgaben, Termine und Automatiken"))
                self.leer.set_text(tr("Alles erledigt. 🎉"))
            else:
                liste = self.n.am_tag(self.tag)
                self.titel.set_text(zeige_datum(self.tag))
                self.leer.set_text(tr("Für diesen Tag steht nichts drin.\n\nUnten kannst du "
                                      "eine Notiz oder Aufgabe anlegen."))
            if not self.erledigt.get_active():
                liste = [e for e in liste if not e["erledigt"]]
            datum_zeigen = such or self.ansicht != "tag"
            letzter = None
            for e in liste:
                if datum_zeigen and e["datum"] != letzter:
                    letzter = e["datum"]
                    k = Gtk.ListBoxRow(activatable=False, selectable=False)
                    k.e = None
                    rot = self.ansicht == "offen" and e["datum"] < heute() and any(
                        x["datum"] == e["datum"] and x["art"] == "plan" for x in liste)
                    k.add(label(zeige_datum(e["datum"]) + (tr(" – überfällig") if rot else ""),
                                "warnung" if rot else "klein", margin_top=8, margin_start=4))
                    self.lb.add(k)
                self.lb.add(self.zeile(e))
            self.lb.show_all()

        def zeile(self, e):
            r = Gtk.ListBoxRow()
            r.e = e
            b = Gtk.Box(spacing=8, margin=4)
            if e["art"] == "plan":
                c = Gtk.CheckButton(active=e["erledigt"], valign=Gtk.Align.START)
                c.set_tooltip_text(tr("Erledigt"))
                c.connect("toggled", lambda c: self.abhaken(e, c.get_active()))
                b.pack_start(c, False, False, 0)
            else:
                b.pack_start(label("⚙" if e["art"] == "auto" else "•", valign=Gtk.Align.START,
                                   margin_start=4, margin_end=4), False, False, 0)
            v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            t = label("", wrap=True, selectable=False)
            text = GLib.markup_escape_text(e["text"])
            if e["art"] == "auto":
                was = GLib.markup_escape_text(auto_beschreibung(e))
                text = f"<b>{was}</b>" + (": " + text if text else "")
            t.set_markup(f"<s>{text}</s>" if e["erledigt"] else text)
            t.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            v.pack_start(t, False, False, 0)
            p = self.n.projekt(e.get("projekt"))
            info = []
            if e["zeit"]:
                info.append("🕑 " + e["zeit"])
            if e["art"] == "auto":
                info.append("📁 " + GLib.markup_escape_text(
                    os.path.basename(e.get("ordner") or self.a_ordner_std.rstrip("/")) or "/"))
                if e.get("zuletzt"):
                    z = dt.datetime.fromtimestamp(e["zuletzt"])
                    info.append(GLib.markup_escape_text(tr("zuletzt {0}", z.strftime(
                        "%d.%m. %H:%M"))))
                if e.get("verpasst"):
                    info.append('<span foreground="#e0605a">' + GLib.markup_escape_text(
                        tr("verpasst – Rechtsklick → Jetzt ausführen")) + "</span>")
            if p and not (self.ansicht == "projekt" and p["id"] == self.pid):
                info.append(f'<span foreground="{p["farbe"]}">●</span> '
                            + GLib.markup_escape_text(p["name"]))
            if info:
                i = label("", "klein")
                i.set_markup("   ".join(info))
                v.pack_start(i, False, False, 0)
            b.pack_start(v, True, True, 0)
            r.add(b)
            r.set_tooltip_text(tr("Doppelklick bearbeitet, Rechtsklick zeigt mehr"))
            return r

        def eintrag_maus(self, lb, ev):
            r = lb.get_row_at_y(int(ev.y))
            e = getattr(r, "e", None)
            if not e:
                return False
            if ev.type == Gdk.EventType.DOUBLE_BUTTON_PRESS and ev.button == 1:
                self.bearbeiten(e)
                return True
            if ev.button != 3 or ev.type != Gdk.EventType.BUTTON_PRESS:
                return False
            morgen = (dt.date.fromisoformat(max(e["datum"], heute()))
                      + dt.timedelta(1)).isoformat()
            punkte = [(tr("Bearbeiten"), lambda: self.bearbeiten(e)),
                      (tr("Zum Tag springen"), lambda: self.springe(e["datum"]))]
            if e["art"] == "plan" and not e["erledigt"]:
                punkte.append((tr("Auf morgen verschieben"), lambda: self.aendere(e, datum=morgen)))
            if e["art"] == "auto":
                punkte += [(tr("Jetzt ausführen"), lambda: (
                    haupt.starte_automatik(e, sofort=True), self.zeige_alles())),
                           (tr("Fortsetzen") if e.get("pause") else tr("Pausieren"),
                            lambda: self.aendere(e, pause=not e.get("pause")))]
            else:
                punkte.append((tr("In Aufgabe umwandeln") if e["art"] == "notiz"
                               else tr("In Notiz umwandeln"),
                               lambda: self.aendere(e, art="plan" if e["art"] == "notiz"
                                                    else "notiz")))
            punkte += [(tr("Text kopieren"), lambda: Gtk.Clipboard.get(
                           Gdk.SELECTION_CLIPBOARD).set_text(e["text"], -1)),
                       (tr("Löschen"), lambda: self.loeschen(e))]
            self.haupt.menue(ev, punkte)
            return True

        def aendere(self, e, **neu):
            self.n.aendere(e, **neu)
            self.zeige_alles()
            self.haupt.notizen_geaendert()

        def abhaken(self, e, an):
            # erst nach dem Klick neu zeichnen, sonst verschwindet der Knopf unter der Maus
            self.n.aendere(e, erledigt=an)
            GLib.timeout_add(250, lambda: self.weg or self.zeige_alles())
            self.haupt.notizen_geaendert()

        def loeschen(self, e):
            kurz = e["text"] if len(e["text"]) < 60 else e["text"][:57] + "…"
            if self.frage(tr("Eintrag löschen?"), kurz, tr("Löschen")) != 0:
                return
            self.n.loesche(e["id"])
            if self.bearbeite is e:
                self.leere_editor()
            self.zeige_alles()
            self.haupt.notizen_geaendert()

        # --- Editor ---
        def leere_editor(self):
            self.bearbeite = None
            self.text.get_buffer().set_text("")
            self.zeit.set_text("")
            self.setze_ed_datum(self.tag)
            if self.ansicht == "projekt" and self.pid:
                self.ed_projekt.set_active_id(self.pid)
            self.ed_titel.set_text(tr("Neuer Eintrag"))
            self.speichern.set_label(tr("Speichern"))
            self.abbruch.hide()
            self.fehler.hide()
            self.setze_auto()
            self.auto_umschalten()

        def bearbeiten(self, e):
            if not e:
                return
            self.bearbeite = e
            self.text.get_buffer().set_text(e["text"])
            {"plan": self.r_plan, "auto": self.r_auto}.get(e["art"], self.r_notiz).set_active(True)
            self.setze_auto(e if e["art"] == "auto" else None)
            self.setze_ed_datum(e["datum"])
            self.zeit.set_text(e["zeit"])
            self.fuelle_ed_projekte()
            self.ed_projekt.set_active_id(e.get("projekt") or "")
            self.auto_umschalten()
            self.ed_titel.set_text(tr("Eintrag bearbeiten"))
            self.speichern.set_label(tr("Übernehmen"))
            self.abbruch.show()
            self.fehler.hide()
            self.text.grab_focus()

        def sichere(self):
            b = self.text.get_buffer()
            text = b.get_text(b.get_start_iter(), b.get_end_iter(), False)
            try:
                felder = dict(text=text.strip(), datum=self.ed_datum(),
                              zeit=lies_zeit(self.zeit.get_text()),
                              projekt=self.ed_projekt.get_active_id() or None)
                plan = self.r_plan.get_active()
                auto = self.lies_auto() if self.r_auto.get_active() else None
                if auto and not os.path.isdir(auto["ordner"]):
                    raise ValueError(tr("Ordner gibt es nicht: {0}", auto["ordner"]))
                if auto and auto["makro"]:
                    felder["text"] = ""     # das Makro bringt seinen Text selbst mit
                if self.bearbeite:
                    e = self.bearbeite
                    if auto is not None:
                        if not felder["text"] and not auto["makro"]:
                            raise ValueError(tr("Die Notiz ist leer."))
                        extra = self.n.pruefe_auto(felder["datum"], felder["zeit"], auto)
                        extra["pause"] = e.get("pause", False)
                        self.n.aendere(e, art="auto", erledigt=False, **extra, **felder)
                    else:
                        self.n.aendere(e, art="plan" if plan else "notiz", **felder)
                else:
                    self.n.neu(aufgabe=plan, auto=auto, **felder)
            except ValueError as x:
                self.fehler.set_text(str(x))
                self.fehler.show()
                return
            datum = felder["datum"]
            self.leere_editor()
            if self.ansicht == "tag" and datum != self.tag:
                self.springe(datum)
            self.zeige_alles()
            self.haupt.notizen_geaendert()
            self.text.grab_focus()

        def taste(self, _w, ev):
            strg = ev.state & Gdk.ModifierType.CONTROL_MASK
            if strg and ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                self.sichere()
                return True
            if strg and ev.keyval in (Gdk.KEY_f, Gdk.KEY_F):
                self.suche.grab_focus()
                return True
            if ev.keyval == Gdk.KEY_Escape:
                if self.bearbeite:
                    self.leere_editor()
                else:
                    self.zu()
                return True
            return False

        def zu(self, *_):
            self.haupt.z["notiz_groesse"] = list(self.get_size())
            self.haupt.z["notiz_erledigte"] = self.erledigt.get_active()
            self.hide()
            return True

    return Fenster()
