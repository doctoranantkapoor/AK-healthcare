"""'Get ready for your video call' checklist (improvement run 2026-12-15 6:43 PM; idea from MDLIVE/Cigna, the US
telehealth.hhs.gov "Preparing for a video visit" and the American Heart Association's checklist). On a confirmed video
booking, until its call window closes or the call is over, the booking page lists 8 things to tick; the ticks stay on
the phone (localStorage), nothing is sent to the server. Not on clinic visits, unconfirmed, cancelled or past calls.
Hindi for every new line. Run with NEWF=1 (booking 1 = Test Patient's confirmed video call now, 4 = in a few hours)."""
import json, os, re, subprocess, sys, requests
from datetime import timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


p1, p2, o1 = s("tok-p1"), s("tok-p2"), s("tok-o1")
F = lambda x, u: x.get(B + u)
import ak_app as A, ak_home as H, ak_ready as R  # ak_app first: it loads the others
bk = lambda i: next(b for b in json.loads(requests.get(B + "/fake/bookings").text) if b["id"] == i)
setb = lambda i, **kw: requests.post(B + f"/fake/booking/{i}", json=kw)
HERE = os.path.dirname(os.path.abspath(__file__))


def card(t):
    m = re.search(r'<div class="card rdc" id="ready"[^>]*>(.*?)</div></div>', t, re.S)
    return m.group(1) if m else ""


# ---------------------------------------------------------------- shown on a confirmed video call
t = F(p1, "/booking/1").text
c = card(t)
check("confirmed video call (now): checklist card", "<h3>Get ready for your video call</h3>" in c, t[:300])
check("8 things to tick", c.count('type="checkbox" data-k=') == 8 == len(R.ITEMS), c.count('type="checkbox"'))
for k, txt, _ in R.ITEMS:
    check(f"item '{k}' is there", f'data-k="{k}"><span>{txt}</span>' in c, txt)
check("link: test the camera and microphone", '<a class="link" href="/call-test">Test now</a>' in c)
check("link: add a report", '<a class="link" href="/reports">Add a report</a>' in c)
check("link: write it for the doctor (pre-visit form)", '<a class="link" href="#intake">Write it for the doctor</a>' in c)
check("the pre-visit form has id=intake for that link", 'id="intake"' in t)
check("counter 'Ready: 0/8' and a hidden 'You are ready'", '<span>Ready:</span> <b class="rdn">0</b>/8' in c
      and '<div class="rdok" hidden>✓ You are ready for your call.</div>' in c, c[-400:])
check("says the ticks stay on this phone", "Your ticks stay on this phone only." in c)
check("nothing is sent to the server: no form in the card", "<form" not in c and "fetch(" not in R.READY_JS)
check("ticks are kept per booking on the phone", "'akrd-'+c.getAttribute('data-b')" in R.READY_JS and 'data-b="1"' in t)
i_call, i_ready, i_intake = t.find("Your video call is confirmed"), t.find('id="ready"'), t.find('id="intake"')
check("order: call card, then the checklist, then the pre-visit form", -1 < i_call < i_ready < i_intake, (i_call, i_ready, i_intake))
check("call later today: checklist too", "Get ready for your video call" in F(p1, "/booking/4").text)

# ---------------------------------------------------------------- not shown
check("clinic visit: no checklist", 'id="ready"' not in F(p1, "/booking/3").text)
check("unpaid clinic visit: no checklist", 'id="ready"' not in F(p1, "/booking/2").text)
check("someone else's booking: not shown", 'id="ready"' not in F(p2, "/booking/1").text)
orig4 = bk(4)
setb(4, status="awaiting_payment")
check("video call not confirmed yet (call the clinic first): no checklist", 'id="ready"' not in F(p1, "/booking/4").text)
setb(4, status="cancelled")
check("cancelled video call: no checklist", 'id="ready"' not in F(p1, "/booking/4").text)
past = (A.now() - timedelta(hours=2)).isoformat()
setb(4, status="confirmed", starts_at=past)
check("call time over (2 hours ago): no checklist", 'id="ready"' not in F(p1, "/booking/4").text)
setb(4, status=orig4["status"], starts_at=orig4["starts_at"])
check("back to normal: checklist again", 'id="ready"' in F(p1, "/booking/4").text)
check("show(): finished call → no", not R.show(dict(kind="video", status="confirmed", starts_at=orig4["starts_at"]), True))
check("show(): clinic visit → no", not R.show(dict(kind="appointment", status="confirmed", starts_at=orig4["starts_at"]), False))

# ---------------------------------------------------------------- Hindi
d = json.loads(A.hi_json())
miss = [en for en, _ in R.HI_PAIRS if H._hash(en) not in d]
check("every new line has Hindi", not miss, miss)
check("Hindi uses plain words (no परामर्श/निदान/उपकरण)", not any(w in hi for _, hi in R.HI_PAIRS for w in ("परामर्श", "निदान", "उपकरण", "सुनिश्चित")))
for en in ("Add a report", "Get ready for your video call", "Test now"):
    check(f"Hindi for '{en}'", H._hash(en) in d)
out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180,
                     env=dict(os.environ, HI_PAGES=json.dumps([["/booking/1", "tok-p1"]]))).stdout
for line in out.strip().splitlines():
    page, _, left = line.partition(" ")
    rest = [w for w in json.loads(left.strip() or "[]") if w not in ("Test Patient",) and not re.search("[\u0900-\u097F]", w)]  # Hindi lines that keep the button word ‘Allow’
    check(f"Hindi page {page}: no English left", not rest, rest)
check("Hindi scan ran", bool(out.strip()), out[-300:])

# ---------------------------------------------------------------- ticking in a browser
pw = subprocess.run(["node", os.path.join(HERE, "ready_pw.js")], capture_output=True, text=True, timeout=180,
                    env=dict(os.environ, NODE_PATH=subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()))
for line in pw.stdout.strip().splitlines():
    name, _, res = line.rpartition(" ")
    check("browser: " + name, res == "ok", line)
check("browser test ran", "ok" in pw.stdout, (pw.stdout + pw.stderr)[-400:])

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
