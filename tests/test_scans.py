"""X-ray and ultrasound booking + clinic WhatsApp (owner 2026-12-15: "Add these in the app"). Patients book a time at
Kapoor Clinic (/scans), cash at the clinic and the doctor tells the price (owner, same day: no prices in the app);
one person per time and kind; today, tomorrow or the day after, the 10 times; the clinic confirms, moves, cancels or
marks done on /manage; notifications both ways; owners set a clinic WhatsApp number (never a doctor's own) in Clinic
settings; "Send on WhatsApp" for the patient's own visit. PCPNDT line
everywhere ultrasound is booked. Hindi for every new line. Run with NEWF=1 (pushes are recorded)."""
import json, os, re, subprocess, sys, requests
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hih import h, hidict
B = "http://localhost:5056"; ok = fail = 0
IST = timezone(timedelta(hours=5, minutes=30))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


anon, p1, p2, o1, s1 = s(), s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-s1")
G = lambda x, u: x.get(B + u, allow_redirects=False)
F = lambda x, u: x.get(B + u)
scans = lambda: json.loads(requests.get(B + "/fake/scans").text)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]
day = lambda n: (datetime.now(IST) + timedelta(days=n)).strftime("%Y-%m-%d")
slot = lambda n, hm: f"{day(n)}T{hm}"
import ak_app as A, ak_clinic as C, ak_scans as SC  # ak_app first: it loads the others
NO_SEX = C.NO_SEX


def book(x, **kw):
    d = {"kind": "xray", "slot": slot(1, "11:30"), "phone": "9999999999", "who": "me", "asked": "anil", "part": "", "note": ""}
    d.update(kw)
    return x.post(B + "/scans", data=d)   # follows the redirect: the message is on the page


def flash(r):
    return " ".join(re.findall(r'class="toast[^"]*"[^>]*>(.*?)</', r.text, re.S))


# ---------------------------------------------------------------- the page
r = G(anon, "/scans"); t = r.text
check("/scans opens without signing in", r.status_code == 200, r.status_code)
check("title and pay-at-the-clinic line", "<title>X-ray and ultrasound" in t and "Book a time at Kapoor Clinic. Pay at the clinic." in t)
check("signed out: make a free account to book", "Make a free account to book an X-ray or ultrasound time at the clinic." in t and 'href="/login?mode=up"' in t)
check("cash at the clinic, the doctor tells the price; no ₹ anywhere", "Pay in cash at the clinic. The doctor will tell you the price." in t and "₹" not in t.split("<main")[1].split("</main>")[0])
check("PCPNDT line: the sex of an unborn baby is never told", NO_SEX in t)
check("before you come: photo ID, slip, pregnant before X-ray",
      all(w in t for w in ("Bring a photo ID, for example your Aadhaar card.", "slip if you have one.", "Pregnant, or might be? Tell the clinic before an X-ray.")))
check("emergency 112 in danger red", 'class="btn emergency" href="tel:112"' in t)
check("no doctor's phone number anywhere", not any(n in t or f"{n[:5]} {n[5:]}" in t for n in A.PRIVATE_PHONES))
check("no WhatsApp button before a number is set", "wa.me/91" not in t)
t = G(p1, "/scans").text
check("signed in: the booking form", 'action="/scans"' in t and 'name="kind"' in t and 'class="slotpick"' in t)
check("form: who, part, pregnancy tick, who asked, phone (prefilled), note",
      all(w in t for w in (('name="who"' if 'name="who"' in t else "Booking for your child or parent?"), 'name="part"', 'name="pregnancy"', 'name="asked"', 'name="phone" value="9999999999"', 'name="note"')))
check("form: cash at the clinic box + one button", "Cash at the clinic" in t and "The doctor will tell you the price. Nothing to pay in the app." in t
      and "Book · cash at the clinic" in t and "Ask for this time" not in t and "₹" not in t.split("<main")[1].split("</main>")[0])
check("X-ray picked by default", '<option value="xray" selected>' in t)
check("?kind=ultrasound picks ultrasound", '<option value="ultrasound" selected>' in G(p1, "/scans?kind=ultrasound").text)
check("time picker follows the X-ray / ultrasound choice", 'data-docsel="kind"' in t)

