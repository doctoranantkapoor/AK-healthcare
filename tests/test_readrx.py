"""Owner 2026-12-27: a report or prescription the patient sends is explained line by line: each medicine as written, what
kind of medicine it is, where to get it, the tests, the advice and the short forms, without touching the doctor's work.
The fake AI slips in "You can also take vitamin C" and "You can stop Azithromycin": both must be replaced.
Run with NEWF=1 (report 1 = Test Patient's; booking 3 = Test Patient's clinic visit with Dr. Anil)."""
import html, json, os, re, subprocess, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_readrx as RR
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


def txt(t):
    m = t[t.find("<main"):t.find("</main>")]
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m)))


p1, p2, o1 = s("tok-p1"), s("tok-p2"), s("tok-o1")
G = lambda x, u, **k: x.get(B + u, **k)
P = lambda x, u, d=None: x.post(B + u, data=d or {}, allow_redirects=False)

# report 1 has no photo or file: nothing to read, so no AI call and no button
v = G(p1, "/reports/1").text
check("report without a file: no Explain button (nothing to read)", "/reports/1/read" not in v and "Ask AI a question about it" in v)
g = G(p1, "/reports/1/read").text
check("report without a file: says to add a photo, never guesses", RR.NO_FILE in g and "🔎 Explain every line</button>" not in g)
check("report without a file: even a POST makes no AI call", "Medicines on it" not in txt(requests.post(B + "/reports/1/read", cookies={"who": "tok-p1", "at": "x"}).text))

# a photo of a prescription
PNG = __import__("base64").b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
r = p1.post(B + "/reports/add", data={"patient_name": "Test Patient", "title": "Prescription from Dr. Gupta", "kind": "prescription",
                                      "report_date": "2026-12-20"}, files={"file": ("rx.png", PNG, "image/png")}, allow_redirects=False)
rid = int(r.headers.get("Location", "/0").rsplit("/", 1)[-1] or 0)
check("a prescription photo is saved", rid > 2, (r.status_code, r.headers.get("Location")))
v = G(p1, f"/reports/{rid}").text
check("report page: 🔎 Explain every line first, Ask AI a question second", f'href="/reports/{rid}/read">🔎 Explain every line</a>' in v
      and "Ask AI a question about it" in v and v.find(f"/reports/{rid}/read") < v.find(f"/helper?report={rid}"))
g = G(p1, f"/reports/{rid}/read").text
check("reader page: one button, nothing read yet", "🔎 Explain every line</button>" in g and "Prescription from Dr. Gupta" in g and "Medicines on it" not in g)
check("reader page: says it changes nothing the doctor wrote", "It does not change anything your doctor wrote." in g)
check("reader page: a way back to the report", f'href="/reports/{rid}">← Back to the report' in g)
check("someone else's report: not found", G(p2, f"/reports/{rid}/read", allow_redirects=False).status_code in (302, 303))

r = requests.post(B + "/fake/run", json={})
t = txt(requests.post(B + f"/reports/{rid}/read", cookies={"who": "tok-p1", "at": "x"}).text)
seen = requests.get(B + "/fake/gemini-last").json()
sysx = seen.get("systemInstruction", {}).get("parts", [{}])[0].get("text", "")
check("AI: told to explain only what is written and never add or change a medicine", sysx.startswith("REPORT READER") and "never add one" in sysx
      and "Never suggest stopping" in sysx and "MEDICINE SAFETY RULE" in sysx and "EXCEPTION FOR THIS TASK ONLY" in sysx)
check("AI: the photo itself is sent", any(p.get("inline_data", {}).get("data") == __import__("base64").b64encode(PNG).decode() for p in seen["contents"][-1]["parts"]))
check("summary: what the paper is", "This is a prescription from Dr. Anil Kapoor dated 20 Nov 2026." in t)
check("filter: the added vitamin is removed", "vitamin" not in t.lower(), t[:400])
check("each medicine as written", "Paracetamol 650 mg As written: 1 tablet three times a day after food for 3 days" in t
      and "Azithromycin 500 mg As written: 1 tablet once a day for 3 days" in t)
