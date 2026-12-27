"""Owner 2026-12-21. Three changes in one test:
1. Booking a clinic visit (detail audit 2, the owner said "Make all four booking changes"):
   A1 a "Check your booking" page before the visit is booked; A2 one name, "Clinic visit", everywhere; A3 the owners'
   "New clinic visit" push opens /manage#m-upcoming; A4 "Please come 10 minutes early. Bring your old prescriptions and
   reports." on the booking page of a confirmed, upcoming clinic visit.
2. Find anything finds the whole app: typing "doctors" on Home lists every doctor place (the doctors page, each
   doctor, booking with each doctor, the doctor chat ...), not one page; extra rows (each doctor, X-ray, help answers,
   after-care sheets, articles) appear only while typing.
3. "Write visit notes" is now "Write prescription": the writer is a prescription pad, the doctor sends it, the patient
   sees "Doctor's prescription" with the clinic address at the foot and big Print and Share buttons.
Run with NEWF=1 (fake data: booking 2 = Test Patient's unpaid clinic visit with Dr. Siddharth tomorrow; booking 5 =
Test Patient's past visit with Dr. Siddharth)."""
import html, json, os, re, subprocess, sys, requests
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hih import h, hidict
B = "http://localhost:5056"; ok = fail = 0
IST = timezone(timedelta(hours=5, minutes=30))
HERE = os.path.dirname(os.path.abspath(__file__))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


p1, p2, o1, o2, s1 = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-o2"), s("tok-s1")
G = lambda x, u: x.get(B + u)
P = lambda x, u, d=None: x.post(B + u, data=d or {}, allow_redirects=False)
books = lambda: json.loads(requests.get(B + "/fake/bookings").text)
bk = lambda i: next(b for b in books() if b["id"] == i)
setb = lambda i, **kw: requests.post(B + f"/fake/booking/{i}", json=kw)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]
clear_pushes = lambda: requests.post(B + "/fake/run", json={})
import ak_app as A, ak_bkcheck as BC, ak_visit as V  # ak_app first: it loads the others


def toast(x, r):
    t = x.get(B + r.headers.get("Location", "/")).text
    return html.unescape(" ".join(re.findall(r'class="toast[^"]*"[^>]*>(.*?)</', t, re.S)))


d2 = (datetime.now(IST) + timedelta(days=2)).date().isoformat()
HI = hidict()

# ------------------------------------------------------------------ 1. booking a clinic visit
form = {"service": "anil", "phone": "9876543210", "slot": f"{d2}T11:30"}
n0 = len(books())
r = p1.post(B + "/book", data=form, allow_redirects=False)
t = r.text
check("A1: booking a clinic visit first shows Check your booking (nothing booked yet)", r.status_code == 200 and "Check your booking" in t and 'id="bkcheck"' in t
      and len(books()) == n0, (r.status_code, len(books()), n0))
check("A1: says nothing is booked until Confirm", "Nothing is booked until you tap Confirm booking." in t)
check("A1: doctor, Clinic visit, fee and the time on the check page", "Dr. Anil Kapoor" in t and "Clinic visit" in t and "₹1,000" in t
      and "11:30 AM" in t, t[t.find("bkcheck"):][:600])
check("A1: who, phone and where (clinic address) on the check page", "9876543210" in t and A.CLINIC_ADDR in t and A.CLINIC_NAME in t)
check("A1: cash at the clinic, nothing to pay in the app", "Pay in cash at the clinic reception when you come. Nothing to pay in the app." in t)
check("A4 on the check page too", BC.COME_LINE in t)
check("A1: the form sends everything again with ok=1", 'name="ok" value="1"' in t and 'name="service" value="anil"' in t
      and f'value="{d2}T11:30"' in t and 'name="phone" value="9876543210"' in t)
check("A1: Confirm booking + Change (back to the picker with the same time)", "✓ Confirm booking" in t
      and f'href="/visits?service=anil&slot={d2}T11:30#book"' in html.unescape(t), re.findall(r'href="/visits[^"]*"', t))