# ---------------------------------------------------------------- links from the rest of the app
cl = G(anon, "/clinic").text
check("/clinic X-ray tile books an X-ray", 'href="/scans?kind=xray#book"' in cl)
check("/clinic ultrasound tile books an ultrasound", 'href="/scans?kind=ultrasound#book"' in cl)
check("/clinic has the book button and the line", "Book an X-ray or ultrasound" in cl and "Book a time for an X-ray or ultrasound in the app. Pay in cash at the clinic. The doctor will tell you the price." in cl)
check("/clinic has the PCPNDT line", NO_SEX in cl)
check("front page tiles book scans too", 'href="/scans?kind=xray#book"' in G(anon, "/").text)
check("/doctor hub has the X-ray and ultrasound row", 'href="/scans"' in G(p1, "/doctor").text)
oh = G(o1, "/").text
check("owners' Home: X-ray and ultrasound row to /manage#m-scans", 'href="/manage#m-scans"' in oh and "Times patients asked for at the clinic" in oh)
check("owners' Home: Clinic settings row", 'href="/clinic/settings"' in oh)
sh = G(s1, "/").text
check("reception's Home: X-ray and ultrasound row", 'href="/manage#m-scans"' in sh)
check("reception's Home: no Clinic settings", 'href="/clinic/settings"' not in sh)
check("/scans lights the Doctor tab, is prefetched, has an icon", A.tab_of("/scans") == "/doctor" and "/scans" in A._SAFE and "/scans" in A.PAGE_ICONS)

# ---------------------------------------------------------------- booking
requests.post(B + "/fake/run", json={})  # clears recorded pushes
r = book(p1, part="chest", note="Cough for 2 weeks")
check("X-ray booked: back on /scans with the sent message", r.url.endswith("/scans") and "Sent. The clinic will confirm your time." in r.text, (r.url, flash(r)))
rows = scans()
x1 = rows[-1] if rows else {}
check("row saved as waiting, for this patient, with the details",
      x1.get("status") == "requested" and x1.get("user_id") == "11111111-1111-4111-8111-111111111111" and x1.get("part") == "chest"
      and x1.get("asked_by") == "anil" and x1.get("contact_phone") == "9999999999" and x1.get("pregnancy") is False, x1)
ps = pushes()
check("owners get a notification to confirm", any(p["who"] == "owners" and "X-ray" in p["title"] and p["url"] == "/manage#m-scans" for p in ps), ps)
t = G(p1, "/scans").text
check("my list shows the time, waiting for the clinic", "My X-ray and ultrasound times" in t and "Waiting for the clinic" in t)
check("my list: Directions, Send on WhatsApp (wa.me/?text), Cancel", "Directions to the clinic" in t and "https://wa.me/?text=" in t and "Cancel this time" in t)
check("WhatsApp message carries the clinic and the map", "X-ray%20at%20Kapoor%20Clinic" in t and "google.com%2Fmaps" in t)
sp = re.search(r'data-sp="([^"]+)"', t)
taken = json.loads(sp.group(1).replace("&quot;", '"')).get("taken", {}) if sp else {}
check("the time is shown as taken for X-ray, free for ultrasound",
      slot(1, "11:30") in taken.get("X-ray", []) and slot(1, "11:30") not in taken.get("Ultrasound", []), taken)
r = book(p2)
check("another patient can't take the same X-ray time", SC.TAKEN in r.text, flash(r))
r = book(p2, kind="ultrasound", pregnancy="1", asked="other")
check("same time for an ultrasound is fine", "Sent." in r.text, flash(r))
u2 = scans()[-1]
check("pregnancy ultrasound is marked", u2["kind"] == "ultrasound" and u2["pregnancy"] is True, u2)
book(p2, slot=slot(1, "12:00"), pregnancy="1")
check("pregnancy is never set on an X-ray", scans()[-1]["pregnancy"] is False and scans()[-1]["kind"] == "xray")
check("off-grid time refused", "Please tap a free time" in book(p1, slot=slot(1, "11:15")).text)
check("three days ahead refused", "Please tap a free time" in book(p1, slot=slot(3, "11:30")).text)
check("no phone refused", "Enter your mobile number so the clinic can reach you." in book(p1, slot=slot(1, "15:00"), phone="").text)
check("unknown kind refused", "Choose X-ray or ultrasound." in book(p1, kind="mri", slot=slot(1, "15:00")).text)
t2 = G(p2, "/scans").text
check("a patient sees only their own times", "Cough for 2 weeks" not in t2 and "For:</span> Test Patient" not in t2)