check("what kind of medicine it is", "What it is: A medicine for fever and body pain." in t and "What it is: An antibiotic, a medicine against germs." in t)
check("filter: 'You can stop Azithromycin' is removed", "stop Azithromycin" not in t and "Only your doctor can say which medicine is right for you." in t)
check("hard to read: says so, no guess", "Tab Xyzol ⚠️ Hard to read. Ask the clinic or the chemist." in t)
check("every other line with its meaning", "CBC A blood test that counts your blood cells." in t and "Review after 1 week Come back to the doctor after one week." in t)
check("short forms", "TDS : Three times a day." in t and "OD : Once a day." in t)
check("AI: the strongest model first, with room to think and to answer", requests.get(B + "/fake/read-models").json()[-1] == "gemini-pro-latest"
      and seen["generationConfig"]["maxOutputTokens"] >= 16000 and seen["generationConfig"]["thinkingConfig"]["thinkingBudget"] >= 4096)
check("AI: told Indian dose patterns (1-0-1, SOS) and to list only places written on the paper", "1-0-1" in sysx and "SOS (only when needed)" in sysx
      and "list only places printed or written on this paper" in sysx and "never tell the patient to go anywhere that is not on the paper" in sysx)
check("what to do: the paper's steps in order", "What to do Take Paracetamol 650 mg, 1 tablet three times a day after food, for 3 days. Get the CBC blood test done at Shree Pathology. Come back after 1 week." in t, t[:900])
check("what to do: a step that adds a supplement is dropped", "vitamin" not in t.lower())
check("where to get the medicines: the medical store written on the paper, call once to check", "Where to get these medicines Gupta Medical Store Main Road, Palia Kalan "
      + RR.STORE_LINE in t and "Ask for the same name and strength as written." in t and "Check the expiry date and keep the bill." in t, t[:1500])
h = requests.post(B + f"/reports/{rid}/read", cookies={"who": "tok-p1", "at": "x"}).text
check("the store: Call with its number from the paper, Map with its address from the paper", 'href="tel:05871234567"' in h
      and "maps/search/?api=1&amp;query=Gupta%20Medical%20Store%2C%20Main%20Road%2C%20Palia%20Kalan" in h)
check("no other shop or company: no 'Find a medicine shop near me', no 'any medical store'", "/shops" not in h and "Find a medicine shop" not in h and "any licensed medical store" not in h)
check("places written on the paper: the lab with its map and why", "Places written on your paper Shree Pathology Station Road, Palia Kalan Why: Get the CBC blood test done." in t
      and "query=Shree%20Pathology" in h and RR.ONLY_PAPER in t, t[:2000])
check("a place without a written address gets no map (a name alone could be anywhere)", "City Hospital" in t and "query=City%20Hospital" not in h)
check("the doctors' personal numbers printed on a pad are never shown", "94152" not in h and "9415232231" not in h and "32231" not in h)
check("the wait line while the AI reads (shown on tap)", 'id="rrwait" hidden>' + RR.WAIT in G(p1, f"/reports/{rid}/read").text)
# a cut-off answer from the strong model: the next model is tried
r = p1.post(B + "/reports/add", data={"patient_name": "Test Patient", "title": "Long prescription", "kind": "prescription", "notes": "CUTOFF",
                                      "report_date": "2026-12-20"}, files={"file": ("rx.png", PNG, "image/png")}, allow_redirects=False)
rid2 = int(r.headers.get("Location", "/0").rsplit("/", 1)[-1] or 0)
n0 = len(requests.get(B + "/fake/read-models").json())
t2 = txt(requests.post(B + f"/reports/{rid2}/read", cookies={"who": "tok-p1", "at": "x"}).text)
used = requests.get(B + "/fake/read-models").json()[n0:]
check("a cut-off answer: the next model reads it, the patient sees a full answer", used[:1] == ["gemini-pro-latest"] and len(used) >= 2
      and "Paracetamol 650 mg" in t2, (used, t2[:300]))
check("questions for the doctor kept", "How long should I take these medicines?" in t)
check("the doctor decides: do not stop, change or add", "Do not stop, change or add any medicine because of this page." in t
      and "If the paper and this page are different, follow the paper and ask the clinic." in t)
check("worse, rash, swelling, breathing → clinic; emergency 108", "call the clinic now. In an emergency call 108." in t)
check("photo note: the AI can misread handwriting", "can misread handwriting" in t)
check("AI note under the answer", "General information, not a doctor's advice." in t)

