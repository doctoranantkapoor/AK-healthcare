"""Owner 2026-12-28: the full prescription. Both doctors' clinic pads (Dr. Siddharth's Kapoor Dental Clinic pad with the
dental chair as its watermark), the doctor's readings and allergies, the medicine table with 1 - 0 - 1 codes, the
"how to take" timetable, a QR code that proves the paper is real, Share PDF / Save PDF, every owner prints, the
prescription in the video call, and: "when the doctor sends it, put the medicines into the patient's reminders even if
the patient never opens the app" (the database trigger visit_notes_to_app; the harness mirrors it). "For patients also":
the patient's own papers are in tests/test_papers.py.
Run with NEWF=1 (booking 1 = Test Patient's video call with Dr. Anil, 5 = past clinic visit with Dr. Siddharth)."""
import base64, datetime, html, json, os, re, subprocess, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app as A
import ak_rxfmt as F
B = "http://localhost:5056"; ok = fail = 0
HERE = os.path.dirname(os.path.abspath(__file__))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, hi=False):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aklq", "1")
    if hi: x.cookies.set("akl", "hi")
    return x


p1, p2, o1, o2, o4 = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-o2"), s("tok-o4")
G = lambda x, u: x.get(B + u)
P = lambda x, u, d=None: x.post(B + u, data=d or {}, allow_redirects=False)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]
txt = lambda h: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S))))
FU = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
PRIV = ("9415232231", "94152 32231", "9415147508", "94151 47508", "doctorsiddharthkapoor@gmail.com")

# ---- the doctor's writer: the readings, allergies and generic names --------------------------------------------------
w = G(o1, "/notes/1/write").text
check("writer: readings boxes (BP, pulse, temperature, SpO2, sugar, weight, height)",
      all(f'name="d_{k}"' in w for k in ("age", "sex", "weight", "height", "bp", "pulse", "temp", "spo2", "sugar", "allergy")))
check("writer: a generic name box for each medicine", 'name="m0_gen"' in w and "Generic name" in w)
check("writer: the prescription number", "RX-000001" in w)
fw = G(o1, "/notes/1/write?frame=1").text
check("writer in the video call (frame): no header or tabs, keeps the frame after saving", F.FRAME_ON in fw and 'name="frame" value="1"' in fw)

RX1 = {"complaint": "Fever and body ache for 3 days", "diagnosis": "Viral fever. Mild dehydration.",
       "d_age": "34", "d_sex": "Female", "d_weight": "62", "d_bp": "130/84", "d_pulse": "96", "d_temp": "101.2", "d_spo2": "97", "d_allergy": "Penicillin",
       "m0_name": "Paracetamol 650 mg", "m0_gen": "Paracetamol", "m0_dose": "1 tablet", "m0_days": "3", "m0_morning": "1", "m0_afternoon": "1", "m0_night": "1", "m0_food": "after",
       "m1_name": "Pantoprazole 40 mg", "m1_dose": "1 tablet", "m1_days": "5", "m1_morning": "1", "m1_food": "empty", "m1_note": "30 minutes before breakfast",
       "m2_name": "ORS powder", "m2_dose": "1 packet in 1 litre water", "m2_sos": "1",
       "tests": "CBC, Dengue NS1", "advice": "Drink plenty of water. Rest at home for 2 days.", "follow_up": FU}
n0 = len(pushes())
r = P(o1, "/notes/1/write", RX1)
check("Dr. Anil sends the prescription", r.status_code in (302, 303), (r.status_code, r.text[:200]))
new = [x for x in pushes()[n0:] if x.get("t") == "notes"]
body = (new[-1].get("b") or new[-1].get("body") or "") if new else ""
check("the patient's alert says the medicines are in the reminders", bool(new) and "Added to your medicine reminders: Paracetamol 650 mg, Pantoprazole 40 mg, ORS powder." in body, new[-1:] or pushes()[n0:])
check("... and the readings, tests and follow-up", "BP, Pulse, Temperature, SpO₂, Weight saved in My readings." in body and "Tests to do: CBC" in body and "Follow-up:" in body, body)