check("A1: no back link on the check page (booking pages: owner's rule)", 'class="backlink' not in t and "← " not in t.split("<main")[-1][:2000])
clear_pushes()
r = P(p1, "/book", {**form, "ok": "1"})
check("A1: Confirm booking books it", r.status_code in (302, 303) and "/booking/" in r.headers.get("Location", ""), r.status_code)
bid = int(re.search(r"/booking/(\d+)", r.headers["Location"]).group(1))
check("A1: confirmed at once (cash at the clinic)", "Your clinic visit is confirmed. Pay in cash at the clinic reception." in toast(p1, r)
      and bk(bid)["status"] == "confirmed")
pu = [x for x in pushes() if x.get("who") == "owners" and "New clinic visit" in x.get("title", "")]
check("A3: the owners' New clinic visit push opens Upcoming", len(pu) == 1 and pu[0]["url"] == "/manage#m-upcoming", pushes())
# a time someone took while the patient was on the check page
r = p2.post(B + "/book", data={"service": "anil", "phone": "9876500000", "slot": f"{d2}T11:30"}, allow_redirects=False)
check("A1: a time taken meanwhile goes back with the taken message", r.status_code in (302, 303) and "already" in toast(p2, r).lower(), toast(p2, r))
# a video call does not get the check page (only clinic visits; the owner said yes to clinic visits)
r = P(p1, "/book", {"service": "video", "phone": "9876543210", "slot": f"{d2}T12:00"})
check("video call: no check page (unchanged)", r.status_code in (302, 303), r.status_code)
# A4 on the booking page
t = G(p1, f"/booking/{bid}").text
check("A4: come 10 minutes early line on a confirmed clinic visit", BC.COME_LINE in t and "Your clinic visit is confirmed" in t)
setb(bid, starts_at=(datetime.now(timezone.utc) - timedelta(hours=5)).isoformat())
check("A4: not on a past visit", BC.COME_LINE not in G(p1, f"/booking/{bid}").text)
# A2: one name
names = {v[2] for v in A.SERVICES.values() if v[0] == "appointment"}
check("A2: services are called Clinic visit with Dr. …", names == {"Clinic visit with Dr. Anil Kapoor", "Clinic visit with Dr. Siddharth Kapoor"}, names)
check("A2: fees list says Clinic visit", all(f[1] != "Appointment" for f in getattr(A, "FEES", {}).values()) if isinstance(getattr(A, "FEES", None), dict) else True)
t = G(p1, "/visits").text
check("A2: /visits heading Book a clinic visit, no 'Appointment with'", "Book a clinic visit" in t and "Appointment with" not in t)
t = G(p1, "/booking/2").text
check("A2: booking page says Clinic visit", "Clinic visit" in t and "At the clinic</b>" not in t and "Appointment with" not in t)
for en in ("Check your booking", "Look at the details. Nothing is booked until you tap Confirm booking.", "✓ Confirm booking", BC.COME_LINE,
           "Clinic visit with Dr. Anil Kapoor", "Your clinic visit is confirmed", "✓ Confirm my clinic visit"):
    check(f"Hindi: {en[:50]}", bool(HI.get(h(en))), en)

# ------------------------------------------------------------------ 2. find anything
t = G(p1, "/find?frag=1").text
for href in ("/doctors/anil", "/doctors/sid", "/visits?service=anil#book", "/visits?service=sid#book", "/telehealth?doc=sid",
             "/scans?kind=xray#book", "/scans?kind=ultrasound#book", "tel:108", "/aftercare/"):
    check(f"find: extra place {href}", f'href="{href}' in html.unescape(t), href)
check("find: extra rows with their own search words", t.count('class="mrow fxr"') >= 8 and 'data-k="doctor doctors anil' in t)
t = G(p1, "/find").text
check("find page: 'More in the app' group, hidden while the box is empty", "More in the app" in t and re.search(r'class="fgrp fx"[^>]*hidden', t))
hm = G(p1, "/").text
check("Home: live results list under the box", 'id="hres"' in hm and 'id="hall"' in hm and "/find?frag=1" in hm)
check("Home: the hint names doctor", 'placeholder="Find anything, like doctor, medicine or BP"' in hm)

# ------------------------------------------------------------------ 3. write prescription
m = G(o2, "/manage").text
check("/manage: Write prescription (not Write visit notes)", "Write prescription" in m and "Write visit notes" not in m and "Visit notes you wrote" not in m)
check("/manage: Prescriptions you wrote", 'href="/notes">Prescriptions you wrote</a>' in m)
w = G(o2, "/notes/5/write").text
check("writer: Write prescription heading + intro", "Write prescription</h" in w and "Change prescription" not in w and "Write it like your paper prescription." in w)
check("writer: a prescription pad (clinic, doctor, patient, date, consultation)", 'class="rx rxpad form"' in w and "Kapoor Clinic" in w
      and "Dr. Siddharth Kapoor" in w and "<small>Patient</small>" in w and "<small>Date</small>" in w and "<small>Consultation</small>" in w)
