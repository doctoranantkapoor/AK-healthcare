"""Six video-call booking fixes (owner 2026-12-21: "Make all six video call booking fixes"; detail audit 3, ASK a–f).
(a) My video calls name each call's doctor. (b) /telehealth's header names the chosen doctor ("Video call with a doctor"
before one is chosen) and the choice survives the family page and error returns. (c) On the call day Start video call
sits at the top of the booking page under "Starts in", and Home puts the upcoming card above Health alerts. (d) A phone
video call keeps Booked, Called, Paid, Confirmed, Video call after the reception confirms it. (e) No Add to calendar on
a video call before it is confirmed. (f) The call screen shows the patient's own camera before "Call Dr. …"
(vcfix_pw.js). No database change. Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = "http://localhost:5056"; ok = fail = 0
IST = ZoneInfo("Asia/Kolkata")


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aklq", "1")
    return x


def setb(bid, **kw):
    requests.post(f"{B}/fake/booking/{bid}", json=kw)


def card(t, cls):
    """The HTML of the first card whose class list starts with cls."""
    i = t.find(f'<div class="{cls}')
    return t[i:i + 6000] if i >= 0 else ""


p1, anon = s("tok-p1"), s()
import ak_app as A, ak_home as H, ak_vcfix as V, ak_paylater as PL  # ak_app first: it loads the others
HI = json.loads(A.hi_json())
HERE = os.path.dirname(os.path.abspath(__file__))
NODE = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
now = datetime.now(IST)

# ---------------------------------------------------------------- (a) My video calls name each call's doctor
setb(4, doctor="Dr. Siddharth Kapoor", amount=500)
t = p1.get(B + "/telehealth").text
rows = re.findall(r'<a class="item rowlink" href="/booking/(\d+)">(.*?)</a>', card(t, "card"))
mine = dict(rows)
check("(a) My video calls lists the two video calls", set(mine) == {"1", "4"}, list(mine))
check("(a) Dr. Anil's call names him", "<span>Dr. Anil Kapoor</span> · ₹1,500" in mine.get("1", ""), mine.get("1"))
check("(a) Dr. Siddharth's call names him", "<span>Dr. Siddharth Kapoor</span> · ₹500" in mine.get("4", ""), mine.get("4"))

# ---------------------------------------------------------------- (b) the header names the chosen doctor
h1 = lambda x: (re.search(r"<h1>([^<]*)</h1>", x) or [None, ""])[1]
check("(b) /telehealth before choosing: 'Video call with a doctor'", h1(t) == "Video call with a doctor", h1(t))
check("(b) ... the browser tab says the same", "<title>Video call with a doctor · AK Healthcare" in t)
check("(b) ... Dr. Anil is still picked in the form", 'name="service" value="video"' in t)
ts = p1.get(B + "/telehealth?doc=sid").text
ta = p1.get(B + "/telehealth?doc=anil").text
check("(b) Dr. Siddharth chosen: his name in the header", h1(ts) == "Video call with Dr. Siddharth Kapoor" and 'name="service" value="video_sid"' in ts, h1(ts))
check("(b) Dr. Anil chosen: his name in the header", h1(ta) == "Video call with Dr. Anil Kapoor" and 'name="service" value="video"' in ta, h1(ta))
check("(b) the doctor choice links both name the doctor", 'href="/telehealth?doc=anil"' in t and 'href="/telehealth?doc=sid"' in t)
check("(b) Hindi for 'Video call with a doctor'", HI.get(H._hash("Video call with a doctor")) == "डॉक्टर से वीडियो कॉल")
check("(b) Dr. Anil's video buttons open his page (doctor page, booking again, AI buttons)",
      'href="/telehealth?doc=anil"' in anon.get(B + "/doctors/anil").text
      and 'href="/telehealth?doc=anil">Video call Dr. Anil' in open(A.__file__).read() and 'href="/telehealth">' not in open(A.__file__).read())
# the family page keeps the chosen doctor
fam_link = re.search(r'href="(/family\?next=[^"]+)"', ts)
check("(b) Siddharth page: the family link keeps him", fam_link and fam_link.group(1) == "/family?next=/telehealth%3Fdoc%3Dsid", fam_link and fam_link.group(1))
ft = p1.get(B + "/family?next=/telehealth?doc=sid").text
check("(b) ... the family form remembers where to go back", 'name="next" value="/telehealth?doc=sid"' in ft)
r = p1.post(B + "/family/add", data={"name": "Asha", "relation": "child", "next": "/telehealth?doc=sid"}, allow_redirects=False)
check("(b) ... after adding someone: back to Dr. Siddharth's video page", r.headers.get("Location") == "/telehealth?doc=sid", (r.status_code, r.headers.get("Location")))
ts2 = p1.get(B + "/telehealth?doc=sid").text
check("(b) ... and Dr. Siddharth is still chosen there", h1(ts2) == "Video call with Dr. Siddharth Kapoor" and "Asha" in ts2)
r = p1.post(B + "/family/add", data={"name": "Ravi", "relation": "parent", "next": "https://evil.example/"}, allow_redirects=False)
check("(b) ... any other address is not followed", r.headers.get("Location") == "/family", r.headers.get("Location"))
r = p1.post(B + "/book", data={"service": "video_sid", "phone": ""}, allow_redirects=False)
check("(b) a mistake on Dr. Siddharth's form goes back to his page", r.headers.get("Location") == "/telehealth?doc=sid", r.headers.get("Location"))
r = p1.post(B + "/book", data={"service": "video", "phone": ""}, allow_redirects=False)
check("(b) a mistake on Dr. Anil's form goes back to his page", r.headers.get("Location") == "/telehealth?doc=anil", r.headers.get("Location"))
setb(4, doctor="Dr. Anil Kapoor", amount=1500)

# ---------------------------------------------------------------- (c) Start video call at the top on the call day
t1 = p1.get(B + "/booking/1").text  # booking 1: a confirmed video call whose time is now (the call can start)
summ = card(t1, "card bk")
summ = summ[:summ.find('<ol class="steps4"')] if '<ol class="steps4"' in summ else summ
check("(c) call time: Start video call in the top card", 'class="callnow"' in summ and 'href="/call/1">📹 Start video call</a>' in summ)
check("(c) ... with who is called", "Dr. Anil Kapoor will be called inside this app." in summ)
check("(c) ... only one Start button on the page", t1.count('href="/call/1"') == 1, t1.count('href="/call/1"'))
check("(c) ... the lower card still says the call is confirmed and recorded",
      "Your video call is confirmed" in t1 and "This consultation is recorded for your medical record." in t1)
check("(c) ... the top button comes before the progress steps", 0 < t1.find('class="callnow"') < t1.find('class="steps4"'))
# later today, before the button turns on
st = now + timedelta(minutes=40)
same_day = (st - timedelta(minutes=10)).date() == now.date()
setb(4, starts_at=st.isoformat(), status="confirmed")
t4 = p1.get(B + "/booking/4").text
if same_day:
    top4 = card(t4, "card bk")
    check("(c) later today: a waiting Start button at the top", 'class="callnow"' in top4 and 'disabled>📹 Start video call</button>' in top4)
    check("(c) ... 'Starts in' right above it", 0 < top4.find('class="soon"') < top4.find('class="callnow"'))
    check("(c) ... says when it turns on", "<span>The button turns on at</span>" in top4 and "<span>, 10 minutes before your time.</span>" in top4)
    check("(c) ... no second waiting button lower down", "disabled>Start video call</button>" not in t4)
    check("(c) ... the page still reloads itself when the button turns on", "location.reload()" in t4)
else:
    print("NOTE late evening: the 40-minute case falls on tomorrow; checked as another day")
# another day: the button stays in the lower card, as before
tom = (now + timedelta(days=1)).replace(hour=11, minute=0, second=0, microsecond=0)
setb(4, starts_at=tom.isoformat())
t4 = p1.get(B + "/booking/4").text
check("(c) another day: nothing at the top", 'class="callnow"' not in t4)
check("(c) another day: the waiting button stays in the confirmed card", "disabled>Start video call</button>" in t4)
check("(c) clinic visit today: no video button at the top", 'class="callnow"' not in p1.get(B + "/booking/6").text)
check("(c) Hindi for the new line", HI.get(H._hash(", 10 minutes before your time.")) == ", आपके समय से 10 मिनट पहले।")
# Home: the upcoming card comes before Health alerts on the call day
home = p1.get(B + "/").text
check("(c) Home on the call day: upcoming card above Health alerts",
      0 < home.find('class="card upc"') < home.find("Health alerts"), (home.find('class="card upc"'), home.find("Health alerts")))
check("(c) ... with the Start video call button", 'href="/call/1">📹 Start video call</a>' in card(home, "card upc"))
check("(c) ... still only one upcoming card", home.count('class="card upc"') == 1)
setb(1, starts_at=tom.isoformat())  # no call today any more: the next booking is today's clinic visit
home = p1.get(B + "/").text
check("(c) Home on other days: Health alerts first, as before",
      0 < home.find("Health alerts") < home.find('class="card upc"'), (home.find("Health alerts"), home.find('class="card upc"')))
check("(c) call_day(): only a confirmed video call today", V.call_day({"kind": "video", "status": "confirmed", "starts_at": now.isoformat()})
      and not V.call_day({"kind": "video", "status": "awaiting_payment", "starts_at": now.isoformat()})
      and not V.call_day({"kind": "appointment", "status": "confirmed", "starts_at": now.isoformat()})
      and not V.call_day({"kind": "video", "status": "confirmed", "starts_at": (now - timedelta(minutes=61)).isoformat()}))
setb(1, starts_at=now.isoformat())

# ---------------------------------------------------------------- (d) the same 5 steps before and after confirming
steps = lambda x: re.findall(r'<li class="(done|now|)"><span class="dot"></span><span>([^<]+)</span></li>', x)
FIVE = ["Booked", "Called", "Paid", "Confirmed", "Video call"]
setb(4, status="awaiting_confirmation", pay_id=None, paid_at=None, pay_later=False, utr=None)
s4 = steps(p1.get(B + "/booking/4").text)
check("(d) after 'I have called': 5 steps, Called done", [x[1] for x in s4] == FIVE and s4[1][0] == "done" and s4[2][0] == "now", s4)
setb(4, utr=PL.paid_mark({"id": 4}))
s4 = steps(p1.get(B + "/booking/4").text)
check("(d) after 'I have paid': Paid done, Confirmed next", [x[1] for x in s4] == FIVE and s4[2][0] == "done" and s4[3][0] == "now", s4)
setb(4, status="confirmed", pay_later=True, paid_at=now.isoformat(), utr=PL.paid_mark({"id": 4}))
s4 = steps(p1.get(B + "/booking/4").text)
check("(d) reception confirmed + money in: still the same 5 steps", [x[1] for x in s4] == FIVE, s4)
check("(d) ... Booked, Called, Paid, Confirmed done; Video call next", [x[0] for x in s4] == ["done", "done", "done", "done", "now"], s4)
setb(4, utr=None)
s4 = steps(p1.get(B + "/booking/4").text)
check("(d) ... also when no 'I have paid' mark was left", [x[1] for x in s4] == FIVE and s4[2][0] == "done", s4)
s1 = steps(p1.get(B + "/booking/1").text)
check("(d) an old booking paid online keeps its 4 steps", [x[1] for x in s1] == ["Booked", "Paid", "Confirmed", "Video call"], s1)
check("(d) a clinic visit keeps its own steps", [x[1] for x in steps(p1.get(B + "/booking/3").text)] == ["Booked", "Paid", "Confirmed", "Visit"])

# ---------------------------------------------------------------- (e) Add to calendar only once a video call is confirmed
CAL = "Add to calendar</summary>"
setb(4, status="awaiting_payment", pay_later=False, paid_at=None, utr=None)
check("(e) video call, call the clinic first: no Add to calendar", CAL not in p1.get(B + "/booking/4").text)
setb(4, status="awaiting_confirmation")
check("(e) video call, called the clinic: no Add to calendar", CAL not in p1.get(B + "/booking/4").text)
setb(4, utr=PL.paid_mark({"id": 4}))
check("(e) video call, waiting for the reception: no Add to calendar", CAL not in p1.get(B + "/booking/4").text)
setb(4, status="confirmed", pay_later=True, paid_at=now.isoformat())
check("(e) video call confirmed: Add to calendar shows", CAL in p1.get(B + "/booking/4").text)
check("(e) confirmed clinic visit: Add to calendar shows, as before", CAL in p1.get(B + "/booking/3").text)
check("(e) unconfirmed clinic visit: unchanged (still shows)", CAL in p1.get(B + "/booking/2").text)

# ---------------------------------------------------------------- (f) the call screen
tc = p1.get(B + "/call/1").text
check("(f) the call screen asks for the own picture first", "preview();" in tc and "This is you. The doctor will see you like this." in tc)
check("(f) the preview is video only and muted (no sound back)", "mv.muted=true;mv.srcObject=new MediaStream(local.getVideoTracks())" in tc)
check("(f) the recording notice is still on the call screen", "This consultation is recorded for your medical record." in tc)
check("(f) the doctor's screen has no preview", "preview()" not in s("tok-o1").get(B + "/call/answer/999").text)
for en, hi in V.HI_PAIRS:
    check(f"Hindi: {en[:50]}", HI.get(H._hash(en)) == hi)
lg = A.LG_JS
check("Hindi: the call screen's intro, call button and ringing lines have rules",
      "Video consultation with (.+)" in lg and "📞 Call (Dr\\. .+)" in lg and "Ringing (Dr\\. .+)…" in lg)
for mode in ("good", "deny", "hi"):
    env = dict(os.environ, NODE_PATH=NODE, MODE=mode)
    out = subprocess.run(["node", os.path.join(HERE, "vcfix_pw.js")], capture_output=True, text=True, timeout=180, env=env)
    lines = [l for l in out.stdout.splitlines() if l.strip()]
    check(f"(f) browser {mode}: {len(lines)} checks", len(lines) >= 5 and all(l.endswith(" ok") for l in lines), out.stdout[-600:] + out.stderr[-400:])

# ---------------------------------------------------------------- Hindi scan of the changed pages
setb(4, status="confirmed", starts_at=(now + timedelta(minutes=40)).isoformat())
pages = [["/telehealth", "tok-p1"], ["/telehealth?doc=sid", "tok-p1"], ["/booking/1", "tok-p1"], ["/booking/4", "tok-p1"], ["/", "tok-p1"]]
out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=240,
                     env=dict(os.environ, NODE_PATH=NODE, HI_PAGES=json.dumps(pages)))
left = []
for l in out.stdout.splitlines():  # "page [..]": a line with Hindi in it ('Allow' is the phone's own word) or a name is fine
    pg, _, arr = l.partition(" ")
    try:
        items = json.loads(arr or "[]")
    except ValueError:
        left.append(l); continue
    left += [f"{pg}: {x}" for x in items if not re.search("[\u0900-\u097F]", x)]
check("Hindi: no English left on the changed pages", out.returncode == 0 and not left, out.stdout[-900:] + out.stderr[-300:])

print(f"\n{ok} passed, {fail} failed")
