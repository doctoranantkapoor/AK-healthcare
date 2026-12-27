"""Owner 2026-12-27 ("2 yes"): the clinic is closed on Sunday (its pad says "रविवार बन्द"), so patients can't book a
clinic visit, a video call or an X-ray / ultrasound on a Sunday, or move a booking to one. Reception and the owners still
can (owner 2026-12-14: staff may book any day and time). The real rule is Sunday (ak_slots.CLOSED = {6}); tests run on
any day of the week, so this test starts the fake backend with CLOSED=1: tomorrow is the closed day.
Run with "NEWF=1 CLOSED=1"."""
import html, json, os, re, subprocess, sys, requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_slots
B = "http://localhost:" + os.environ.get("PORT", "5056"); ok = fail = 0
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
IST = ZoneInfo("Asia/Kolkata")


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


def toast(x, r):
    t = x.get(B + r.headers.get("Location", "/")).text
    return html.unescape(" ".join(re.findall(r'class="toast[^"]*"[^>]*>(.*?)</', t, re.S)))


p1, p2, s1 = s("tok-p1"), s("tok-p2"), s("tok-s1")
G = lambda x, u: x.get(B + u)
P = lambda x, u, d=None: x.post(B + u, data=d or {}, allow_redirects=False)
now = datetime.now(IST)
tom = (now + timedelta(days=1)).date().isoformat()   # closed in this test
d2 = (now + timedelta(days=2)).date().isoformat()    # open

check("the real rule: closed on Sunday", ak_slots.CLOSED == {6} and ak_slots.CLOSED_LINE == "Closed on Sunday."
      and ak_slots.SUN_MSG == "The clinic is closed on Sunday. Please pick another day.")
check("the real rule: Sunday 3 Jan 2027 is closed, Monday 4 Jan is open",
      ak_slots.closed(datetime(2027, 1, 3).date()) and not ak_slots.closed(datetime(2027, 1, 4).date()))

# the day row
h = G(p1, "/visits?service=anil").text
m = re.search(r'data-sp="([^"]+)"', h)
D = json.loads(html.unescape(m.group(1))) if m else {}
days = D.get("days", [])
check("the picker marks the closed day", len(days) == 3 and [x["c"] for x in days] == [0, 1, 0], days)
check("no taken times listed for the closed day", not any(k.startswith(tom) for v in D.get("taken", {}).values() for k in v))
check("the picker carries the closed-day words", D.get("shut") == ak_slots.SUN_MSG)
check("the form says: closed on Sunday", "<span>Closed on Sunday.</span>" in h)
t = G(p1, "/telehealth").text
check("video form: times line says Monday to Saturday, closed on Sunday", ak_slots.TIMES_LINE in t
      and "Monday to Saturday" in ak_slots.TIMES_LINE and ak_slots.TIMES_LINE.endswith("Closed on Sunday."))
dp = G(s(), "/doctors/anil").text
nf = re.findall(r'class="nextfree">(.*?)</span></b></span>', dp, re.S)
check("next free time never falls on the closed day", nf and "Tomorrow" not in nf[0], nf)

# patients can't book or move to the closed day
n_before = len(G(p1, "/visits").text)
r = P(p1, "/book", {"service": "anil", "phone": "9876543210", "slot": f"{tom}T11:30"})
check("clinic visit on the closed day: refused with the Sunday words", ak_slots.SUN_MSG in toast(p1, r))
r = P(p1, "/book", {"ok": "1", "service": "anil", "phone": "9876543210", "slot": f"{tom}T11:30"})
check("... also after the check page", ak_slots.SUN_MSG in toast(p1, r))
r = P(p2, "/book", {"service": "video", "phone": "9876543211", "slot": f"{tom}T12:00"})
check("video call on the closed day: refused", ak_slots.SUN_MSG in toast(p2, r))
r = P(p1, "/scans", {"kind": "xray", "slot": f"{tom}T11:30", "phone": "9999999999", "who": "me", "asked": "anil"})
check("X-ray on the closed day: refused", ak_slots.SUN_MSG in toast(p1, r))
r = P(p1, "/book", {"ok": "1", "service": "anil", "phone": "9876543210", "slot": f"{d2}T15:30"})
loc = r.headers.get("Location", "")
check("an open day still books", r.status_code in (302, 303) and re.search(r"/booking/\d+", loc), (r.status_code, loc))
bid = re.search(r"/booking/(\d+)", loc).group(1) if re.search(r"/booking/(\d+)", loc) else "0"
r = P(p1, f"/booking/{bid}/move", {"slot": f"{tom}T15:30"})
check("moving it to the closed day: refused", ak_slots.SUN_MSG in toast(p1, r))
r = P(p1, "/scans", {"kind": "ultrasound", "slot": f"{d2}T16:30", "phone": "9999999999", "who": "me", "asked": "none"})
check("an X-ray/ultrasound on an open day still works", "Sent. The clinic will confirm your time." in toast(p1, r))

# staff may still use the closed day
r = P(s1, f"/booking/{bid}/move", {"when": f"{tom}T16:15", "next": "/manage"})
check("reception can still move a booking to the closed day", r.status_code in (302, 303) and "New time saved" in toast(s1, r), toast(s1, r))

# the database (migration) has the same rule, after the staff check
sql = open(os.path.join(ROOT, "supabase/migrations/20261227120000_owners_write_rx_sunday_closed.sql")).read()
nc = sql.split("create or replace function public.bookings_no_clash()")[1].split("$function$;")[0]
check("SQL: bookings refuse Sunday for patients", "extract(isodow from (new.starts_at at time zone 'Asia/Kolkata')) = 7" in nc
      and ak_slots.SUN_MSG in nc and nc.index("isodow") > nc.index("is_staff()"))
sg = sql.split("create or replace function public.scan_bookings_guard()")[1].split("$function$;")[0]
check("SQL: X-ray/ultrasound refuse Sunday for patients", "extract(isodow from ist) = 7 and not staff" in sg and ak_slots.SUN_MSG in sg)
check("SQL: the other booking rules are unchanged", "+ 2 then" in nc and "'11:00', '11:30', '12:00', '12:30', '13:00', '15:00', '15:30', '16:00', '16:30', '17:00'" in nc
      and "That time is already booked. Please pick another time." in nc and "pg_advisory_xact_lock" in nc)
check("the app reads the database's Sunday refusal", ak_slots.refused("ERROR: The clinic is closed on Sunday. Please pick another day.") == ak_slots.SUN_MSG
      and ak_slots.refused("You can book only today, tomorrow or the day after.") == ak_slots.PICK_MSG and ak_slots.refused("other") is None)

# Hindi
hi = G(p1, "/i18n/hi.json").text
check("Hindi for the Sunday words", all(x in hi for x in ("रविवार को क्लिनिक बंद रहता है।", "रविवार को क्लिनिक बंद रहता है। कोई और दिन चुनें।",
                                                          "सोमवार से शनिवार", '"बंद"')))

# browser
out = subprocess.run(["node", os.path.join(HERE, "sunday_pw.js")], capture_output=True, text=True, timeout=180,
                     env=dict(os.environ, TOM=tom, PORT=os.environ.get("PORT", "5056")))
lines = [l for l in out.stdout.splitlines() if l[:3] in ("OK ", "NO ")]
for l in lines:
    check("browser: " + l[3:], l.startswith("OK "), l)
check("browser test ran", len(lines) >= 10, out.stdout[-800:] + out.stderr[-800:])
print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
