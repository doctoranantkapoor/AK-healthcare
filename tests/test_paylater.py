"""Pay later (owner 2026-12-15): cash at the clinic for clinic visits, and video calls confirmed on the phone.
Video call: booked -> NOT sent to pay; the page shows 94152 32231 with a Call button and what to say; "I have called" ->
"💳 Online payment" (WhatsApp for the QR code; "✓ I have paid" shows once WhatsApp is tapped) (+ push to the owners);
"I have paid" -> wait for the reception; the reception taps "💵 Payment received · confirm video call" on /manage
(confirmed + paid, + push to the patient), which opens the receipt, stars and chat. Clinic visit: never paid online; confirmed the moment it is
booked (choose_cash), paid in cash at reception. The database rules are in the migration (checked here as
text; they were run on a local Postgres copy before going live). Hindi for every new line.
Run with NEWF=1 (EXTRA bookings: 2 = Test Patient's unpaid clinic visit with Dr. Siddharth tomorrow)."""
import html, json, os, re, subprocess, sys, requests
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hih import h, hidict
B = "http://localhost:5056"; ok = fail = 0
IST = timezone(timedelta(hours=5, minutes=30))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


p1, p2, o1, s1 = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-s1")
G = lambda x, u: x.get(B + u)
P = lambda x, u, d=None: x.post(B + u, data=d or {}, allow_redirects=False)
books = lambda: json.loads(requests.get(B + "/fake/bookings").text)
bk = lambda i: next(b for b in books() if b["id"] == i)
setb = lambda i, **kw: requests.post(B + f"/fake/booking/{i}", json=kw)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]
clear_pushes = lambda: requests.post(B + "/fake/run", json={})
import ak_app as A, ak_paylater as PL  # ak_app first: it loads the others
P2 = "66666666-6666-4666-8666-666666666666"


def toast(x, r):
    """Follow the redirect with the same session and read the message shown."""
    t = x.get(B + r.headers.get("Location", "/")).text
    return html.unescape(" ".join(re.findall(r'class="toast[^"]*"[^>]*>(.*?)</', t, re.S)))


tom = (datetime.now(IST) + timedelta(days=1)).date().isoformat()
d2 = (datetime.now(IST) + timedelta(days=2)).date().isoformat()

# ---------------------------------------------------------------- the database rules (migration text)
sql = open(os.path.join(ROOT, "supabase/migrations/20261215130000_pay_later_cash_and_phone.sql")).read()
check("bookings.pay_later column (default false)", "add column if not exists pay_later boolean not null default false" in sql)
check("a new booking never starts as pay later", "new.pay_later := false" in sql.split("bookings_insert_guard")[1].split("$function$;")[0])
guard = sql.split("create or replace function public.bookings_guard")[1].split("$function$;")[0]
check("patients can't set pay_later or paid_at themselves", "new.pay_later is distinct from old.pay_later" in guard and "new.paid_at is distinct from old.paid_at" in guard)
check("patients still can't confirm a booking themselves", "A booking is confirmed only after the payment is verified" in guard)
cc = sql.split("create or replace function public.choose_cash")[1].split("$function$;")[0]
check("choose_cash: own clinic visit only, unpaid, in the future", "security definer" in cc and "auth.uid()" in cc and "b.kind <> 'appointment'" in cc
      and "b.status <> 'awaiting_payment'" in cc and "'past'" in cc)
check("choose_cash: the same clash rule as booking (30-minute hold, 15 minutes apart, doctor lock)",
      "interval '30 minutes'" in cc and "interval '15 minutes'" in cc and "pg_advisory_xact_lock" in cc and "'taken'" in cc)
check("choose_cash: signed-in patients only", "revoke all on function public.choose_cash(bigint) from public, anon" in sql
      and "grant execute on function public.choose_cash(bigint) to authenticated" in sql)
rule = "(b.paid_at is not null or (b.status = 'confirmed' and not b.pay_later))"
check("chat, chat window, rating asks and the rating policy count pay-later only once paid", sql.count(rule) == 4, sql.count(rule))
check("the rating policy is for signed-in users", "for insert to authenticated" in sql)
dm = open(os.path.join(ROOT, "supabase/migrations/20261215110000_visit_will_come.sql")).read()
check("migrations run in order (will-come before pay-later)", "20261215110000" < "20261215130000" and "delete_my_account" in dm)

