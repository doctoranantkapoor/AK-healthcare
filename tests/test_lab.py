"""🧪 Write lab report (owner 2026-12-29; ak_lab.py, migration 20261229120000_clinic_lab_reports): the button next to
Payment received and Write prescription on /manage (owners only), the writer, the report in the patient's My reports
with a notification, the clinic's sheet (Print, Share PDF, Ask AI), nobody changes what the clinic sent, Hindi.
Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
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


p1, p2, o1, o4, s1 = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-o4"), s("tok-s1")
import ak_app as A, ak_home as H, ak_lab as L  # ak_app first: it loads the others
reports = lambda: json.loads(requests.get(B + "/fake/reports").text)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]
loc = lambda r: r.headers.get("Location", "")
flash = lambda t: " ".join(re.findall(r'class="toast[^"]*"[^>]*>(.*?)</', t, re.S))
JPG = b"\xff\xd8\xff\xe0" + b"0" * 400


def send(x, bid, files=None, **kw):
    d = {"kind": "blood", "title": "CBC and Thyroid", "report_date": A.today(), "findings": "", "note": "",
         "r_name": ["Haemoglobin", "TSH", ""], "r_result": ["12.5", "3.1", ""], "r_unit": ["g/dL", "mIU/L", ""], "r_range": ["12 to 15", "0.4 to 4.0", ""]}
    d.update(kw)
    return x.post(B + f"/labs/{bid}/write", data=d, files=files or {"file": ("", b"")}, allow_redirects=False)


# ---------------------------------------------------------------- the button on the Bookings list
m = o1.get(B + "/manage").text
rows = re.findall(r'<div class="row">(.*?)</div>', m, re.S)
both = [r for r in rows if "✍️ Write prescription" in r and L.BTN in r]
check("owner: '🧪 Write lab report' in the same row as Write prescription", both and 'href="/labs/1/write"' in m, rows[:6])
pay = [r for r in rows if "Payment received" in r]
check("... and Payment received shares that row when it shows", all(L.BTN in r or "/money-in" not in r for r in pay), pay)
check("not-a-doctor owner (Chandni / Dr. Anant) gets it too", L.BTN in o4.get(B + "/manage").text)
check("reception doesn't", L.BTN not in s1.get(B + "/manage").text)
check("patient can't open the writer", "/labs/" not in loc(p1.get(B + "/labs/1/write", allow_redirects=False)) and p1.get(B + "/labs/1/write", allow_redirects=False).status_code in (302, 303))
check("reception can't open the writer", s1.get(B + "/labs/1/write", allow_redirects=False).status_code in (302, 303))

# ---------------------------------------------------------------- the writer
w = o1.get(B + "/labs/1/write").text
check("writer: patient, kinds, name, date, results table, findings, note, file, send button",
      all(x in w for x in ("Test Patient", 'name="kind"', "Urine test", "X-ray", "Ultrasound", 'name="title"', 'name="report_date"',
                            "<th>Test</th><th>Result</th><th>Unit</th><th>Normal range</th>", 'name="r_name"', "+ Add a row",
                            'name="findings"', 'name="note"', 'name="file"', "📤 Send lab report to the patient")), w[-2500:])
check("... 8 result rows at first", w.count('name="r_name"') == L.ROWS, w.count('name="r_name"'))

# refusals
r = send(o1, 1, r_name=[""], r_result=[""], r_unit=[""], r_range=[""])
check("nothing written: refused", "Write a result, what the report says, or add the lab" in flash(o1.get(B + loc(r)).text) if loc(r) else False, loc(r))
r = send(o1, 1, r_name=["", "TSH"], r_result=["12", "3"], r_unit=["", ""], r_range=["", ""])
check("a result without the test's name: refused", "Each result needs the name of the test." in flash(o1.get(B + loc(r)).text), loc(r))
r = send(o1, 1, kind="mri")
check("unknown kind: refused", "Choose the kind of test." in flash(o1.get(B + loc(r)).text))
r = send(o1, 1, report_date="2999-01-01")
check("date in the future: refused", "Pick the date of the test." in flash(o1.get(B + loc(r)).text))
check("nothing was saved by the refusals", not [x for x in reports() if x.get("lab_booking")])

# send one
k = len(pushes()); n0 = len(reports())
r = send(o1, 1, findings="All normal.", note="Show this at your next visit.", files={"file": ("lab.jpg", JPG, "image/jpeg")})
check("sent: back to Bookings with the message", loc(r).endswith("/manage"), loc(r))
check("... message says it is in My reports", L.SENT_MSG.replace("'", "&#x27;") in flash(o1.get(B + "/manage").text) or L.SENT_MSG in flash(o1.get(B + "/manage").text), flash(o1.get(B + "/manage").text))
new = [x for x in reports()[n0:] if x.get("lab_booking") == 1]
lab = new[0] if new else {}
check("the report is the patient's, shared with the clinic, read already", lab.get("user_id", "").startswith("11111111") and lab.get("shared") is True and lab.get("read_at"), lab)
check("... kind, name, date and the results", lab.get("kind") == "blood" and lab.get("title") == "CBC and Thyroid" and lab.get("report_date") == A.today()
      and lab.get("lab_data", {}).get("results") == [{"name": "Haemoglobin", "result": "12.5", "unit": "g/dL", "range": "12 to 15"},
                                                       {"name": "TSH", "result": "3.1", "unit": "mIU/L", "range": "0.4 to 4.0"}], lab)
check("... findings and note", lab.get("lab_data", {}).get("findings") == "All normal." and lab.get("lab_data", {}).get("note") == "Show this at your next visit.")
check("... the paper went to the clinic folder", re.fullmatch(r"clinic/[0-9a-f]{24}\.jpg", lab.get("file_path") or "") and lab.get("file_type") == "image/jpeg", lab.get("file_path"))
pp = pushes()[k:]
check("patient got '🧪 Your lab report is ready' → the report", any(p.get("title") == "🧪 Your lab report is ready" and p.get("url") == f"/reports/{lab.get('id')}"
                                                                    and "CBC and Thyroid" in p.get("body", "") for p in (q.get("data", q) for q in pp)), pp)
rid = lab.get("id")

# a urine test with only a typed result; an X-ray with only findings
send(o1, 6, kind="urine", title="", r_name=["Sugar"], r_result=["Nil"], r_unit=[""], r_range=[""])
send(o1, 6, kind="xray", title="Chest X-ray", r_name=[""], r_result=[""], r_unit=[""], r_range=[""], findings="Lungs clear.")
u = [x for x in reports() if x.get("lab_booking") == 6]
check("urine test saved as Other + 'Urine test', named by its kind when no name", u and u[0]["kind"] == "other" and u[0]["kind_other"] == "Urine test" and u[0]["title"] == "Urine test", u[:1])
check("X-ray with only what the report says", len(u) == 2 and u[1]["kind"] == "xray" and u[1]["lab_data"] == {"findings": "Lungs clear."}, u[1:])

# ---------------------------------------------------------------- the Bookings list now
m = o1.get(B + "/manage").text
check("Bookings list shows what was sent", f'href="/reports/{rid}">🧪 CBC and Thyroid ✓</a>' in m, m[-3000:])
check("... and not again under 'Shared with the doctors'", not re.search(r"Shared with the doctors[^<]*(<[^>]+>[^<]*){0,8}CBC and Thyroid", m))

# ---------------------------------------------------------------- the patient
lst = p1.get(B + "/reports").text
check("My reports lists it with 'From the clinic'", re.search(rf'href="/reports/{rid}".*?CBC and Thyroid.*?From the clinic', lst, re.S), lst[-2000:])
pg = p1.get(B + f"/reports/{rid}").text
check("report page: the clinic's sheet", 'id="rxsheet"' in pg and "<b>Kapoor Clinic</b>" in pg and "<b>Lab report</b>" in pg and f"LAB-{rid:06d}" in pg)
check("... patient, date, the table", "Test Patient" in pg and "<td>Haemoglobin</td><td><b>12.5</b> <span>g/dL</span></td><td>12 to 15</td>" in pg, pg[:3000])
check("... findings, note, ask your doctor, call 108, not medico-legal",
      "All normal." in pg and "Show this at your next visit." in pg and "Ask your doctor what these results mean for you." in pg and L.NOT_ML in pg)
check("... the clinic's address at the foot", A.CLINIC_ADDR in pg and A.CLINIC_REG in pg)
check("... Print, Share PDF, Ask AI about this report", "🖨️ Print" in pg and 'id="rxpdf"' in pg and f'href="/helper?report={rid}">Ask AI about this report' in pg)
check("... the lab's paper", "The lab's paper" in pg and "/object/sign/reports/clinic/" in pg)
check("... no 'change this report' form, no delete, no 'Reading your paper'", "Change this report" not in pg and "Delete report" not in pg and "Reading your paper" not in pg)
check("... who typed it is not shown to the patient", "owner1@example.com" not in pg and "Typed by" not in pg)

# the patient can't change it
r = p1.post(B + f"/reports/{rid}/save", data={"patient_name": "X", "title": "Changed", "kind": "blood", "notes": "", "doctor": "", "report_date": ""}, allow_redirects=True)
check("patient can't change what the clinic sent", next(x for x in reports() if x["id"] == rid)["title"] == "CBC and Thyroid")
check("another patient can't open it", "Lab report" not in p2.get(B + f"/reports/{rid}").text)

# Ask AI gets the clinic's words
P = lambda x, u, d: x.post(B + u, data=d, allow_redirects=False)
P(p1, "/ai-agree", {"ok": "on", "next": "/helper"})
p1.post(B + "/helper", data={"q": "What does my report say?", "report": str(rid), "data": "on"})
gem = json.dumps(requests.get(B + "/fake/gemini-last").json(), ensure_ascii=False)
check("Ask AI: the lab report as the clinic typed it", f"Lab report LAB-{rid:06d} from Kapoor Clinic" in gem and "Haemoglobin: 12.5 g/dL" in gem and "normal range on the report: 12 to 15" in gem, gem[:900])
check("... not called the patient's words", "The patient wrote: Lab report" not in gem)

# ---------------------------------------------------------------- the clinic's view and changing it
og = o1.get(B + f"/reports/{rid}").text
check("owner: the same sheet + Change this lab report + who typed it", 'id="rxsheet"' in og and f'href="/labs/1/write?id={rid}">Change this lab report' in og and "Typed by" in og)
cw = o1.get(B + f"/labs/1/write?id={rid}").text
check("change form: filled in", 'value="CBC and Thyroid"' in cw and 'value="Haemoglobin"' in cw and "All normal." in cw and "📤 Save and send again" in cw)
k = len(pushes())
send(o1, 1, id=str(rid), title="CBC", r_name=["Haemoglobin"], r_result=["13.0"], r_unit=["g/dL"], r_range=["12 to 15"])
lab2 = next(x for x in reports() if x["id"] == rid)
check("changed in place (same report), the paper kept", lab2["title"] == "CBC" and lab2["lab_data"]["results"][0]["result"] == "13.0" and lab2["file_path"] == lab["file_path"], lab2)
check("... the patient is told again", any("🧪 Your lab report is ready" in json.dumps(q, ensure_ascii=False) for q in pushes()[k:]))
r = send(o1, 6, id=str(rid))
check("a report can't be moved to another booking", "That lab report was not found." in flash(o1.get(B + loc(r)).text), loc(r))

# ---------------------------------------------------------------- Hindi
d = json.loads(A.hi_json())
miss = [en for en, _ in L.HI_PAIRS if H._hash(en) not in d]
check("Hindi: every new line has Hindi", not miss, miss)
env = dict(os.environ, HI_PAGES=json.dumps([[f"/reports/{rid}", "tok-p1"], ["/labs/1/write", "tok-o1"], ["/reports", "tok-p1"]]))
r = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180, env=env)
allowed = {"Test Patient", "Dr. Anil Kapoor", "Kapoor Clinic", "CBC", "Haemoglobin", "TSH", "g/dL", "mIU/L", "12 to 15", "0.4 to 4.0",
           "All normal.", "Show this at your next visit.", "Lungs clear.", "Chest X-ray", "Sugar", "Nil", "akhealthcare.site", "Private scan", "Full blood count"}  # the harness's sample reports
for line in r.stdout.splitlines():
    page, _, left = line.partition(" ")
    rest = [t for t in json.loads(left or "[]") if t not in allowed and "@" not in t and not re.search("[\u0900-\u097F]", t)
            and not re.fullmatch(r"LAB-\d{6}|[\d.]+|RMEE\d+.*|·.*", t) and "Uttar Pradesh" not in t]
    check(f"Hindi scan {page}: no English left", not rest, rest)
if r.returncode or not r.stdout.strip():
    check("Hindi scan ran", False, r.stderr[-800:])
print(f"\n{ok} passed, {fail} failed")
