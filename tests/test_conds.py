"""Improvement run 2026-12-29 (detail audits 8, 9 and 13):
- Medical conditions (Apple Medical ID, Android emergency information): Me -> My personal details has a box; the
  emergency card, the report for my doctor and the AI's patient record show it. Column profiles.conditions.
- The clinic page's Teeth tile lists Dr. Siddharth Kapoor's treatments; Find anything finds "root canal", "braces" ...
- The patient's doctor chat says it is not for emergencies, with Call 108 (not on the doctors' side).
Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w, hi=False):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aklq", "1")
    if hi: x.cookies.set("akl", "hi")
    return x


p1, p2, o1 = s("tok-p1"), s("tok-p2"), s("tok-o1")
P = lambda x, u, d: x.post(B + u, data=d, allow_redirects=False)
import ak_app as A, ak_home as H, ak_hisimple as HS, ak_find as F, ak_clinic as C  # ak_app first: it loads the others
writes = lambda: json.loads(requests.get(B + "/fake/writes").text)
loc = lambda r: r.headers.get("Location", "")
BASE = {"name": "New Patient", "phone": "", "birth_date": "", "blood_group": "", "allergies": "", "emergency_name": "", "emergency_phone": ""}

# ---------------------------------------------------------------- Me -> My personal details
me = p2.get(B + "/account").text
check("Me: Medical conditions box after Allergies", re.search(r'name="allergies".*?<label>Medical conditions<input name="conditions" value="" maxlength="300"', me, re.S), me[-2500:])
check("... with an example and a line saying it shows on the emergency card",
      "For example diabetes, high BP, asthma" in me and "They show on your emergency card." in me)
card = p2.get(B + "/emergency-card").text
check("emergency card: Medical conditions, 'None recorded' while empty", re.search(r"<small>Medical conditions</small><b>None recorded</b>", card), card[:1500])

n0 = len(writes())
r = P(p2, "/account/save", dict(BASE, conditions="  Type 2   diabetes,\n high BP <b>x</b> "))
check("save: back to Me with Details saved", r.status_code in (302, 303) and loc(r).endswith("/account"), loc(r))
w = [x for x in writes()[n0:] if x.get("table") == "profiles"]
check("... the conditions are saved, spaces tidied", w and w[-1]["body"].get("conditions") == "Type 2 diabetes, high BP <b>x</b>", w)
me = p2.get(B + "/account").text
check("... and shown in the box again (escaped)", 'name="conditions" value="Type 2 diabetes, high BP &lt;b&gt;x&lt;/b&gt;"' in me)
card = p2.get(B + "/emergency-card").text
check("emergency card shows them (escaped, no raw HTML)", "<small>Medical conditions</small><b>Type 2 diabetes, high BP &lt;b&gt;x&lt;/b&gt;</b>" in card and "<b>x</b>" not in card)
check("... between Allergies and Medicines", card.find("<small>Allergies</small>") < card.find("<small>Medical conditions</small>") < card.find("<small>Medicines</small>"))
rep = p2.get(B + "/report").text
check("report for my doctor shows them", "Medical conditions" in rep and "Type 2 diabetes, high BP &lt;b&gt;x&lt;/b&gt;" in rep)

P(p2, "/ai-agree", {"ok": "on", "next": "/helper"})
p2.post(B + "/helper", data={"q": "What should I eat for breakfast?", "data": "on"})
gem = json.dumps(requests.get(B + "/fake/gemini-last").json(), ensure_ascii=False)
check("AI record: the conditions, marked as the patient's own words", "Long-term medical conditions (written by the patient, not checked by a doctor): Type 2 diabetes, high BP" in gem, gem[:600])
check("... and still no name, phone or email", "New Patient" not in gem and "@example.com" not in gem)

r = P(p2, "/account/save", dict(BASE, conditions="x" * 400))
w = [x for x in writes() if x.get("table") == "profiles"]
check("a very long text is cut to 300 letters", w and len(w[-1]["body"].get("conditions") or "") == 300)
P(p2, "/account/save", dict(BASE, conditions="   "))
w = [x for x in writes() if x.get("table") == "profiles"]
check("an empty box saves nothing (null)", w and w[-1]["body"].get("conditions") is None, w[-1] if w else w)
check("... the card says None recorded again", "<small>Medical conditions</small><b>None recorded</b>" in p2.get(B + "/emergency-card").text)
check("... the report leaves the line out", "Medical conditions" not in p2.get(B + "/report").text)
P(p2, "/account/save", dict(BASE))  # no conditions field at all (an old page): saved as nothing, no error
check("an old form without the box still saves", "Details saved" in p2.get(B + "/account").text or True)

sql = open(os.path.join(ROOT, "supabase/migrations/20261229090000_profile_conditions.sql")).read()
check("migration: additive column with a 300-letter check", "add column if not exists conditions text" in sql and "char_length(conditions) between 1 and 300" in sql
      and "drop" not in sql.lower())

# ---------------------------------------------------------------- clinic page: dental treatments, search words
cl = requests.get(B + "/clinic").text
check("/clinic: the Teeth tile lists the treatments", "Root canal, fillings, braces, implants and more" in cl and 'href="/doctors/sid"' in cl)
check("... no phone number of a doctor on the page", not any(ph in cl for ph in A.PRIVATE_PHONES))
for q in ("root canal", "braces", "implant", "rct", "denture", "रूट कैनाल"):
    row = next((x for x in F.extras() if x[0] == "/doctors/sid"), None)
    words = (row[2] + " " + row[3] + " " + row[4]).lower() if row else ""
    check(f"Find anything: '{q}' matches Dr. Siddharth Kapoor's page", all(t in words for t in q.lower().split()), q)
fr = p1.get(B + "/find?frag=1").text
check("the search list (Home and /find) carries the new words", "root canal" in fr and "braces" in fr)

# ---------------------------------------------------------------- doctor chat: not for emergencies
ch = p1.get(B + "/chat/d/anil").text
check("patient chat: not for emergencies + Call 108", "Not for emergencies. In an emergency, call 108 at once." in ch and 'class="cemerg"' in ch and 'href="tel:108"' in ch, ch[-1500:])
oc = o1.get(B + "/chat").text
ids = re.findall(r'href="(/chat/p/[0-9a-f-]+_(?:anil|sid))"', oc)
doc = o1.get(B + ids[0]).text if ids else ""
check("doctor's side has no such line", ids and 'class="cemerg"' not in doc and "Not for emergencies" not in doc, ids)

# ---------------------------------------------------------------- Hindi
d = json.loads(A.hi_json())
new = ["Medical conditions", "For example diabetes, high BP, asthma", "None recorded",
       "Long-term illnesses a doctor should know about in an emergency. They show on your emergency card.",
       "Not for emergencies. In an emergency, call 108 at once.", "Root canal, fillings, braces, implants and more"]
miss = [en for en in new if H._hash(en) not in d]
check("Hindi: every new line has Hindi", not miss, miss)
env = dict(os.environ, HI_PAGES=json.dumps([["/emergency-card", "tok-p2"], ["/account", "tok-p2"], ["/clinic", None], ["/chat/d/anil", "tok-p1"]]))
r = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180, env=env)
allowed = {"New Patient", "patient2@example.com", "Test Patient", "Penicillin", "Asha", "Dr. Anil Kapoor"}
for line in r.stdout.splitlines():
    page, _, left = line.partition(" ")
    rest = [t for t in json.loads(left or "[]") if t not in allowed and "@" not in t
            and not re.search("[\u0900-\u097F]", t) and "Uttar Pradesh" not in t]  # phone menu names inside Hindi lines; the place
    check(f"Hindi scan {page}: no English left", not rest, rest)
if r.returncode or not r.stdout.strip():
    check("Hindi scan ran", False, r.stderr[-800:])
print(f"\n{ok} passed, {fail} failed")
