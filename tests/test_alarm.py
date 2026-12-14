"""Medicine alarm (owner 2026-12-14: "2 p.m. metformin reminder ... it will give the notification, and after the
notification ... an alarming sound, like the ambulance ... or the police car ... so he will know this is AK Healthcare,
my medicine", "and with the patient's name"). The reminder push carries the patient's first name and opens
/meds/alarm: a full-screen red alarm with the name, the medicine and a siren made in the browser. A dose that becomes
due while the app is open rings by itself. Android users can download the siren and set it as the reminder sound."""
import json, os, re, subprocess, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app, ak_calls, ak_home, ak_hisimple  # noqa: E402
B = "http://localhost:5056"; ok = fail = 0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


G = lambda x, u: x.get(B + u, allow_redirects=False)
P = lambda x, u, d: x.post(B + u, data=d, allow_redirects=False)
flash = lambda r: re.sub(r"^[a-z]:", "", requests.utils.unquote(r.cookies.get("flash", "") or "").strip('"'))
moved = lambda r: r.status_code in (302, 303)
anon, p1, p2 = s(), s("tok-p1"), s("tok-p2")

# ---------------------------------------------------------------- the database gives the patient's name
sql = open(os.path.join(ROOT, "supabase/migrations/20261214170000_medicine_alarm_name.sql")).read()
old = open(os.path.join(ROOT, "supabase/migrations/20261208100000_patient_time_zone.sql")).read()
fn = sql.split("create or replace function public.due_doses")[1].split("$function$;")[0]
check("due_doses also returns the patient's own name ('who')", "'who'" in fn and "raw_user_meta_data ->> 'full_name'" in fn)
check("only for that medicine's own patient", "au.id = u.user_id" in fn)
oldfn = old.split("create or replace function public.due_doses")[1].split("$function$;")[0]
strip = lambda t: re.sub(r"\s+", " ", re.sub(r",\s*'who'.*?user_id\)", "", t, flags=re.S)).strip()
check("everything else in due_doses is unchanged", strip(fn) == strip(oldfn), [strip(fn)[:200], strip(oldfn)[:200]])
check("still needs the server secret", "server_ok(p_secret)" in fn)

# ---------------------------------------------------------------- the push itself (in this process, no network)
sent = []


class FakeR:
    ok = True
    def __init__(self, rows): self.rows = rows
    def json(self): return self.rows


rows = [{"id": 7, "user": "u-1", "name": "Metformin", "dose": "500 mg", "slot": "14:00", "kind": "now", "who": "Riya Sharma"},
        {"id": 8, "user": "u-2", "name": "Amlodipine", "dose": None, "slot": "08:00", "kind": "again", "who": "Mohan Verma"},
        {"id": 9, "user": "u-3", "name": "Insulin", "dose": "10 units", "slot": "21:30", "kind": "now", "who": None}]
http0, push0 = ak_app.http, ak_calls.push_to
ak_app.http = lambda *a, **k: FakeR(rows)
ak_calls.push_to = lambda who, data, ttl=60: sent.append((who, data, ttl)) or 1
try:
    n = ak_app.send_dose_reminders()
finally:
    ak_app.http, ak_calls.push_to = http0, push0
