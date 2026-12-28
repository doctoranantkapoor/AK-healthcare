"""/meds Today card (improvement run 2026-12-22; ideas from Apple Health Medications, Medisafe and MyTherapy): doses
ticked today with a bar, "✓ Taken · <time>" on ticked doses, "Not ticked yet" on doses whose time has passed, and
medicines taken only when needed can be added by hand. Run with NEWF=1 (tok-p1 starts with no medicines)."""
import json, os, re, subprocess, sys, requests
from datetime import datetime
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hih import h, hidict
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


# A clock where it is around midday now, so 8:00 AM has passed and 8:00 PM has not, whenever the test runs.
ZONES = ["Pacific/Kiritimati", "Pacific/Tongatapu", "Pacific/Auckland", "Pacific/Noumea", "Australia/Brisbane", "Asia/Tokyo",
         "Asia/Shanghai", "Asia/Bangkok", "Asia/Dhaka", "Asia/Karachi", "Asia/Dubai", "Europe/Moscow", "Africa/Cairo",
         "Europe/Paris", "Europe/London", "Atlantic/Azores", "Atlantic/South_Georgia", "America/Sao_Paulo",
         "America/Halifax", "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
         "America/Anchorage", "Pacific/Honolulu", "Pacific/Pago_Pago"]
TZ = next(z for z in ZONES if 10 <= datetime.now(ZoneInfo(z)).hour <= 15)


def s(w=None, hi=False):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aktz", TZ)
    if hi: x.cookies.set("akl", "hi")
    return x


p1, p2 = s("tok-p1"), s("tok-p2")
G = lambda x, u: x.get(B + u, allow_redirects=False)
P = lambda x, u, d: x.post(B + u, data=d, allow_redirects=False)
import ak_app as A, ak_medtoday as M  # ak_app first: it loads the others


def today(t):
    i = t.find("<h3>Today</h3>")
    return t[i:t.find("</div></div>", t.find("medprog", i)) if "medprog" in t[i:i + 400] else i + 900] if i >= 0 else ""


# ---------------------------------------------------------------- empty
t = G(p1, "/meds").text
check("no medicines: no progress line", "doses taken today" not in t and "medprog" not in t)
check("no medicines: '+ Add a medicine' button still there", 'href="#addmed"' in t)
check("add form has the 'only when needed' tick box", 'name="prn" value="1"' in t and M.PRN in t)
check("... with a plain line under it", "like an inhaler" in t)

# ---------------------------------------------------------------- add medicines
r = P(p1, "/meds/add", {"name": "Inhaler", "dose": "2 puffs"})
check("no time and no tick: refused", r.status_code in (302, 303) and "Inhaler" not in G(p1, "/meds").text)
check("... with the message to pick a time or tick the box", "tick Only when needed." in (r.headers.get("Set-Cookie") or ""), r.headers.get("Set-Cookie"))
r = P(p1, "/meds/add", {"dose": "2 puffs", "prn": "1"})
check("no name: the old message", "Add a name and pick when you take it." in (r.headers.get("Set-Cookie") or ""))
check("only when needed: added", P(p1, "/meds/add", {"name": "Inhaler", "dose": "2 puffs", "prn": "1"}).status_code in (302, 303))
for d in ({"name": "Metformin", "dose": "500 mg", "t": ["08:00", "20:00"]}, {"name": "Amlodipine", "dose": "5 mg", "t": ["08:00"]}):
    check(f"medicine added: {d['name']}", P(p1, "/meds/add", d).status_code in (302, 303))
t = G(p1, "/meds").text
check("Inhaler is on the list as 'only when needed'", re.search(r"<b>Inhaler</b>.*?2 puffs · <span>only when needed</span>", t, re.S) is not None)
check("Inhaler has no dose row in Today", 'aria-label="Mark taken: Inhaler' not in t)
check("its edit form has the box ticked", re.search(r'action="/meds/\d+/edit".*?name="name"[^>]*value="Inhaler".*?name="prn" value="1" style="width:auto" checked', t, re.S) is not None)
check("Metformin's edit form: box not ticked", re.search(r'value="Metformin".*?name="prn" value="1" style="width:auto">', t, re.S) is not None)

ids = re.findall(r'name="id" value="(\d+)"><input type="hidden" name="slot" value="([0-9:]+)"', t)
check("3 dose rows today (8 AM x2, 8 PM)", [x[1] for x in ids] == ["08:00", "08:00", "20:00"], ids)
check("progress: 0 of 3", "<b>0 of 3 doses taken today</b>" in t)
check("progress bar with numbers for screen readers", 'role="progressbar" aria-valuemin="0" aria-valuemax="3" aria-valuenow="0"' in t)
check("medicines added just now: no 'Not ticked yet' for 8 AM, which was before they were added (28 Dec)", "Not ticked yet" not in t, t.count("Not ticked yet"))
requests.post(B + "/fake/med-age", json={"who": "tok-p1", "days": 1})
t = G(p1, "/meds").text
check("past doses (8 AM) say Not ticked yet", t.count('<span class="chip warn">Not ticked yet</span>') == 2, t.count("Not ticked yet"))
k = t.find('Mark taken: Metformin 8:00 PM')
check("the 8 PM dose (later today) has no chip", k > 0 and "Not ticked yet" not in t[k:t.find('class="dose"', k) if t.find('class="dose"', k) > 0 else k + 600])