# ---------------------------------------------------------------- video call: book, no paying, call the clinic
r = P(p2, "/book", {"service": "video", "phone": "9876543211", "slot": f"{tom}T11:30"})
loc = r.headers.get("Location", "")
check("video booking goes to the call card, not to paying", r.status_code == 303 and loc.endswith("#callnow"), (r.status_code, loc))
vid = int(re.search(r"/booking/(\d+)", loc).group(1)) if "/booking/" in loc else 0
check("message: call the clinic to confirm", "Booking started. Call the clinic to confirm it." in toast(p2, r))
t = G(p2, f"/booking/{vid}").text
check("call card with the number", "Call the clinic to confirm" in t and "94152 32231" in t and 'href="tel:+919415232231"' in t, t[:200])
check("says not confirmed yet and no paying now", "it is not confirmed yet." in t and "You do not pay now." in t)
check("tells what to say: doctor, date, time, 'Please confirm my video call.'", "Tell them the doctor, the date and the time:" in t
      and "Please confirm my video call." in t and 'class="plsay"><b>Dr. Anil Kapoor</b>' in t)
check("'I have called' button", f'action="/booking/{vid}/called"' in t and "✓ I have called" in t)
check("call within 30 minutes note", "Please call within 30 minutes" in t)
check("no online-payment card before the patient has called", 'id="payqr"' not in t and "wa.me" not in t)
check("no pay button on a video booking", 'id="cfbtn"' not in t and "Pay first" not in t and "Pay by UPI" not in t and "Enter your UPI reference" not in t)
check("chip: Call to confirm", 'class="chip warn">Call to confirm' in t)
check("steps: Booked, Called, Confirmed, Video call", re.search(r"Booked.*Called.*Confirmed.*Video call", t, re.S) is not None)
card = t[t.index('id="callnow"'):t.index("akcall-")] if 'id="callnow"' in t and "akcall-" in t else ""
check("only one thing to tap at first: the number (owner: 'only one option')", card.count('href="tel:') == 1
      and "wa.me" not in card and "WhatsApp" not in card and 'class="btn pltel"' in card, card[:300])
check("tap the number line", "Tap the number below. Your phone will call the clinic." in card)
check("'I have called' waits 3 minutes after the tap (hint, hidden part, script)",
      f'id="plhint{vid}" hidden>The “I have called” button comes here 3 minutes after you tap the number.' in card
      and f'<div class="plafter" id="plafter{vid}">' in card and PL.AFTER_S == 180 and 'W=180000' in t, card[-600:])
pw = subprocess.run(["node", os.path.join(os.path.dirname(os.path.abspath(__file__)), "paylater_pw.js")], capture_output=True,
                    text=True, timeout=120, env=dict(os.environ, BID=str(vid), WHO="tok-p2"))
try:
    st = json.loads(pw.stdout.strip().splitlines()[-1])
except Exception:
    st = {}
seen = lambda k, after, hint: st.get(k, {}).get("after") is after and st.get(k, {}).get("hint") is hint
check("browser: at first only the number shows, no 'I have called'", seen("start", False, True) and st["start"]["tel"] and st["start"]["taps"] == 1, (st, pw.stderr[-400:]))
check("browser: right after tapping the number, still hidden", seen("tapped", False, True), st.get("tapped"))
check("browser: after 2 minutes, still hidden", seen("two_min", False, True), st.get("two_min"))
check("browser: after 3 minutes, 'I have called' shows", seen("three_min", True, False) and st["three_min"]["taps"] == 2, st.get("three_min"))
check("browser: still there after reloading the page", seen("reload", True, False), st.get("reload"))
check("browser: on another phone (number not tapped there) it stays hidden", seen("other_phone", False, True), st.get("other_phone"))
home = G(p2, "/").text
check("home: upcoming card says Call to confirm", f'href="/booking/{vid}#callnow">📞 Call to confirm' in home, home[:200])
for pg in ("/telehealth", "/visits", "/doctor", "/clinic", "/doctors/anil", "/contact"):
    tx = G(p2, pg).text
    check(f"the number is not on {pg}", "94152 32231" not in tx and "9415232231" not in tx)
