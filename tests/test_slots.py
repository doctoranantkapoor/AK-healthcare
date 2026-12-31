"""Tap-a-time booking (2026-12-14, after comparing with Practo, Apollo 24|7, Zocdoc and Doctolib).
Day row + free times (owner 2026-12-14: only today, tomorrow or the day after, and only 10 times in two groups of 5:
11:00 AM-1:00 PM and 3:00-5:00 PM India time), taken times greyed, no double booking
(database rule bookings_no_clash, mirrored in the harness), "Next free" on doctor cards, the doctor's page with
"Book a time", clinic, FAQs and share, and a check when an unpaid booking's time was taken meanwhile."""
import json, os, re, subprocess, sys, requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app, ak_home, ak_slots  # noqa: E402
B = "http://localhost:5056"; ok = fail = 0
IST = ZoneInfo("Asia/Kolkata")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, cc=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if cc: x.headers["x-vercel-ip-country"] = cc
    return x


G = lambda x, u, **k: x.get(B + u, allow_redirects=False, **k)
P = lambda x, u, d, **k: x.post(B + u, data=d, allow_redirects=False, **k)
flash = lambda r: requests.utils.unquote(r.cookies.get("flash", "") or "")
text = lambda h: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))
books = lambda: json.loads(requests.get(B + "/fake/bookings").text)


def sp(html):
    m = re.search(r'class="slotpick" hidden data-sp="([^"]+)"', html)
    if not m: return None
    import html as H
    return json.loads(H.unescape(m.group(1)))


# ---------------------------------------------------------------- the time grid (pure)
day = (datetime.now(IST) + timedelta(days=2)).date()
g = ak_slots.grid(day)
check("10 times a day: 11:00 AM-1:00 PM and 3:00-5:00 PM India time, 30 minutes apart",
      [t.strftime("%H:%M") for t in g] == ["11:00", "11:30", "12:00", "12:30", "13:00", "15:00", "15:30", "16:00", "16:30", "17:00"]
      and all(t.tzinfo == ak_app.TZ for t in g), [t.strftime("%H:%M") for t in g])
check("two groups of 5 on the buttons: 11 AM to 1 PM, 3 PM to 5 PM",
      [[n for n, a, b in ak_slots.GROUPS], [sum(a <= t.hour < b for t in g) for n, a, b in ak_slots.GROUPS]] == [["11 AM to 1 PM", "3 PM to 5 PM"], [5, 5]])
t0 = g[4]  # 10:00
check("taken: a booking 10 minutes away blocks the time", ak_slots.taken(t0, [t0 + timedelta(minutes=10)]))
check("taken: a booking 15 minutes away does not", not ak_slots.taken(t0, [t0 + timedelta(minutes=15), t0 - timedelta(minutes=15)]))

# ---------------------------------------------------------------- the database rule (file)
sql = open(os.path.join(ROOT, "supabase/migrations/20261214090000_booking_slots_no_clash.sql")).read()
fn = sql.split("create or replace function public.busy_times")[1].split("$function$;")[0]
check("busy_times gives only the doctor and the time", "returns table (doctor text, starts_at timestamptz)" in fn
      and "user_id" not in fn and "patient_name" not in fn and "contact_phone" not in fn)
check("an unpaid booking holds its time 30 minutes", fn.count("interval '30 minutes'") == 1 and "awaiting_payment" in fn)
guard = sql.split("create or replace function public.bookings_no_clash")[1].split("$function$;")[0]
check("no two bookings for one doctor under 15 minutes apart", "interval '15 minutes'" in guard and "b.doctor = new.doctor" in guard
      and "b.id <> new.id" in guard and "already booked" in guard)
check("staff may still put two together; two Book taps wait for each other", "public.is_staff()" in guard and "pg_advisory_xact_lock" in guard)
check("checked on new bookings and moves only (paying never fails here)",
      "before insert or update of starts_at, doctor on public.bookings" in sql and "new.starts_at = old.starts_at" in guard)
check("everyone can read the free times (public doctor pages)", "grant execute on function public.busy_times(bigint) to anon, authenticated" in sql)

# ---------------------------------------------------------------- the forms
p1, p2 = s("tok-p1"), s("tok-p2")
h = G(p1, "/telehealth").text
d = sp(h)
check("/telehealth has the time buttons", d is not None and 'name="slot"' in h, h[:300])
check("3 days: today, tomorrow and the day after (owner 2026-12-14)", d and len(d["days"]) == 3 and d["days"][0]["r"] == "Today"
      and d["days"][1]["r"] == "Tomorrow" and d["days"][2]["d"] == (datetime.now(IST) + timedelta(days=2)).date().isoformat(), d and d["days"])
