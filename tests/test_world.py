"""Patients outside India and the new front page (2026-12-08): local emergency number, India time + the patient's own
clock, medicine days on the patient's clock (/api/tz, cookie aktz), AI questions in other languages answered through the
medicine filter, /abroad, the prescription note abroad, and the front page's "Everything the app does".
The in-browser parts (number swap, "Your time" lines) are checked by world_pw.js, run at the end."""
import json, os, subprocess, sys, requests
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hih import h
from himiss2_base import P
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, cc=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if cc: x.headers["x-vercel-ip-country"] = cc
    return x


anon, p1, anil, sid = s(), s("tok-p1"), s("tok-o1"), s("tok-o2")
G = lambda x, u, **k: x.get(B + u, allow_redirects=False, **k)

# ---------------------------------------------------------------- front page
f = G(anon, "/").text
groups = ("See a doctor", "Medicines", "Track your health", "Your health records", "Ask AI", "Patients outside India", "Safe and simple")
check("front page lists what the app does, in 7 groups", "Everything the app does" in f and all(f"<h3>{t}</h3>" in f for t in groups),
      [t for t in groups if f"<h3>{t}</h3>" not in f])
check("front page explains what AK Healthcare is", "What is AK Healthcare?" in f and "Kapoor Clinic" in f)
check("how it works has 4 steps, starting with the free account", "See a doctor in 4 steps" in f and f.count("<li><div><b>") == 4
      and "Create your free account" in f, f.count("<li><div><b>"))
check("front page links the page for patients abroad", 'href="/abroad"' in f)
check("front page still has both buttons", f.count('href="/login?mode=up"') >= 2 and 'href="/login"' in f)
import ak_app, ak_front, ak_world, ak_ai  # noqa: E402
lines = [t for g_ in ak_front.FEATURES for t in g_[3]]
check("no feature line names a medicine", all(ak_ai.safe_text(t) == t for t in lines), [t for t in lines if ak_ai.safe_text(t) != t])

# ---------------------------------------------------------------- emergency number by country
check("visitor from the USA gets 911 for the page script", 'window.AKSOS="911"' in G(s(cc="US"), "/").text)
check("visitor from Nepal gets 102", 'window.AKSOS="102"' in G(s(cc="NP"), "/").text)
check("visitor from Russia gets 112 (not in the list; India's 108 would not work there)", 'window.AKSOS="112"' in G(s(cc="RU"), "/").text)
check("visitor from India keeps 108", 'window.AKSOS="' not in G(s(cc="IN"), "/").text and 'window.AKSOS="' not in f)
check("signed-in pages say so to the script", "window.AKIN=1" in G(p1, "/").text and "window.AKIN=1" not in f)
check("the script is on every page once", G(p1, "/meds").text.count("<script>window.AKIN") == 1)
check("numbers are plain digits", all(n.isdigit() for _, n in ak_world.SOS.values()) and "IN" not in ak_world.SOS)

# ---------------------------------------------------------------- /abroad
a = G(anon, "/abroad")
check("/abroad opens without signing in", a.status_code == 200 and "Patients outside India" in a.text, a.status_code)
for t in ("Book in your own time", "In an emergency", "Medicines and prescriptions", "Medicine reminders on your clock",
          "Your language", "Your phone number", "₹2,500"):
    check(f"/abroad: {t}", t in a.text)
check("/abroad lists the emergency numbers", '<td data-cc="US">United States</td><td>911</td>' in a.text and '<td data-cc="NP">Nepal</td><td>102</td>' in a.text)  # data-cc: names in Hindi (30 Dec)
g = G(s(cc="GB"), "/abroad").text
check("from the UK it says where you seem to be", "United Kingdom" in g and 'href="tel:999"' in g)
check("from India there is no 'you seem to be in'", "You seem to be in" not in G(s(cc="IN"), "/abroad").text)
check("telehealth links to /abroad", 'href="/abroad"' in G(p1, "/telehealth").text)

