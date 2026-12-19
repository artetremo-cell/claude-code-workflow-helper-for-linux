"""Gerüst für GUI-Tests mit Fake-Home und Fake-Claude. Braucht ein eigenes DISPLAY."""
import json, os, sys, tempfile, time, traceback
D = os.path.dirname(os.path.abspath(__file__)); H = tempfile.mkdtemp(prefix="cockpit-")
os.environ.update(HOME=H, COCKPIT_CLAUDE=D + "/fake_claude.py", COCKPIT_ID="x.test.Cockpit" + str(os.getpid()))
os.environ.pop("LC_ALL", 0); os.environ.pop("LC_MESSAGES", 0); os.environ["LANG"] = "de_DE.UTF-8"
sys.path.insert(0, D + "/.."); os.makedirs(H + "/.claude")
json.dump({"claudeAiOauth": {"accessToken": "a", "refreshToken": "ra", "accountUuid": "aaa", "subscriptionType": "pro"}}, open(H + "/.claude/.credentials.json", "w"))
json.dump({"oauthAccount": {"accountUuid": "aaa", "emailAddress": "eins@x"}, "projects": {}}, open(H + "/.claude.json", "w"))
import cockpit as c, konten
from gi.repository import GLib, Gtk
c.BILDER = H + "/bilder"; OUT = os.environ.get("OUT", H)
meld = []
class N:
    Urgency = c.Notify.Urgency
    class Notification:
        @staticmethod
        def new(a, b, i): n = N.Notification(); n.a = a; n.zu = False; meld.append(n); return n
        def set_urgency(self, u): self.u = u
        def add_action(self, i, l, cb): self.cb = cb
        def show(self): pass
        def close(self): self.zu = True
    init = staticmethod(lambda *_: True)
c.Notify = N; c.TON = "/gibtsnicht/"
log = lambda: [json.loads(x) for x in open(H + "/log")] if os.path.exists(H + "/log") else []
ein = lambda: [x["eingabe"] for x in log() if "eingabe" in x]
def bild(f, n):
    from gi.repository import Gdk
    w = Gdk.get_default_root_window(); Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height()).savev(f"{OUT}/{n}.png", "png", [], [])
def starte(ablauf):
  def los(app):
      g = ablauf(app.f); s = {"w": next(g), "ab": time.time()}
      def tick():
          try:
              name, ok = s["w"]
              if ok(): print("ok ", name, round(time.time() - s["ab"], 1), flush=True); s["w"] = next(g); s["ab"] = time.time()
              elif time.time() - s["ab"] > 60: raise AssertionError("Zeit um: " + name + str(log()[-5:]))
          except Exception: traceback.print_exc(); bild(app.f, "fehler"); os._exit(1)
          return True
      GLib.timeout_add(100, tick)
  app = c.App(); app.connect_after("activate", los); app.run(None)
  print("GUI-Test fertig, offene Prozesse:", len(c.sitzungen.laufende()))