check("writer: same fields as before", all(f'name="{n}"' in w for n in ("complaint", "diagnosis", "m0_name", "m0_dose", "tests", "advice", "follow_up")))
check("writer: ℞ medicines and Send prescription button", "℞" in w and "📤 Send prescription to the patient" in w)
check("writer: shared reports still there", "Reports the patient shared" in w)
check("writer: 'Medicine 1' stays on one line (one label part)", '<span class="mnum"><span>Medicine</span> 1</span>' in w)
r = G(p1, "/notes/999999")
check("a missing prescription says 'That prescription was not found.' (not 'notes')", "That prescription was not found." in r.text and "Those notes" not in r.text, r.url)
r = P(p1, "/notes/5/write", {"diagnosis": "x"})
check("a patient can't write a prescription", "Only the clinic's doctors can write prescriptions." in toast(p1, r))
clear_pushes()
r = P(o2, "/notes/5/write", {"diagnosis": "Tooth decay, lower molar", "m0_name": "Amoxicillin 500 mg", "m0_dose": "1 capsule",
                             "m0_morning": "1", "m0_night": "1", "m0_days": "5", "advice": "Warm salt water rinse after meals."})
check("send: Prescription sent", r.headers.get("Location", "").endswith("/notes/5") and "Prescription sent. The patient can see it now." in toast(o2, r))
pu = [x for x in pushes() if "prescription" in x.get("title", "")]
check("patient push: Dr. … sent your prescription", len(pu) == 1 and "sent your prescription" in pu[0]["title"]
      and pu[0]["body"].startswith("Your prescription is ready") and pu[0]["url"] == "/notes/5", pushes())
w = G(o2, "/notes/5/write").text
check("writer again: Change prescription + Save and send again", "Change prescription</h" in w and "📤 Save and send again" in w)
r = P(o1, "/notes/5/write", {"diagnosis": "y"})
check("only the writing doctor changes it", "Only Dr. Siddharth Kapoor can change this prescription." in toast(o1, r))
m = G(o2, "/manage").text
check("/manage: Prescription sent ✓", "Prescription sent ✓" in m)
v = G(p1, "/notes/5").text
check("patient: Prescription page with the sheet", "Prescription</h" in v and 'class="rx"' in v and "Amoxicillin 500 mg" in v)
check("patient: clinic name and address at the foot", 'class="rx-foot"' in v and A.CLINIC_ADDR in v and "Open in Google Maps" in v
      and v.find("rx-foot") > v.find("rx-sig"))
check("patient: big Print and Share buttons right under the sheet", '🖨️ Print</button>' in v and 'id="rxshare"' in v and v.find('id="rxshare"') > v.find("rx-foot"))
st = json.loads(html.unescape(re.search(r'<script type="application/json" id="rxtext">(.*?)</script>', v, re.S).group(1)))
check("share text: the whole prescription + clinic address", all(x in st for x in ("Prescription · AK Healthcare", "Dr. Siddharth Kapoor",
      "Tooth decay, lower molar", "1. Amoxicillin 500 mg · 1 capsule · Morning · Night · 5 days", "Warm salt water rinse", A.CLINIC_ADDR)), st)
# owner 2026-12-21: a medico-legal line at the bottom, and an AK Healthcare watermark on the prescription
ML = "This prescription is not valid for medico-legal purposes."
check("medico-legal line: the last line of the sheet, after the clinic address", f'<p class="rx-ml">{ML}</p></div>' in v
      and v.find('class="rx-ml"') > v.find("rx-foot") and v.find('class="rx-ml"') < v.find('id="rxshare"'))
check("medico-legal line: also at the end of the Share text", st.rstrip().endswith(ML), st[-120:])
check("medico-legal line: on the doctor's writing pad too", ML in w and w.find(ML) > w.find('class="rx-sig"'))
check("watermark: faint AK Healthcare logo and name inside the sheet, hidden from screen readers",
      '<div class="rx-wm" aria-hidden="true"><svg' in v and v.find('class="rx-wm"') > v.find('<div class="rx">')
      and "AK Healthcare</b></div>" in v[v.find('class="rx-wm"'):v.find('class="rx-head"')])