check("the form says so", "You can book only today, tomorrow or the day after." in h)
check("the 10 times in the form", d and len(d["grid"]) == 10 and d["grid"][0] == "11:00" and d["grid"][-1] == "17:00", d and d["grid"])
check("the form says the times", ak_slots.TIMES_LINE in h and "11:00 AM to 1:00 PM" in ak_slots.TIMES_LINE and "3:00 to 5:00 PM" in ak_slots.TIMES_LINE)
check("the groups go to the page", d and d.get("groups") == [list(x) for x in ak_slots.GROUPS], d and d.get("groups"))
check("the doctor of this form", d and list(d["docs"].values()) == ["Dr. Anil Kapoor"], d and d["docs"])
check("old date box only for phones without scripts (hidden once the buttons are drawn)", 'class="sp-other"' in h and 'name="when"' in h
      and "other.hidden=true" in h)
check("page script for the buttons", "querySelectorAll('.slotpick')" in h)
check("Next free on the booking card", 'class="nextfree"' in h and "Next free:" in h)
h = G(p1, "/telehealth?doc=sid").text
check("Dr. Siddharth's video form follows him", (sp(h) or {}).get("docs") == {"video_sid": "Dr. Siddharth Kapoor"}, (sp(h) or {}).get("docs"))
h = G(p1, "/visits").text
d = sp(h)
check("/visits buttons follow the doctor select", d and d["docs"] == {"anil": "Dr. Anil Kapoor", "sid": "Dr. Siddharth Kapoor"} and 'data-docsel="service"' in h,
      d and d["docs"])

# ---------------------------------------------------------------- book a tapped time
tom = (datetime.now(IST) + timedelta(days=1)).date().isoformat()
slot = f"{tom}T11:00"
n0 = len(books())
r = P(p1, "/book", {"service": "video", "phone": "9876543210", "slot": slot})
check("booking a tapped time", r.status_code == 303 and "/booking/" in r.headers.get("Location", ""), (r.headers.get("Location"), flash(r)))
nb = [b for b in books() if b["id"] not in range(0, 7)]
mine = nb[-1] if nb else {}
at = datetime.fromisoformat(mine.get("starts_at", "2000-01-01T00:00+00:00")).astimezone(IST)
check("stored at 11:00 AM India time", at.strftime("%Y-%m-%dT%H:%M") == slot, mine.get("starts_at"))
r = P(p2, "/book", {"service": "video", "phone": "9876543211", "slot": slot})
check("a second patient can't take the same time", r.status_code == 303 and r.headers.get("Location") == "/telehealth?doc=anil"
      and "already booked" in flash(r), (r.headers.get("Location"), flash(r)))
r = P(p2, "/book", {"ok": "1", "service": "anil", "phone": "9876543211", "slot": f"{tom}T11:00"})
check("...not even as a clinic visit with the same doctor", r.headers.get("Location") == "/visits" and "already booked" in flash(r), flash(r))
r = P(p2, "/book", {"service": "video", "phone": "9876543211", "when": f"{tom}T11:10"})
check("...nor 10 minutes later with the old box (not one of the 10 times)", "tap a free time" in flash(r), flash(r))
check("no booking was made for those", len(books()) == n0 + 1, len(books()) - n0)
r = P(p2, "/book", {"service": "video", "phone": "9876543211", "slot": f"{tom}T11:30"})
check("the next time (11:30 AM) is fine", "/booking/" in r.headers.get("Location", ""), flash(r))
r = P(p2, "/book", {"ok": "1", "service": "sid", "phone": "9876543211", "slot": slot})
check("the other doctor at the same time is fine", "/booking/" in r.headers.get("Location", ""), flash(r))
d = sp(G(p2, "/telehealth").text)
check("the taken time is greyed for others", slot in d["taken"]["Dr. Anil Kapoor"] and f"{tom}T11:30" in d["taken"]["Dr. Anil Kapoor"]
      and f"{tom}T12:00" not in d["taken"]["Dr. Anil Kapoor"], d["taken"])
d = sp(G(p2, "/visits").text)
check("…and on the clinic form, per doctor", slot in d["taken"]["Dr. Anil Kapoor"] and slot in d["taken"]["Dr. Siddharth Kapoor"]
      and f"{tom}T11:30" not in d["taken"]["Dr. Siddharth Kapoor"], d["taken"])

# wrong slots are refused
for bad, why in ((f"{tom}T11:07", "not one of the 10 times"), (f"{tom}T21:00", "at night"), (f"{tom}T10:00", "before 11 AM"),
                 (f"{tom}T14:00", "in the break (1 to 3 PM)"), (f"{tom}T17:30", "after 5 PM"), (f"{tom}T11:15", "a quarter past"),
                 ("2020-01-01T11:00", "in the past"), ("tomorrow", "not a time")):
    r = P(p1, "/book", {"service": "video", "phone": "9876543210", "slot": bad})
    check(f"slot refused: {why}", r.headers.get("Location") == "/telehealth?doc=anil" and "tap a free time" in flash(r), (r.headers.get("Location"), flash(r)))