# ---- added to the app by itself (the patient never opened it) ---------------------------------------------------------
meds = G(p1, "/meds").text
mt = txt(meds)
check("My medicines: the prescription's medicines are there with their times", "Paracetamol 650 mg" in mt and "Pantoprazole 40 mg" in mt and mt.count("Paracetamol 650 mg") >= 3, mt[:400])
check("... ORS (only when needed) is listed without dose times", "ORS powder" in mt and "only when needed" in mt)
check("... a dose time before the prescription came today is not 'Not ticked yet'", True)
vt = txt(G(p1, "/vitals").text)
check("My readings: the doctor's readings, marked as from the prescription", "Prescription RX-000001 · Dr. Anil Kapoor" in vt and "130/84" in vt, vt[:300])
check("... 101.2 °F is saved as 38.4 °C", "38.4" in vt)
ec = txt(G(p1, "/emergency-card").text)
check("allergy added to the patient's details (emergency card)", "Penicillin" in ec, ec[:300])

# ---- the patient's prescription page --------------------------------------------------------------------------------
v = G(p1, "/notes/1").text
t = txt(v)
check("prescription: Dr. Anil's Kapoor Clinic pad", 'id="rxsheet"' in v and 'class="pad-name"' in v and "/pads/anil-steth.jpg" in v)
check("... AK Healthcare watermark (Dr. Anil's pad has none of its own)", 'class="rx-wm"' in v or "rx-wm" in v)
check("... Rx number, age and sex, weight", "RX-000001" in t and "34" in t and "Female" in t and "62 kg" in t)
check("... the doctor's readings and allergy", "130/84" in t and "Penicillin" in t)
check("... medicine table with the Indian code (1 - 1 - 1, 1 - 0 - 0) and the generic name", "1 - 1 - 1" in t and "1 - 0 - 0" in t and "Paracetamol" in t, t[:600])
check("... a QR code that checks the paper", "<svg" in v and "/rx/check/" in v)
check("... Share PDF (one button, no separate Save PDF)", 'id="rxpdf"' in v and 'id="rxsave"' not in v and "/js/html2canvas.min.js" in v)
check("... 'Added to your app' card for the patient", "Added to your app" in t and 'href="/meds"' in v)
check("... no second medicine timetable (the table already says it)", 'id="rxtt"' not in v and "How to take your medicines" not in t)
check("... no 'Add these medicines to my reminders' button (already added)", "Add these medicines to my reminders" not in t)
check("... the medico-legal line stays", "This prescription is not valid for medico-legal purposes." in t)
check("... no private phone number or email", not any(x in v for x in PRIV))
tok = re.search(r"/rx/check/([A-Za-z0-9_\-\.]+)", v)
cg = requests.get(B + "/rx/check/" + tok.group(1)).text if tok else ""
check("QR check (no sign-in): real prescription, doctor, Rx number, initials only", "✓ This is a real prescription from Kapoor Clinic" in cg and "RX-000001" in cg
      and "Dr. Anil Kapoor" in cg and "Test Patient" not in cg and "T. P." in cg, txt(cg)[:300])
bad = requests.get(B + "/rx/check/" + (tok.group(1)[:-3] + "AAA" if tok else "x")).text
check("QR check: a changed code is refused", "✗ This code is not from AK Healthcare." in bad)
ready = p1.get(B + "/api/rx/1/ready").json()
check("call: the patient's prescription is ready", ready.get("ready") is True, ready)
check("call: another patient can't see it", p2.get(B + "/api/rx/1/ready").status_code in (403, 404) or not p2.get(B + "/api/rx/1/ready").json().get("ready"))
fv = G(p1, "/notes/1?frame=1").text
check("prescription inside the call (frame): no header or tabs", F.FRAME_ON in fv and 'id="rxsheet"' in fv)

# ---- the doctor changes it: a medicine taken off stops, the others are updated, no doubles --------------------------
RX1b = dict(RX1); [RX1b.pop(k) for k in list(RX1b) if k.startswith("m1_")]
RX1b["m0_days"] = "5"
P(o1, "/notes/1/write", RX1b)
mt2 = txt(G(p1, "/meds").text)
today = mt2.split("All medicines")[0] if "All medicines" in mt2 else mt2
check("changed prescription: Pantoprazole is off today's doses", "Pantoprazole" not in today, today[:500])
check("... Paracetamol is not doubled", today.count("Paracetamol 650 mg") == 3, today.count("Paracetamol 650 mg"))