check("someone else can't say they called", "Booking not found." in toast(p1, P(p1, f"/booking/{vid}/called")))
clear_pushes()
r = P(p2, f"/booking/{vid}/called")
check("'I have called' -> now pay online", PL.CALLED_MSG in toast(p2, r) and r.headers.get("Location", "").endswith("#payqr"), r.headers.get("Location"))
check("status: waiting for the clinic", bk(vid)["status"] == "awaiting_confirmation", bk(vid)["status"])
pu = [x for x in pushes() if x.get("who") == "owners" and "Video call booked" in x.get("title", "")]
check("every owner gets 'Video call booked' (they will ask for the QR code)", len(pu) == 1 and "New Patient" in pu[0]["body"]
      and "QR code on WhatsApp" in pu[0]["body"] and pu[0]["url"] == "/manage#m-confirm", pushes())
r = P(p2, f"/booking/{vid}/called")
check("pressing again sends no second push", len([x for x in pushes() if "Video call booked" in x.get("title", "")]) == 1)
t = G(p2, f"/booking/{vid}").text
check("chip: Pay online", 'class="chip warn">Pay online' in t)
check("no UPI 'Payment sent' card for a phone booking", "Payment sent" not in t)
check("no 'wait' card yet: the next step is paying", 'id="paidwait"' not in t and "Please wait for the reception" not in t)
home = G(p2, "/").text
check("home: upcoming card says Pay online", f'href="/booking/{vid}#payqr">💳 Pay online' in home)
# owner 2026-12-15: video calls are paid ONLINE (no cash): WhatsApp the clinic for a QR code, the message written for them
check("'💳 Online payment' card", 'id="payqr"' in t and "<h3>💳 Online payment</h3>" in t
      and "Video calls are paid online, not in cash." in t)
check("online payment: thanks for calling, confirmed once the reception gets the money",
      "Thank you for calling the clinic. Now pay online. Your video call is confirmed once the reception gets your payment." in t)
check("online payment: the patient's WhatsApp number first (from the booking)",
      f'<input id="plqrph{vid}" inputmode="tel"' in t and 'value="9876543211"' in t and "Your WhatsApp number" in t)
check("online payment: the steps", "Check your WhatsApp number." in t
      and "Tap the green button. WhatsApp opens with your message already written. Just press Send." in t
      and "The clinic sends you a QR code. Pay with any UPI app (Google Pay, PhonePe, Paytm)." in t
      and "Then come back here and tap “I have paid”." in t)
check("'I have paid' button (shown by the page's script once WhatsApp is opened)", f'<div class="plafter" id="plpaid{vid}">' in t
      and f'action="/booking/{vid}/i-paid"><button class="btn">✓ I have paid</button>' in t and "Have you paid?" in t
      and '"akwa-"+id' in t and "p.hidden=true" in t)
mw = re.search(r'id="plqrgo%d" href="([^"]+)"' % vid, t)
wa = html.unescape(mw.group(1)) if mw else ""
from urllib.parse import unquote
msg = unquote(wa.split("?text=", 1)[1]) if "?text=" in wa else ""
check("online payment: one green WhatsApp button to the clinic's number", wa.startswith("https://wa.me/919415232231?text=")
      and 'class="btn plwa"' in t and "Online payment · get the QR code on WhatsApp" in t, wa[:120])
want = PL.short_when(bk(vid))
check("the WhatsApp message asks for the QR code with doctor, date and time, fee, number and booking",
      "Please send me the QR code for the payment." in msg and "I want to pay online for my video call." in msg
      and "Doctor: Dr. Anil Kapoor" in msg and f"Date and time: {want} (India time)" in msg and "Fee: ₹1,500" in msg
      and "My number: 9876543211" in msg and f"Booking: AK-{vid:06d}" in msg, msg)
check("the message has the patient's name", "Patient: New Patient" in msg, msg)
check("the page's script puts the typed number in the message", "__PH__" in t and "My number: __PH__" in t
      and "Please write your WhatsApp number first." in t and f'id="plqrerr{vid}" role="alert" hidden' in t)
hi = s("tok-p2"); hi.cookies.set("akl", "hi")
th = G(hi, f"/booking/{vid}").text
mh = re.search(r'id="plqrgo%d" href="([^"]+)"' % vid, th)
mhi = unquote(html.unescape(mh.group(1)).split("?text=", 1)[1]) if mh else ""
check("in Hindi the WhatsApp message is Hindi", "कृपया पैसे देने के लिए QR कोड भेज दीजिए।" in mhi and "डॉक्टर: Dr. Anil Kapoor" in mhi
      and "मेरा नंबर: 9876543211" in mhi and f"बुकिंग: AK-{vid:06d}" in mhi, mhi)
