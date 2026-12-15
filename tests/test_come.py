"""'Will you come?' before a clinic visit (improvement run 2026-12-15 10:43; idea from Sehhaty). From 2 days before a
confirmed clinic visit until its time the patient says "Yes, I will come" or "I can't come"; "can't come" (and changing
back) pushes the owners; /manage shows the answer to every staff member; the day-before reminder asks for it; hidden
after "I have arrived", on video calls, unpaid or cancelled bookings and further ahead. Hindi for every new line.
Run with NEWF=1 (booking 6 = Test Patient's confirmed clinic visit with Dr. Anil in 50 minutes; pushes are recorded)."""
import json, os, re, subprocess, sys, requests
from datetime import timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hih import h, hidict
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


p1, p2, o1, s1 = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-s1")
G = lambda x, u: x.get(B + u, allow_redirects=False)
F = lambda x, u: x.get(B + u)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]
import ak_app as A, ak_come as CM  # ak_app first: it loads the others
P1 = "11111111-1111-4111-8111-111111111111"
bk = lambda i: next(b for b in json.loads(requests.get(B + "/fake/bookings").text) if b["id"] == i)
setb = lambda i, **kw: requests.post(B + f"/fake/booking/{i}", json=kw)
answer = lambda x, i, v: x.post(B + f"/booking/{i}/coming", data={"coming": v})


def flash(r):
    import html
    return html.unescape(" ".join(re.findall(r'class="toast[^"]*"[^>]*>(.*?)</', r.text, re.S)))


def card(t):
    m = re.search(r'<div class="card" id="coming">(.*?)</div>', t, re.S)
    return m.group(1) if m else ""


start6 = bk(6)["starts_at"]


def hi_scan(label):
    js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clinic_hi.js")
    out = subprocess.run(["node", js], capture_output=True, text=True, timeout=180,
                         env=dict(os.environ, HI_PAGES=json.dumps([["/booking/6", "tok-p1"]]))).stdout
    lines = out.strip().splitlines()
    check(f"Hindi scan ran ({label})", bool(lines), out[-300:])
    for line in lines:
        page, _, left = line.partition(" ")
        rest = [w for w in json.loads(left.strip() or "[]") if w not in ("Test Patient",)]
        check(f"Hindi page {page} ({label}): no English left", not rest, rest)

# ---------------------------------------------------------------- the question
t = F(p1, "/booking/6").text
c = card(t)
check("confirmed clinic visit in 50 minutes: 'Will you come?' card", "<h3>Will you come?</h3>" in c, c)
check("why it matters: the time can go to another patient", "If you can't come, the doctor can give this time to another patient." in c)
check("two buttons: Yes, I will come / I can't come",
      'name="coming" value="yes">✓ Yes, I will come</button>' in c and 'name="coming" value="no">I can\'t come</button>' in c)
check("the card comes before 'At the clinic?'", t.find('id="coming"') < t.find("At the clinic?"), (t.find('id="coming"'), t.find("At the clinic?")))
check("video call booking: no question", 'id="coming"' not in F(p1, "/booking/1").text)
hi_scan("the question")

# ---------------------------------------------------------------- answers
before = len(pushes())
r = answer(p1, 6, "yes")
check("yes: thank-you message", "Thank you. The clinic knows you will come." in flash(r), flash(r))
c = card(r.text)
check("yes: card says 'You will come ✓' with a way to change it", "You will come ✓" in c and "I can't come after all" in c, c)
check("yes: nobody is disturbed (no push)", len(pushes()) == before, pushes()[before:])
r = answer(p1, 6, "no")
check("no: message points to a new time or cancelling", "The clinic knows you can't come. Please pick a new time or cancel the booking." in flash(r), flash(r))
c = card(r.text)
check("no: card says 'You can't come', Change date or time, refund rules, change back",
      "You can't come" in c and "Change date or time" in c and 'href="/refunds"' in c and "I can come after all" in c, c)
pu = [x for x in pushes() if str(x.get("tag", "")) == "coming-6"]
check("no: every owner gets '📅 Patient can't come' that opens /manage",
      pu and pu[-1]["who"] == "owners" and pu[-1]["title"] == "📅 Patient can't come" and pu[-1]["url"] == "/manage"
      and "Test Patient" in pu[-1]["body"] and "Dr. Anil Kapoor" in pu[-1]["body"], pu)
hi_scan("after 'I can't come'")
n = len(pushes())
answer(p1, 6, "no")
check("the same answer again sends nothing", len(pushes()) == n)
answer(p1, 6, "yes")
pu = [x for x in pushes() if str(x.get("tag", "")) == "coming-6"]
check("back to yes: owners get '📅 Patient will come after all'", pu and pu[-1]["title"] == "📅 Patient will come after all", pu[-1:] if pu else pu)

