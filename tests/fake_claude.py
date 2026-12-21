#!/usr/bin/env python3
"""Tut so, als wäre es Claude Code: Statusdatei, Transkript, Eingaben mitschreiben."""
import json, os, signal, sys, termios, time, tty, uuid
H = os.environ["HOME"]; a = sys.argv[1:]
def log(x):
    with open(H + "/log", "a") as f: f.write(json.dumps(x) + "\n")
if a[:2] == ["auth", "login"]:
    d = os.environ["CLAUDE_CONFIG_DIR"]
    json.dump({"claudeAiOauth": {"accessToken": "b", "refreshToken": "rb", "accountUuid": "bbb", "subscriptionType": "max"}}, open(d + "/.credentials.json", "w"))
    json.dump({"oauthAccount": {"accountUuid": "bbb", "emailAddress": "zwei@x"}}, open(d + "/.claude.json", "w"))
    sys.exit(0)
sid = a[a.index("--resume") + 1] if "--resume" in a else str(uuid.uuid4())
konto = json.load(open(H + "/.claude/.credentials.json"))["claudeAiOauth"]["accountUuid"]
log({"start": sid, "args": a, "konto": konto})
sd = H + "/.claude/sessions"; os.makedirs(sd, exist_ok=True); sf = f"{sd}/{os.getpid()}.json"
start = open("/proc/self/stat").read().rsplit(")", 1)[1].split()[19]
def st(s):
    json.dump({"pid": os.getpid(), "sessionId": sid, "procStart": start, "status": s, "statusUpdatedAt": int(time.time() * 1000), "name": a[a.index("--remote-control") + 1] if "--remote-control" in a else a[a.index("--name") + 1] if "--name" in a else "Fake " + sid[:4], **({} if os.path.exists(H + "/kein_rc") else {"bridgeSessionId": "x"})}, open(sf + ".t", "w")); os.replace(sf + ".t", sf)
def ende(*_): os.unlink(sf); log({"ende": sid}); os._exit(0)
signal.signal(signal.SIGTERM, ende); tty.setraw(0); st("idle"); print("bereit", sid, konto, "https://example.org/x.", "\r")
p = H + "/.claude/projects/" + os.getcwd().replace("/", "-").replace(".", "-").replace("_", "-"); os.makedirs(p, exist_ok=True)
puf = b""
while True:
    puf += os.read(0, 4096)
    if puf.endswith(b"\r"):
        t = puf.decode(); puf = b""; log({"eingabe": t, "sid": sid}); print(repr(t), "\r")
        if t.strip("\x13\r").startswith("/"): continue
        def z(**k):
            with open(f"{p}/{sid}.jsonl", "a") as f: f.write(json.dumps({"uuid": str(uuid.uuid4()), **k}) + "\n")
        with open(f"{p}/{sid}.jsonl", "a") as f: f.write(json.dumps({"type": "user", "cwd": os.getcwd(), "message": {"content": t.strip("\x13\r")}}) + "\n")
        if "arbeite" in t: st("busy"); time.sleep(4); st("idle")
        if "frage" in t: st("waiting")
        elif "kurz" in t or "Mach bitte" in t: st("busy"); time.sleep(.15); st("idle")
        if "hinten" in t: st("busy"); time.sleep(1.5); st("shell"); time.sleep(6); st("busy"); time.sleep(1.2); st("idle")
        if "limit" in t or "oberfehler" in t or "esc" in t:
            st("busy"); time.sleep(1.5)
            if "limit" in t: z(type="assistant", isApiErrorMessage=True, error="rate_limit", quotaLimits={"resetsAt": int(time.time()) + 7}, message={"content": [{"type": "text", "text": "You've hit your 5-hour limit"}]})
            elif "esc" in t: z(type="user", message={"content": [{"type": "text", "text": "[Request interrupted by user]"}]})
            else: z(type="assistant", isApiErrorMessage=True, error="server_error", message={"content": [{"type": "text", "text": "API Error"}]})
            st("idle")
        else: z(type="assistant", message={"model": "claude-x-1", "content": [{"type": "text", "text": "ok"}]})