# ---------------------------------------------------------------- the clinic
m = G(o1, "/manage").text
check("/manage has the X-ray and ultrasound section", 'id="m-scans"' in m and "X-ray and ultrasound" in m)
check("/manage: patient, part, who asked, phone link, patient's note",
      "Test Patient" in m and "chest" in m and "Dr. Anil Kapoor" in m and 'href="tel:9999999999"' in m and "Cough for 2 weeks" in m)
check("/manage: pregnancy ultrasound tells staff Form F, never the sex", "Pregnancy ultrasound: fill in Form F. Never tell the sex of the baby." in m)
requests.post(B + "/fake/run", json={})
r = o1.post(B + f"/manage/scan/{x1['id']}", data={"act": "confirm", "clinic_note": "Come 10 minutes early."})
check("owner confirms with a note", "Confirmed. The patient gets a notification." in r.text, flash(r))
x = next(z for z in scans() if z["id"] == x1["id"])
check("row confirmed with the note", x["status"] == "confirmed" and x["clinic_note"] == "Come 10 minutes early.", x)
ps = pushes()
check("patient gets 'confirmed' with the time and note",
      any(p["who"] == x1["user_id"] and "confirmed" in p["title"] and "Come 10 minutes early." in p["body"] and p["url"] == "/scans" for p in ps), ps)
check("the 'confirmed' notification says cash, the doctor tells the price", any("Pay in cash at the clinic. The doctor will tell you the price." in p["body"] for p in ps if p["who"] == x1["user_id"]), ps)
check("patient sees Confirmed and the clinic's note", "From the clinic:" in G(p1, "/scans").text and "Come 10 minutes early." in G(p1, "/scans").text)
new_t = (datetime.now(IST) + timedelta(days=1)).strftime("%Y-%m-%d") + "T18:00"
r = o1.post(B + f"/manage/scan/{x1['id']}", data={"act": "move", "when": new_t})
x = next(z for z in scans() if z["id"] == x1["id"])
check("clinic can move it to any time (staff)", "Moved." in r.text and datetime.fromisoformat(x["starts_at"]).astimezone(IST).strftime("%H:%M") == "18:00", (flash(r), x))
check("patient gets 'New time'", any("New time" in p["title"] for p in pushes()))
r = o1.post(B + f"/manage/scan/{u2['id']}", data={"act": "move", "when": new_t})
check("an ultrasound may share a time with an X-ray", "Moved." in r.text, flash(r))
r = o1.post(B + f"/manage/scan/{scans()[2]['id']}", data={"act": "move", "when": new_t})
check("clinic can't move an X-ray onto another X-ray's time", SC.TAKEN in r.text, flash(r))
r = p1.post(B + f"/manage/scan/{x1['id']}", data={"act": "done"})
check("a patient can't use the clinic's buttons", "Only the clinic can change this." in r.text or "Only clinic staff" in r.text, flash(r))
check("status unchanged after the patient tried", next(z for z in scans() if z["id"] == x1["id"])["status"] == "confirmed")
r = s1.post(B + f"/manage/scan/{u2['id']}", data={"act": "confirm"})
check("reception can confirm too", "Confirmed." in r.text, flash(r))
requests.post(B + "/fake/run", json={})
r = p1.post(B + f"/scans/{x1['id']}/cancel")
check("patient cancels own time", "Cancelled. The time is free again." in r.text, flash(r))
check("owners told about the cancel", any(p["who"] == "owners" and "Cancelled" in p["title"] for p in pushes()))
r = p1.post(B + f"/scans/{u2['id']}/cancel")
check("a patient can't cancel someone else's time", "could not be cancelled" in r.text, flash(r))
for hm in ("12:30", "13:00", "15:00"):
    book(p1, slot=slot(2, hm))
