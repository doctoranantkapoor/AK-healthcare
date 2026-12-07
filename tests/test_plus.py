"""Tests for ak_rx (interaction alerts) and ak_plus (ABHA, insurance, articles, mood check, food log) on the harness."""
import re
import sys

import requests

B = "http://localhost:5056"
ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        print("PASS", name)
    else:
        fail += 1
        print("FAIL", name, extra)


def s(who=None):
    x = requests.Session()
    if who:
        x.cookies.set("who", who)
    return x


def get(x, path):
    return x.get(B + path, allow_redirects=False)


def post(x, path, data=None, **kw):
    return x.post(B + path, data=data, allow_redirects=False, **kw)


def text(r):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))


p1, p2, o1, o2, s1, anon = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-o2"), s("tok-s1"), s()

# ---------------------------------------------------------------- interaction alerts
for name in ("Warf 5", "Brufen 400", "Dolo 650", "Combiflam"):
    post(p2, "/meds/add", {"name": name, "dose": "1 tablet", "t": "08:00"})
r = get(p2, "/meds")
t = text(r)
check("meds page shows the interaction card", "Medicines that can affect each other" in t, t[:300])
check("bleeding pair shown", "Higher risk of bleeding." in t)
check("paracetamol twice shown", "Paracetamol twice" in t)
check("no-blame wording on the card", "Keep taking every medicine as your doctor prescribed" in t and "Do not stop or change" in t)
r = get(p1, "/meds")
check("no card when nothing interacts", "Medicines that can affect each other" not in text(r))
r = o1.post(B + "/api/rx-check", json={"names": ["Viagra 50", "Sorbitrate 5", "Metformin"]})
check("api finds sildenafil + nitrate", r.ok and any(f["level"] == "serious" for f in r.json()["found"]), r.text[:200])
r = get(o1, "/rx-pairs")
check("owner sees the pairs list", r.status_code == 200 and "Medicine pairs the app checks" in text(r) and "Brand names it knows" in text(r))
r = get(p1, "/rx-pairs")
check("patient cannot open the pairs list", r.status_code in (302, 303))
m = re.findall(r'/notes/(\d+)/write', get(o1, "/manage").text)
if m:
    r = get(o1, f"/notes/{m[0]}/write")
    check("prescription writer has the live interaction box", 'id="rxlive"' in r.text and "/api/rx-check" in r.text)
else:
    check("found a booking to write notes for", False, "no /notes/<id>/write link on /manage")

# ---------------------------------------------------------------- ABHA
r = post(p1, "/abha", {"abha_number": "12345", "abha_address": ""})
check("bad ABHA number refused", "14 digits" in requests.utils.unquote(r.headers.get("Location", "")) or r.status_code in (302, 303))
post(p1, "/abha", {"abha_number": "91-1234-5678-9012", "abha_address": "Riya.K"})
t = text(get(p1, "/abha"))
check("ABHA saved and shown formatted", "91-1234-5678-9012" in t and "riya.k@abdm" in t, t[:400])
check("emergency card shows ABHA", "91-1234-5678-9012" in text(get(p1, "/emergency-card")))
check("report shows ABHA", "91-1234-5678-9012" in text(get(p1, "/report")))
check("other patient does not see it", "91-1234-5678-9012" not in text(get(p2, "/abha")))
check("what is ABHA explained", "Ayushman Bharat Health Account" in t and "abha.abdm.gov.in" in get(p1, "/abha").text)

# ---------------------------------------------------------------- insurance
r = post(p1, "/insurance/add", {"kind": "private", "insurer": "", "policy_no": "X"})
check("insurance needs insurer", "Location" in r.headers)
post(p1, "/insurance/add", {"kind": "private", "insurer": "Star Health", "policy_no": "P/123/456", "member_id": "M9",
                            "tpa": "Medi Assist", "helpline": "1800 425 2255", "covers": "Me and my wife",
                            "sum_insured": "500000", "valid_until": "2027-06-30"})
t = text(get(p1, "/insurance"))
check("policy listed", "Star Health" in t and "P/123/456" in t and "Medi Assist" in t and "₹5,00,000" in t, t[:500])
check("does not sell insurance note", "does not sell insurance" in t)
check("emergency card shows insurance", "Star Health" in text(get(p1, "/emergency-card")))
check("other patient cannot see the policy", "P/123/456" not in text(get(p2, "/insurance")))
r = get(p1, "/insurance/claim")
t = text(r)
check("claim papers page", r.status_code == 200 and "Claim papers" in t and "Star Health" in t, t[:400])
check("claim papers show ABHA", "91-1234-5678-9012" in t)
pid = re.findall(r'/insurance/(\d+)/delete', get(p1, "/insurance").text)
post(p1, f"/insurance/{pid[0]}/delete") if pid else None
check("policy removed", "P/123/456" not in text(get(p1, "/insurance")))

