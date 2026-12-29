"""How to get ready for an X-ray or ultrasound (owner 2026-12-29: "Yes"; ak_scanprep.py): the steps inside the
"Before you come" card on /scans, only the steps for that test under each booked time, a line in the "confirmed"
notification, no medicine names, Hindi everywhere. Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
from datetime import datetime, timedelta, timezone
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
B = "http://localhost:5056"; ok = fail = 0
IST = timezone(timedelta(hours=5, minutes=30))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:400])


def s(w=None, hi=False):
    x = requests.Session(); x.cookies.set("aklq", "1")
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if hi: x.cookies.set("akl", "hi")
    return x


anon, p1, o1 = s(), s("tok-p1"), s("tok-o1")
import ak_app as A, ak_home as H, ak_scanprep as PR, ak_ai  # ak_app first: it loads the others
scans = lambda: json.loads(requests.get(B + "/fake/scans").text)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]
day = lambda n: (datetime.now(IST) + timedelta(days=n)).strftime("%Y-%m-%d")


def book(x, **kw):
    d = {"kind": "xray", "slot": f"{day(1)}T11:30", "phone": "9999999999", "who": "me", "asked": "anil", "part": "", "note": ""}
    d.update(kw)
    return x.post(B + "/scans", data=d)


# ---------------------------------------------------------------- matching the typed body part
cases = {("xray", "chest", False): "xray", ("ultrasound", "whole abdomen", False): "whole", ("ultrasound", "upper abdomen", False): "upper",
         ("ultrasound", "gall bladder", False): "upper", ("ultrasound", "liver", False): "upper", ("ultrasound", "KUB", False): "pelvis",
         ("ultrasound", "lower tummy", False): "pelvis", ("ultrasound", "prostate", False): "pelvis", ("ultrasound", "", True): "preg",
         ("ultrasound", "thyroid", False): "none", ("ultrasound", "knee", False): "none", ("ultrasound", "", False): None,
         ("ultrasound", "पेट", False): "whole", ("ultrasound", "किडनी", False): "pelvis", ("ultrasound", "tummy", False): "whole",
         ("ultrasound", "liver and kidney", False): "whole", ("ultrasound", "stomach pain", False): "whole",
         ("ultrasound", "pregnancy 7 months", False): "preg", ("ultrasound", "गर्भ", False): "preg"}
bad = {k: (PR.group(*k), v) for k, v in cases.items() if PR.group(*k) != v}
check("body part → the right preparation (English, Hinglish, Hindi)", not bad, bad)

# ---------------------------------------------------------------- no medicine names, no new advice
lines = [PR.X1, PR.X2, PR.X3, PR.FAST, PR.FULL, PR.SUGAR, PR.PREG, PR.NONE, PR.CLINIC_SAYS, PR.BLADDER_HOW] + [b for _, b in PR.ROWS]
changed = [t for t in lines if ak_ai.safe_text(t) != t]
check("every step passes the no-medicine filter unchanged", not changed, changed)
check("diabetes: ask the doctor before staying without food (no medicine named)", "Ask your doctor before you stay without food." in PR.SUGAR)

# ---------------------------------------------------------------- /scans
t = anon.get(B + "/scans").text
m = re.search(r'<h3>Before you come</h3>(.*?)</div></div>\s*<div class="card"><h3>Your report', t, re.S)
check("How to get ready sits inside the one 'Before you come' card (no second card)", m and 'id="prep"' in m.group(1) and t.count("<h3>Before you come</h3>") == 1, t[-3000:])
check("... X-ray steps", all(x in t for x in (PR.X1, PR.X2, PR.X3)))
check("... each kind of ultrasound with what to do", all(f"<b>{a}</b><span>{b}</span>" in t for a, b in PR.ROWS))
check("... what a full bladder means", PR.BLADDER in t and PR.BLADDER_HOW in t)
check("... diabetes line and 'do what the clinic says'", PR.SUGAR in t and PR.CLINIC_SAYS in t)
check("... the PCPNDT line is still there", A.esc(__import__("ak_clinic").NO_SEX) in t or __import__("ak_clinic").NO_SEX in t)
f = p1.get(B + "/scans").text
check("booking form links to How to get ready", 'href="#prep">How to get ready for your test</a>' in f)

# ---------------------------------------------------------------- under each booked time: only that test's steps
n0 = len(scans())
book(p1, kind="ultrasound", part="whole abdomen", slot=f"{day(1)}T12:30")
book(p1, kind="xray", part="chest", slot=f"{day(1)}T15:00")
book(p1, kind="ultrasound", part="", slot=f"{day(1)}T15:30")
mine = scans()[n0:]
check("three times booked", len(mine) == 3, mine)
f = p1.get(B + "/scans").text
items = re.findall(r'<div class="sc-item">(.*?)</div><div class="acts">', f, re.S)
def item_for(kind, part):
    return next((i for i in items if f"<b>{kind}</b>" in i and (part in i if part else "<span>For:</span>" in i and "abdomen" not in i and "chest" not in i)), "")
us = item_for("Ultrasound", "whole abdomen")
check("whole tummy ultrasound: fast 6 hours + full bladder + diabetes line", PR.FAST in us and PR.FULL in us and PR.SUGAR in us, us)
xr = item_for("X-ray", "chest")
check("chest X-ray: metal and jewellery steps, nothing about food", PR.X2 in xr and PR.X3 in xr and PR.FAST not in xr, xr)
unk = item_for("Ultrasound", "")
check("ultrasound without a part: a link to How to get ready", PR.UNSURE in unk and 'href="#prep"' in unk, unk)

# ---------------------------------------------------------------- the clinic confirms: the notification points to it
sid = mine[0]["id"]
k = len(pushes())
o1.post(B + f"/manage/scan/{sid}", data={"act": "confirm", "clinic_note": ""})
pp = pushes()[k:]
check("'confirmed' notification says to see how to get ready", any("See how to get ready in the app." in json.dumps(p, ensure_ascii=False) for p in pp), pp)

# ---------------------------------------------------------------- Hindi
d = json.loads(A.hi_json())
miss = [en for en, _ in PR.HI_PAIRS if H._hash(en) not in d]
check("Hindi: every new line has Hindi", not miss, miss)
env = dict(os.environ, HI_PAGES=json.dumps([["/scans", "tok-p1"], ["/scans", None]]))
r = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180, env=env)
allowed = {"Test Patient", "Dr. Anil Kapoor", "Dr. Siddharth Kapoor"}
for line in r.stdout.splitlines():
    page, _, left = line.partition(" ")
    rest = [x for x in json.loads(left or "[]") if x not in allowed and "@" not in x and not re.search("[\u0900-\u097F]", x)
            and x not in ("whole abdomen", "chest") and "Uttar Pradesh" not in x]  # what the patient typed; the place
    check(f"Hindi scan {page}: no English left", not rest, rest)
if r.returncode or not r.stdout.strip():
    check("Hindi scan ran", False, r.stderr[-800:])
print(f"\n{ok} passed, {fail} failed")