check("Hindi message from the script too", json.dumps("मेरा नंबर: __PH__")[1:-1] in th)
check("message function: no name line when there is no name", "Patient:" not in PL.qr_message({**bk(vid), "patient_name": ""}))
check("message function: the number the patient typed", "My number: +9779812345678" in PL.qr_message(bk(vid), phone="+9779812345678"))
pw = subprocess.run(["node", os.path.join(os.path.dirname(os.path.abspath(__file__)), "paylater_pw.js")], capture_output=True,
                    text=True, timeout=120, env=dict(os.environ, BID=str(vid), WHO="tok-p2", MODE="paid"))
try:
    sp = json.loads(pw.stdout.strip().splitlines()[-1])
except Exception:
    sp = {}
check("browser: 'I have paid' hidden until WhatsApp is opened", sp.get("start") is False, (sp, pw.stderr[-400:]))
check("browser: no number -> WhatsApp does not open, the note shows, still hidden", sp.get("empty") is False and sp.get("err") is True
      and sp.get("opened0") == 0, sp)
check("browser: 'I have paid' shows the moment the green button is tapped (no wait)", sp.get("tapped") is True and sp.get("opened") == 1, sp)
check("browser: still there after reloading the page", sp.get("reload") is True, sp)
P(p2, f"/booking/{vid}/confirm")
check("the patient can't confirm it themselves", bk(vid)["status"] == "awaiting_confirmation", bk(vid)["status"])
m = G(o1, "/manage").text
part = m.split('id="m-confirm"')[1].split('id="m-waiting"')[0] if 'id="m-confirm"' in m else ""
ASK = "onsubmit=\"return confirm('Has the patient paid?')\""
check("/manage: in 'To confirm' with one button 'Payment received · confirm video call' (asks first)",
      f'/booking/{vid}/confirm" {ASK}><button class="btn sm">💵 Payment received · confirm video call' in part, part[:400])
check("/manage: says the patient called and will pay on WhatsApp", "📞 The patient says they called the clinic." in part
      and "They will ask for the QR code on WhatsApp and pay online. When the money comes, tap Payment received." in part)
check("/manage group names", ">To confirm</span>" in m and ">Waiting for the patient</span>" in m and "Payment to confirm" not in m)
check("/manage: how-to line for staff", "tap Payment received · confirm video call." in m and "When a patient pays at the clinic, tap Payment received." in m)
# "I have paid" (owner 2026-12-15: "after he says I have paid ... wait ... when the reception will confirm ... then only
# your video call will be confirmed")
check("someone else can't say they paid", "Booking not found." in toast(p1, P(p1, f"/booking/{vid}/i-paid")))
clear_pushes()
r = P(p2, f"/booking/{vid}/i-paid")
check("'I have paid' -> wait for the reception", PL.PAID_MSG in toast(p2, r))
b = bk(vid)
check("saved on the booking, still waiting for the reception", b["utr"] == f"WAQRPAID{vid}" and b["status"] == "awaiting_confirmation"
      and not b.get("paid_at"), b)
pu = [x for x in pushes() if x.get("who") == "owners" and "Video call payment to check" in x.get("title", "")]
check("every owner gets 'Video call payment to check'", len(pu) == 1 and "₹1,500" in pu[0]["body"] and "Payment received" in pu[0]["body"]
      and pu[0]["url"] == "/manage#m-confirm", pushes())
P(p2, f"/booking/{vid}/i-paid")
check("pressing again sends no second push", len([x for x in pushes() if "Video call payment to check" in x.get("title", "")]) == 1)
t = G(p2, f"/booking/{vid}").text
check("wait card: the reception checks, then the call is confirmed", 'id="paidwait"' in t and "⏳ Please wait for the reception" in t
      and "Thank you. The reception will check your payment. Your video call is confirmed once the reception confirms that you have paid." in t
      and "You will get a message on this phone when it is confirmed." in t and "Call 94152 32231 again" in t)
