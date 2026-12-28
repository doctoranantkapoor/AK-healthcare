"""My health checks (owner said yes 2026-12-28; ak_chkhist.py, migration 20261228090000_health_check_history).
- The Smart health check saves its result when "Save this check" is ticked (on by default); unticked, nothing is kept.
- /check/history lists them; /check/history/<id> shows the whole check with Print, Share and an in-page delete step.
- Only the patient sees their own checks; a family member's check keeps the name for the patient, never for the AI.
- The Report for my doctor lists the patient's own checks; /export and Delete my account include them.
Run with "NEWF=1"."""
import html, json, os, re, subprocess, sys, requests
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app as A, ak_home as H, ak_chkhist as C
B = "http://localhost:" + os.environ.get("PORT", "5056"); ok = fail = 0
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)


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
prompt = lambda: " ".join(p.get("text", "") for p in json.loads(G(p1, "/fake/gemini-last").text)["contents"][-1]["parts"])
FORM = {"who": "me", "symptom": "headache since morning", "age": "46", "sex": "Male", "dur": "Since today", "sev": "moderate",
        "extra": ["fever", "cough"], "cond": "BP", "save": "1"}
ids = lambda t: re.findall(r'href="/check/history/(\d+)"', t)

# ---------------------------------------------------------------- the box on the check
t = G(p1, "/check").text
check("the check has a Save box, ticked at first", re.search(r'name="save" value="1"[^>]*checked><span>Save this check in My health checks \(only you can see it\)', t), t[t.find('name="save"') - 20:][:200])
check("no My health checks link before anything is saved", 'id="hclink"' not in t)
check("the note says the app keeps the result only when Save is ticked",
      "The app keeps the result only when Save is ticked, and only you can see it." in t and "They are not saved." not in t)

r = P(p1, "/check", dict(FORM, save=""))
check("unticked: no line about saving, nothing kept", r.status_code == 200 and 'id="hcsaved"' not in r.text and not ids(G(p1, "/check/history").text))
check("unticked: the box stays unticked after the check", re.search(r'name="save" value="1" style="width:auto"><span>', r.text))

r = P(p1, "/check", FORM)
check("ticked: the result says it is saved, with a link to it", "✓ <span>Saved. Only you can see it.</span>" in r.text and "Open it in My health checks" in r.text)
first = (ids(r.text) or [None])[0]
check("ticked: the link opens this check", first and f'href="/check/history/{first}"' in r.text)
check("after saving, the check page links to My health checks", 'id="hclink"' in r.text and 'href="/check/history"' in r.text)
src = open(os.path.join(ROOT, "ak_app.py")).read()
check("what is saved is the filtered result (after the no-blame filter)",
      src.find("rest = ak_ai.safe_text(rest") < src.find("saved = ak_chkhist.save(") and "result=rest)" in src)

# ---------------------------------------------------------------- the list
L = G(p1, "/check/history").text
check("the list has a title and says only you can see them", "<h1>My health checks</h1>" in L and "Only you can see them." in L)
check("the list shows the problem, the time, who it was for and the urgency chip",
      "<b>headache since morning</b>" in L and "· <span>Me</span>" in L and 'class="chip warn hc-mini">See a doctor this week</span>' in L)
check("a button for a new check", 'href="/check">+ New health check</a>' in L)
check("the list goes back to Something wrong?", 'href="/health/unwell">← <span>Something wrong?</span>' in L, re.findall(r'class="link back"[^>]*>[^<]*<span>[^<]*', L))

# ---------------------------------------------------------------- one check
V = G(p1, f"/check/history/{first}").text
check("the check page: title, time and urgency", "<h1>Health check</h1>" in V and 'class="chip warn"' in V)
check("the check page: the answers", all(x in V for x in ("<b>headache since morning</b>", "<small>For</small><b><span>Me</span></b>", "<small>Age</small><b>46</b>",
                                                      "<span>Male</span>", "<span>Since today</span>", "<span>Medium</span>", '<span class="chip">Fever</span>',
                                                      '<span class="chip">Cough</span>', "Existing conditions", "<p>BP</p>")))
