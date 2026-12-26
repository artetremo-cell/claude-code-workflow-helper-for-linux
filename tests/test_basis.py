import json, os, sys, tempfile, time, unittest
H = tempfile.mkdtemp(); os.environ["HOME"] = H
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import konten as k, sitzungen as s

def login(u, tok, ablauf=None):
    return ({"accessToken": tok, "refreshToken": "r" + tok, "accountUuid": u,
             "subscriptionType": "pro",
             "refreshTokenExpiresAt": ablauf or (time.time() + 9999) * 1000},
            {"accountUuid": u, "emailAddress": u + "@x"})

class T(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(H, ignore_errors=True); os.makedirs(H + "/.claude")
        o, a = login("aaa", "1")
        k.schreibe(k.CRED, {"claudeAiOauth": o, "mcpOAuth": {"x": 1}})
        k.schreibe(k.CONF, {"oauthAccount": a, "projects": {"ü": 1}})
    def zweites(self, **kw):
        d = k.login_vorbereiten(); o, a = login("bbb", "2", **kw)
        k.schreibe(d + "/.credentials.json", {"claudeAiOauth": o})
        k.schreibe(d + "/.claude.json", {"oauthAccount": a})
        return k.login_uebernehmen()
    def test_wechsel_hin_und_zurueck_mit_token_erneuerung(self):
        k.sichere_aktiven(); self.assertEqual(self.zweites(), ("bbb", True))
        self.assertFalse(os.path.exists(k.LOGIN_TMP))
        self.assertEqual(k.aktiv(), "aaa")
        c = k.lies(k.CRED); c["claudeAiOauth"]["refreshToken"] = "NEU"; k.schreibe(k.CRED, c)
        k.wechsle("bbb"); self.assertEqual(k.aktiv(), "bbb")
        self.assertEqual(k.lies(k.CRED)["mcpOAuth"], {"x": 1})
        self.assertEqual(k.lies(k.CONF)["projects"], {"ü": 1})
        k.wechsle("aaa")
        self.assertEqual(k.lies(k.CRED)["claudeAiOauth"]["refreshToken"], "NEU")
        self.assertEqual(os.stat(k.CRED).st_mode & 0o777, 0o600)
        self.assertFalse(os.path.exists(k.CONF + ".lock"))
    def test_abgelaufen_und_kaputt_laesst_alten_login(self):
        self.zweites(ablauf=1000)
        self.assertTrue(k.liste()[0]["abgelaufen"])
        for u in ("bbb", "gibtsnicht", "../x"):
            with self.assertRaises(k.KontoFehler): k.wechsle(u)
        self.assertEqual(k.aktiv(), "aaa")
    def test_halber_login_wird_nicht_gespeichert(self):
        c = k.lies(k.CRED); c["claudeAiOauth"]["accountUuid"] = "zzz"; k.schreibe(k.CRED, c)
        self.assertIsNone(k.sichere_aktiven()); self.assertEqual(k.liste(), [])
    def test_fehler_beim_schreiben_rollt_zurueck(self):
        self.zweites(); echt = k.schreibe
        def f(p, *a, **kw):
            if p == k.CONF: raise OSError("voll")
            return echt(p, *a, **kw)
        k.schreibe = f
        try:
            with self.assertRaises(OSError): k.wechsle("bbb")
        finally: k.schreibe = echt
        self.assertEqual(k.aktiv(), "aaa")
    def test_name_bleibt_und_entfernen(self):
        k.sichere_aktiven(); k.umbenennen("aaa", "Haupt")
        c = k.lies(k.CRED); c["claudeAiOauth"]["accessToken"] = "q"; k.schreibe(k.CRED, c)
        k.sichere_aktiven(); self.assertEqual(k.liste()[0]["name"], "Haupt")
        with self.assertRaises(k.KontoFehler): k.entfernen("aaa")
    def test_zentrale_protokoll_und_loeschen(self):
        import protokoll as p, uuid, subprocess
        ids = [str(uuid.uuid4()) for _ in range(6)]; alt, leer, offen, frisch, fremd, laeuft = ids
        o = H + "/.claude/projects/-x"; os.makedirs(o + "/" + alt)
        def z(typ, inhalt, **k): return json.dumps({"type": typ, "timestamp": "2026-12-19T16:42:27.131Z", "message": {"content": inhalt}, **k}) + "\n"
        for i in ids:
            with open(f"{o}/{i}.jsonl", "w") as f:
                f.write(json.dumps({"type": "custom-title", "customTitle": "Zentrale"}) + "\nkaputt\n")
                if i != leer:
                    f.write(z("user", [{"type": "text", "text": "Mach Neustart"}]) + z("user", [{"type": "tool_result", "content": "GEHEIM"}]) + z("user", "x", isMeta=True)
                            + z("assistant", [{"type": "tool_use", "name": "Bash", "input": {"command": "python3 /a/steuern.py neustart"}}, {"type": "text", "text": "Läuft"}]))
            if i != frisch: os.utime(f"{o}/{i}.jsonl", (1, 1))
            if i != fremd: p.merke(i); p.merke(i)
        p.merke("../../x"); self.assertEqual(len(p.gemerkte()), 5)
        da = lambda: {i for i in ids if os.path.exists(f"{o}/{i}.jsonl")}
        kind = subprocess.Popen(["sleep", "60"]); os.makedirs(H + "/.claude/sessions")
        k.schreibe(H + "/.claude/sessions/1.json", {"pid": kind.pid, "sessionId": laeuft})
        try:
            echt = p.schreibe                         # Protokoll geht nicht: nichts löschen
            def voll(*a): raise OSError("voll")
            p.schreibe = voll
            try: p.raeume_auf({offen})
            finally: p.schreibe = echt
            self.assertEqual(da(), set(ids)); self.assertIn(alt, p.gemerkte())
            p.schreibe(alt, f"{o}/{alt}.jsonl")       # schon protokolliert: nicht doppelt
            p.raeume_auf({offen, None})
        finally: kind.kill(); kind.wait()
        self.assertEqual(da(), {offen, frisch, fremd, laeuft}); self.assertFalse(os.path.exists(o + "/" + alt))
        self.assertEqual(set(p.gemerkte()), {offen, frisch, laeuft})
        (n,) = os.listdir(p.ORDNER); t = open(p.ORDNER + "/" + n).read()
        self.assertEqual((n, t.count("===")), ("zentrale-2026-12.txt", 1))
        for x in ("Du: Mach Neustart", "→ Cockpit: neustart", "Zentrale: Läuft", alt): self.assertEqual(t.count(x), 1, t)
        self.assertNotIn("GEHEIM", t); self.assertEqual(os.stat(p.ORDNER + "/" + n).st_mode & 0o777, 0o600)
    def test_jeder_text_ist_uebersetzt(self):
        import ast, re, sprache
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); n = 0
        for datei in ("cockpit.py", "konten.py", "protokoll.py", "steuern.py", "notizen.py", "leiste.py"):
            baum = ast.parse(open(os.path.join(d, datei)).read())
            drin = set()
            for x in ast.walk(baum):
                if isinstance(x, ast.Call) and getattr(x.func, "id", "") == "tr":
                    drin |= {id(y) for y in ast.walk(x)}
                    if isinstance(x.args[0], ast.Constant):
                        n += 1; self.assertIn(x.args[0].value, sprache.EN, f"{datei}:{x.lineno}")
            for x in ast.walk(baum):        # Oberflächentext ohne tr()
                if isinstance(x, ast.Call) and getattr(x.func, "attr", getattr(x.func, "id", "")) in (
                        "label", "melde", "frage", "set_tooltip_text", "zeilenknopf", "iconknopf", "knopf", "KontoFehler"):
                    for a in x.args:
                        if id(a) not in drin and isinstance(a, (ast.Constant, ast.JoinedStr)):
                            t = a.value if isinstance(a, ast.Constant) else "".join(v.value for v in a.values if isinstance(v, ast.Constant))
                            if isinstance(t, str): self.assertFalse(re.search("[äöüßÄÖÜ„]|[a-z] [a-z]", t), f"{datei}:{a.lineno} {t}")
        self.assertGreater(n, 250); feld = lambda t: sorted(set(re.findall(r"\{\d[^}]*\}", t)))
        for a, b in sprache.EN.items(): self.assertEqual(feld(a), feld(b), a); self.assertFalse(re.search("[äöüßÄÖÜ„]", b) and a != "Switch to English", b)
    def test_sprache_wahl(self):
        import sprache as l; alt = dict(os.environ)
        try:
            for x in ("LC_ALL", "LC_MESSAGES"): os.environ.pop(x, 0)
            for lang, soll in (("de_AT.UTF-8", "de"), ("en_US.UTF-8", "en"), ("fr_FR", "en"), ("", "en")):
                os.environ["LANG"] = lang; l.lade({}); self.assertEqual(l.aktuell, soll)
            l.lade({"sprache": "de"}); self.assertEqual(l.tr("Für später ({0})", 2), "Für später (2)")
            l.lade({"sprache": "quatsch"}); self.assertEqual(l.aktuell, "en"); self.assertEqual(l.tr("Für später ({0})", 2), "For later (2)")
            self.assertEqual(l.tr("{unbekannt} Name"), "{unbekannt} Name")
        finally: os.environ.clear(); os.environ.update(alt); l.setze("de")
    def test_session_lesen_grosse_datei(self):
        d = s.PROJEKTE + "/-a-b"; os.makedirs(d)
        with open(d + "/x.jsonl", "w") as f:
            f.write(json.dumps({"type": "user", "cwd": "/a/b", "message": {"content": "hallo"}}) + "\n")
            for i in range(800): f.write(json.dumps({"type": "user", "cwd": "/a/b/c", "message": {"content": [{"type": "tool_result", "content": "y" * 1000}]}}) + "\n")
            f.write(json.dumps({"type": "ai-title", "aiTitle": "Titel"}) + "\n")
        open(d + "/leer.jsonl", "w").write('{"type":"mode"}\n')
        a = s.alle(); self.assertEqual(len(a), 1)
        self.assertEqual((a[0]["titel"], a[0]["cwd"], a[0]["letzter"]), ("Titel", "/a/b", "hallo"))
class Ende(unittest.TestCase):
    def test_arten(self):
        d = s.PROJEKTE + "/-e"; os.makedirs(d, exist_ok=True)
        U = lambda t, **k: {"type": "user", "message": {"content": t}, **k}
        A = {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}}
        L = {**A, "isApiErrorMessage": True, "error": "rate_limit", "quotaLimits": {"resetsAt": 5}}
        F = {**A, "isApiErrorMessage": True, "error": "server_error"}
        for zeilen, soll in (([U("a"), A], None), ([U("a"), L, U("<command-name>/x"), {"type": "system"}], "limit"),
                             ([L, U("weiter", isMeta=True), A], None), ([L, U("weiter")], None), ([A, F], "fehler"),
                             ([A, U([{"type": "text", "text": "[Request interrupted by user for tool use]"}])], "abbruch"),
                             ([A, {**L, "isSidechain": True}], None)):
            with open(d + "/z.jsonl", "w") as f: f.write("\n".join(map(json.dumps, zeilen)) + "\n")
            e = s.ende("z"); self.assertEqual(e and e["art"], soll, zeilen)
        self.assertIsNone(s.ende("fehlt"))
unittest.main()