# only today, tomorrow or the day after (owner 2026-12-14)
d2, d3 = [(datetime.now(IST) + timedelta(days=k)).date().isoformat() for k in (2, 3)]
n1 = len(books())
for f_, v in (("slot", f"{d3}T11:00"), ("when", f"{d3}T11:00"), ("slot", f"{(datetime.now(IST) + timedelta(days=30)).date()}T11:00")):
    r = P(p1, "/book", {"service": "video", "phone": "9876543210", f_: v})
    check(f"3 days ahead or later is refused ({f_} {v[:10]})", r.headers.get("Location") == "/telehealth?doc=anil"
          and "tomorrow or the day after" in flash(r), (r.headers.get("Location"), flash(r)))
check("…and nothing was booked", len(books()) == n1, len(books()) - n1)
r = P(p1, "/book", {"ok": "1", "service": "anil", "phone": "9876543210", "slot": f"{d2}T17:00"})
check("the day after tomorrow, last time of the day, is fine", "/booking/" in r.headers.get("Location", ""), flash(r))
check("the database refuses it too", "+ 2 then" in guard and "today, tomorrow or the day after" in guard and guard.index("+ 2 then") > guard.index("is_staff()"))
check("the database allows only the same 10 times", "(" + ", ".join(f"'{h:02d}:{m:02d}'" for h, m in ak_slots.TIMES) + ")" in " ".join(guard.split())
      and guard.index("'11:00'") > guard.index("is_staff()"))
r = P(p1, "/book", {"ok": "1", "service": "anil", "phone": "9876543210", "when": f"{d2}T09:00"})
check("the old typed box can't book a morning time either", "tap a free time" in flash(r), flash(r))

# ---------------------------------------------------------------- moving
bid = mine.get("id")
h = G(p1, f"/booking/{bid}").text
d = sp(h)
check("Change date or time has the buttons", d is not None and "/move" in h)
check("…with this booking's own time marked, not taken", d and d["cur"] == slot and slot not in d["taken"]["Dr. Anil Kapoor"], d and (d["cur"], d["taken"]))
r = P(p1, f"/booking/{bid}/move", {"slot": f"{tom}T11:30"})
check("can't move onto someone else's time", "already booked" in flash(r), flash(r))
r = P(p1, f"/booking/{bid}/move", {"slot": f"{d3}T15:30"})
check("can't move it 3 days ahead", "tomorrow or the day after" in flash(r), flash(r))
r = P(p1, f"/booking/{bid}/move", {"slot": f"{tom}T10:00"})
check("can't move it to 10 AM", "tap a free time" in flash(r), flash(r))
r = P(p1, f"/booking/{bid}/move", {"slot": f"{tom}T15:30"})
check("move to a free time", "New time saved" in flash(r), flash(r))
nb = {b["id"]: b for b in books()}
check("moved to 3:30 PM", datetime.fromisoformat(nb[bid]["starts_at"]).astimezone(IST).strftime("%H:%M") == "15:30", nb[bid]["starts_at"])
r = P(p2, "/book", {"service": "video", "phone": "9876543211", "slot": slot})
check("the old time is free again", "/booking/" in r.headers.get("Location", ""), flash(r))
h = G(s("tok-s1"), "/manage").text
check("reception's /manage keeps the plain box (no buttons on every card)", 'class="slotpick"' not in h and "/move" in h)
r = P(s("tok-s1"), f"/booking/{bid}/move", {"when": f"{(datetime.now(IST) + timedelta(days=6)).date()}T11:00", "next": "/manage"})
check("reception may still move a booking further ahead, at any time", "New time saved" in flash(r), flash(r))
r = P(s("tok-s1"), f"/booking/{bid}/move", {"when": f"{tom}T11:00", "next": "/manage"})

# ---------------------------------------------------------------- an unpaid booking holds its time for 30 minutes
r = P(p1, "/book", {"service": "video_sid", "phone": "9876543210", "slot": f"{tom}T15:00"})
old = int(r.headers["Location"].rsplit("/", 1)[1].split("#")[0])
requests.post(B + f"/fake/booking/{old}", json={"created_at": (datetime.now(IST) - timedelta(minutes=40)).isoformat()})
d = sp(G(p2, "/telehealth?doc=sid").text)
check("after 30 unpaid minutes the time is free for others", f"{tom}T15:00" not in d["taken"]["Dr. Siddharth Kapoor"], d["taken"])
r = P(p2, "/book", {"service": "video_sid", "phone": "9876543211", "slot": f"{tom}T15:00"})
check("someone else books it", "/booking/" in r.headers.get("Location", ""), flash(r))
# video calls are confirmed on the phone since 2026-12-15 ("I have called"), not paid in the app
r = P(p1, f"/booking/{old}/called", {})
check("saying 'I have called' for the old booking now asks for a new time", "pick a new time" in flash(r), flash(r))
r = P(p1, f"/booking/{old}/move", {"slot": f"{tom}T16:00"})
r = P(p1, f"/booking/{old}/called", {})
check("after moving, 'I have called' works (then: pay online)", "Now pay online for your video call" in flash(r)
      and requests.get(B + "/fake/bookings").json() and [x for x in requests.get(B + "/fake/bookings").json() if x["id"] == old][0]["status"] == "awaiting_confirmation", flash(r))