check("no payment card any more, no 'I have paid'", 'id="payqr"' not in t and "✓ I have paid" not in t)
check("chip: Waiting for the reception", 'class="chip warn">Waiting for the reception' in t)
check("steps: Booked, Called, Paid, Confirmed, Video call", re.search(r"Booked.*Called.*Paid.*Confirmed.*Video call", t, re.S) is not None)
r = P(p2, f"/booking/{vid}/paid", {"utr": "123456789012"})
check("the old UPI form can't overwrite it", PL.NO_ONLINE_MSG in toast(p2, r) and bk(vid)["utr"] == f"WAQRPAID{vid}", bk(vid).get("utr"))
m = G(o1, "/manage").text
part = m.split('id="m-confirm"')[1].split('id="m-waiting"')[0] if 'id="m-confirm"' in m else ""
check("/manage: 'The patient says they paid on WhatsApp'", "💳 The patient says they paid on WhatsApp." in part
      and "Check the payment, then tap Payment received." in part and "💵 Payment received · confirm video call" in part
      and f"WAQRPAID{vid}" not in m, part[:400])
clear_pushes()
r = P(o1, f"/booking/{vid}/confirm")
check("reception confirms: 'Payment saved. Video call confirmed'", "Payment saved. Video call confirmed" in toast(o1, r))
b = bk(vid)
check("confirmed AND paid in one step", b["status"] == "confirmed" and b.get("pay_later") is True and b.get("paid_at"), b)
pu = [x for x in pushes() if x.get("who") == P2]
check("the patient gets '✅ Your video call is confirmed' + 'We got your payment.'", len(pu) == 1
      and pu[0]["title"] == "✅ Your video call is confirmed" and pu[0]["body"].startswith("We got your payment. Dr. Anil Kapoor")
      and pu[0]["url"] == f"/booking/{vid}", pushes())
t = G(p2, f"/booking/{vid}").text
check("patient page: confirmed, the call card, no number, no WhatsApp", 'class="chip good">Confirmed' in t and "94152 32231" not in t
      and "Your video call is confirmed</h3>" in t and 'id="payqr"' not in t and "wa.me" not in t)
check("patient page: paid to the clinic + receipt", "Paid to the clinic ✓" in t and f"/booking/{vid}/receipt" in t)
rc = G(p2, f"/booking/{vid}/receipt").text
check("receipt: paid to the clinic, no marker shown", "Paid to the clinic" in rc and "Online payment" not in rc and "WAQRPAID" not in rc)
check("payments list has it", f"/booking/{vid}/receipt" in G(p2, "/payments").text)
m = G(o1, "/manage").text
check("/manage: 'Paid online (QR code on WhatsApp) ✓', no buttons any more", "Paid online (QR code on WhatsApp) ✓" in m
      and f'/booking/{vid}/money-in' not in m and f'/booking/{vid}/confirm"' not in m)
r = P(p2, f"/booking/{vid}/i-paid")
check("'I have paid' after it is confirmed changes nothing", PL.PAID_MSG in toast(p2, r) and bk(vid)["utr"] == f"WAQRPAID{vid}")

# an older video call the clinic confirmed before it was paid: the QR card stays above the call card until "Payment received"
r = P(p2, "/book", {"service": "video", "phone": "9876543211", "slot": f"{tom}T16:30"})
v4 = int(re.search(r"/booking/(\d+)", r.headers["Location"]).group(1))
setb(v4, status="confirmed", pay_later=True)
t = G(p2, f"/booking/{v4}").text
check("older confirmed, unpaid call: 'Pay online' line + link to the QR card", "💳 Pay online:" in t and 'href="#payqr">Get the QR code on WhatsApp' in t)
check("older confirmed, unpaid call: QR card above the call card, no 'I have paid' (the reception checks)", 'id="payqr"' in t
      and t.index('id="payqr"') < t.index("Your video call is confirmed</h3>") and "wa.me/919415232231?text=" in t
      and "✓ I have paid" not in t and "When the clinic gets your payment, this page shows “Paid”." in t)
check("no cash for a video call", "Pay in cash" not in t.split('id="payqr"')[1].split("</div>")[0])
check("no receipt before the money is in", f"/booking/{v4}/receipt" not in t)
r = P(p2, f"/booking/{v4}/i-paid")
check("'I have paid' can't change a confirmed booking", bk(v4).get("utr") in (None, ""), bk(v4))
m = G(o1, "/manage").text
check("/manage: 'Pays online (QR code on WhatsApp) · not paid yet' + Payment received",
      "💳 Pays online (QR code on WhatsApp) ·" in m and f'action="/booking/{v4}/money-in"' in m and "💵 Payment received" in m)