check("the check page: the result as it was shown, with the AI note", "<h3>Result</h3>" in V and "Rest and drink water." in V and A.ak_ai.AI_NOTE in V
      and "It is not a diagnosis. In an emergency call 108." in V)
check("the check page: who to see next", 'href="/telehealth?doc=anil"' in V)
check("the check page: Print and Share", 'onclick="print()">🖨️ Print</button>' in V and 'id="hcshare">📤 Share</button>' in V)
check("the check page: delete is an in-page step, not a browser pop-up",
      'id="hcdel"' in V and "Yes, delete this check" in V and "No, keep it" in V and "confirm(" not in V.split('id="hcdel"')[1].split("</details>")[0])
check("the check page goes back to My health checks", 'href="/check/history">← <span>My health checks</span>' in V)
sh = json.loads(re.search(r'id="hctext">(.*?)</script>', V, re.S).group(1))
check("Share text: the whole check", all(x in sh for x in ("Health check · AK Healthcare", "For: Me", "Age: 46 · Sex: Male", "Problem: headache since morning",
                                                         "For how long: Since today · How bad: Medium", "Other symptoms: Fever, Cough",
                                                         "Existing conditions: BP", "Result: See a doctor this week", "Rest and drink water.")), sh)
check("Share text: says it is not a diagnosis, and the emergency number", "It is not a diagnosis and not a doctor's advice. In an emergency call 108." in sh and "**" not in sh)
check("Share uses the phone's share sheet, else WhatsApp", "navigator.share" in V and "wa.me/?text=" in V)
check("print hides the header, tabs and buttons", "body:has(.hcp) header.bar" in A.css_all() and "body:has(.hcp) .noprint" in A.css_all())

# ---------------------------------------------------------------- family member, someone else, emergency, teeth
baby = (date.today() - timedelta(days=150)).isoformat()
P(p1, "/family/add", {"name": "Baby Riya", "relation": "child", "birth_date": baby, "sex": "female"})
t = G(p1, "/check").text
bid = dict((m.group(2), m.group(1)) for m in re.finditer(r'<option value="(\d+)"[^>]*>([^<]+)</option>', t)).get("Baby Riya (Child)")
r = P(p1, "/check", dict(FORM, who=bid, symptom="EMERG not feeding", age="0", sex="Female", extra=[], cond=""))
check("a family member: the AI never gets the name", "Baby Riya" not in prompt() and "child" in prompt())
babyid = ids(r.text)[0]
L = G(p1, "/check/history").text
check("a family member: the list shows the name, the relation in its own words", "Baby Riya (<span>Child</span>)" in L)
V = G(p1, f"/check/history/{babyid}").text
check("an emergency check: Call 108 at the top of the saved check, and a red chip",
      V.find("If this is happening now, call 108 first.") < V.find("<h3>Result</h3>") and 'href="tel:108"' in V and 'class="chip bad"' in V)
check("an emergency check: the Call 108 card is not printed", '<div class="card noprint" style="border-color:var(--bad)"><b>If this is happening now' in V)
r = P(p1, "/check", dict(FORM, who="else", symptom="tooth pain and swollen gum", age="30", sex="Female", extra=[], cond=""))
tid = ids(r.text)[0]
L = G(p1, "/check/history").text
check("someone else: saved as Someone else", "· <span>Someone else</span>" in L)
V = G(p1, f"/check/history/{tid}").text
check("a teeth check points to Dr. Siddharth on the saved check too", 'href="/telehealth?doc=sid"' in V and 'href="/teeth"' in V)
order = ids(G(p1, "/check/history").text)
check("newest first", order[:3] == [tid, babyid, first], order)

# ---------------------------------------------------------------- only the patient
P(p2, "/ai-agree", {"ok": "on", "next": "/check"})
L2 = G(p2, "/check/history").text
check("another patient: an empty list with a short how-to", "No saved health checks yet." in L2 and not ids(L2))
r = p2.get(B + f"/check/history/{first}", allow_redirects=False)
check("another patient can't open my check", r.status_code in (302, 303) and r.headers.get("Location", "").startswith("/check/history"))
P(p2, f"/check/history/{first}/delete")
check("another patient can't delete my check", first in ids(G(p1, "/check/history").text))

