"""Changing or cancelling a booking (detail audit, journey 1; the owner said yes on 2026-12-20).
Pushes both ways (patient → clinic, clinic → patient), no changes once the time has passed (the clinic still can),
the in-page cancel step with this booking's refund rule and an optional reason, and "Book a new time" on a cancelled
booking. Run with NEWF=1 (tok-p1: 2 = unpaid clinic visit tomorrow, 3 = paid clinic visit in 2 days, 4 = paid video
call in about 3 hours, 5 = clinic visit 3 hours ago, 6 = clinic visit in 50 minutes; pushes are recorded)."""
import json, os, re, subprocess, sys, requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hih import h, hidict
B = "http://localhost:5056"
ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, hi=False):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if hi: x.cookies.set("akl", "hi")
    return x


p1, p2, o1 = s("tok-p1"), s("tok-p2"), s("tok-o1")
G = lambda x, u: x.get(B + u, allow_redirects=False)
P = lambda x, u, d=None: x.post(B + u, data=d or {}, allow_redirects=False)
def flash(r):  # the message cookie is "o:…" (ok) or "e:…" (error), quoted, with \054 for commas
    v = requests.utils.unquote(r.cookies.get("flash", "") or "").strip('"').replace("\\054", ",")
    return v[2:] if v[:2] in ("o:", "e:") else v
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]
P1 = "11111111-1111-4111-8111-111111111111"
tom = (datetime.now(ZoneInfo("Asia/Kolkata")) + timedelta(days=1)).date().isoformat()
import ak_app as A, ak_bkchange as C  # ak_app first: it loads the others


def hi_scan(pages, n):
    out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=240,
                         env=dict(os.environ, HI_PAGES=json.dumps(pages),
                                  NODE_PATH=subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip())).stdout
    lines = out.strip().splitlines()
    check(f"Hindi scan ran on {n} pages", len(lines) == n, out[-300:])
    for line in lines:
        page, _, left = line.partition(" ")
        left = [x for x in json.loads(left or "[]") if x != "Test Patient" and "Allow" not in x  # the phone's own button
                and not re.match(r"^डॉ\. ", x)]  # the call card's Hindi line (only cut off at 80 letters by the scan)
        check(f"Hindi page {page}: no English left", not left, left)


# ---------------------------------------------------------------- the cancel step on the booking page
t3 = G(p1, "/booking/3").text
check("booking 3: an in-page cancel step", 'id="cancel3"' in t3 and "Cancel this booking?" in t3)
check("no browser pop-up any more (it was English only)", "confirm('Cancel this booking?')" not in t3 and "confirm(\\'Cancel" not in t3)
check("paid, 2 days ahead: says how much was paid", "Amount you paid:" in t3 and "₹1,000" in t3[t3.find('id="cancel3"'):])
check("paid, 24+ hours ahead: full refund in 5 to 7 working days", "You get all of it back within 5 to 7 working days" in t3)
check("links to the refund rules", 'href="/refunds">Refund rules' in t3)
check("optional reason with 5 choices", t3.count('<option value="') - t3.count('<option value="">') >= 5
      and 'name="reason"' in t3 and "Why are you cancelling? (you can skip this)" in t3, t3.count("<option"))
check("only the clinic sees the reason", "Only the clinic sees your reason." in t3)
check("Yes / No buttons", "Yes, cancel this booking" in t3 and "No, keep this booking" in t3)
t4 = G(p1, "/booking/4").text
check("paid, less than 24 hours ahead: no refund, move instead",
      "This is less than 24 hours before your time, so the money is not returned." in t4)
t2 = G(p1, "/booking/2").text
check("nothing paid: says nothing is lost", "You have not paid anything for this booking, so you lose nothing." in t2)
check("the cancel step's CSS is in app.css", ".bkc-box" in requests.get(B + "/app.css").text)
hi_scan([["/booking/3", "tok-p1"], ["/booking/4", "tok-p1"], ["/booking/2", "tok-p1"]], 3)

# ---------------------------------------------------------------- after the time has passed
t5 = G(p1, "/booking/5").text
check("past booking: no Change or Cancel", "Need a different time?" not in t5 and 'id="cancel5"' not in t5
      and "/booking/5/move" not in t5)
check("past booking: Book again is still there", ">Book again<" in t5)
n0 = len(pushes())
r = P(p1, "/booking/5/cancel")
check("past booking: the patient can't cancel it", flash(r) == C.PAST_MSG, flash(r))
r = P(p1, "/booking/5/move", {"slot": f"{tom}T15:30"})
check("past booking: the patient can't move it", flash(r) == C.PAST_MSG, flash(r))
check("past booking: still not cancelled", "This booking is cancelled" not in G(p1, "/booking/5").text)
check("nothing was sent", len(pushes()) == n0, pushes()[n0:])
m = G(o1, "/manage").text
check("the clinic can still cancel a past booking on /manage", 'id="cancel5"' in m)
check("clinic's step: the patient gets a message", "The patient gets a message on their phone." in m)
check("clinic's step: shows what the patient paid", "Amount the patient paid:" in m
      and "When the clinic cancels, the patient gets all of it back." in m)