# ---------------------------------------------------------------- the clinic's list
t = F(o1, "/manage").text
check("/manage (doctor): 'Will come' with the time of the answer", '<span class="chip good">Will come</span>' in t and "<span>Answered</span>" in t)
t = F(s1, "/manage").text
check("/manage (reception): sees the answer too", '<span class="chip good">Will come</span>' in t)
answer(p1, 6, "no")
check("/manage: 'Can't come' in amber after no", '<span class="chip warn">Can\'t come</span>' in F(o1, "/manage").text)

# ---------------------------------------------------------------- who and when
r = answer(p2, 6, "yes")
check("another patient can't answer for this booking", "Booking not found." in flash(r), flash(r))
check("... and the answer is unchanged", '<span class="chip warn">Can\'t come</span>' in F(o1, "/manage").text)
r = answer(p1, 1, "yes")
check("video call: refused with a plain message",
      "You can answer this from 2 days before a confirmed clinic visit until it starts." in flash(r), flash(r))
setb(6, starts_at=(A.now() + timedelta(days=3)).isoformat())
check("3 days ahead: no question yet", 'id="coming"' not in F(p1, "/booking/6").text)
r = answer(p1, 6, "yes")
check("3 days ahead: answer refused", "You can answer this from 2 days before" in flash(r), flash(r))
setb(6, starts_at=(A.now() - timedelta(minutes=5)).isoformat())
check("after the start time: no question", 'id="coming"' not in F(p1, "/booking/6").text)
setb(6, starts_at=(A.now() + timedelta(hours=30)).isoformat(), status="awaiting_payment")
check("unpaid booking: no question", 'id="coming"' not in F(p1, "/booking/6").text)
setb(6, status="cancelled")
check("cancelled booking: no question", 'id="coming"' not in F(p1, "/booking/6").text)
setb(6, starts_at=start6, status="confirmed")
p1.post(B + "/booking/6/arrived")
t = F(p1, "/booking/6").text
check("after 'I have arrived': the question goes away", 'id="coming"' not in t and "At the clinic ✓" in t)
t = F(o1, "/manage").text
check("/manage shows 'Arrived' instead of the answer", "<span>Arrived</span>" in t and "Can't come</span>" not in t.split("Arrived")[0][-400:])

# ---------------------------------------------------------------- the day-before reminder
r = requests.post(B + "/fake/run", json={"due_visit_reminders": [
    {"booking": 6, "user": P1, "kind": "day", "bkind": "appointment", "doctor": "Dr. Anil Kapoor", "starts_at": start6, "form": False},
    {"booking": 4, "user": P1, "kind": "day", "bkind": "video", "doctor": "Dr. Anil Kapoor", "starts_at": start6, "form": True}]}).json()
pv = {x["tag"]: x for x in r["pushes"] if str(x.get("tag", "")).startswith("visit-")}
v6, v4 = pv.get("visit-6-day", {}), pv.get("visit-4-day", {})
check("day-before clinic reminder asks 'Will you come?' and opens the card",
      "Will you come? Tap to tell the clinic." in v6.get("body", "") and v6.get("url") == "/booking/6#coming", v6)
check("... and still mentions the pre-visit form when it is empty", "You can also tell the doctor why you are coming." in v6.get("body", ""), v6)
check("video-call reminder unchanged", v4.get("title") == "📅 Tomorrow: video call" and "Open AK Healthcare at that time" in v4.get("body", "")
      and v4.get("url") == "/booking/4", v4)

# ---------------------------------------------------------------- data, rules in the SQL, Hindi
ex = G(p1, "/export")
check("Download my data includes the answers", ex.status_code == 200 and '"visit_answers"' in ex.text)
sql = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "supabase/migrations/20261215110000_visit_will_come.sql")).read()
check("SQL: own confirmed clinic visit in the next 48 hours only",
      sql.count("b.kind = 'appointment' and b.status = 'confirmed'") == 2 and sql.count("b.starts_at - interval '48 hours' and b.starts_at") == 2)
check("SQL: the patient may set only the answer", "grant insert (booking_id, coming)" in sql and "grant update (coming)" in sql)
check("SQL: Delete my account removes the answers", "delete from public.visit_confirms where user_id = uid;" in sql)
d = hidict()
miss = [en for en, _ in CM.HI_PAIRS if h(en) not in d]
check("every new English line has Hindi", not miss, miss)
print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