# ---------------------------------------------------------------- booking times carry the moment for "Your time"
t = G(p1, "/telehealth").text
check("video call list rows carry their time", "data-at=" in t)
import datetime as _dt
d2 = (_dt.datetime.now(_dt.timezone(_dt.timedelta(hours=5, minutes=30))) + _dt.timedelta(days=2)).date()  # booking: today + 2 days at most (owner 2026-12-14)
r = p1.post(B + "/book", data={"service": "video", "phone": "+7 912 345 6789", "when": f"{d2}T12:00"}, allow_redirects=False)
bid = r.headers.get("Location", "").rsplit("/", 1)[-1]
bk = G(p1, f"/booking/{bid}").text
check("booking page carries the booked moment (India time)", f'data-at="{d2}T12:00:00+05:30"' in bk, bid)

# ---------------------------------------------------------------- the phone's time zone
r = p1.post(B + "/api/tz", json={"tz": "Europe/Moscow"})
check("/api/tz saves a time zone outside India", r.ok and r.json().get("tz") == "Europe/Moscow", r.text)
ex = G(p1, "/export").text
check("it is in the patient's own data", '"tz": "Europe/Moscow"' in ex or '"tz":"Europe/Moscow"' in ex)
r = p1.post(B + "/api/tz", json={"tz": "Asia/Kolkata"})
check("India time saves nothing (tz cleared)", r.ok and r.json().get("tz") is None, r.text)
r = p1.post(B + "/api/tz", json={"tz": "Asia/Colombo"})
check("another +5:30 zone also saves nothing", r.ok and r.json().get("tz") is None, r.text)
for bad in ("../../etc/passwd", "Mars/Base", "", "Europe/Moscow; drop"):
    check(f"bad zone refused: {bad!r}", p1.post(B + "/api/tz", json={"tz": bad}).status_code == 400)
check("signed out cannot save", anon.post(B + "/api/tz", json={"tz": "Europe/Moscow"}, allow_redirects=False).status_code in (302, 303, 401))

# medicine "today" follows the phone's clock: pick a zone whose date is not India's date right now
ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()
far = next(z for z in ("Pacific/Kiritimati", "Pacific/Pago_Pago") if datetime.now(ZoneInfo(z)).date() != ist)
p1.post(B + "/meds/add", data={"name": "Worldtest", "t": "08:00"}, allow_redirects=False)
m = G(p1, "/meds").text
import re  # noqa: E402
mid = re.search(r'name="id" value="(\d+)"><input type="hidden" name="slot" value="08:00"><button class="tick[^"]*" aria-label="[^"]*Worldtest', m)
check("test medicine added", bool(mid))
if mid:
    p1.cookies.set("aktz", far)
    p1.post(B + "/meds/dose", data={"id": mid.group(1), "slot": "08:00"}, allow_redirects=False)
    on_far = 'class="tick on" aria-label="Mark not taken: Worldtest' in G(p1, "/meds").text
    p1.cookies.set("aktz", "Asia/Kolkata")
    on_ist = 'class="tick on" aria-label="Mark not taken: Worldtest' in G(p1, "/meds").text
    check(f"a dose ticked on the phone's day ({far}) is that day's dose", on_far and not on_ist, (on_far, on_ist))
    p1.cookies.set("aktz", "Mars/Base")
    check("a broken time zone cookie falls back to India time", G(p1, "/meds").status_code == 200)
    p1.cookies.set("aktz", "Asia/Kolkata")

# ---------------------------------------------------------------- the prescription note abroad
sid.post(B + "/notes/5/write", data={"diagnosis": "Tooth pain", "m0_name": "Amoxicillin", "m0_dose": "500 mg", "m0_days": "5", "m0_morning": "on"},
         allow_redirects=False)
check("in India: no note under the prescription", "Outside India?" not in G(p1, "/notes/5").text)
check("from the UK: the note says a local doctor or pharmacist checks", "Outside India?" in G(s("tok-p1", "GB"), "/notes/5").text)
p1.cookies.set("aktz", "Europe/Moscow")
check("phone on Moscow time: the note shows too", "Outside India?" in G(p1, "/notes/5").text)
p1.cookies.set("aktz", "Asia/Kolkata")
check("the doctor's own view has no note", "Outside India?" not in G(s("tok-o2", "GB"), "/notes/5").text)