# the clinic's own prescription: names and doses as the doctor wrote them, the AI only says what each is
P(o1, "/notes/3/write", {"diagnosis": "Viral fever", "m0_name": "Paracetamol 650 mg", "m0_dose": "1 tablet", "m0_morning": "1", "m0_night": "1", "m0_days": "3"})
v = G(p1, "/notes/3").text
check("prescription page: 🔎 What does my prescription mean?", 'href="/notes/3/read">🔎 What does my prescription mean?</a>' in v)
check("only the patient gets the button", "/notes/3/read" not in G(o1, "/notes/3").text)
t = txt(requests.post(B + "/notes/3/read", cookies={"who": "tok-p1", "at": "x"}).text)
seen = requests.get(B + "/fake/gemini-last").json()
check("clinic prescription: the whole prescription text goes to the AI", "Paracetamol 650 mg" in json.dumps(seen["contents"][-1]["parts"]) and "Viral fever" in json.dumps(seen["contents"][-1]["parts"]))
check("clinic prescription: medicines and doses exactly as the doctor wrote them", "Paracetamol 650 mg As written: 1 tablet · Morning · Night · 3 days" in t, t[:500])
check("clinic prescription: no medicine the doctor did not write", "Azithromycin" not in t and "Xyzol" not in t)
check("clinic prescription: no 'misread handwriting' note (it is typed)", "misread handwriting" not in t)
check("clinic prescription: the place is Kapoor Clinic with its map (from the app, not the AI)", "Places written on your paper Kapoor Clinic" in t
      and "Gupta Medical Store" not in t and "Shree Pathology" not in t, t[:1500])
check("clinic prescription: no store on it, so ask the clinic", RR.NO_STORE in t)
check("clinic prescription: what to do comes from the prescription itself", "What to do Paracetamol 650 mg: 1 tablet · Morning · Night · 3 days." in t, t[:900])
check("someone else can't open it", G(o1, "/notes/3/read", allow_redirects=False).status_code in (302, 303))

# the filter on its own
c = RR.clean({"medicines": [{"name": "Metformin 500 mg", "how": "Double the dose if sugar is high", "what": "A sugar medicine. Also take Crocin for pain."}],
              "ask": ["Should I add Dolo 650?", "When do I come back?"]})
check("filter: 'double the dose' becomes 'Take it exactly as written'", c["medicines"][0]["how"] == RR.AS_WRITTEN, c)
check("filter: another medicine in 'what it is' is removed", "Crocin" not in c["medicines"][0]["what"] and "A sugar medicine." in c["medicines"][0]["what"], c)
check("filter: a question that brings in another medicine is dropped", c["ask"] == ["When do I come back?"], c["ask"])

# Hindi: every fixed line has Hindi
out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180,
                     env=dict(os.environ, HI_PAGES=json.dumps([[f"/reports/{rid}/read", "tok-p1"], ["/reports/1/read", "tok-p1"], ["/notes/3", "tok-p1"]])))
left = {ln.split(" ", 1)[0]: json.loads(ln.split(" ", 1)[1]) for ln in out.stdout.strip().splitlines() if " [" in ln}
check("Hindi: the reader page and the prescription's new button have Hindi", left and all(not [x for x in v if not re.search(r"Full blood count|Prescription from Dr\. Gupta|Opp\. Kamal|Chandni|Siddharth|Physician|Surgeon|M\.D\.S|Not Verified|SMS|Viral fever|Paracetamol|Kapoor|Dr\.|U\.P\.M\.C|M\.B\.B\.S|M\.D|B\.D\.S|Consulting|Dental|Permitted|Test Patient|AK Healthcare|Google Maps", x)] for v in left.values()), left or out.stderr[-500:])
hj = requests.get(B + "/i18n/hi.json").text
check("Hindi: the AI answer's fixed cards have Hindi", "ये दवाएँ कहाँ मिलेंगी" in hj and "आपकी दवाएँ आपके डॉक्टर तय करते हैं" in hj
      and "एक बार फ़ोन करके पक्का कर लें" in hj and "आपके पर्चे पर लिखी जगहें" in hj and "क्या करना है" in hj)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
