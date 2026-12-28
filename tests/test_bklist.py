"""Clearer booking list (catch-up improvement run 2026-12-20; ideas from HotDoc, Patient Access and MyChart).
Chips say what is true now ("Past", "Not confirmed yet"), a past booking with the doctor's notes links to them on
My bookings, and the doctor's notes are also under My records. Run with NEWF=1 (tok-p1: booking 2 = unpaid clinic
visit, 3 = confirmed clinic visit, 5 = past confirmed clinic visit with Dr. Siddharth)."""
import json, os, re, subprocess, sys, requests
from datetime import timedelta
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hih import h, hidict
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, hi=False):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if hi: x.cookies.set("akl", "hi")
    return x


p1, p2, o1, sid = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-o2")
G = lambda x, u: x.get(B + u, allow_redirects=False)
chips = lambda t: re.findall(r'class="chip[^"]*"[^>]*>([^<]+)<', t)
import ak_app as A, ak_bklist as L  # ak_app first: it loads the others

# ---------------------------------------------------------------- the chip rules
now = A.now()
iso = lambda d: (now + d).isoformat()
cv = lambda st, d, kind="appointment": {"status": st, "starts_at": iso(d), "kind": kind, "doctor": "Dr. Anil Kapoor"}
check("past confirmed booking: Past", L.chip(cv("confirmed", -timedelta(hours=3))) == ("Past", "off"))
check("confirmed booking 1 hour ago: still Confirmed (visit may run late)", L.chip(cv("confirmed", -timedelta(hours=1))) is None)
check("confirmed booking later: Confirmed", L.chip(cv("confirmed", timedelta(hours=5))) is None)
check("unconfirmed booking whose time passed: Not confirmed", L.chip(cv("awaiting_payment", -timedelta(days=1))) == ("Not confirmed", "off"))
check("upcoming unconfirmed clinic visit: Not confirmed yet", L.chip(cv("awaiting_payment", timedelta(hours=5))) == ("Not confirmed yet", "warn"))
check("upcoming unconfirmed video call: left to the call-the-clinic chip",
      L.chip(cv("awaiting_payment", timedelta(hours=5), "video")) is None)
check("doctor choices on /visits have Hindi (made from the real fees)", sum(1 for en, _ in L.HI_PAIRS if " · ₹" in en) == 2,
      [en for en, _ in L.HI_PAIRS if " · ₹" in en])
check("cancelled: stays Cancelled", L.chip(cv("cancelled", -timedelta(days=2))) is None)
check("waiting for the clinic, time passed: left as it is", L.chip(cv("awaiting_confirmation", -timedelta(days=1))) is None)
check("bad date: no crash", L.chip({"status": "confirmed", "starts_at": "nope"}) is None)

# ---------------------------------------------------------------- My bookings and the booking pages
t = G(p1, "/visits").text
c = chips(t)
check("My bookings: the unpaid clinic visit says Not confirmed yet", "Not confirmed yet" in c, c)
check("My bookings: no clinic visit says 'Pay to confirm' any more", "Pay to confirm" not in c, c)
check("My bookings: the past visit says Past", "Past" in c, c)
check("My bookings: upcoming visits still say Confirmed", "Confirmed" in c, c)
check("booking 2 page: Not confirmed yet", chips(G(p1, "/booking/2").text)[:1] == ["Not confirmed yet"], chips(G(p1, "/booking/2").text))
check("booking 5 page (3 hours ago): Past", chips(G(p1, "/booking/5").text)[:1] == ["Past"], chips(G(p1, "/booking/5").text))
check("booking 3 page (upcoming): Confirmed", chips(G(p1, "/booking/3").text)[:1] == ["Confirmed"], chips(G(p1, "/booking/3").text))
m = G(o1, "/manage").text
check("clinic's booking list uses the same chips", "Past" in chips(m) and "Not confirmed yet" in chips(m), sorted(set(chips(m))))
# owner 2026-12-20: "Write visit notes" as soon as a booking is confirmed (it used to wait until 1 hour before)
check("Write visit notes: on a confirmed clinic visit 2 days away", 'href="/notes/3/write"' in m)
check("Write visit notes: on a confirmed video call 3 hours away", 'href="/notes/4/write"' in m)
check("Write visit notes: not on an unconfirmed booking", 'href="/notes/2/write"' not in m)
w = G(o1, "/notes/3/write")
check("Dr. Anil can open the notes writer for that booking now", w.status_code == 200 and 'name="diagnosis"' in w.text, w.status_code)
check("the clinic's help line says notes can be written once confirmed", "As soon as a booking is confirmed, you can tap" in m)
check("Hindi for the new help line", hidict().get(h("For a confirmed video call, the patient calls you inside the app at the booked time. As soon as a booking is confirmed, you can tap")) == "पक्की वीडियो कॉल में मरीज़ तय समय पर ऐप के अंदर आपको कॉल करता है। बुकिंग पक्की होते ही आप")
check("no notes link before the doctor writes notes", 'class="bk-notes"' not in t)