check("clinic's step asks no reason", "Why are you cancelling" not in m)

# ---------------------------------------------------------------- the patient cancels → the clinic hears
r = P(p2, "/booking/3/cancel")
check("another patient can't cancel it", flash(r) == "Booking not found.", flash(r))
n0 = len(pushes())
r = P(p1, "/booking/2/cancel", {"reason": "time"})
check("cancelled: the patient is told the clinic knows", flash(r) == "Booking cancelled. The clinic has been told.", flash(r))
new = pushes()[n0:]
check("one push, to the owners", len(new) == 1 and new[0]["who"] == "owners", new)
pu = new[0] if new else {}
check("push says who, which doctor and when", pu.get("title") == "❌ Patient cancelled a booking"
      and "Test Patient · Dr. Siddharth Kapoor" in pu.get("body", ""), pu)
check("push carries the reason", "Reason: This time does not suit me." in pu.get("body", ""), pu)
check("nothing was paid: no money line", "Paid" not in pu.get("body", ""), pu)
check("push opens Past and cancelled on /manage", pu.get("url") == "/manage#m-past" and pu.get("tag") == "bk-2", pu)
t2 = G(p1, "/booking/2").text
check("cancelled page: Book a new time (same doctor, clinic visit)",
      '<a class="btn" href="/visits?service=sid#book">Book a new time</a>' in t2)
check("cancelled page: no Change or Cancel", "Need a different time?" not in t2 and 'id="cancel2"' not in t2)
check("cancelled page: no second, small Book again", ">Book again<" not in t2)
r = P(p1, "/booking/2/cancel", {"reason": "time"})
check("cancelling twice: already cancelled, nothing sent", flash(r) == C.GONE_MSG and len(pushes()) == n0 + 1, flash(r))
n0 = len(pushes())
r = P(p1, "/booking/4/cancel", {"reason": "nonsense"})
pu = (pushes()[n0:] or [{}])[0]
check("paid, less than 24 hours: the clinic sees 'no refund'", "Paid ₹1,500: no refund (less than 24 hours before)." in pu.get("body", ""), pu)
check("an unknown reason is left out", "Reason" not in pu.get("body", ""), pu)
check("video call: Book a new time goes to the video form", 'href="/telehealth?doc=anil">Book a new time' in G(p1, "/booking/4").text)

# ---------------------------------------------------------------- the clinic cancels → the patient hears
n0 = len(pushes())
r = P(o1, "/booking/3/cancel", {"next": "/manage"})
check("clinic cancels: told the patient knows", flash(r) == "Booking cancelled. The patient has been told.", flash(r))
pu = (pushes()[n0:] or [{}])[0]
check("push goes to the patient", pu.get("who") == P1, pu)
check("push: cancelled by the clinic, full refund", pu.get("title") == "❌ Your booking was cancelled"
      and "Dr. Anil Kapoor" in pu.get("body", "") and "The clinic cancelled it." in pu.get("body", "")
      and "You get all your money back." in pu.get("body", ""), pu)
check("push opens the booking", pu.get("url") == "/booking/3", pu)

# ---------------------------------------------------------------- moving
n0 = len(pushes())
r = P(p1, "/booking/6/move", {"slot": f"{tom}T15:30"})
check("patient moves: told the clinic knows", flash(r) == "New time saved. The clinic has been told.", flash(r))
pu = (pushes()[n0:] or [{}])[0]
check("push to the owners: from … to the new time", pu.get("who") == "owners" and pu.get("title") == "📅 Patient moved a booking"
      and "from " in pu.get("body", "") and "3:30 PM." in pu.get("body", ""), pu)
check("push opens Upcoming on /manage", pu.get("url") == "/manage#m-upcoming", pu)
n0 = len(pushes())
r = P(o1, "/booking/6/move", {"next": "/manage", "when": f"{tom}T12:00"})
check("clinic moves: told the patient knows", flash(r) == "New time saved. The patient has been told.", flash(r))
pu = (pushes()[n0:] or [{}])[0]
check("push to the patient with the new time", pu.get("who") == P1 and pu.get("title") == "📅 New time for your booking"
      and "Dr. Anil Kapoor: now" in pu.get("body", "") and "12:00 PM" in pu.get("body", ""), pu)
check("a cancelled booking can't be moved", flash(P(p1, "/booking/2/move", {"slot": f"{tom}T16:00"})) == C.GONE_MSG)

# ---------------------------------------------------------------- Hindi
d = hidict()
miss = [en for en, _ in C.HI_PAIRS if h(en) not in d]
check("every new English line has Hindi", not miss, miss)
check("Hindi: Book a new time = नया समय बुक करें", d.get(h("Book a new time")) == "नया समय बुक करें")
hi_scan([["/booking/2", "tok-p1"]], 1)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
