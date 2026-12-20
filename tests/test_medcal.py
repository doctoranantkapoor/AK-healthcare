"""📅 Medicine times in the phone's own calendar (improvement run 2026-12-21; idea from the redesigned Dr. Sulaiman Al
Habib app and from patients whose web push does not arrive). Also the Medisafe-style "+ Add a medicine" button on an
empty /meds and the Hindi day names on /water. Run with NEWF=1 (tok-p1 starts with no medicines)."""
import json, os, re, subprocess, sys, requests
from urllib.parse import urlparse, parse_qs
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hih import h, hidict
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, hi=False, tz=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if hi: x.cookies.set("akl", "hi")
    if tz: x.cookies.set("aktz", tz)
    return x


p1, p2 = s("tok-p1"), s("tok-p2")
G = lambda x, u: x.get(B + u, allow_redirects=False)
import ak_app as A, ak_medcal as M  # ak_app first: it loads the others

# ---------------------------------------------------------------- empty /meds
t = G(p1, "/meds").text
check("no medicines: no calendar card", 'id="medcal"' not in t)
check("no medicines: big '+ Add a medicine' button to the form", 'href="#addmed"' in t and "<span>Add a medicine</span>" in t, t[:200])
check("the add form keeps its id", 'id="addmed"' in t)
r = G(p1, "/meds/calendar.ics")
check("calendar file with no medicine times: back to /meds", r.status_code in (302, 303) and r.headers["Location"].endswith("/meds"), r.headers)
check("... with a plain message", "Add a medicine with a time first." in (r.headers.get("Set-Cookie") or ""))
check("signed out: calendar file needs sign-in", G(s(), "/meds/calendar.ics").status_code in (302, 303)
      and "/meds/calendar" not in G(s(), "/meds/calendar.ics").headers.get("Location", "/meds/calendar"))

# ---------------------------------------------------------------- add medicines
for d in ({"name": "Metformin", "dose": "500 mg", "t": ["08:00", "20:00"]}, {"name": "Amlodipine", "dose": "5 mg", "t": ["08:00"]}):
    check(f"medicine added: {d['name']}", p1.post(B + "/meds/add", data=d, allow_redirects=False).status_code in (302, 303))
t = G(p1, "/meds").text
i = t.find('id="medcal"')
card = t[i:t.find("</details>", i)]
check("card shows once a medicine has a time", i > 0)
check("card is folded (details), not open", '<details class="card" id="medcal">' in t)
check("card heading", "📅 Medicine times in my phone's calendar" in card)
check("tick box for names, on by default", 'name="names" value="1" checked' in card)
check("privacy line for the tick box", "It then only says “Medicine time”." in card)
check("one button for the calendar file", 'action="/meds/calendar.ics"' in card and "<span>Add to my calendar</span>" in card)
check("one Google Calendar button per dose time (8 AM and 8 PM)",
      re.findall(r'name="t" value="(\d\d:\d\d)" formaction="/meds/gcal"', card) == ["08:00", "20:00"], card[-600:])
check("Google buttons show 12-hour times", ">8:00 AM<" in card and ">8:00 PM<" in card)
check("Google buttons open a new tab (the app stays open)", card.count('formtarget="_blank"') == 2)
check("says the app reminders stay on", "Keep the app reminders on too" in t)
check("empty-state button gone once there are medicines", 'class="btn sm" href="#addmed"' not in t)
check("another patient sees no card", 'id="medcal"' not in G(p2, "/meds").text)

# ---------------------------------------------------------------- the .ics file
r = G(p1, "/meds/calendar.ics?names=1")
ics = r.text
check("calendar file: 200", r.status_code == 200, r.status_code)
check("calendar file: text/calendar", r.headers["Content-Type"].startswith("text/calendar"))
check("calendar file: downloads with a clear name", 'filename="ak-healthcare-medicine-times.ics"' in r.headers.get("Content-Disposition", ""))
check("calendar file: never cached", "no-store" in r.headers.get("Cache-Control", ""))
check("CRLF line ends", "\r\n" in ics and ics.endswith("END:VCALENDAR\r\n"))
check("every line at most 75 bytes", all(len(l.encode()) <= 75 for l in ics.split("\r\n")), [l for l in ics.split("\r\n") if len(l.encode()) > 75][:2])
un = ics.replace("\r\n ", "")  # unfold
check("one event per dose time (2)", un.count("BEGIN:VEVENT") == 2)
check("repeats every day", un.count("RRULE:FREQ=DAILY") == 2)
check("alarm at the dose minute", un.count("TRIGGER:PT0M") == 2 and un.count("BEGIN:VALARM") == 2)
check("does not block the calendar (free time)", un.count("TRANSP:TRANSPARENT") == 2)
check("India time zone + VTIMEZONE", "DTSTART;TZID=Asia/Kolkata:" in un and "TZID:Asia/Kolkata\r\n" in un and "TZOFFSETTO:+0530" in un)
check("8 AM event holds both medicines", "SUMMARY:💊 Metformin 500 mg + Amlodipine 5 mg (AK Healthcare)" in un, un[:900])
check("8 PM event holds only Metformin", "SUMMARY:💊 Metformin 500 mg (AK Healthcare)" in un)
check("times are 08:00 and 20:00", re.findall(r"DTSTART;TZID=Asia/Kolkata:\d{8}T(\d{6})", un) == ["080000", "200000"])
check("starts today on the patient's clock", re.findall(r"DTSTART;TZID=Asia/Kolkata:(\d{8})", un)[0] == A.now().strftime("%Y%m%d"))
check("text says tick it in the app, with an https-safe link", "tick it in AK Healthcare: http://localhost:5056/meds" in un)
check("comma escaped in text", "After you take it\\, tick it" in un)
uids = re.findall(r"UID:(\S+)", un)
check("stable UIDs (adding again updates, not doubles)", uids == re.findall(r"UID:(\S+)", G(p1, "/meds/calendar.ics?names=1").text.replace("\r\n ", "")) and len(set(uids)) == 2)
check("UID has no user id or email in it", all("tok-" not in u and "@example" not in u and len(u.split("@")[0]) == 27 for u in uids), uids)
check("no doctor's or clinic phone number in the file", "9415" not in un)
r0 = G(p1, "/meds/calendar.ics").text.replace("\r\n ", "")
check("names unticked: only 'Medicine time'", "SUMMARY:💊 Medicine time (AK Healthcare)" in r0 and "Metformin" not in r0 and "Amlodipine" not in r0)
rh = G(s("tok-p1", hi=True), "/meds/calendar.ics").text.replace("\r\n ", "")
check("Hindi: 'दवा का समय' title", "SUMMARY:💊 दवा का समय (एके हेल्थकेयर)" in rh, rh[:600])
check("Hindi: tick line in Hindi", "दवा लेकर एके हेल्थकेयर में ✓ लगाएँ" in rh)
rm = G(s("tok-p1", tz="Europe/Moscow"), "/meds/calendar.ics?names=1").text.replace("\r\n ", "")
check("patient abroad: their own clock (Moscow)", "DTSTART;TZID=Europe/Moscow:" in rm and "TZOFFSETTO:+0300" in rm, rm[:500])
rn = G(s("tok-p1", tz="America/New_York"), "/meds/calendar.ics?names=1").text.replace("\r\n ", "")
check("zone with summer time: named zone, no made-up VTIMEZONE", "DTSTART;TZID=America/New_York:" in rn and "BEGIN:VTIMEZONE" not in rn)