# ---------------------------------------------------------------- the notes link
r = sid.post(B + "/notes/5/write", data={"diagnosis": "Decayed lower molar", "advice": "Soft food today"}, allow_redirects=False)
check("Dr. Siddharth saves notes for booking 5", r.status_code in (302, 303), r.status_code)
t = G(p1, "/visits").text
check("My bookings: past visit links to its notes", '<a class="bk-notes" href="/notes/5">📝 <span>Doctor\'s prescription</span>' in t, t[t.find("bk-notes") - 100:][:300])
check("only that booking gets the link", t.count('class="bk-notes"') == 1, t.count('class="bk-notes"'))
check("the link sits under booking 5's row", t.find('href="/booking/5"') < t.find('href="/notes/5"'), (t.find('href="/booking/5"'), t.find('href="/notes/5"')))
n = G(p1, "/notes/5")
check("the link opens the notes", n.status_code == 200 and "Decayed lower molar" in n.text, n.status_code)
check("another patient sees no link and can't open the notes",
      'href="/notes/5"' not in G(p2, "/visits").text and "Decayed lower molar" not in G(p2, "/notes/5").text)
check("note_ids is safe when the database fails", L.note_ids("not-a-uuid'") == set() or isinstance(L.note_ids("x"), set))

# ---------------------------------------------------------------- My records
rec = G(p1, "/health/records").text
check("My health → My records: no separate prescription row; prescriptions are in My reports (owner 28 Dec: no duplicates)", 'href="/notes"' not in rec and 'href="/reports"' in rec)
check("My reports says it holds prescriptions", "Prescriptions, X-rays, scans and test reports" in rec)
acc = G(p1, "/account").text
i_rec = acc.find('<div class="hsec">My records</div>')
check("Me → My records: My reports, no separate prescription row", i_rec > 0 and acc.find('href="/reports"', i_rec) > i_rec and acc.find('href="/notes"', i_rec) < 0)
check("patients' /notes opens My reports", G(p1, "/notes").headers.get("Location", "").endswith("/reports"))

# ---------------------------------------------------------------- Hindi
d = hidict()
miss = [en for en, _ in L.HI_PAIRS if h(en) not in d]
check("every new English line has Hindi", not miss, miss)
for en in ("Past", "Doctor's prescription", "Prescriptions from your doctor after each visit", "Confirmed"):
    check(f"Hindi for: {en}", h(en) in d, en)
check("Hindi: Not confirmed yet = अभी पक्की नहीं", d.get(h("Not confirmed yet")) == "अभी पक्की नहीं")
th = G(s("tok-p1", hi=True), "/visits").text
check("Hindi page carries the dictionary version", "/i18n/hi.json" in th or "i18n" in th)
pages = '[["/visits","tok-p1"],["/booking/2","tok-p1"],["/booking/5","tok-p1"],["/health/records","tok-p1"]]'
out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=240,
                     env=dict(os.environ, HI_PAGES=pages, NODE_PATH=subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip())).stdout
lines = out.strip().splitlines()
check("Hindi scan ran on 4 pages", len(lines) == 4, out[-300:])
for line in lines:
    page, _, left = line.partition(" ")
    left = [x for x in json.loads(left or "[]") if x not in ("Decayed lower molar", "Soft food today", "Test Patient")]
    check(f"Hindi page {page}: no English left", not left, left)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