# ---------------------------------------------------------------- report, export, find, hub
R = G(p1, "/report").text
card = R.split("<h3>Health checks in the app</h3>")[1].split("</div></div>")[0] if "<h3>Health checks in the app</h3>" in R else ""
check("Report for my doctor: my own checks are listed", "headache since morning" in card, R[-1500:])
check("Report for my doctor: not the checks for my child or someone else", "not feeding" not in card and "tooth pain" not in card)
ex = G(p1, "/export").text
check("Download my data includes the health checks", '"health_checks"' in ex and "headache since morning" in ex)
u = G(p1, "/health/unwell").text
check("Something wrong? has a My health checks row after the Smart health check",
      0 < u.find('href="/check"') < u.find('href="/check/history"') and "Checks you saved, to read again or show a doctor" in u)
f = G(p1, "/find").text
check("Find anything lists My health checks", 'href="/check/history"' in f)
check("Find anything: 'history' and 'इतिहास' find it", "history" in __import__("ak_find").KEYS.get("/check/history", "") and "इतिहास" in __import__("ak_find").KEYS["/check/history"])
dl = G(p1, "/account/delete").text
check("Delete my account says health checks are deleted", "health checks, mood checks and vaccines" in dl)
pv = G(p1, "/privacy").text
check("Privacy: saved health checks are private", "Saved health checks are private." in pv)

# ---------------------------------------------------------------- delete
r = P(p1, f"/check/history/{tid}/delete")
check("delete goes back to the list", r.status_code in (302, 303) and r.headers.get("Location", "").startswith("/check/history"))
check("deleted: gone from the list", tid not in ids(G(p1, "/check/history").text) and first in ids(G(p1, "/check/history").text))
check("a deleted check can't be opened", p1.get(B + f"/check/history/{tid}", allow_redirects=False).status_code in (302, 303))
check("the not-saved line names the reason", "This check was not saved." in C.saved_line("You can keep up to 300 of these.")
      and "You can keep up to 300 of these." in C.saved_line("You can keep up to 300 of these."))

# ---------------------------------------------------------------- the database rules (migration file)
sql = open(os.path.join(ROOT, "supabase/migrations/20261228090000_health_check_history.sql")).read()
check("SQL: private table, own rows only", "enable row level security" in sql and "using (user_id = (select auth.uid()))" in sql and "revoke all on public.health_checks from anon, authenticated" in sql)
check("SQL: no update, the owner and time can't be sent", "grant select, delete on public.health_checks to authenticated" in sql and "update" not in sql.split("grant insert")[1].split(";")[0]
      and "user_id" not in sql.split("grant insert (")[1].split(")")[0] and "created_at" not in sql.split("grant insert (")[1].split(")")[0])
check("SQL: at most 300", "per_user_limit('300')" in sql)
check("SQL: Delete my account removes them", "delete from public.health_checks where user_id = uid;" in sql)

# ---------------------------------------------------------------- Hindi
d = json.loads(A.hi_json())
miss = [en for en, _ in C.HI_PAIRS if H._hash(en) not in d]
check("Hindi: every new line has Hindi", not miss, miss)
check("Hindi: the hub row and the link", all(H._hash(x) in d for x in ("My health checks", "Checks you saved, to read again or show a doctor", "📋 My health checks")))
r = subprocess.run(["node", os.path.join(HERE, "chkhist_pw.js")], capture_output=True, text=True, timeout=180,
                   env=dict(os.environ, HID=first, BABY=babyid))
for line in r.stdout.splitlines():
    if line.startswith(("OK ", "NO ")):
        check("browser: " + line[3:], line.startswith("OK "), line)
if r.returncode or not r.stdout.strip():
    check("browser test ran", False, r.stderr[-800:])
print(f"\n{ok} passed, {fail} failed")
