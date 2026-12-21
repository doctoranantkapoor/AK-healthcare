"""Kapoor Clinic page (improvement run 2026-12-15): /clinic shows what the clinic has (doctor's check-ups, teeth, X-ray,
ultrasound) and the way there; linked from the front page, the /doctor hub, /about, /contact and the doctor page; a
confirmed clinic visit gets "Directions to the clinic". Facts only from the registration board, no prices, no
doctor's phone number. Hindi for every new line, plus the /contact page and two half-English booking lines."""
import os, re, subprocess, sys, requests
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


anon, p1, o1 = s(), s("tok-p1"), s("tok-o1")
G = lambda x, u: x.get(B + u, allow_redirects=False)

# ---------------------------------------------------------------- the page
r = G(anon, "/clinic")
t = r.text
check("/clinic opens without signing in", r.status_code == 200, r.status_code)
check("title is the clinic's registered name", "<title>Kapoor Clinic" in t, re.findall(r"<title>[^<]*", t))
for w in ("Doctor's check-up", "Teeth", "X-ray", "Ultrasound", "Book a time at the clinic", "Dr. Anil Kapoor", "Dr. Siddharth Kapoor"):
    check(f"lists {w}", w in t)
check("address and Google Maps link", "Nighasan Road, opposite Kamal Cinema" in t and "google.com/maps/search/?api=1" in t and "query=Kapoor+Clinic" in t)
check("Google Maps opens in a new tab safely", 'target="_blank" rel="noopener"' in t)
check("share button (shown by script)", 'id="dshare" hidden' in t and "Share the clinic" in t)
check("booking times line", "11:00 AM to 1:00 PM and 3:00 to 5:00 PM" in t)
check("registration and HFR shown", "RMEE2108430" in t and "IN0911572051" in t)
check("emergency 112 in danger red", 'class="btn emergency" href="tel:112"' in t)
check("no price on the page until an owner sets scan prices (Clinic settings, test_scans)", "₹" not in t.split("<main")[1].split("</main>")[0], "₹ found")
check("no doctor's phone number anywhere", not re.search(r"94152|\b[6-9]\d{9}\b", t))
check("signed out: Book goes to sign-up", 'href="/login?mode=up">Book a clinic visit' in t)
check("doctor tiles open the doctor pages", 'href="/doctors/anil"' in t and 'href="/doctors/sid"' in t)
t2 = G(p1, "/clinic").text
check("signed in: Book goes to the clinic booking form", 'href="/visits#book">Book a clinic visit' in t2)
check("signed in: Add a report goes to /reports", 'href="/reports">Add a report' in t2)
check("signed in: the Doctor tab is lit", re.search(r'href="/doctor"[^>]*aria-current', t2) is not None)
check("page header banner with its own icon", 'class="phead"' in t2 or "phead" in t2)

# ---------------------------------------------------------------- where it is linked
front = G(anon, "/").text
check("front page has the clinic section", "At Kapoor Clinic" in front and 'href="/clinic">See the clinic' in front)
check("front page clinic section comes after the doctors", front.find("Meet your doctors") < front.find("At Kapoor Clinic") < front.find("See a doctor in 4 steps"))
hub = G(p1, "/doctor").text
check("/doctor hub row 'Our clinic'", 'href="/clinic"' in hub and "X-ray, ultrasound, teeth, check-ups and the way there" in hub)
rows = hub[hub.find("At Kapoor Clinic"):]  # since 2026-12-20 the hub rows are in labelled groups (ak_home.doctor_groups)
check("hub row is the first row of 'At Kapoor Clinic', before X-ray and ultrasound",
      "At Kapoor Clinic" in hub and -1 < rows.find('href="/clinic"') < rows.find('href="/scans"'))
ab = G(anon, "/about").text
check("/about lists the clinic's services and links /clinic",
      "At the clinic: doctor's check-ups, teeth, X-ray and ultrasound." in ab and 'href="/clinic"' in ab)
check("/about says both doctors do video calls (Dr. Siddharth since 13 Dec)",
      "Dr. Anil Kapoor and Dr. Siddharth Kapoor, our dentist, see patients at the clinic and by video call." in ab
      and "sees patients in person." not in ab)
co = G(anon, "/contact").text
check("/contact: Dr. Siddharth does video calls too", "Dr. Siddharth Kapoor (dentist): clinic visits and video calls." in co)
check("/contact links /clinic", 'href="/clinic"' in co)
dp = G(anon, "/doctors/anil").text
check("doctor page clinic card links /clinic", 'href="/clinic">X-ray, ultrasound and more at the clinic' in dp)

# ---------------------------------------------------------------- directions on a confirmed clinic visit
b3 = G(p1, "/booking/3").text   # confirmed clinic visit, in 2 days
check("confirmed clinic visit has Directions to the clinic", "Directions to the clinic" in b3)
b2 = G(p1, "/booking/2").text   # clinic visit waiting for payment (the video's pay screen: unchanged)
check("unpaid clinic visit: no directions button (pay screen unchanged)", "Directions to the clinic" not in b2)
b1 = G(p1, "/booking/1").text   # video call
check("video call booking: no directions button", "Directions to the clinic" not in b1)
b5 = G(p1, "/booking/5").text   # clinic visit 3 hours ago
check("past clinic visit: no directions button", "Directions to the clinic" not in b5)
check("confirmed card: date in its own node and come-early line split for Hindi",
      "<span>Please come 10 minutes early. Bring your old prescriptions and reports.</span>" in b3)

# ---------------------------------------------------------------- speed, menu
import ak_app as A
check("/clinic is in the safe prefetch list", "/clinic" in A._SAFE)
check("/clinic lights the Doctor tab", A.tab_of("/clinic") == "/doctor")
check("/clinic has a page icon and subtitle", "/clinic" in A.PAGE_ICONS and "/clinic" in A.PAGE_SUBS)

# ---------------------------------------------------------------- Hindi
import ak_clinic as C
d = hidict()
miss = [en for en, _ in C.HI_PAIRS if h(en) not in d]
check("every new English line has Hindi", not miss, miss)
for en in ("Kapoor Clinic", "Open in Google Maps", "Add a report", "Our clinic", "Clinic registration", "Call 112",
           "In an emergency, call 112. Do not wait for an appointment.", A.ak_slots.TIMES_LINE):
    check(f"existing Hindi for: {en}", h(en) in d, en)
check("Hindi uses everyday words (no 'सुविधा' jargon in tiles)", d[h("Doctor's check-up")] == "डॉक्टर से जाँच" and d[h("X-ray")] == "एक्स-रे")
check("Hindi hint quotes the Hindi tick box, not English",
      "Let my doctors" not in d[h("Have reports, X-rays or old prescriptions? Add them in My reports and keep “Let my doctors at AK Healthcare see this report” ticked, so the doctor can read them before your visit.")])
# the browser scan: no English left on these pages in Hindi
js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clinic_hi.js")
out = subprocess.run(["node", js], capture_output=True, text=True, timeout=180).stdout
for line in out.strip().splitlines():
    page, _, left = line.partition(" ")
    check(f"Hindi page {page}: no English left", left.strip() == "[]", left)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