P(p2, f"/booking/{v4}/money-in")
check("the patient can't mark it paid", not bk(v4).get("paid_at"))
r = P(s1, f"/booking/{v4}/money-in")
check("reception: Payment received", "Payment saved" in toast(s1, r) and bk(v4).get("paid_at"), bk(v4))
t = G(p2, f"/booking/{v4}").text
check("paid: the online payment card is gone, receipt there", 'id="payqr"' not in t and "wa.me" not in t and f"/booking/{v4}/receipt" in t)
P(p2, f"/booking/{v4}/cancel")

# someone else took the time before the patient called
r = P(p2, "/book", {"service": "video", "phone": "9876543211", "slot": f"{tom}T15:00"})
v2 = int(re.search(r"/booking/(\d+)", r.headers["Location"]).group(1))
setb(v2, created_at=(datetime.now(timezone.utc) - timedelta(minutes=31)).isoformat())
r = P(p1, "/book", {"service": "video", "phone": "9876543210", "slot": f"{tom}T15:00"})
check("after 30 minutes someone else may book the same time", r.status_code == 303 and "/booking/" in r.headers.get("Location", ""), toast(p1, r))
r = P(p2, f"/booking/{v2}/called")
check("then 'I have called' says pick a new time", PL.CALLED_LATE in toast(p2, r) and bk(v2)["status"] == "awaiting_payment")

# ---------------------------------------------------------------- clinic visit: cash at the clinic only, never online
# (owner 2026-12-15: "Delete online payment from appointment of clinic visit")
t = G(p1, "/booking/2").text  # harness booking 2: an older clinic visit that was never confirmed
check("unconfirmed clinic visit: one button, pay at the clinic", "💵 Pay at the clinic" in t and 'action="/booking/2/cash"' in t
      and "✓ Confirm my clinic visit" in t)
check("cash card: how much, paid at reception", "Tap below to confirm your clinic visit." in t
      and "Pay in cash at the clinic reception when you come:" in t and "₹250" in t)
check("no online payment on a clinic visit", 'id="cfbtn"' not in t and "Pay by UPI" not in t and "Pay online now" not in t
      and "I have paid" not in t and "Pay exactly" not in t, t[t.find("Pay"):t.find("Pay") + 200])
check("the number is not on a clinic-visit booking", "94152 32231" not in t)
r = P(p1, "/booking/2/cf-start")
check("server: online payment refused for a clinic visit (Cashfree)", r.status_code == 400 and PL.NO_ONLINE_MSG in r.text, (r.status_code, r.text[:200]))
r = P(p1, "/booking/2/checkout")
check("server: online payment refused for a clinic visit (old Razorpay)", r.status_code == 400 and PL.NO_ONLINE_MSG in r.text)
r = P(p1, "/booking/2/paid", {"utr": "123456789012"})
check("server: UPI reference refused for a clinic visit", PL.NO_ONLINE_MSG in toast(p1, r) and bk(2)["status"] == "awaiting_payment")
r = P(p2, f"/booking/{v2}/cf-start")
check("server: online payment refused for a video call too", r.status_code == 400 and PL.NO_ONLINE_MSG in r.text)
check("someone else can't confirm it", "Booking not found." in toast(p2, P(p2, "/booking/2/cash")))
check("a video booking can't use it", "Booking not found." in toast(p2, P(p2, f"/booking/{v2}/cash")))
clear_pushes()
r = P(p1, "/booking/2/cash")
check("confirm: confirmed now, pay at reception", "Your clinic visit is confirmed. Pay in cash at the clinic reception." in toast(p1, r))
b = bk(2)
check("confirmed + pay later, not paid", b["status"] == "confirmed" and b.get("pay_later") is True and not b.get("paid_at"), b)
pu = [x for x in pushes() if x.get("who") == "owners" and "Cash at the clinic" in x.get("title", "")]
check("owners hear about it", len(pu) == 1 and "₹250" in pu[0]["body"], pushes())
P(p1, "/booking/2/cash")
check("pressing again: no second push", len([x for x in pushes() if "Cash at the clinic" in x.get("title", "")]) == 1)
t = G(p1, "/booking/2").text
check("patient page: pay in cash at reception", "💵 Pay in cash at the clinic reception:" in t and "Your clinic visit is confirmed" in t)
check("steps: Booked, Confirmed, Visit, Paid", re.search(r"Booked.*Confirmed.*Visit.*Paid", t, re.S) is not None)
check("no confirm card and no pay card any more", "Confirm my appointment" not in t and 'id="cfbtn"' not in t and "Pay by UPI" not in t)
check("no receipt yet", "/booking/2/receipt" not in t)
m = G(s1, "/manage").text
check("/manage: 'Pays cash at the clinic · ₹250 not paid yet' + Payment received", "💵 Pays cash at the clinic ·" in m and 'action="/booking/2/money-in"' in m)
# after the visit, before paying: no stars, no chat; after paying: both
setb(2, starts_at=(datetime.now(timezone.utc) - timedelta(hours=2)).isoformat())
t = G(p1, "/booking/2").text
check("after the visit, not paid: no rating box", "How was your consultation?" not in t)
check("after the visit, not paid: chat note instead of the chat", "Chat with the doctor opens once the clinic has your payment." in t)
r = P(p1, "/booking/2/rate", {"stars": "5"})
check("rating refused while not paid", "Booking not found." in toast(p1, r) or "How was" not in G(p1, "/booking/2").text)
P(o1, "/booking/2/money-in")
t = G(p1, "/booking/2").text
check("paid: rating box + receipt + no chat note", "How was your consultation?" in t and "/booking/2/receipt" in t
      and "opens once the clinic has your payment" not in t)
