"""Owner 2026-12-28: papers are saved in My reports by themselves, with the date and a title from the paper; the same
paper is never saved twice; a prescription's medicines, readings and allergy go into the app with no step for the
patient; a photo of Dr. Anil's or Dr. Siddharth's paper is typed onto that doctor's own pad, and a paper from any other
doctor or place onto an AK Healthcare pad that shows that doctor and place (never our three doctors' names); papers come
in through My reports or the 📎 in Ask AI; the clinic's own prescriptions are in My reports too; "Explain every line"
is gone (a duplicate of Ask AI). The harness reads the fake paper's kind from the file's bytes (b"PAPER:anil" ...)."""
import html, json, os, re, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app as A
import ak_papers as PP
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, hi=False):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aklq", "1")
    if hi: x.cookies.set("akl", "hi")
    return x


p1, p2, o1 = s("tok-p1"), s("tok-p2"), s("tok-o1")
txt = lambda h: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</?span[^>]*>", "", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S)))))
JPG = lambda tag, n=0: b"\xff\xd8\xff\xe0" + b"\x00" * 40 + f"PAPER:{tag}".encode() + b"#%d" % n + b"\xff\xd9"
reads = lambda: requests.get(B + "/fake/paper-reads").json()
PRIV = ("9415232231", "94152 32231", "9415147508", "94151 47508", "doctorsiddharthkapoor@gmail.com")


def add(sess, tag, n=0, **form):
    d = {"patient_name": "Test Patient", "title": "", "kind": "xray", "report_date": A.today()}
    d.update(form)
    return sess.post(B + "/reports/add", data=d, files={"file": ("p.jpg", JPG(tag, n), "image/jpeg")}, allow_redirects=False)


def rid_of(r):
    m = re.search(r"/reports/(\d+)", r.headers.get("Location", ""))
    return int(m.group(1)) if m else 0


# ---- "Explain every line" is gone ----------------------------------------------------------------------------------
r = p1.get(B + "/reports/1/read", allow_redirects=False)
check("old 'Explain every line' link opens Ask AI with the report", r.status_code in (302, 303) and "/helper?report=1" in r.headers.get("Location", ""), r.headers.get("Location"))
rp = p1.get(B + "/reports/1").text
check("report page: no 'Explain every line' button, Ask AI is the one place", "Explain every line" not in rp and "/reports/1/read" not in rp and "/helper?report=1" in rp)

# ---- My reports: add a photo of Dr. Anil's paper; it is named, dated, typed on his pad, medicines added -------------
up = p1.get(B + "/reports").text
check("Add a report: the title is optional (the app names it)", "Leave it empty: the app names it from the paper" in up and "The same paper is not saved twice" in txt(up))
r = add(p1, "anil")
rid = rid_of(r)
check("paper saved, then its page", r.status_code in (302, 303) and rid > 0, r.headers.get("Location"))
pg = p1.get(B + f"/reports/{rid}").text
check("its page reads it by itself (no button)", 'id="rdwait"' in pg and f"/api/reports/{rid}/read" not in pg and "/api/reports/" in pg and "Reading your paper" in txt(pg))
j = p1.post(B + f"/api/reports/{rid}/read").json()
check("read: done, back to the page", j.get("ok") and j.get("go") == f"/reports/{rid}", j)
pg = p1.get(B + f"/reports/{rid}").text
t = txt(pg)
check("title and type from the paper: 'Prescription: Fever and cough'", "Prescription: Fever and cough" in t and "Prescription" in t, t[:300])
d0 = (A.now().date() - __import__("datetime").timedelta(days=2))
check("the date written on the paper (2 days ago), not today", d0.isoformat() in t or d0.strftime("%-d %b %Y") in t, t[:300])
check("Dr. Anil's paper is typed onto his Kapoor Clinic pad", 'class="pad-name"' in pg and "/pads/anil-steth.jpg" in pg and 'id="rxsheet"' in pg)
check("... with the paper's medicines, readings and allergy", "Tab Dolo 650" in t and "140/90" in t and "Sulpha drugs" in t)
check("... 'typed from your photo, the paper is the real one'", "Typed by the app from your photo of the paper." in t)
check("... no Rx number and no QR check on a typed copy", "RX-0" not in t and "/rx/check/" not in pg)
check("... the photo is one tap away", "See the photo of the paper" in t)
check("... 'Added to your app' says what was added", "Added to My medicines, with reminders:" in t and "Tab Dolo 650" in t.split("Added to My medicines")[1][:80])
check("... no private phone number", not any(x in pg for x in PRIV))
mt = txt(p1.get(B + "/meds").text)
check("My medicines: Dolo 650 added with reminders (no step for the patient)", "Tab Dolo 650" in mt, mt[:300])
check("... a 1-day course that already ended is not added", "Tab Azee 500" not in mt)
check("... a line the AI could not read is not made into a reminder", "Syp Gr" not in mt)
vt = txt(p1.get(B + "/vitals").text)
check("My readings: the paper's BP (dated as the paper)", "140/90" in vt and "Paper · Dr. A.K. Kapoor" in vt, vt[:300])
check("allergy from the paper in my details", "Sulpha drugs" in txt(p1.get(B + "/emergency-card").text))
n_reads = len(reads())
j2 = p1.post(B + f"/api/reports/{rid}/read").json()
check("a paper is read only once (asking again just opens it, no second AI call)", j2.get("go") == f"/reports/{rid}" and len(reads()) == n_reads, (j2, len(reads())))

