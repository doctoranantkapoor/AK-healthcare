"""Sleep, walking and exercise, calm breathing (NEWF=1 harness, fresh start)."""
import re, sys, requests
B = "http://localhost:5056"; ok = fail = 0
def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])
def s(w):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); return x
def text(r): return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text).replace("&nbsp;", " "))
def flash(r): return r.headers.get("Set-Cookie", "")
p1, p2 = s("tok-p1"), s("tok-p2")
G = lambda x, u: x.get(B + u, allow_redirects=False)
P = lambda x, u, d: x.post(B + u, data=d, allow_redirects=False)
t = text(G(p1, "/health/body"))
check("health hub rows", "Sleep" in t and "Walking and exercise" in t and "Calm breathing" in t, t[:300])
# sleep
t = text(G(p1, "/sleep"))
check("sleep page empty", "How long did you sleep?" in t and "Last 7 nights" not in t and "Tell your doctor if" in t, t[:300])
r = P(p1, "/sleep/save", {"h": "7", "m": "30", "q": "3", "night": "0"})
check("sleep saved", "Sleep saved" in flash(r), flash(r))
t = text(G(p1, "/sleep"))
check("sleep summary", "7 h 30 min" in t and "1 of 1 night with 7 hours or more" in t and "Good. Most adults" in t, t[:600])
check("sleep button Update", ">Update<" in G(p1, "/sleep").text)
P(p1, "/sleep/save", {"h": "5", "m": "0", "q": "1", "night": "1"})
t = text(G(p1, "/sleep"))
check("two nights average 6 h 15 min, short", "6 h 15 min" in t and "A little short" in t and "1 of 2 nights" in t, t[:600])
P(p1, "/sleep/save", {"h": "8", "m": "45", "night": "0"})
t = text(G(p1, "/sleep"))
check("update last night (no quality)", "8 h 45 min" in t, t[:600])
for bad in ({"h": "20", "m": "0"}, {"h": "7", "m": "10"}, {"h": "x"}, {"h": "7", "m": "0", "night": "5"}):
    check(f"sleep bad {bad}", "Please pick the hours" in flash(P(p1, "/sleep/save", bad)))
check("other patient sees nothing", "Last 7 nights" not in text(G(p2, "/sleep")))
# move
t = text(G(p1, "/move"))
check("move page", "Walking and exercise" in t and "0 minutes" in t and "150 more minutes" in t, t[:400])
check("+10", "Added 10 minutes" in flash(P(p1, "/move/add", {"d": "10"})))
check("+30", "Added 30 minutes" in flash(P(p1, "/move/add", {"d": "30"})))
t = text(G(p1, "/move"))
check("40 minutes today", "40 minutes" in t and "40 of 150 minutes" in t and "110 more minutes" in t, t[:500])
r = P(p1, "/move/save", {"minutes": "160", "steps": "4321"})
t = text(G(p1, "/move"))
check("exact save + steps + goal", "160 minutes" in t and "4,321 steps" in t and "You reached 150 minutes" in t, t[:500])
check("move bad minutes", "check the numbers" in flash(P(p1, "/move/save", {"minutes": "800"})))
check("move bad steps", "numbers only" in flash(P(p1, "/move/save", {"minutes": "10", "steps": "abc"})))
check("+ adds to steps kept", "4,321 steps" in (P(p1, "/move/add", {"d": "10"}) and text(G(p1, "/move"))))
check("other patient move empty", "0 minutes" in text(G(p2, "/move")))
# breathe
r = G(p1, "/breathe"); t = text(r)
check("breathe page", "Calm breathing" in t and "Start" in t and "14416" in t and 'name="brm"' in r.text, t[:300])
# report and export
t = text(G(p1, "/report"))
check("report daily habits", "Daily habits" in t and "Sleep:" in t and "Active minutes:" in t and "steps" in t, t[t.find("Daily"):t.find("Daily") + 300])
r = G(p1, "/export")
check("export has sleep and activity", '"sleep"' in r.text and '"activity"' in r.text, r.text[:200])
print(f"\n{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