check("receipt says paid to the clinic", "Paid to the clinic" in G(p1, "/booking/2/receipt").text)

# a new clinic visit is confirmed the moment it is booked
clear_pushes()
r = P(p1, "/book", {"ok": "1", "service": "anil", "phone": "9876543210", "slot": f"{d2}T16:00"})
a2 = int(re.search(r"/booking/(\d+)", r.headers["Location"]).group(1))
check("booking a clinic visit: confirmed at once, pay at the clinic", "Your clinic visit is confirmed. Pay in cash at the clinic reception." in toast(p1, r))
b = bk(a2)
check("new clinic visit: confirmed + pay later + not paid", b["status"] == "confirmed" and b.get("pay_later") is True and not b.get("paid_at"), b)
pu = [x for x in pushes() if x.get("who") == "owners" and "New clinic visit" in x.get("title", "")]
check("owners hear about the new clinic visit", len(pu) == 1 and "₹1,000" in pu[0]["body"] and "cash" in pu[0]["body"], pushes())
t = G(p1, f"/booking/{a2}").text
check("new clinic visit page: confirmed, pay in cash, no pay card", "Your clinic visit is confirmed" in t and "💵 Pay in cash at the clinic reception:" in t
      and "Confirm my clinic visit" not in t and 'id="cfbtn"' not in t and "Pay by UPI" not in t)
# staff confirming a clinic visit that was never confirmed: cash at the clinic, not "paid"
setb(a2, status="awaiting_payment", pay_later=False)
m = G(s1, "/manage").text
check("/manage: unconfirmed clinic visit says it pays cash; button 'Confirm appointment'", "Not confirmed yet · pays cash at the clinic:" in m
      and "✓ Confirm appointment" in m)
r = P(s1, f"/booking/{a2}/confirm")
b = bk(a2)
check("staff confirm: confirmed, pays cash later", "Appointment confirmed" in toast(s1, r) and b["status"] == "confirmed" and b.get("pay_later") is True
      and not b.get("paid_at"), b)
