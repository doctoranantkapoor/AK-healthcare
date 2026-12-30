"""📋 Copy the last prescription (improvement run 2026-12-30 6:43 PM, detail audit 18: the clinic's side; ak_rxcopy.py):
the card "Same as last time?" in the prescription writer, what is copied and what is not, only the same doctor and the
same person, not on a prescription already sent, inside the video call, the earlier-prescriptions list, the owners'
back links on Clinic prescriptions and Patient reports, and Hindi for the clinic's own screens. Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
from datetime import timedelta
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:400])


def s(w, hi=False):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aklq", "1")
    if hi: x.cookies.set("akl", "hi")
    return x


import ak_app as A, ak_home as H, ak_rxcopy as C  # ak_app first: it loads the others
p1, o1, o2, o4 = s("tok-p1"), s("tok-o1"), s("tok-o2"), s("tok-o4")
loc = lambda r: r.headers.get("Location", "")
card = lambda t: (re.search(r'id="rxcopy".*?</div></div>', t, re.S) or re.search("x^", "")) and re.search(r'id="rxcopy".*?</div></div>', t, re.S).group(0)
val = lambda t, name: (re.search(rf'name="{name}"[^>]*value="([^"]*)"', t) or [None, None])[1]

RX = {"complaint": "BP check", "diagnosis": "Hypertension", "m0_name": "Telma 40", "m0_gen": "Telmisartan", "m0_dose": "1 tablet",
      "m0_days": "30", "m0_morning": "1", "m0_food": "after", "m1_name": "Ecosprin 75", "m1_dose": "1 tablet", "m1_night": "1",
      "tests": "Lipid profile", "advice": "Less salt in food", "follow_up": A.today(), "care": ["wound"],
      "d_sex": "Male", "d_age": "54", "d_weight": "72", "d_height": "170", "d_bp": "150/95", "d_pulse": "88", "d_allergy": "Sulfa"}

# ---------------------------------------------------------------- an earlier prescription, then a new booking
r = o1.post(B + "/notes/3/write", data=RX, allow_redirects=False)
check("the doctor sends a prescription for booking 3", r.status_code == 303 and loc(r).endswith("/notes/3"), (r.status_code, loc(r)))
t = o1.get(B + "/notes/4/write").text
c = card(t) or ""
check("a new prescription for the same patient offers 'Same as last time?'", "Same as last time?" in c, t[:300])
check("... from the same doctor, with the date", "Last prescription from" in c and "Dr. Anil Kapoor" in c, c)
check("... shows the diagnosis and how many medicines", "Hypertension" in c and "2 <span>medicines</span>" in c, c)
check("... names the medicines", "Telma 40, Ecosprin 75" in c, c)
check("... one button: Copy the last prescription (?copy=3)", 'href="?copy=3"' in c and "Copy the last prescription" in c, c)
check("... and says nothing is sent before the doctor taps Send", "You can change anything before you send it." in c, c)
check("the writer is still empty until the doctor taps Copy", val(t, "m0_name") in ("", None) and "Telma 40" not in t.split('id="rxpad"')[1].split("</form>")[0], val(t, "m0_name"))

t = o1.get(B + "/notes/4/write?copy=3").text
form = t.split('id="rxpad"')[1].split("</form>")[0]
check("Copy fills the medicines", val(form, "m0_name") == "Telma 40" and val(form, "m1_name") == "Ecosprin 75", (val(form, "m0_name"), val(form, "m1_name")))
check("... with generic name, dose and days", val(form, "m0_gen") == "Telmisartan" and val(form, "m0_dose") == "1 tablet" and val(form, "m0_days") == "30")
check("... the times and food", 'name="m0_morning" value="1" checked' in form and 'name="m1_night" value="1" checked' in form and '<option value="after" selected' in form)
check("... the diagnosis, tests and advice", "Hypertension</textarea>" in form and val(form, "tests") == "Lipid profile" and "Less salt in food</textarea>" in form)
check("... the after-care step", re.search(r'name="care" value="wound"[^>]*checked', form) is not None, re.findall(r'name="care"[^>]*>', form)[:3])
check("... sex, height and allergy (they stay the same)", '<option value="Male" selected' in form and val(form, "d_height") == "170" and val(form, "d_allergy") == "Sulfa")
check("... and the age (the last one is new)", val(form, "d_age") == "54", val(form, "d_age"))
check("readings are NOT copied (BP, pulse, weight are taken again)", val(form, "d_bp") == "" and val(form, "d_pulse") == "" and val(form, "d_weight") == "",
      (val(form, "d_bp"), val(form, "d_pulse"), val(form, "d_weight")))
check("the follow-up date is NOT copied", val(form, "follow_up") == "", val(form, "follow_up"))
check("the complaint is NOT copied", val(form, "complaint") != "BP check", val(form, "complaint"))
check("the green line says it was copied and what to check", "Copied from the last prescription" in t and "Check every medicine, dose and number of days before you send it." in t)
check("... with 'Start empty instead'", 'href="?">Start empty instead' in t)
check("the copy card is gone once copied", 'id="rxcopy"' not in t)

# ---------------------------------------------------------------- send it, then nothing more is offered
d = dict(RX, complaint="Follow-up", follow_up="", d_bp="138/86", d_pulse="80", d_weight="71")
r = o1.post(B + "/notes/4/write", data=d, allow_redirects=False)
check("the doctor sends the copied prescription", r.status_code == 303 and loc(r).endswith("/notes/4"), (r.status_code, loc(r)))
sheet = o1.get(B + "/notes/4").text
check("the patient's prescription has the copied medicines and today's BP", "TELMA" in sheet.upper() and "138/86" in sheet, sheet[:200])
t = o1.get(B + "/notes/4/write?copy=3").text
check("changing a sent prescription offers no copy (it would overwrite it)", 'id="rxcopy"' not in t and "Copied from the last prescription" not in t)
check("... and keeps what was sent", val(t, "d_bp") == "138/86", val(t, "d_bp"))

# ---------------------------------------------------------------- inside the video call
t = o1.get(B + "/notes/1/write?frame=1").text
c = card(t) or ""
check("in the call's prescription panel the copy link stays in the panel", 'href="?frame=1&copy=4"' in c, c[:400])
t = o1.get(B + "/notes/1/write?frame=1&copy=4").text
check("... and the copied form is still sent from the panel", 'action="?frame=1"' in t and val(t, "m0_name") == "Telma 40" and 'href="?frame=1">Start empty instead' in t)

# ---------------------------------------------------------------- only the same doctor, only the same person
t = o2.get(B + "/notes/2/write").text
check("Dr. Siddharth is not offered Dr. Anil's prescription", 'id="rxcopy"' not in t)
t = o2.get(B + "/notes/2/write?copy=3").text
check("... and ?copy= of Dr. Anil's one is ignored", "Copied from the last prescription" not in t and "Telma 40" not in t.split('id="rxpad"')[1].split("</form>")[0])
t = o4.get(B + "/notes/1/write").text
check("an owner who is not a doctor (writing for Dr. Anil) is offered Dr. Anil's last one", 'href="?copy=4"' in (card(t) or ""), (card(t) or t)[:300])
requests.post(B + "/fake/booking/6", json={"patient_name": "Riya Kapoor (7 years, child)"})
t = o1.get(B + "/notes/6/write").text
check("a child's booking on the same account is not offered the parent's prescription", 'id="rxcopy"' not in t)
t2 = o1.get(B + "/notes/6/write?copy=4").text
check("... and ?copy= of the parent's one is ignored", "Copied from the last prescription" not in t2 and val(t2, "m0_name") in ("", None))
check("the earlier list names the other person on the account", "Test Patient · " in t and "Earlier prescriptions for this patient" in t)
check("the old heading 'Earlier notes' is gone", "Earlier notes for this patient" not in t)
r = o1.post(B + "/notes/6/write", data=dict(RX, diagnosis="Fever", m0_name="Calpol syrup", m1_name="", d_age="7 years", d_allergy=""), allow_redirects=False)
check("the child's own prescription is sent", r.status_code == 303)
requests.post(B + "/fake/booking/2", json={"patient_name": "Riya Kapoor (8 years, child)", "doctor": "Dr. Anil Kapoor"})
t = o1.get(B + "/notes/2/write").text
check("a year later the child's next booking is offered the child's own last one", 'href="?copy=6"' in (card(t) or ""), (card(t) or "")[:300])
check("... (the age in brackets does not matter)", C.person("Riya Kapoor (7 years, child)") == C.person("riya  KAPOOR (8 years, child)") != C.person("Test Patient"))
for bad in ("999", "abc", "3%20or%201"):
    r = o1.get(B + f"/notes/2/write?copy={bad}")
    check(f"?copy={bad} is ignored without an error", r.status_code == 200 and "Copied from the last prescription" not in r.text, r.status_code)
r = p1.get(B + "/notes/4/write?copy=3", allow_redirects=False)
check("a patient can't open the writer", r.status_code in (302, 303) and "/notes/4/write" not in loc(r), (r.status_code, loc(r)))

# ---------------------------------------------------------------- what is copied (unit)
now = A.now()
n_new = {"diagnosis": "X", "medicines": [{"name": "A 1", "when": ["night"], "dose": "1", "days": 5, "food": "", "note": "", "generic": None}, {"name": ""}],
         "details": {"age": "40", "sex": "Female", "bp": "120/80", "weight": "60", "allergy": "None", "height": "155", "sugar": "110"},
         "created_at": now.isoformat(), "care": [], "tests": None, "advice": None}
cp = C.copied(n_new)
check("copied(): only sex, height, allergy and a fresh age come from the details", cp["details"] == {"sex": "Female", "height": "155", "allergy": "None", "age": "40"}, cp["details"])
check("copied(): empty medicine rows are dropped", [m["name"] for m in cp["medicines"]] == ["A 1"], cp["medicines"])
cp = C.copied(dict(n_new, created_at=(now - timedelta(days=300)).isoformat()))
check("copied(): an age from 10 months ago is not copied", "age" not in cp["details"], cp["details"])

# ---------------------------------------------------------------- owners' back links
t = o1.get(B + "/notes").text
check("owners: Clinic prescriptions goes back to Home (it said Me)", '<a class="link back" href="/">← <span>Home</span></a>' in t, re.findall(r'class="link back"[^>]*>.*?</a>', t)[:1])
t = o1.get(B + "/reports/all").text
check("owners: Patient reports goes back to Home (it said My health)", '<a class="link back" href="/">← <span>Home</span></a>' in t, re.findall(r'class="link back"[^>]*>.*?</a>', t)[:1])
t = p1.get(B + "/reports").text
check("patients: My reports still goes back to My records", 'href="/health/records">← <span>My records</span>' in t, re.findall(r'class="link back"[^>]*>.*?</a>', t)[:1])

# ---------------------------------------------------------------- Hindi
hi = json.loads(A.hi_json())
miss = [en for en, _ in C.HI_PAIRS if H._hash(en) not in hi]
check("every new English line has Hindi", not miss, miss)
check("'Same as last time?' in Hindi", hi.get(H._hash("Same as last time?")) == "पिछली बार जैसा?")
env = dict(os.environ, HI_PAGES=json.dumps([["/notes/2/write", "tok-o1"], ["/notes/2/write?copy=6", "tok-o1"], ["/recordings", "tok-o1"],
                                            ["/chat", "tok-o1"], ["/reports/all", "tok-o1"], ["/doctors/anil/edit", "tok-o1"]]))
out = subprocess.run(["node", os.path.join(HERE, "hindi17_pw.js")], env=env, capture_output=True, text=True, timeout=180).stdout
DATA = re.compile(r"^(Hypertension|Fever|Telma 40, Ecosprin 75|Calpol syrup|Lipid profile|Less salt in food|Dr\. Anil Kapoor( · .*)?|Test Patient · .*|\(mmHg\)|\(/min\)|SpO₂|\(cm\)|\(kg\)|KB|0 KB|Riya Kapoor.*)$")
for line in out.splitlines():
    try: page, res = json.loads(line)
    except ValueError: continue
    left = [x for x in res["text"] if not DATA.match(x)] + res["attr"]
    check(f"Hindi: no English left on {page}", not left, left)
    check(f"Hindi: the tab name of {page} is Hindi", re.search(r"[\u0900-\u097F]", res["title"]) is not None, res["title"])
check("the Hindi scan ran on 6 pages", out.count('"]') >= 6 or len([l for l in out.splitlines() if l.startswith("[")]) == 6, out[-300:])

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
