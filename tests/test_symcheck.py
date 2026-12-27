"""Detail audit 10 (improvement run 2026-12-28): the Smart health check and "Tap where it hurts" (ak_symcheck.py).
- "Who is this for?" on the health check (Ada, Symptomate): me, a family member, someone else; the age and sex fill in;
  the AI gets "the person's child" and a baby's age in months, never the name.
- An "Emergency now" result starts with the Call 108 card (NHS 111 online), even when the typed words did not sound urgent.
- Teeth, gum and jaw problems point to Dr. Siddharth Kapoor and the teeth photo check.
- The body map in Hindi: every part, every feeling and every line; the feeling sent to the check is Hindi too.
Run with "NEWF=1"."""
import html, json, os, re, subprocess, sys, requests
from datetime import datetime, timedelta
from urllib.parse import unquote
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app as A, ak_home as H, ak_bodymap, ak_symcheck
B = "http://localhost:" + os.environ.get("PORT", "5056"); ok = fail = 0
HERE = os.path.dirname(os.path.abspath(__file__))
IST = ZoneInfo("Asia/Kolkata")


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, lang=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if lang: x.cookies.set("akl", lang)
    return x


p1, p2 = s("tok-p1"), s("tok-p2")
G = lambda x, u: x.get(B + u)
P = lambda x, u, d=None: x.post(B + u, data=d or {}, allow_redirects=False)
last = lambda: json.loads(G(p1, "/fake/gemini-last").text)
prompt = lambda: " ".join(p.get("text", "") for p in last()["contents"][-1]["parts"])
today = datetime.now(IST).date()
my_age = today.year - 1980 - ((today.month, today.day) < (5, 1))

# ---------------------------------------------------------------- "Who is this for?"
t = G(p1, "/check").text
check("the check asks who it is for", 'name="who" id="ckwho"' in t and "Who is this for?" in t)
check("me first, with my age from my date of birth", f'<option value="me" selected data-age="{my_age}">Me (Test Patient)</option>' in t, re.findall(r'<option value="me"[^>]*>[^<]*', t))
check("the age box starts with my age", f'inputmode="numeric" value="{my_age}"' in t)
check("someone else", '<option value="else" data-age="">Someone else</option>' in t)
check("a link to add a family member that comes back here", 'href="/family?next=/check"' in t)
check("the page fills the age and sex when the choice changes", "getElementById('ckwho')" in t and "data-age" in t)
P(p2, "/ai-agree", {"ok": "on", "next": "/check"})
check("a patient without a date of birth gets an empty age box", 'inputmode="numeric" value=""' in G(p2, "/check").text)
check("sex and how long keep fixed values (Hindi words on screen don't change what is sent)",
      '<option value="Female">Female</option>' in t and '<option value="Since today">Since today</option>' in t)

baby = (today - timedelta(days=150)).isoformat()
r = P(p1, "/family/add", {"name": "Baby Riya", "relation": "child", "birth_date": baby, "sex": "female", "next": "/check"})
check("adding a family member from the check comes back to the check", r.headers.get("Location", "").startswith("/check"), r.headers.get("Location"))
r = P(p1, "/family/add", {"name": "Papa Ram", "relation": "parent", "birth_date": "1950-01-10", "sex": "male"})
t = G(p1, "/check").text
fam = {m.group(2): m.group(1) for m in re.finditer(r'<option value="(\d+)"[^>]*>([^<]+)</option>', t)}
bid, pid = fam.get("Baby Riya (Child)"), fam.get("Papa Ram (Parent)")
check("family members are listed with their relation", bid and pid, fam)
check("a baby's choice carries age 0 and Female", re.search(rf'<option value="{bid}" data-age="0" data-sex="Female">', t or ""), t[t.find("ckwho"):t.find("ckwho") + 600])
check("a parent's choice carries the age and Male", re.search(rf'<option value="{pid}" data-age="\d+" data-sex="Male">', t))

# ---------------------------------------------------------------- what the AI gets
r = P(p1, "/check", {"who": bid, "symptom": "fever since morning", "age": "0", "sex": "Female", "dur": "Since today", "sev": "moderate"})
pr = prompt()
check("the AI hears it is for the person's child", "Who this is for: the person's child" in pr, pr[:300])
check("a baby's age goes in months", re.search(r"Age: \d+ months", pr), pr[:300])
check("the family member's name is never sent", "Baby Riya" not in pr and "Test Patient" not in pr)
P(p1, "/check", {"who": "else", "symptom": "cough", "age": "30"})
check("someone else", "Who this is for: someone else, not the person using the app" in prompt() and "Age: 30" in prompt())
P(p1, "/check", {"who": "me", "symptom": "cough", "age": "46"})
check("me", "Who this is for: the person using the app" in prompt())
r = P(p1, "/check", {"who": "99999", "symptom": "cough", "age": "46"})
check("an unknown family member counts as me, no error", r.status_code == 200 and "Who this is for: the person using the app" in prompt())
r = P(p2, "/check", {"who": bid, "symptom": "cough", "age": "46"})
check("another patient's family member is not used", "child" not in prompt())

