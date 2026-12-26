"""Seitenleiste: Anzeige je Tab, Punkt bei Neuem, Knopf, Zitat, Wiederkommen, farbiger Tab."""
import sys
from gui_basis import *  # noqa
c.konten.schreibe(c.ZUSTAND, {"textleiste": True})
TEXT = """# Plan für heute
Ein **fetter** Satz mit `code`, *kursiv* und [Link](https://example.org/a).

## Schritte
- [x] erledigt
- [ ] offen, mit einem längeren Satz, der in der schmalen Leiste umbrechen muss
  - Unterpunkt
1. eins
2. zwei

| Art | Wert |
|---|---:|
| **a** | 12 |
| länger | 3 |

> Zitat

```
code = 1  # **bleibt**
```
"""
def ablauf(f):
    bereit = lambda: f.tabs() and all(t.kann_empfangen() for t in f.tabs())
    inhalt = lambda: f.leiste.b.get_text(*f.leiste.b.get_bounds(), False)
    def schreib(t, s): open(c.leiste.pfad(t.leiste), "w").write(s)
    yield "start", bereit
    a = f.tab(); assert f.leiste.get_visible() and "noch nichts" in inhalt()
    arg = log()[0]["args"]; s = json.loads(arg[arg.index("--settings") + 1])
    p = c.leiste.pfad(a.leiste)
    assert s["permissions"]["allow"][0] == f"Edit(/{p})" and p.startswith("/")
    import subprocess
    assert p in subprocess.check_output(["sh", "-c", s["hooks"]["SessionStart"][0]["hooks"][0]["command"]], text=True)
    schreib(a, TEXT); yield "erscheint", lambda: "Plan für heute" in inhalt()
    t = inhalt(); assert "☑ erledigt" in t and "☐ offen" in t and "**bleibt**" in t and "**fetter" not in t and "länger │ 3" in t, t
    assert [u for *_, u in f.leiste.links] == ["https://example.org/a"] and not f.b_leiste.text.get_text()
    ab = time.time(); yield "gemalt", lambda: time.time() > ab + 1
    bild(f, "leiste")
    # Auswahl als Zitat ins Eingabefeld, ohne abzuschicken
    f.leiste.antworte(); assert not ein()
    i = f.leiste.b.get_start_iter(); e = i.copy(); e.forward_to_line_end(); f.leiste.b.select_range(i, e)
    f.leiste.antworte(); a.t.feed_child(b"\r"); yield "zitat", lambda: any("> Plan für heute" in x for x in ein())
    # zweiter Tab hat seine eigene; Tabwechsel tauscht den Text
    f.neuer_tab(); yield "b", bereit
    b = f.tab(); assert b.leiste != a.leiste; yield "b leer", lambda: "noch nichts" in inhalt()
    f.waehle_tab(a); yield "a wieder", lambda: "Plan für heute" in inhalt()
    # ausgeblendet: Punkt bei Neuem, weg nach dem Einblenden
    f.textleiste_umschalten(); assert not f.leiste.get_visible() and c.konten.lies(c.ZUSTAND)["textleiste"] is False
    schreib(a, "neu da"); yield "punkt", lambda: f.b_leiste.text.get_text() == "●"
    f.textleiste_umschalten(); assert "neu da" in inhalt() and not f.b_leiste.text.get_text()
    # schließen und wieder öffnen: derselbe Text, zugleich offen: ein eigener
    sid, k = a.sid, a.leiste; assert f.leisten[sid] == k
    assert f.leiste_fuer(sid) != k; f.leisten[sid] = k
    f.tab_schliessen(a); yield "zu", lambda: a not in f.tabs()
    n = f.neuer_tab(sid=sid); yield "wieder", bereit
    assert n.leiste == k and "neu da" in inhalt(), (n.leiste, k)
    f.wechsle_sprache(); f.waehle_tab(b); yield "englisch", lambda: "Nothing here yet" in inhalt()
    f.beenden(); yield "ENDE", lambda: False
starte(ablauf)