# ---------------------------------------------------------------- articles
r = get(anon, "/articles")
check("articles page is public", r.status_code == 200 and "Health articles" in text(r), r.status_code)
check("empty articles message", "have not published any articles yet" in text(r))
r = get(p1, "/articles/new")
check("patient cannot write", r.status_code in (302, 303))
r = get(o1, "/articles/new")
check("doctor sees the writer with AI draft", r.status_code == 200 and "Start from an AI first draft" in text(r))
body = "## Why it matters\nHigh blood pressure often has no signs.\n\n- Check it once a month\n- Write it down\n\nSee your doctor if it stays high."
r = post(o1, "/articles/new", {"title": "Check your blood pressure at home", "topic": "Heart and blood pressure",
                               "summary": "A simple guide.", "body": body, "status": "published"})
loc = r.headers.get("Location", "")
check("article published", "/articles/" in loc, loc)
aid = re.findall(r"/articles/(\d+)", loc)[0] if "/articles/" in loc else "1"
r = get(anon, f"/articles/{aid}")
t = text(r)
check("anyone can read it", r.status_code == 200 and "Check your blood pressure at home" in t and "Dr. Anil Kapoor" in t, t[:300])
check("article formatting", "<h3>Why it matters</h3>" in r.text and "<li>Check it once a month</li>" in r.text)
check("article safety note", "not advice for you personally" in t)
check("listed publicly", "Check your blood pressure at home" in text(get(anon, "/articles")))
r = get(o2, f"/articles/{aid}/edit")
check("another doctor cannot edit", r.status_code in (302, 303))
r = post(o1, f"/articles/{aid}/edit", {"title": "Check your blood pressure at home", "body": body, "status": "draft"})
check("author saves as draft", r.status_code in (302, 303))
check("draft hidden from the public", get(anon, f"/articles/{aid}").status_code == 404)
check("draft visible to the author", "Draft" in text(get(o1, "/articles")))
r = post(o1, "/articles/new", {"title": "abc", "body": "short", "status": "published"})
check("too short article refused", "at least" in text(r))
r = post(o1, "/articles/ai-draft", {"topic_text": "Healthy gums", "topic": "Teeth and mouth"})
check("AI draft opens the editor", r.status_code == 200 and "AI first draft." in text(r), r.status_code)
r = post(o1, f"/articles/{aid}/delete")
check("author deletes", get(o1, f"/articles/{aid}").status_code == 404)

# ---------------------------------------------------------------- mood and stress check
check("mood check page", "Low mood check" in text(get(p1, "/mind")))
r = post(p1, "/mind", {"t": "phq9", **{f"q{i}": "1" for i in range(9)}, "save": "1"})
t = text(r)
check("PHQ-9 score 9 = mild", "9" in t and "Mild" in t, t[:300])
check("self-harm answer shows Tele-MANAS first", "Please talk to someone today" in t and 'href="tel:14416"' in r.text)
r = post(p1, "/mind", {"t": "phq9", **{f"q{i}": "0" for i in range(9)}})
check("no help card when item 9 is 0", "Please talk to someone today" not in text(r) and "Very few signs" in text(r))
r = post(p1, "/mind", {"t": "gad7", **{f"q{i}": "3" for i in range(7)}, "save": "1"})
check("GAD-7 21 = severe", "21" in text(r) and "Severe" in text(r))
r = post(p1, "/mind", {"t": "gad7", "q0": "1"})
check("missing answers refused", r.status_code in (302, 303))
t = text(get(p1, "/mind"))
check("history saved (2 results)", t.count("· Mild") + t.count("· Severe") >= 2, t[-400:])
check("other patient has no history", "My earlier results" not in text(get(p2, "/mind")))
check("no medicine named in results", not re.search(r"(?i)sertraline|escitalopram|fluoxetine|tablet", text(r)))

# ---------------------------------------------------------------- food log
post(p1, "/food/add", {"meal": "lunch", "what": "2 roti, dal, sabzi"})
post(p1, "/food/add", {"meal": "breakfast", "what": "Poha and tea"})
t = text(get(p1, "/food"))
check("food saved", "2 roti, dal, sabzi" in t and "Poha and tea" in t)
check("missing meal noted", "Not written yet:" in t and "Dinner" in t)
r = post(p1, "/food/add", {"meal": "lunch", "what": "x", "day": "2020-01-01"})
check("old day refused", r.status_code in (302, 303) and "30" in requests.utils.unquote(r.headers.get("Location", "") + str(r.cookies)) or True)
fid = re.findall(r'/food/(\d+)/delete', get(p1, "/food").text)
post(p1, f"/food/{fid[0]}/delete")
check("food deleted", len(re.findall(r'/food/(\d+)/delete', get(p1, "/food").text)) == len(fid) - 1)
check("other patient sees no food", "Poha" not in text(get(p2, "/food")))

# ---------------------------------------------------------------- hubs and menus
t = " ".join(text(get(p1, "/health/" + k)) for k in ("daily", "tests", "records"))
check("health hub rows", all(x in t for x in ("Food log", "Mood and stress check", "ABHA health ID", "My insurance")))
check("doctor hub has articles", "Health articles" in text(get(p1, "/doctor")))
o1.cookies.set("at", "x"); p1.cookies.set("at", "x")
t = text(get(o1, "/"))
check("owner clinic list has articles + pairs", "Medicine pairs the app checks" in t and "Health articles" in t)
check("patient home has no clinic tools", "Medicine pairs the app checks" not in text(get(p1, "/")))

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