# ---------------------------------------------------------------- next free, doctor cards, the doctor's page
nf = ak_slots.next_free("Dr. Anil Kapoor", {})
lo = ak_slots.earliest()
allg = [t for dd in ak_slots.days() for t in ak_slots.grid(dd) if t >= lo]
check("next free with nothing booked = the first of the 10 times from 15 minutes ahead", nf is not None and allg and nf == allg[0]
      and ak_slots.on_grid(nf), (nf, lo))
check("next free skips a taken time", len(allg) < 2 or ak_slots.next_free("Dr. Anil Kapoor", {"Dr. Anil Kapoor": [nf]}) == allg[1])
check("next free words", ak_slots.nice(datetime.now(IST).replace(hour=16, minute=30)) == "<span>Today</span>, <span>4:30 PM</span>")
for path in ("/doctor", "/doctors"):
    h = G(p1, path).text
    check(f"{path}: Next free on both doctors", h.count('class="nextfree"') == 2, h.count('class="nextfree"'))
anon = s()
h = G(anon, "/doctors/anil").text
t = text(h)
check("doctor page works signed out", "Dr. Anil Kapoor" in t and 'class="slotpick"' in h)
d = sp(h)
check("doctor page: the doctor's own times", d and d["docs"] == {"anil": "Dr. Anil Kapoor"})
check("doctor page: video and clinic buttons after a time is tapped", 'class="sp-go" hidden' in h and 'data-base="/telehealth?doc=anil#book"' in h
      and 'data-base="/visits?service=anil#book"' in h, re.findall(r'data-base="[^"]+"', h))
check("doctor page: both fees on top", "Video call" in t and "₹1,500" in t and "Clinic visit" in t and "₹1,000" in t)
check("doctor page: free chat days, prescription, clinic and map", "Free chat for 7 days after your visit" in t and "Your prescription in the app" in t
      and ak_app.CLINIC_ADDR in t and "google.com/maps/search" in h)
check("doctor page: questions answered", all(q in t for q in ("How do I book this doctor?", "How does the video call work?", "Where is the clinic?",
                                                                 "Can I change or cancel my booking?", "What if it is an emergency?")))
check("doctor page: what to see the doctor for (same as the chooser)", "Book this doctor for" in t and "Fever, cough or cold" in t and "Tooth pain" not in t)
check("doctor page: share button", 'id="dshare"' in h and "navigator.share" in h)
check("doctor page: no phone number", not any(p in h for p in ak_app.PRIVATE_PHONES), [p for p in ak_app.PRIVATE_PHONES if p in h])
h = G(anon, "/doctors/sid").text
check("Dr. Siddharth's page: teeth, his fees", "Tooth pain or teeth" in text(h) and "₹250" in text(h) and "₹500" in text(h)
      and 'data-base="/telehealth?doc=sid#book"' in h)
h = G(p1, "/telehealth?slot=" + f"{tom}T16:30").text
check("a time from the doctor's page arrives picked", (sp(h) or {}).get("pre") == f"{tom}T16:30")
h = G(p1, "/telehealth?slot=<script>").text
check("a strange slot in the address is ignored safely", (sp(h) or {}).get("pre") == "" and "<script>" not in h.split("data-sp=")[1][:2000])

# ---------------------------------------------------------------- Hindi
hi = json.loads(G(s(), "/i18n/hi.json").text)
need = [en for en, _ in ak_slots.WORDS]
miss = [w for w in need if ak_home._hash(w) not in hi]
check("every picker and doctor-page line has Hindi", not miss, miss)
check("Hindi uses अकाउंट/simple words, no भुगतान", not any("भुगतान" in hi[ak_home._hash(w)] for w in need if ak_home._hash(w) in hi))

# ---------------------------------------------------------------- in a browser
out = subprocess.run(["node", os.path.join(HERE, "slots_pw.js")], capture_output=True, text=True, timeout=240)
for line in out.stdout.splitlines():
    if line.startswith("OK "): check("browser: " + line[3:], True)
    elif line.startswith("NO "): check("browser: " + line[3:], False, line)
if out.returncode != 0 or "OK " not in out.stdout:
    check("browser test ran", False, (out.stdout + out.stderr)[-600:])

print(f"{ok} passed, {fail} failed")
