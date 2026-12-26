"""Textleiste rechts: zeigt je Tab eine Markdown-Datei, die Claude selbst schreibt."""
import json
import os
import re
import shlex

from gi.repository import Gdk, GLib, Gtk, Pango

import konten
from sprache import tr

ORDNER = os.path.join(konten.BASIS, "leiste")
MAX = 400_000       # mehr zeigt die Leiste nicht an
HINWEIS = """Diese Session läuft im Claude-Cockpit. Rechts neben dem Terminal gibt es eine Textleiste für den Nutzer. \
Sie zeigt die Markdown-Datei {0} und aktualisiert sich von selbst, sobald du die Datei mit Write oder Edit änderst.
Nutze sie von dir aus, wenn der Nutzer etwas beim Weiterarbeiten vor Augen haben oder in Ruhe lesen soll: Pläne, \
Anleitungen, Checklisten, Vergleiche, längere Texte und Entwürfe, Zwischenstände. Auch wenn er „Seitenleiste“ oder \
„Leiste“ sagt, ist sie gemeint. Kurze Antworten gehören weiter ins Terminal.
Steht etwas in der Leiste, wiederhole es nicht im Terminal, sondern weise mit einem Satz darauf hin. Halte es aktuell \
(Checklisten abhaken) und ersetze Altes, statt endlos anzuhängen. Die Leiste ist schmal: kurze Zeilen, höchstens \
kleine Tabellen, keine Bilder, kein HTML. Der Nutzer kann sie ausblenden; dann zeigt ein Punkt am Knopf, dass etwas \
Neues darin steht. Verlangt eine andere Anweisung für einen Plan eine bestimmte Datei, gilt diese."""
INLINE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\((https?://[^\s)]+)\)"
                    r"|(https?://[^\s<>\"'`]*[^\s<>\"'`.,;:!?)])|(?<![\w*])\*([^\s*][^*]*)\*(?!\w)")


def pfad(kennung):
    return os.path.join(ORDNER, kennung + ".md")


def stand(kennung):
    """Änderungszeit der Datei, 0 = es gibt sie nicht."""
    try:
        return os.stat(pfad(kennung)).st_mtime_ns
    except OSError:
        return 0


def einstellungen(kennung):
    """Für --settings: erinnert Claude bei jedem Start, Fortsetzen, /clear und Komprimieren
    an die Leiste und erlaubt ihm genau diese eine Datei ohne Rückfrage."""
    p = pfad(kennung)
    return json.dumps({
        "hooks": {"SessionStart": [{"hooks": [{
            "type": "command", "command": "printf %s " + shlex.quote(tr(HINWEIS, p))}]}]},
        "permissions": {"allow": [f"Edit(/{p})", f"Read(/{p})"]}}, ensure_ascii=False)


def _tabelle(zeilen):
    """Spalten auf gleiche Breite bringen, Trennzeile als Strich."""
    rang = [[re.sub(r"\*\*|`", "", z.strip()) for z in r.strip().strip("|").split("|")]
            for r in zeilen]
    n = max(map(len, rang))
    rang = [r + [""] * (n - len(r)) for r in rang]
    strich = [all(re.fullmatch(r":?-+:?", z) for z in r if z) and any(r) for r in rang]
    breit = [max((len(r[i]) for r, s in zip(rang, strich) if not s), default=0)
             for i in range(n)]
    return ["─┼─".join("─" * b for b in breit) if s
            else " │ ".join(z.ljust(b) for z, b in zip(r, breit)).rstrip()
            for r, s in zip(rang, strich)]


def zerlege(text):
    """Markdown → Liste von Zeilen, jede eine Liste von (Text, Stile, Link)."""
    aus, code, tab = [], False, []

    def inline(s, *stile):
        teile, pos = [], 0
        for m in INLINE.finditer(s):
            teile.append((s[pos:m.start()], stile, None))
            c, fett, name, url, nackt, kursiv = m.groups()
            if c:
                teile.append((c, stile + ("code",), None))
            elif fett:
                teile += inline(fett, *stile, "fett")
            elif url or nackt:
                teile.append((name or nackt, stile + ("link",), url or nackt))
            else:
                teile += inline(kursiv, *stile, "kursiv")
            pos = m.end()
        teile.append((s[pos:], stile, None))
        return [t for t in teile if t[0]]

    def tabelle_fertig():
        if tab:
            aus.extend([(z, ("tabelle",), None)] for z in _tabelle(tab))
            tab.clear()
    for z in text.splitlines():
        if re.match(r"\s*(```|~~~)", z):
            tabelle_fertig()
            code = not code
            continue
        if code:
            aus.append([(z, ("block",), None)])
            continue
        if re.match(r"\s*\|.*\|\s*$", z):
            tab.append(z)
            continue
        tabelle_fertig()
        if m := re.match(r"(#{1,6})\s+(.*?)\s*#*$", z):
            aus.append(inline(m[2], f"h{min(len(m[1]), 3)}"))
        elif re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", z):
            aus.append([("─" * 24, ("matt",), None)])
        elif m := re.match(r"(\s*)([-*+]|\d+[.)])\s+(?:\[([ xX])\]\s+)?(.*)", z):
            tiefe = f"liste{min(len(m[1].expandtabs(4)) // 2, 3)}"
            punkt = m[2] if m[2][0].isdigit() else "•"
            if m[3]:
                punkt = "☐" if m[3] == " " else "☑"
            aus.append([(punkt + " ", (tiefe,), None)] + inline(
                m[4], tiefe, *(("matt",) if m[3] and m[3] != " " else ())))
        elif m := re.match(r"\s*>\s?(.*)", z):
            aus.append([("┃ ", ("zitat",), None)] + inline(m[1], "zitat"))
        else:
            aus.append(inline(z))
    tabelle_fertig()
    return aus


class Leiste(Gtk.Box):
    """Rechte Spalte: Kopf mit Knöpfen, darunter der formatierte Text."""

    def __init__(self, fenster):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.f, self.zeigt = fenster, None
        self.text = ""
        kopf = Gtk.Box(spacing=2, margin_start=10, margin_end=4, margin_top=4, margin_bottom=4)
        name = Gtk.Label(label=tr("Seitenleiste"), xalign=0)
        name.get_style_context().add_class("titel")
        kopf.pack_start(name, True, True, 0)
        for icon, tip, klick in (
                ("window-close-symbolic", tr("Seitenleiste ausblenden (F8)"),
                 self.f.textleiste_umschalten),
                ("edit-copy-symbolic", tr("Auswahl kopieren, sonst den ganzen Text"),
                 self.kopiere),
                ("mail-reply-sender-symbolic",
                 tr("Markierte Stelle ins Eingabefeld übernehmen, um etwas dazu zu schreiben"),
                 self.antworte)):
            b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.MENU)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_tooltip_text(tip)
            b.connect("clicked", lambda _b, k=klick: k())
            kopf.pack_end(b, False, False, 0)
        self.pack_start(kopf, False, False, 0)
        self.pack_start(Gtk.Separator(), False, False, 0)
        self.v = Gtk.TextView(editable=False, cursor_visible=False, left_margin=12,
                              right_margin=12, top_margin=8, bottom_margin=16,
                              wrap_mode=Gtk.WrapMode.WORD_CHAR, pixels_below_lines=3)
        self.b = self.v.get_buffer()
        fett = Pango.Weight.BOLD
        for n, kw in {
                "matt": {"foreground": "#8a8a8a"},
                "zitat": {"foreground": "#a8a8a8"},
                "h1": {"weight": fett, "scale": 1.35, "pixels_above_lines": 6},
                "h2": {"weight": fett, "scale": 1.18, "pixels_above_lines": 8},
                "h3": {"weight": fett, "pixels_above_lines": 6},
                "fett": {"weight": fett}, "kursiv": {"style": Pango.Style.ITALIC},
                "code": {"family": "monospace", "foreground": "#c08a2e"},
                "block": {"family": "monospace", "scale": 0.92, "foreground": "#c8d8c8",
                          "paragraph_background": "#1b1b1d"},
                "tabelle": {"family": "monospace", "scale": 0.92,
                            "wrap_mode": Gtk.WrapMode.NONE},
                "link": {"foreground": "#6ca9e8", "underline": Pango.Underline.SINGLE},
                **{f"liste{i}": {"left_margin": 12 + 18 * i, "indent": -16}
                   for i in range(4)}}.items():
            self.b.create_tag(n, **kw)
        self.v.connect("button-release-event", self.klick)
        self.sw = Gtk.ScrolledWindow()
        self.sw.add(self.v)
        self.pack_start(self.sw, True, True, 0)
        self.set_size_request(240, -1)

    def zeige(self, kennung, neu=False):
        """Text zu dieser Kennung (None = kein Tab) anzeigen, falls er sich geändert hat."""
        jetzt = (kennung, stand(kennung) if kennung else 0)
        if jetzt == self.zeigt and not neu:
            return
        gleich = self.zeigt and self.zeigt[0] == kennung
        self.zeigt, self.text = jetzt, ""
        if jetzt[1]:
            try:
                with open(pfad(kennung), encoding="utf-8", errors="replace") as f:
                    self.text = f.read(MAX)
            except OSError:
                pass
        adj = self.sw.get_vadjustment()
        pos = adj.get_value() if gleich else 0
        self.b.set_text("")
        self.links = []         # (Anfang, Ende, Adresse)
        if not self.text.strip():
            self.schreibe(tr("Hier ist noch nichts.\n\nClaude legt hier Pläne, Listen und längere "
                             "Texte ab. Du kannst auch einfach sagen: „Schreib das in die "
                             "Seitenleiste.“"), ("matt",))
        else:
            for teile in zerlege(self.text):
                for t, stile, url in teile:
                    a = self.b.get_char_count()
                    self.schreibe(t, stile)
                    if url:
                        self.links.append((a, self.b.get_char_count(), url))
                self.schreibe("\n", teile[-1][1] if teile else ())
        GLib.idle_add(lambda: adj.set_value(pos) and False)

    def schreibe(self, text, stile):
        self.b.insert_with_tags_by_name(self.b.get_end_iter(), text, *stile)

    def auswahl(self):
        g = self.b.get_selection_bounds()
        return self.b.get_text(*g, False).strip() if g else ""

    def klick(self, _v, ev):
        if ev.button != 1 or self.b.get_has_selection():
            return False
        x, y = self.v.window_to_buffer_coords(Gtk.TextWindowType.TEXT, int(ev.x), int(ev.y))
        drauf, it = self.v.get_iter_at_location(x, y)
        url = next((u for a, e, u in self.links if a <= it.get_offset() < e), None)
        if drauf and url:
            Gtk.show_uri_on_window(self.f, url, ev.time)
        return False

    def kopiere(self):
        text = self.auswahl() or self.text
        if text:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)

    def antworte(self):
        t, text = self.f.tab(), self.auswahl()
        if not text:
            self.f.melde(tr("Erst in der Seitenleiste eine Stelle markieren."))
        elif t and t.pid:
            t.fuege_ein(tr("Zu dieser Stelle in der Seitenleiste:") + "\n"
                        + "\n".join("> " + z for z in text.splitlines()) + "\n")
            self.f.fokus()