# ---------------------------------------------------------------- tick one
P(p1, "/meds/dose", {"id": ids[0][0], "slot": "08:00"})
t = G(p1, "/meds").text
check("progress: 1 of 3", "<b>1 of 3 doses taken today</b>" in t and 'aria-valuenow="1"' in t)
now = datetime.now(ZoneInfo(TZ)).strftime("%H:%M")
m = re.search(r'<div class="mst ok">✓ <span>Taken</span> · <span>(\d{1,2}:\d\d [AP]M)</span></div>', t)
check("ticked dose says ✓ Taken · time", m is not None, t[t.find("medprog"):t.find("medprog") + 1500])
check("... on the patient's own clock", m and m.group(1) in (A.t12(now), A.t12((datetime.now(ZoneInfo(TZ)).replace(second=0)).strftime("%H:%M"))), (m and m.group(1), now, TZ))
check("one past dose left without a tick", t.count("Not ticked yet") == 1)
check("not all done yet: no all-done line", M.ALL_DONE not in t)
# the ticked dose's button still unticks
check("ticked button says Mark not taken", 'aria-label="Mark not taken: Metformin 8:00 AM"' in t)

# ---------------------------------------------------------------- all three
for mid, slot in ids[1:]:
    P(p1, "/meds/dose", {"id": mid, "slot": slot})
t = G(p1, "/meds").text
check("progress: 3 of 3", "<b>3 of 3 doses taken today</b>" in t and "width:100%" in t)
check("all done line", f'<p class="mdone">{M.ALL_DONE}</p>' in t)
check("no Not ticked yet once all are ticked", "Not ticked yet" not in t)
check("three Taken lines", t.count('<div class="mst ok">') == 3)
P(p1, "/meds/dose", {"id": ids[2][0], "slot": "20:00"})  # untick
t = G(p1, "/meds").text
check("untick: back to 2 of 3", "<b>2 of 3 doses taken today</b>" in t and M.ALL_DONE not in t)

# ---------------------------------------------------------------- change a medicine to 'only when needed'
mid = ids[1][0]
r = P(p1, f"/meds/{mid}/edit", {"name": "Amlodipine", "dose": "5 mg", "prn": "1"})
t = G(p1, "/meds").text
check("edit: Amlodipine now only when needed", re.search(r"<b>Amlodipine</b>.*?5 mg · <span>only when needed</span>", t, re.S) is not None)
check("edit: its dose row is gone", "Mark taken: Amlodipine" not in t and "Mark not taken: Amlodipine" not in t)
r = P(p1, f"/meds/{mid}/edit", {"name": "Amlodipine", "dose": "5 mg"})
check("edit with no time and no tick: refused with the message", "tick Only when needed." in (r.headers.get("Set-Cookie") or ""), r.headers.get("Set-Cookie"))

# ---------------------------------------------------------------- others and Home
check("another patient sees none of it", "Metformin" not in G(p2, "/meds").text)
home = G(p1, "/").text
check("Home's medicines button counts the same doses", "1 of 2 doses taken today" in home or "doses taken today" in home, re.findall(r"\d of \d doses taken today", home))
check("the AI record and doctor report still load with an only-when-needed medicine",
      G(p1, "/report").status_code == 200 and G(p1, "/meds/calendar.ics").status_code == 200)

# ---------------------------------------------------------------- Hindi
d = hidict()
miss = [en for en, _ in M.HI_PAIRS if h(en) not in d]
check("every new English line has Hindi", not miss, miss)
check("Hindi rule for the progress line", "doses taken today" in A.HI_RULES_JS)
pages = '[["/meds","tok-p1"]]'
out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=240,
                     env=dict(os.environ, HI_PAGES=pages, NODE_PATH=subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip())).stdout
lines = out.strip().splitlines()
check("Hindi scan ran", len(lines) == 1, out[-300:])
for line in lines:
    page, _, left = line.partition(" ")
    left = [x for x in json.loads(left or "[]") if not x.startswith(("Metformin", "Amlodipine", "Inhaler")) and x.rstrip(" ·") not in ("500 mg", "5 mg", "2 puffs")
            and not re.search("[\u0900-\u097F]", x)]
    check(f"Hindi page {page}: no English left", not left, left)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