check("watermark + top logo use their own colour id (the header's is hidden on paper)",
      v.count('id="lgrx"') == 2 and "url(#lgrx)" in v[v.find('class="rx-wm"'):])
check("watermark sits behind the writing, faint, and prints", ".rx-wm{position:absolute;z-index:-1" in v and "opacity:.07" in v
      and "isolation:isolate" in v and "@media print{.rx-wm{opacity:.09" in v)
check("Hindi: the medico-legal line", HI.get(h(ML)) == "यह पर्चा मेडिको-लीगल (कानूनी) काम के लिए मान्य नहीं है।")
check("patient: Change prescription only for the doctor", "Change prescription" not in v)
check("patient: still add to reminders / ask the doctor", "Add these medicines to my reminders" in v and "Ask the doctor" in v)
vd = G(o2, "/notes/5").text
check("doctor's view: Print, no Share, Change prescription", "🖨️ Print" in vd and 'id="rxshare"' not in vd and "Change prescription" in vd)
check("another patient can't open it", "Amoxicillin" not in G(p2, "/notes/5").text)
check("patient list: Doctor's prescription", "Doctor's prescription</h" in html.unescape(G(p1, "/notes").text))
check("doctor list: Prescriptions you wrote", "Prescriptions you wrote" in G(o2, "/notes").text)
rec = G(p1, "/health/records").text
check("My records row: Doctor's prescription", "Doctor's prescription" in html.unescape(rec) and "Doctor's notes" not in html.unescape(rec))
t = G(p1, "/visits").text
check("My bookings link: Doctor's prescription", "Doctor's prescription" in html.unescape(t) or "Doctor\\'s prescription" in t)
bp = G(p1, "/booking/5").text
check("booking page card: Your prescription / Open prescription", "Your prescription" in bp and "Open prescription" in bp)
for en in ("Doctor's prescription", "Prescription", "Write prescription", "✍️ Write prescription", "Change prescription", "Prescription sent ✓",
           "📤 Send prescription to the patient", "Prescription sent. The patient can see it now.", "🖨️ Print", "📤 Share",
           "Share sends the whole prescription and the clinic address. You choose WhatsApp, SMS or email, and who gets it.",
           "Prescriptions you wrote", "Your prescription", "Open prescription", "Clinic registration",
           "They appear under the prescription, in English or Hindi, and print with it."):
    check(f"Hindi: {en[:50]}", bool(HI.get(h(en))), en)
check("Hindi: Doctor's prescription = डॉक्टर का पर्चा", HI.get(h("Doctor's prescription")) == "डॉक्टर का पर्चा")

# ------------------------------------------------------------------ browser: the check page, Home search, Share, Hindi
out = subprocess.run(["node", os.path.join(HERE, "bkcheck_pw.js")], capture_output=True, text=True, timeout=180,
                     env={**os.environ, "NODE_PATH": subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip(), "D2": d2})
try:
    R = json.loads(out.stdout.strip().splitlines()[-1])
except Exception:
    R = {}
    print(out.stdout[-2000:], out.stderr[-2000:])
check("browser: tap a time + Book → Check your booking page", R.get("check") == "Check your booking", R)
check("browser: Confirm booking → booked", R.get("booked"), R)
check("browser: Home, 'doctors' lists many doctor places", R.get("docRows", 0) >= 6 and "Our doctors" in R.get("docTitles", []), R.get("docTitles"))
check("browser: Home, 'doctors' ends with See all results", R.get("seeAll"), R)
check("browser: Home, empty box hides the list", R.get("hiddenEmpty"), R)
check("browser: Share gives the whole prescription with the address", A.CLINIC_ADDR in (R.get("shared") or ""), R.get("shared"))
check("browser: no script errors", not R.get("errors"), R.get("errors"))
check("browser, Hindi: no English left on the prescription, writer and check pages", not R.get("hiLeft"), R.get("hiLeft"))
check("browser, Hindi: the check page heading is in Hindi", R.get("hiCheck") and not re.search(r"[A-Za-z]{3,}", R["hiCheck"]), R.get("hiCheck"))

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