# ---------------------------------------------------------------- Ask AI in another language
p1.post(B + "/ai-agree", data={"ok": "on", "next": "/helper"}, allow_redirects=False)
ru = p1.post(B + "/helper", data={"q": "Какое у меня давление?"}).text
check("a Russian question gets the translated answer", "ПЕРЕВОД" in ru, ru[:200])
check("the translator got only the checked English (no medicine)", "paracetamol" not in ru.lower() and "500 mg" not in ru)
check("the 'only your doctor' line survives translation", "Only your doctor can say which medicine is right for you." in ru)
check("the LANG line is never shown", "LANG:" not in ru)
form_a = re.search(r'name="a" value="([^"]*)"', ru)
check("the doctor check gets the English answer", form_a and "ПЕРЕВОД" not in form_a.group(1) and "150/95" in form_a.group(1))
en = p1.post(B + "/helper", data={"q": "Is 150/95 high?"}).text
sysmsg = requests.get(B + "/fake/gemini-last").json().get("systemInstruction", {}).get("parts", [{}])[0].get("text", "")
check("the AI is told to answer other languages in English and name the language", "write your whole answer in simple" in sysmsg and "LANG:" in sysmsg)
check("an English question is not translated", "ПЕРЕВОД" not in en and "LANG:" not in en and "150/95" in en)
check("Ask AI offers Nepali, Russian and Arabic for speaking", all(x in G(p1, "/helper").text for x in ('value="ne-NP"', 'value="ru-RU"', 'value="ar-SA"')))
check("translator is told to add nothing", "never add a medicine" in ak_world.TRANSLATE_SYS)
check("pop_lang reads and removes the line", ak_world.pop_lang("Hi\nNEXT: video\nLANG: Russian") == ("Hi\nNEXT: video", "Russian"))
check("English and Hindi are never sent for translation", ak_world.translate("x", "English") == "x" and ak_world.translate("x", "Hindi") == "x")

# ---------------------------------------------------------------- Hindi
d = requests.get(B + "/i18n/hi.json").json()
pairs = list(ak_world.WORDS) + list(ak_front.FRONT_HI)
import ak_hisimple  # noqa: E402  the very simple Hindi lines (2026-12-13) replace the older ones on purpose
SIMPLE = dict(ak_hisimple.PAIRS)
check("every new sentence has its Hindi", all(d.get(h(en)) == SIMPLE.get(en, hi) for en, hi in pairs),
      [en for en, hi in pairs if d.get(h(en)) != SIMPLE.get(en, hi)])
check("no new sentence names a medicine", all(ak_ai.safe_text(en) == en for en, _ in pairs), [en for en, _ in pairs if ak_ai.safe_text(en) != en])
hi_anon, hi_p1 = s(), s("tok-p1")
for x in (hi_anon, hi_p1): x.get(B + "/lang/hi")
names = {nm for nm, _ in ak_world.SOS.values()}
miss = set()
for x, u in ((hi_anon, "/"), (hi_anon, "/abroad"), (hi_p1, "/abroad"), (hi_p1, "/telehealth")):
    pp = P(); pp.feed(G(x, u).text)
    miss |= {t for t in pp.out if h(t) not in d and not t.endswith("· AK Healthcare") and t not in names
             and not re.fullmatch(r"[\d₹,.:+ ()/-]+|AK Healthcare|Dr\. .*|Kapoor Clinic|RMEE\d+|AK|SK|🌐 EN|EN|हिन्दी|English|SIDDHARTH KAPOOR|→|(Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d+ \w+, \d+:\d\d [AP]M|\d+:\d\d [AP]M", t)}
check("no English left on the front page and /abroad in Hindi", not miss, miss)

# ---------------------------------------------------------------- the in-browser parts
out = subprocess.run(["node", os.path.join(os.path.dirname(os.path.abspath(__file__)), "world_pw.js")], capture_output=True, text=True, timeout=240)
for line in out.stdout.splitlines():
    if line.startswith(("PASS ", "FAIL ")):
        check("browser: " + line[5:], line.startswith("PASS"), line)
check("browser checks ran", "PASS" in out.stdout, out.stderr[-500:])

print(f"{ok} passed, {fail} failed")