# ---------------------------------------------------------------- the result
t = P(p1, "/check", {"who": "me", "symptom": "EMERG feeling very unwell", "age": "46"}).text
check("an emergency result starts with Call 108", 'id="ck108"' in t and t.find('id="ck108"') < t.find("Your result") and 'href="tel:108"' in t[t.find('id="ck108"'):t.find("Your result")])
check("the emergency card's words", "This may be an emergency." in t and "Call 108 now. Do not wait for an appointment or a reply in the app." in t)
check("the urgency chip is red", '<span class="chip bad"' in t and "Emergency now" in t)
t = P(p1, "/check", {"who": "me", "symptom": "EMERG chest pain", "age": "46"}).text
check("typed urgent words: one Call 108 card, not two", "If this is happening now, call 108 first." in t and 'id="ck108"' not in t)
t = P(p1, "/check", {"who": "me", "symptom": "MILD cough", "age": "46"}).text
check("a mild result: green chip, no emergency card", '<span class="chip good"' in t and 'id="ck108"' not in t)
check("a general problem points to Dr. Anil", 'href="/telehealth?doc=anil"' in t and "Video call Dr. Anil Kapoor" in t and 'href="/teeth"' not in t)
t = P(p1, "/check", {"who": "me", "symptom": "tooth pain when chewing", "age": "46"}).text
res = t[t.find("Your result"):t.find("<form")]
check("a tooth problem points to the dentist", all(x in res for x in ('href="/telehealth?doc=sid"', "Video call Dr. Siddharth Kapoor",
                                                                     'href="/visits?service=sid#book"', "Clinic visit with Dr. Siddharth Kapoor", 'href="/teeth"', "Teeth photo check")), res[:600])
check("and not to Dr. Anil", 'href="/telehealth?doc=anil"' not in res)
t = P(p1, "/check", {"who": "me", "symptom": "मसूड़ों से खून", "age": "46"}).text
check("a Hindi teeth problem points to the dentist too", 'href="/telehealth?doc=sid"' in t[t.find("Your result"):t.find("<form")])
check("the result keeps the AI note and the medicine filter", "Your result" in t and "not a doctor's advice" in t)
check("Hindi urgency words colour the chip", 'chip bad' in A.urgency_chip("Urgency: अभी इमरजेंसी\nx")[1]
      and 'chip good' in A.urgency_chip("Urgency: जल्दी नहीं\nx")[1] and 'chip warn' in A.urgency_chip("Urgency: See a doctor today\nx")[1])

# ---------------------------------------------------------------- the body map
t = G(p1, "/bodymap").text
names = sorted(set(re.findall(r'data-n="([^"]+)"', t)))
check("the body map still has every part", len(names) == 77, len(names))
check("the pictures are called Front view and Back view", "<figcaption>Front view</figcaption>" in t and "<figcaption>Back view</figcaption>" in t)
check("English: no Hindi words in the script", "H=null" in t)
hi_t = G(s("tok-p1", "hi"), "/bodymap").text
check("Hindi: the script gets the Hindi words", '"दायाँ घुटना"' in hi_t and '"दाँत दर्द"' in hi_t and "H=null" not in hi_t)
d = json.loads(G(p1, "/i18n/hi.json").text)
miss = [n for n in names if H._hash(n) not in d]
check("Hindi for every part of the body", not miss, miss)
sy = sorted({x for v in ak_bodymap.SYMPTOMS.values() for x in v} | {"Something else"})
miss = [x for x in sy if H._hash(x) not in d]
check("Hindi for every feeling", not miss, miss)
miss = [en for en, _ in ak_symcheck.BODYMAP_UI if H._hash(en) not in d]
check("Hindi for every line of the body map", not miss, miss)
check('"Back view" is the back of the body, not "go back"', d.get(H._hash("Back view")) == "पीछे से" and d.get(H._hash("Front view")) == "आगे से")
check("both sides of the body in Hindi", d.get(H._hash("Left knee")) == "बायाँ घुटना" and d.get(H._hash("Right eye")) == "दाईं आँख"
      and d.get(H._hash("Back of the left knee")) == "बाएँ घुटने का पिछला हिस्सा" and d.get(H._hash("Left side of the chest")) == "सीने की बाईं ओर")
check("Hindi for the urgency words and the new lines", all(H._hash(x) in d for x in ("Emergency now", "See a doctor today", "Not urgent", "This may be an emergency.",
      "Call 108 now. Do not wait for an appointment or a reply in the app.", "Video call Dr. Siddharth Kapoor", "Checking for your child or parent?", "Add them to My family")))
check("no medicine names in the new words", all(A.ak_ai.safe_text(v) == v for v in list(ak_symcheck.SYMPTOMS_HI.values()) + list(ak_symcheck.parts_hi().values())))

# ---------------------------------------------------------------- browser
out = subprocess.run(["node", os.path.join(HERE, "symcheck_pw.js")], capture_output=True, text=True, timeout=180,
                     env=dict(os.environ, PORT=os.environ.get("PORT", "5056"), BID=str(bid)))
lines = [l for l in out.stdout.splitlines() if l[:3] in ("OK ", "NO ")]
for l in lines:
    check("browser: " + l[3:], l.startswith("OK "), l)
check("browser test ran", len(lines) >= 10, out.stdout[-800:] + out.stderr[-800:])
print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