# ---- the same paper again: not saved twice -------------------------------------------------------------------------
n_rep = len([x for x in requests.get(B + "/fake/reports").json() if x.get("user_id") == "11111111-1111-4111-8111-111111111111"])
r = add(p1, "anil")  # the very same file
check("the same file again: not saved, opens the one already there", f"/reports/{rid}?same=1" in r.headers.get("Location", ""), r.headers.get("Location"))
r = add(p1, "anil", 2)  # another photo of the same paper (different bytes, same writing)
rid2 = rid_of(r)
j = p1.post(B + f"/api/reports/{rid2}/read").json()
check("another photo of the same paper: the copy is dropped, opens the first", j.get("go") == f"/reports/{rid}?same=1", j)
mine = [x for x in requests.get(B + "/fake/reports").json() if x.get("user_id") == "11111111-1111-4111-8111-111111111111"]
check("... only one copy in My reports", len(mine) == n_rep and not any(x["id"] == rid2 for x in mine), (len(mine), n_rep))
check("... 'This paper is already in My reports.'", "This paper is already in My reports." in txt(p1.get(B + f"/reports/{rid}?same=1").text))
check("... no medicine added twice", txt(p1.get(B + "/meds").text).split("All medicines")[-1].count("Tab Dolo 650") == 1)

# ---- Dr. Siddharth's paper → the Kapoor Dental Clinic pad ------------------------------------------------------------
rs = rid_of(add(p1, "sid"))
p1.post(B + f"/api/reports/{rs}/read")
ps = p1.get(B + f"/reports/{rs}").text
check("Dr. Siddharth's paper: typed onto the Kapoor Dental Clinic pad", "KAPOOR DENTAL CLINIC" in ps and "/pads/sid-chair.webp" in ps and "Tab Ketorol DT" in txt(ps))
check("... his phone number and email are left off", not any(x in ps for x in PRIV))
check("... title 'Prescription: Tooth pain'", "Prescription: Tooth pain" in txt(ps))

# ---- a paper from another doctor or lab → the AK Healthcare pad with that doctor and place ---------------------------
ro = rid_of(add(p1, "other"))
p1.post(B + f"/api/reports/{ro}/read")
po = p1.get(B + f"/reports/{ro}").text
to = txt(po)
check("another lab's report: typed onto the AK Healthcare pad", 'class="rx akpad"' in po and "Typed copy of your paper" in to)
check("... shows the doctor and the place written on it", "Dr. R. Gupta" in to and "City Care Lab" in to and "Station Road, Lakhimpur" in to)
check("... every line as written", "TSH 6.2 uIU/mL (normal 0.4 to 4.0)" in to)
check("... named and dated from the paper: 'Blood test: Thyroid test', 10 Dec 2026", "Blood test: Thyroid test" in to and ("2026-12-10" in to or "10 Dec 2026" in to), to[:300])
akpad = po.split('class="rx akpad"', 1)[1].split("</div></div></div>", 1)[0] if 'class="rx akpad"' in po else ""
padt = txt(po.split('class="rx akpad"', 1)[1].split("See the photo of the paper")[0]) if akpad else po
check("... none of our doctors' names on the AK Healthcare pad (owner)", not re.search(r"Anil|Siddharth|Chandni|A\.K\. Kapoor", padt), padt[:600])
check("... and not Kapoor Clinic's address", "Kamal Cinema" not in to.split("Typed copy of your paper")[1].split("See the photo")[0] if "Typed copy" in to else False)

# ---- someone else's prescription on my phone (a parent's): medicines for them, no readings or allergy on me ---------
rr = rid_of(add(p1, "otherrx"))
p1.post(B + f"/api/reports/{rr}/read")
mt = txt(p1.get(B + "/meds").text)
check("a family member's prescription: medicine added 'For Ramesh'", "Tab Montair LC" in mt and "For Ramesh" in mt, mt[-400:])
vt = txt(p1.get(B + "/vitals").text)
check("... their BP is not put in my readings", "150/95" not in vt, vt[:400])
check("... their allergy is not put in mine", "Latex" not in txt(p1.get(B + "/emergency-card").text))