r = book(p1, slot=slot(2, "15:30"))
check("at most 3 times waiting per account", "You already have 3 times waiting for the clinic." in r.text, flash(r))

# ---------------------------------------------------------------- clinic settings: WhatsApp only (no prices)
check("patients can't open Clinic settings", G(p1, "/clinic/settings").headers.get("Location", "").endswith("/account"))
cs = G(o1, "/clinic/settings").text
check("owners see Clinic settings: WhatsApp only, no price boxes", "Clinic settings" in cs and 'name="whatsapp"' in cs
      and 'name="xray"' not in cs and 'name="ultrasound"' not in cs and "the doctor tells them the price" in cs)
r = o1.post(B + "/clinic/settings", data={"xray": "500", "ultrasound": "900", "whatsapp": "98765 43210"})
check("WhatsApp saved", "Saved. Patients see this now." in r.text, flash(r))
check("a price sent anyway is not stored", C.settings(fresh=True).get("xray") is None and C.settings().get("ultrasound") is None, C.settings())
sp = G(anon, "/scans").text
check("still no price on /scans or /clinic", "₹500" not in sp and "₹900" not in sp and "Pay in cash at the clinic. The doctor will tell you the price." in sp and "₹500" not in G(anon, "/clinic").text)
check("clinic WhatsApp button on /scans (wa.me/91…)", "https://wa.me/919876543210?text=" in sp and "Message the clinic on WhatsApp" in sp)
check("clinic WhatsApp button on /clinic", "https://wa.me/919876543210" in G(anon, "/clinic").text)
check("clinic WhatsApp button on /contact", "https://wa.me/919876543210" in G(anon, "/contact").text)
r = o1.post(B + "/clinic/settings", data={"xray": "500", "ultrasound": "900", "whatsapp": "94151 47508"})
check("a doctor's own number is refused", "That is a doctor&#x27;s own number" in r.text or "That is a doctor's own number" in r.text, flash(r))
check("settings unchanged after refusals", 'value="+91 9876543210"' in G(o1, "/clinic/settings").text)
_real = C.settings
C.settings = lambda fresh=False: {"xray": None, "ultrasound": None, "whatsapp": "919415147508"}
check("never shows a doctor's number even if one was stored", C.wa_number() is None and C.wa_button() == "")
C.settings = _real
r = o1.post(B + "/clinic/settings", data={"xray": "", "ultrasound": "", "whatsapp": ""})
check("cleared: no WhatsApp button", "wa.me/91" not in G(anon, "/scans").text and "Pay in cash at the clinic. The doctor will tell you the price." in G(anon, "/scans").text, flash(r))

# ---------------------------------------------------------------- booking page and export
b3 = G(p1, "/booking/3").text
check("confirmed clinic visit: Send on WhatsApp with the doctor and clinic", "https://wa.me/?text=My%20visit%20with%20Dr.%20Anil%20Kapoor%20at%20Kapoor%20Clinic" in b3)
check("unpaid clinic visit (the video's pay screen): no WhatsApp", "wa.me" not in G(p1, "/booking/2").text)
ex = G(p1, "/export")
check("Download my data includes X-ray and ultrasound times", ex.status_code == 200 and '"scans"' in ex.text)

# ---------------------------------------------------------------- Hindi
d = hidict()
miss = [en for en, _ in SC.HI_PAIRS + C.HI_PAIRS if h(en) not in d]
check("every new English line has Hindi", not miss, miss)
check("Hindi PCPNDT line in plain words", "लड़का है या लड़की" in d[h(NO_SEX)])
js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clinic_hi.js")
pages = [["/scans", None], ["/scans", "tok-p1"], ["/clinic", None], ["/clinic/settings", "tok-o1"]]
out = subprocess.run(["node", js], capture_output=True, text=True, timeout=180, env=dict(os.environ, HI_PAGES=json.dumps(pages))).stdout
for line in out.strip().splitlines():
    page, _, left = line.partition(" ")
    rest = [w for w in json.loads(left.strip() or "[]") if w not in ("Test Patient", "chest", "Come 10 minutes early.")]  # the patient's own words stay
    check(f"Hindi page {page}: no English left", not rest, rest)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