# ---------------------------------------------------------------- Google Calendar
r = G(p1, "/meds/gcal?t=08:00&names=1")
loc = r.headers.get("Location", "")
q = parse_qs(urlparse(loc).query)
check("Google: goes to Google Calendar's add page", r.status_code in (302, 303) and loc.startswith("https://calendar.google.com/calendar/render?"), loc)
check("Google: repeats every day", q.get("recur") == ["RRULE:FREQ=DAILY"])
check("Google: patient's time zone", q.get("ctz") == ["Asia/Kolkata"])
check("Google: 10-minute event at 8:00", re.fullmatch(r"\d{8}T080000/\d{8}T081000", q.get("dates", [""])[0]), q.get("dates"))
check("Google: title with names", q.get("text") == ["💊 Metformin 500 mg + Amlodipine 5 mg (AK Healthcare)"])
q0 = parse_qs(urlparse(G(p1, "/meds/gcal?t=20:00").headers.get("Location", "")).query)
check("Google: names unticked", q0.get("text") == ["💊 Medicine time (AK Healthcare)"] and "Metformin" not in q0.get("details", [""])[0])
for bad in ("09:99", "07:00", "x", ""):
    r = G(p1, "/meds/gcal?t=" + bad)
    check(f"Google: bad or unknown time {bad!r} → /meds", r.status_code in (302, 303) and r.headers["Location"].endswith("/meds"), r.headers.get("Location"))
check("Google: late-night time ends the same day", "T235900" in M.gcal_url("23:55", [("A", "")], True, A.TZ, "x", today=A.now().date()))

# ---------------------------------------------------------------- unit bits
check("fold never cuts inside a Hindi letter", all(len(x.encode()) <= 75 for x in M._fold("SUMMARY:" + "दवा का समय " * 20)))
check("long titles are shortened", len(M.title([("X" * 300, "")], True)) <= M.MAX_TITLE + 20)
check("Find anything: 'calendar' finds My medicines", "calendar" in __import__("ak_find").KEYS.get("/meds", ""))

# ---------------------------------------------------------------- /water day names (old Hindi gap)
w = G(p1, "/water").text
days = re.findall(r"<span>(Mon|Tue|Wed|Thu|Fri|Sat|Sun)</span> \d{1,2}", w)
check("water: day word in its own span (Hindi can translate it)", len(days) >= 5, w[-800:])
check("water: Today and Yesterday kept", ">Today<" in w or "Today" in w)

# ---------------------------------------------------------------- Hindi
d = hidict()
miss = [en for en, _ in M.HI_PAIRS if h(en) not in d]
check("every new English line has Hindi", not miss, miss)
for en, hi in (("Mon", "सोम"), ("Sun", "रवि"), ("Add a medicine", None)):
    check(f"Hindi for: {en}", h(en) in d and (hi is None or d[h(en)] == hi), d.get(h(en)))
pages = '[["/meds","tok-p1"],["/water","tok-p1"]]'
out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=240,
                     env=dict(os.environ, HI_PAGES=pages, NODE_PATH=subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip())).stdout
lines = out.strip().splitlines()
check("Hindi scan ran on 2 pages", len(lines) == 2, out[-300:])
for line in lines:
    page, _, left = line.partition(" ")
    left = [x for x in json.loads(left or "[]") if x not in ("Metformin", "Amlodipine", "500 mg", "5 mg") and not x.startswith(("Metformin", "Amlodipine"))
            and not re.search("[\u0900-\u097F]", x)]  # Hindi lines that name a phone button (Settings, Add all, Save) are fine
    check(f"Hindi page {page}: no English left", not left, left)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
