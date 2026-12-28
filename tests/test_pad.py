"""Owner 2026-12-27 (photo of the clinic's paper pad): Dr. Anil's prescriptions come out on the Kapoor Clinic pad, on the
phone, on paper and on the doctor's writing page. Dr. Siddharth keeps the AK Healthcare sheet until his pad comes.
The pad's printed words stay as printed in Hindi; Dr. Siddharth's phone number (printed on the paper pad) stays out.
Run with NEWF=1 (booking 3 = Test Patient's clinic visit with Dr. Anil; booking 5 = past visit with Dr. Siddharth)."""
import html, json, os, re, subprocess, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app as A
import ak_pad
B = "http://localhost:5056"; ok = fail = 0
HERE = os.path.dirname(os.path.abspath(__file__))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


p1, o1, o2 = s("tok-p1"), s("tok-o1"), s("tok-o2")
G = lambda x, u: x.get(B + u)
P = lambda x, u, d=None: x.post(B + u, data=d or {}, allow_redirects=False)

# Dr. Anil's writing page is the pad
w = G(o1, "/notes/3/write").text
check("Dr. Anil's writer: the Kapoor Clinic pad at the top", 'class="rx rxpad form pad-form"' in w and ">Kapoor Clinic</b>" in w
      and ak_pad.ADDR in w and ak_pad.CLOSED in w, w[:300])
check("Dr. Anil's writer: the pad's footer band", ak_pad.BAND in w and w.find('class="pad-band"') > w.find("Send prescription to the patient"))
check("Dr. Anil's writer: still the medico-legal line", "This prescription is not valid for medico-legal purposes." in w)
w2 = G(o2, "/notes/5/write").text
check("Dr. Siddharth's writer: his own Kapoor Dental Clinic pad (owner sent it 28 Dec)", "dpad-form" in w2 and 'class="pad-top"' not in w2)

r = P(o1, "/notes/3/write", {"complaint": "Fever and cough for 3 days", "diagnosis": "Viral fever", "m0_name": "Paracetamol 650 mg",
                             "m0_dose": "1 tablet", "m0_morning": "1", "m0_night": "1", "m0_days": "3", "tests": "CBC",
                             "advice": "Rest at home.", "follow_up": (__import__("datetime").date.today() + __import__("datetime").timedelta(days=7)).isoformat()})
check("Dr. Anil sends the prescription", r.status_code == 303 and r.headers.get("Location", "").endswith("/notes/3"), r.status_code)
v = G(p1, "/notes/3").text
pad = v[v.find('<div class="pad"'):]
check("patient: Dr. Anil's prescription is on the pad", '<div class="pad" id="rxsheet">' in v and 'class="rx-head"' not in v)
check("patient: band with Kapoor Clinic, the address, KC logo and Sunday closed", 'class="pad-top" translate="no"' in v and ">Kapoor Clinic</b>" in v
      and ak_pad.ADDR in v and 'class="pad-kcl"' in v and ak_pad.CLOSED in v)
check("patient: the doctors' column as printed on the pad", all(x in v for x in ("Dr. A.K. Kapoor", "M.B.B.S., M.D. (Med.) Lko.", "U.P.M.C. 17204",
      "Consulting Physician", "Dr. Siddharth Kapoor", "M.D.S.", "मुख व दंत रोग विशेषज्ञ", "Dr. Chandni Kapoor", "B.D.S.", "Dental Surgeon")))
check("patient: Date and Rx on the right", '<span>Date</span>' in v and 'class="pad-sym"' in v and "R<sub>x</sub>" in v)
check("patient: what the doctor wrote is on the pad", all(x in pad for x in ("Fever and cough for 3 days", "Viral fever", "Paracetamol 650 mg", "CBC", "Rest at home.")))
check("patient: footer band with the pad's own words", ak_pad.BAND in v and v.find('class="pad-band"') > v.lower().find("paracetamol") > 0)
check("patient: the medico-legal line and the watermark stay", "This prescription is not valid for medico-legal purposes." in pad and 'class="rx-wm"' in pad)
check("patient: emergency 108 line stays", "in an emergency call 108." in pad)
check("doctors' numbers stay private: no phone number on the pad page", not any(p in v for p in ("9415232231", "94152 32231")) and not re.search(r"\b[6-9]\d{9}\b", pad))
check("patient: Google Maps link under the pad (not printed)", 'class="noprint pad-map sm"' in v and "Open in Google Maps" in v)
check("patient: Print and Share PDF still there", '🖨️ Print</button>' in v and 'id="rxpdf"' in v)
# the whole prescription goes to Ask AI as text (owner 2026-12-28: "Ask AI about this prescription")
r = p1.get(B + "/helper?rx=3")
rid = re.search(r'<option value="(\d+)" selected>', r.text)
check("Ask AI about this prescription: Dr. Anil's prescription is picked", bool(rid) and "Please explain my prescription in simple words." in r.text)
p1.post(B + "/helper", data={"q": "Please explain my prescription in simple words.", "report": rid.group(1) if rid else "", "data": "on"})
st = json.dumps(requests.get(B + "/fake/gemini").json(), ensure_ascii=False)
check("Ask AI gets the prescription: Kapoor Clinic, Dr. A.K. Kapoor, medicines, address, medico-legal line, no phone number",
      "Prescription · Kapoor Clinic" in st and ak_pad.SHARE_DOC["anil"] in st and "Paracetamol 650 mg" in st and ak_pad.ADDR in st
      and "This prescription is not valid for medico-legal purposes." in st and "9415232231" not in st, st[-400:])
P(o2, "/notes/5/write", {"diagnosis": "Tooth decay", "advice": "Warm salt water rinse."})
v5 = G(p1, "/notes/5").text
check("Dr. Siddharth's prescriptions: his dental pad, not Dr. Anil's", 'class="pad dpad"' in v5 and "Tooth decay" in v5 and '<div class="pad"' not in v5, re.findall(r'<div class="d?pad[^>]*>', v5)[:3])
v_o = G(o1, "/notes/3").text
check("Dr. Anil sees the same pad", '<div class="pad"' in v_o)
css = requests.get(B + "/app.css").text
check("print: the page banner is hidden and the pad fills one page", "body:has(.pad) .phead{display:none!important}" in css and "min-height:25.6cm" in css)
check("print: the pad keeps its colours on paper", "print-color-adjust:exact" in css[css.find(".pad{border:0"):])
check("Hindi: 'Follow-up' has a Hindi pair now", "फ़ॉलो-अप" in G(p1, "/i18n/hi.json").text)

# browser: the pad's printed words stay as printed in Hindi, the rest is Hindi; printing makes one A4 page
out = subprocess.run(["node", os.path.join(HERE, "pad_pw.js")], capture_output=True, text=True, timeout=180)
try:
    R = json.loads(out.stdout.strip().splitlines()[-1])
except Exception:
    R = {}
    print(out.stdout[-2000:], out.stderr[-2000:])
check("browser, Hindi: 'Kapoor Clinic' stays as printed", R.get("name") == "Kapoor Clinic", R.get("name"))
check("browser, Hindi: the doctors' column stays as printed", R.get("docs", "").startswith("Dr. A.K. Kapoor"), R.get("docs"))
check("browser, Hindi: no other English left on the prescription", not R.get("hiLeft"), R.get("hiLeft"))
check("browser: printing gives one A4 page", R.get("pages") == 1, R.get("pages"))
check("browser: no script errors", not R.get("errors"), R.get("errors"))

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