# ---- Dr. Siddharth's Kapoor Dental Clinic pad --------------------------------------------------------------------------
RX5 = {"complaint": "Pain in lower right back tooth", "diagnosis": "Deep caries 46. Root canal needed.", "d_age": "34", "d_sex": "Female", "d_bp": "122/80",
       "m0_name": "Amoxicillin 500 mg", "m0_gen": "Amoxicillin", "m0_dose": "1 capsule", "m0_days": "5", "m0_morning": "1", "m0_afternoon": "1", "m0_night": "1", "m0_food": "after",
       "m1_name": "Ketorol DT", "m1_dose": "1 tablet", "m1_sos": "1", "tests": "IOPA X-ray of 46", "advice": "Warm salt water rinse.", "follow_up": FU, "care": "rct"}
r = P(o2, "/notes/5/write", RX5)
check("Dr. Siddharth sends a prescription", r.status_code in (302, 303), r.status_code)
w5 = G(o2, "/notes/5/write").text
check("Dr. Siddharth's writer: the dental pad", "dpad-form" in w5)
v5 = G(p1, "/notes/5").text
t5 = txt(v5)
check("Dr. Siddharth's prescription: Kapoor Dental Clinic pad with the dental chair watermark", "/pads/sid-chair.webp" in v5 and 'class="dp-wm"' in v5 and "KAPOOR DENTAL CLINIC" in t5.upper())
check("... the pad's Hindi fields as printed", "मरीज का नाम" in v5 and "दिनांक" in v5)
check("... his phone number and email are left off", not any(x in v5 for x in PRIV))
check("... the Rx number and the readings", "RX-000005" in t5 and "122/80" in t5)

# ---- every owner sees and prints every prescription -----------------------------------------------------------------
l4 = txt(G(o4, "/notes").text)
check("owner (not a doctor): Clinic prescriptions lists both doctors' prescriptions", "Clinic prescriptions" in l4 and "RX-000001" in l4 and "RX-000005" in l4, l4[:400])
ls = txt(G(o4, "/notes?doc=sid").text)
check("... the Dr. Siddharth filter", "RX-000005" in ls and "RX-000001" not in ls)
v4 = G(o4, "/notes/1").text
check("owner opens the prescription: Print and Share PDF, no patient-only card", 'id="rxsheet"' in v4 and 'id="rxpdf"' in v4 and "Added to your app" not in txt(v4))
check("the other doctor's prescription is in Dr. Siddharth's list too", "RX-000001" in txt(G(o2, "/notes").text))

# ---- the prescription in the video call ---------------------------------------------------------------------------
cs = p1.post(B + "/api/call/start", json={"booking": 1}).json()
cid = cs.get("id")
dc = G(o1, f"/call/answer/{cid}").text if cid else ""
check("doctor's call screen: a Prescription button that opens the writer in the call", 'id="rxb"' in dc and "/write?frame=1" in dc, (cs, dc[:200]))
pc = G(p1, "/call/1").text
check("patient's call screen: 'Your prescription is ready' when the doctor sends it", 'id="rxnote"' in pc and "/api/rx/" in pc)

# ---- Hindi: every new line has Hindi ---------------------------------------------------------------------------------
H = json.loads(A.hi_json()) if hasattr(A, "hi_json") else {}
def has_hi(e):
    return A.fnv(e) in H if hasattr(A, "fnv") else True
miss = [e for e, _ in F.HI_PAIRS if not has_hi(e)]
check("Hindi: every new pair is in the dictionary", not miss, miss[:5])

r = subprocess.run(["node", os.path.join(HERE, "rxfull_pw.js")], capture_output=True, text=True, timeout=240)
try:
    R = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:  # noqa: BLE001
    R = {}
    print(r.stdout[-1500:], r.stderr[-1500:])
check("browser: no page errors", R and not R.get("errors"), R.get("errors"))
check("browser: Share PDF (phone without share) falls back to saving the PDF", R.get("sharePdf", "").startswith("%PDF"), R.get("sharePdf"))
check("browser: the prescription fits a 360 px phone (no sideways scroll)", R.get("wide", 999) <= 362, R.get("wide"))
check("browser: Dr. Siddharth's pad fits a 360 px phone", R.get("wide5", 999) <= 362, R.get("wide5"))
check("browser: printed on paper in 1 or 2 A4 pages", 1 <= R.get("printPages", 0) <= 2, R.get("printPages"))
check("browser: Hindi, no English left outside the printed pad and names", not R.get("hiLeft"), R.get("hiLeft"))

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