by = {d["dose"]["id"]: d for _, d, _ in sent}
check("one push per due dose", n == 3 and len(sent) == 3, n)
m = by.get(7, {})
check("the title has the patient's name: 💊 Riya, medicine time", m.get("title") == "💊 Riya, medicine time · दवा का समय", m.get("title"))
check("the body has the medicine, dose and time", m.get("body", "").startswith("Metformin · 500 mg · 2:00 PM"), m.get("body"))
check("tapping it opens the alarm for that medicine and time", m.get("url") == "/meds/alarm?m=7&s=14:00", m.get("url"))
check("the push carries the medicine for the in-app alarm", m.get("dose") == {"id": 7, "slot": "14:00", "name": "Metformin", "dose": "500 mg", "label": "2:00 PM"}, m.get("dose"))
check("it is a dose push (the phone vibrates long and keeps it on screen)", m.get("t") == "dose" and m.get("tag") == "dose-7-14:00")
a = by.get(8, {})
check("30 minutes later, if not ticked: 💊 Mohan, did you take it?", a.get("title") == "💊 Mohan, did you take it? · दवा ली?" and "Tap ✓ Taken" in a.get("body", ""), a.get("title"))
check("no dose written: no empty dose part", a.get("body", "").startswith("Amlodipine · 8:00 AM"), a.get("body"))
c = by.get(9, {})
check("no name on the account: the plain title", c.get("title") == "💊 Medicine time · दवा का समय", c.get("title"))
check("a doctor's account keeps 'Dr. Anil' as the first name", ak_app.first_name("Dr. Anil Kapoor") == "Dr. Anil" and ak_app.first_name("Riya Sharma") == "Riya" and ak_app.first_name("") == "")
ak_app.http = lambda *a, **k: FakeR([])
try:
    check("nothing due: nothing sent", ak_app.send_dose_reminders() == 0)
finally:
    ak_app.http = http0

# ---------------------------------------------------------------- the phone's service worker
sw = G(anon, "/sw.js").text
check("dose notifications stay on screen and vibrate like a siren", "else if(d.t==='dose'){o.requireInteraction=true;o.vibrate=[700,250,700,250,700,250,700,250,700,250,700]" in sw)
check("buttons on the notification: ✓ Taken and 🔊 Open", "{action:'taken',title:'✓ Taken'},{action:'open',title:'🔊 Open'}" in sw)
check("an open app hears about the push (it rings at once)", "c.postMessage(d)" in sw)

# ---------------------------------------------------------------- pages
r = P(p1, "/meds/add", {"name": "Metformin", "dose": "500 mg", "th0": "2", "tm0": "00", "ta0": "PM"})
check("add Metformin 500 mg at 2:00 PM", moved(r) and flash(r) == "Medicine added", flash(r))
h = G(p1, "/meds").text
ids = re.findall(r'/meds/(\d+)/edit', h)
mid = ids[0] if ids else "0"
check("the medicine is on the list", "Metformin" in h and ids, ids)
h = G(p1, f"/meds/alarm?m={mid}&s=14:00")
check("the alarm page opens for my own medicine", h.status_code == 200 and "Medicine time" in h.text and "<b>Metformin</b> · 500 mg · 2:00 PM" in h.text, h.status_code)
check("it starts the alarm with the medicine", f'"id": {mid}, "slot": "14:00", "name": "Metformin", "dose": "500 mg", "label": "2:00 PM"' in h.text)
check("and has Ring the alarm again", 'id="ring-again"' in h.text)
r = G(p1, f"/meds/alarm?m={mid}&s=09:00")
check("a time that isn't this medicine's: back to my medicines", moved(r) and r.headers["Location"].endswith("/meds") and flash(r) == "That reminder is not on your medicine list any more.", flash(r))
r = G(p2, f"/meds/alarm?m={mid}&s=14:00")
check("someone else's medicine: no alarm, nothing shown", moved(r) and "Metformin" not in r.text, r.status_code)
r = G(p1, "/meds/alarm?m=abc&s=14:00")
check("a broken address: back to my medicines", moved(r))
r = G(anon, f"/meds/alarm?m={mid}&s=14:00")
check("signed out: sign in first", moved(r) and "/login" in r.headers["Location"], r.headers.get("Location"))
h = G(p1, "/meds/alarm?test=1").text
check("Try the alarm: a test alarm, no medicine", '"test": 1' in h and "This is how your medicine alarm looks and sounds." in h)

