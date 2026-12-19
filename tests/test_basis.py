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