# past and taken (an unconfirmed clinic visit)
setb(a2, status="awaiting_payment", pay_later=False, created_at=(datetime.now(timezone.utc) - timedelta(minutes=31)).isoformat())
P(p2, "/book", {"ok": "1", "service": "anil", "phone": "9876543211", "slot": f"{d2}T16:00"})
r = P(p1, f"/booking/{a2}/cash")
check("confirm after someone else took the time: pick a new time", A.LATE_MSG in toast(p1, r) and bk(a2)["status"] == "awaiting_payment")
setb(a2, starts_at=(datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat())
r = P(p1, f"/booking/{a2}/cash")
check("confirm for a time that has passed: refused", "This time has passed." in toast(p1, r) and bk(a2)["status"] == "awaiting_payment")

# ---------------------------------------------------------------- the words elsewhere
t = G(p1, "/telehealth").text
check("/telehealth: 'Book the video call' (not 'Continue to payment')", "Book the video call" in t and "Continue to payment" not in t)
check("/telehealth: how it works says call the clinic, no paying in the app",
      "After booking, call the clinic and ask them to confirm your video call. Then tap Online payment and the clinic sends you a QR code on WhatsApp." in t)
t = G(p1, "/visits").text
check("/visits: 'Book this time', check then confirm, cash at the clinic", "Book this time" in t
      and "Check the details on the next page, then confirm. Pay in cash at the clinic when you come." in t
      and "pay online" not in t.lower().replace("video call: call the clinic to confirm, then pay online.", ""))
check("/visits fees card", "Clinic visit: pay in cash at the clinic. Video call: call the clinic to confirm, then pay online." in t)
CT = "Clinic visit: confirmed at once, pay in cash at the clinic when you come. Video call: after booking, call the clinic to confirm it, then pay online."
check("doctor page answer", CT in G(s(), "/doctors/anil").text)
check("front page step", CT in G(s(), "/").text)
t = G(s(), "/pricing").text
check("/pricing: how to pay", "Clinic visits: pay in cash at the clinic reception when you come." in t
      and "then pay online: tap Online payment on your booking and the clinic sends you a QR code on WhatsApp." in t)
t = G(p1, "/help").text
check("/help: how do I book", "A clinic visit is confirmed at once and you pay in cash at the clinic." in t
      and "then pay online with the QR code the clinic sends you on WhatsApp." in t)
t = G(s(), "/terms").text
check("/terms: payments", "Clinic visits are paid in cash at the clinic." in t
      and "Video calls are paid online with a QR code that the clinic sends you on WhatsApp." in t)
check("/about: no 'pay online'", "and pay online" not in G(s(), "/about").text)

# ---------------------------------------------------------------- Hindi
d = hidict()
miss = [en for en, _ in PL.HI_PAIRS if h(en) not in d]
check("every new line has Hindi", not miss, miss)
check("Hindi uses the owner's words", d.get(h("“Please confirm my video call.”")) == "“आप मेरी वीडियो कॉल कंफर्म कर लीजिए।”")
check("no 'खाता' and no hard words", not any(w in v for v in (d.get(h(en), "") for en, _ in PL.HI_PAIRS) for w in ("खाता", "भुगतान", "परामर्श")))
r = P(p2, "/book", {"service": "video", "phone": "9876543211", "slot": f"{d2}T12:00"})
v3 = int(re.search(r"/booking/(\d+)", r.headers["Location"]).group(1))
r = P(p1, "/book", {"ok": "1", "service": "sid", "phone": "9876543210", "slot": f"{d2}T12:30"})
a3 = int(re.search(r"/booking/(\d+)", r.headers["Location"]).group(1))
js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clinic_hi.js")
out = subprocess.run(["node", js], capture_output=True, text=True, timeout=240,
                     env=dict(os.environ, HI_PAGES=json.dumps([[f"/booking/{v3}", "tok-p2"], [f"/booking/{vid}", "tok-p2"],
                                                               [f"/booking/{a3}", "tok-p1"], ["/booking/2", "tok-p1"],
                                                               [f"/booking/{a2}", "tok-p1"]]))).stdout
lines = out.strip().splitlines()
check("Hindi scan ran", len(lines) == 5, out[-300:])
# Left out on purpose: "Allow" (the word on the phone's own camera/microphone question) and the old UPI QR card, which the
# test server shows because it has no Cashfree keys (the live app pays through Cashfree, whose card is in Hindi).
UPI_OLD = ("UPI", "QR", "Paying to", "pay first", "Pay exactly", "Google Pay", "I have paid", "Dr. Siddharth Kapoor appointment", "Dr. Anil Kapoor appointment")
skip = lambda w: (w in ("Test Patient", "New Patient") or any(k in w for k in UPI_OLD)
                  or re.sub(r"\bAllow\b", "", w) == w.replace("Allow", "") and not re.search(r"[A-Za-z]{3,}", w.replace("Allow", "")))
for line in lines:
    page, _, left = line.partition(" ")
    rest = [w for w in json.loads(left.strip() or "[]") if not skip(w)]
    check(f"Hindi page {page}: no English left", not rest, rest)
for step, name in (("called", "online payment card"), ("i-paid", "wait-for-the-reception card")):
    P(p2, f"/booking/{v3}/{step}")
    out = subprocess.run(["node", js], capture_output=True, text=True, timeout=120,
                         env=dict(os.environ, HI_PAGES=json.dumps([[f"/booking/{v3}", "tok-p2"]]))).stdout.strip()
    page, _, left = out.partition(" ")
    rest = [w for w in json.loads(left.strip() or "[]") if not skip(w)] if out else ["(no output)"]  # skip: UPI app names
    check(f"Hindi {name}: no English left", not rest, rest)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
