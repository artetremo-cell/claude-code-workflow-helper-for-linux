"""Neustart über steuern.py: Warnung, Übergehen, alles wieder da. Braucht ein eigenes DISPLAY."""
import json, os, signal, subprocess, sys, tempfile, time
D = os.path.dirname(os.path.abspath(__file__)); H = tempfile.mkdtemp(prefix="cockpit-"); R = os.path.dirname(D)
os.environ.update(HOME=H, COCKPIT_CLAUDE=D + "/fake_claude.py", COCKPIT_ID="x.test.Neu" + str(os.getpid()), COCKPIT_PAUSE="2")
os.environ.pop("LC_ALL", 0); os.environ.pop("LC_MESSAGES", 0); os.environ["LANG"] = "de_DE.UTF-8"
os.makedirs(H + "/.claude"); os.makedirs(H + "/Ordner X")
json.dump({"claudeAiOauth": {"accessToken": "a", "refreshToken": "ra", "accountUuid": "aaa", "subscriptionType": "pro"}}, open(H + "/.claude/.credentials.json", "w"))
json.dump({"oauthAccount": {"accountUuid": "aaa", "emailAddress": "eins@x"}, "projects": {}}, open(H + "/.claude.json", "w"))
def ruf(*a):
    p = subprocess.run([sys.executable, R + "/steuern.py", *a], capture_output=True, text=True); return p.returncode, p.stdout
def bis(name, ok, zeit=60):
    ab = time.time()
    while not ok():
        assert time.time() - ab < zeit, "Zeit um: " + name + str(ruf("liste"))
        time.sleep(.2)
    print("ok ", name, round(time.time() - ab, 1), flush=True)
def cockpits():
    r = []
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            a = open(f"/proc/{p}/cmdline").read().split("\0")
            if H + "/Ordner X" in a and a[0] != "/bin/sh": r.append((int(p), a))
        except OSError: pass
    return r
alt = subprocess.Popen([sys.executable, R + "/cockpit.py", "--ordner", H + "/Ordner X", "--zentrale"])
try:
    bis("start", lambda: ruf("liste")[0] == 0)
    assert ruf("neu", "--name", "Langer Job", "--auftrag", "hallo")[0] == 0
    bis("bereit", lambda: "Langer Job – bereit" in ruf("liste")[1])
    ruf("sende", "Langer", "arbeite"); bis("arbeitet", lambda: "Langer Job – arbeitet" in ruf("liste")[1])
    code, text = ruf("neustart"); assert code == 1 and "Langer Job" in text and "--trotzdem" in text, text
    time.sleep(4); assert alt.poll() is None and ruf("liste")[0] == 0     # Warnung heißt: nichts passiert
    ruf("sende", "Langer", "arbeite")
    bis("arbeitet wieder", lambda: "Langer Job – arbeitet" in ruf("liste")[1])
    code, text = ruf("neustart", "--trotzdem"); assert code == 0 and "Langer Job" in text, text
    assert "läuft schon" in ruf("neustart")[1]
    bis("beendet", lambda: alt.poll() is not None)
    bis("neues cockpit", lambda: any("cockpit.py" in " ".join(a) for _, a in cockpits()))
    neu, args = cockpits()[0]; assert neu != alt.pid and args[2:5] == ["--ordner", H + "/Ordner X", "--zentrale"], args
    bis("session wieder da", lambda: "Langer Job – bereit" in ruf("liste")[1])
    starts = [x["args"] for x in map(json.loads, open(H + "/log")) if "start" in x]
    assert any(a[:4] == ["--remote-control", "Langer Job", "--name", "Langer Job"] and "--resume" in a for a in starts), starts
    assert sum("Zentrale" in a for a in starts) == 2
    # ohne laufende Arbeit: keine Warnung
    code, text = ruf("neustart"); assert code == 0 and "Unterbrochen" not in text, text
    bis("zweiter neustart", lambda: cockpits() and cockpits()[0][0] != neu)
    bis("erreichbar", lambda: "Langer Job – bereit" in ruf("liste")[1])
    print("Neustart-Test fertig")
finally:
    for p, _ in cockpits(): os.kill(p, signal.SIGTERM)
    if alt.poll() is None: alt.kill()