# ---- a photo that is not a medical paper ----------------------------------------------------------------------------
rx = rid_of(add(p1, "rash", title="My knee"))
p1.post(B + f"/api/reports/{rx}/read")
px = txt(p1.get(B + f"/reports/{rx}").text)
check("not a medical paper: kept as the patient named it, nothing typed or added", "My knee" in px and "Typed by the app" not in px and "Reading your paper" not in px)

# ---- another patient can't read my paper ----------------------------------------------------------------------------
check("another patient can't read my paper", not p2.post(B + f"/api/reports/{rid}/read").json().get("ok"))
check("... nor put a made-up reading on a pad (only the server can)", requests.post(B + "/fake/rest/v1/rpc/report_rx_put", json={"p_secret": "x", "p_report": rid, "p_data": {}, "p_pad": "anil"},
      cookies={"who": "tok-p1"}).status_code >= 400)

# ---- Ask AI: 📎 attach a paper ---------------------------------------------------------------------------------------
h = p1.get(B + "/helper").text
check("Ask AI: an attach button for a photo or PDF", 'id="afile"' in h and 'enctype="multipart/form-data"' in h and "Attach a photo or PDF" in txt(h))
r = p1.post(B + "/helper", data={"q": "", "data": "on"}, files={"file": ("x.jpg", JPG("other", 9), "image/jpeg")})
ha = r.text
check("Ask AI with only a paper: answered, and 'already in My reports' (same lab report)", "This paper is already in My reports:" in txt(ha) and f"/reports/{ro}" in ha, txt(ha)[-500:])
r = p1.post(B + "/helper", data={"q": "What is this?", "data": "on"}, files={"file": ("y.jpg", JPG("sid2x", 1), "image/jpeg")})
check("Ask AI with a non-medical photo: nothing saved", "Saved in My reports" not in txt(r.text))
before = len(requests.get(B + "/fake/reports").json())
r = p1.post(B + "/helper", data={"q": "Is my X-ray normal?", "data": "on"}, files={"file": ("z.jpg", JPG("xray", 5), "image/jpeg")})
tz = txt(r.text)
check("Ask AI: a new paper is saved in My reports with its title and date", "Saved in My reports:" in tz and "X-ray: Chest X-ray · 2 Nov 2026 · Dr. P. Singh" in tz, tz[-600:])
check("... the AI got the photo with the question", any(any(p.get("inline_data") for p in b["contents"][-1]["parts"]) and "attached a photo" in json.dumps(b) for b in requests.get(B + "/fake/gemini").json()[-3:]))
check("... one new report", len(requests.get(B + "/fake/reports").json()) == before + 1)

# ---- the clinic's own prescription is in My reports ----------------------------------------------------------------
RX = {"complaint": "Fever", "diagnosis": "Viral fever", "m0_name": "Paracetamol 650 mg", "m0_dose": "1 tablet", "m0_days": "3", "m0_morning": "1", "m0_night": "1"}
o1.post(B + "/notes/1/write", data=RX, allow_redirects=False)
lst = p1.get(B + "/reports").text
check("clinic prescription in My reports: 'Prescription: Viral fever', From the clinic", "Prescription: Viral fever" in txt(lst) and "From the clinic" in txt(lst) and 'href="/notes/1"' in lst, txt(lst)[:500])
rxr = next((x for x in requests.get(B + "/fake/reports").json() if x.get("rx_booking") == 1), {})
r = p1.get(B + f"/reports/{rxr.get('id', 0)}", allow_redirects=False)
check("... its report page opens the prescription itself", "/notes/1" in r.headers.get("Location", ""))
check("... not shown twice to the doctors (not shared)", rxr.get("shared") is False)
o1.post(B + "/notes/1/write", data=dict(RX, diagnosis="Viral fever with sore throat"), allow_redirects=False)
check("... follows the doctor's change, still one", sum(1 for x in requests.get(B + "/fake/reports").json() if x.get("rx_booking") == 1) == 1
      and "Prescription: Viral fever with sore throat" in txt(p1.get(B + "/reports").text))
r = p1.get(B + "/notes", allow_redirects=False)
check("patient's old 'Doctor's prescription' list → My reports (no duplicate list)", "/reports" in r.headers.get("Location", ""))
check("owners still have their list of prescriptions", "RX-000001" in txt(o1.get(B + "/notes").text))
v = p1.get(B + "/notes/1").text
check("the prescription page: no 'What does my prescription mean?', no timetable, no Save PDF (duplicates)",
      "What does my prescription mean" not in v and 'id="rxtt"' not in v and 'id="rxsave"' not in v and 'id="rxpdf"' in v)

# ---- Hindi ---------------------------------------------------------------------------------------------------------
H = json.loads(A.hi_json())
import ak_home as HM
miss = [e for e, _ in PP.HI_PAIRS if HM._hash(e) not in H]
check("Hindi: every new line has Hindi", not miss, miss[:5])

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