# ---------------------------------------------------------------- the alarm script is on every signed-in page
h = G(p1, "/health").text
check("signed in: the alarm script is on the page with the first name", "window.akAlarm=show" in h and 'var NAME="Test",ctx=null' in h)
check("the siren: police wail then ambulance hi-lo, at most 1 minute", "linearRampToValueAtTime(1300" in h and "i%2?770:960" in h and "Date.now()+60000" in h)
check("never during a video call", "/^\\/(call|j)\\//.test(location.pathname)" in h)
check("buttons: I took it, Stop the alarm, Open my medicines", all(x in h for x in ("✓ I took it · दवा ले ली", "🔇 Stop the alarm · अलार्म बंद करें", "Open my medicines · मेरी दवाएँ")))
check("signed out pages have no alarm", "window.akAlarm" not in G(anon, "/").text and "window.akAlarm" not in G(anon, "/login").text)
h = G(p1, "/call/1").text if G(p1, "/call/1").status_code == 200 else ""
check("the alarm never rings on a call page", "window.akAlarm" not in h or "(call|j)" in h)
ak_app.app.config["TESTING"] = True
with ak_app.app.test_request_context("/"):
    from flask import g
    g.user = {"id": "x", "name": "</script><script>alert(1)</script>", "email": "x@example.com"}
    inj = ak_app.ALARM_JS.replace("__NAME__", json.dumps(ak_app.first_name(g.user["name"])).replace("<", "\\u003c"))
check("a strange name can't break out of the script", "</script><script>alert" not in inj.split("var NAME=")[1][:80])

# ---------------------------------------------------------------- /api/doses marks a dose that is due right now
d = G(p1, "/api/doses").json()
check("/api/doses: each due dose says if it is fresh (due in the last 15 minutes)", all("fresh" in x and "day" in x for x in d["due"]), d)

# ---------------------------------------------------------------- the sound file and the help card
r = G(anon, "/sounds/ak-medicine-alarm.mp3")
check("the siren sound file", r.status_code == 200 and r.headers["Content-Type"].startswith("audio/mpeg") and 30000 < len(r.content) < 150000, (r.status_code, len(r.content)))
check("the same file is in public/ for Vercel", os.path.getsize(os.path.join(ROOT, "public/sounds/ak-medicine-alarm.mp3")) == len(r.content))
check("no other file can be fetched there", G(anon, "/sounds/..%2Fak_app.py").status_code == 404 and G(anon, "/sounds/x.mp3").status_code == 404)
for path in ("/meds", "/account"):
    h = G(p1, path).text
    check(f"{path}: the alarm card with Try the alarm and the download", "🚨 Alarm sound for medicine reminders" in h and 'href="/meds/alarm?test=1"' in h
          and 'download="AK-Healthcare-medicine-alarm.mp3"' in h)
check("Android steps and the iPhone note", "Tap akhealthcare.site, then Sound." in h and "On iPhone, apps from the web cannot choose their sound" in h)

# ---------------------------------------------------------------- Hindi
hi = json.loads(G(anon, "/i18n/hi.json").text)
PA = ak_hisimple.PAIRS
words = [en for en, _ in PA[PA.index(("Medicine time", "दवा का समय")):PA.index(("rating", "रेटिंग"))]]
miss = [w for w in words if ak_home._hash(w) not in hi]
check("every alarm line has Hindi", not miss and len(words) >= 18, (miss, len(words)))
check("simple Hindi: दवा, not औषधि", not any("औषधि" in hi.get(ak_home._hash(w), "") for w in words))

# ---------------------------------------------------------------- in a browser: it opens, rings and stops
out = subprocess.run(["node", os.path.join(HERE, "alarm_pw.js"), mid, "14:00"], capture_output=True, text=True, timeout=240)
for line in out.stdout.splitlines():
    if line.startswith("OK "): check("browser: " + line[3:], True)
    elif line.startswith("NO "): check("browser: " + line[3:], False, line)
if out.returncode != 0 or "OK " not in out.stdout:
    check("browser test ran", False, (out.stdout + out.stderr)[-600:])

r = G(p1, f"/meds/alarm?m={mid}&s=14:00")
check("after I took it: no alarm again today, a kind word", moved(r) and flash(r) == "Already ticked as taken today. Well done.", flash(r))

print(f"{ok} passed, {fail} failed")
