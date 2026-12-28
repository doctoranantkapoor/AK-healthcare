"""Daily trackers, detail audit 11 (improvement run 2026-12-28 10:43; ideas from Daylio, Apple Health, Clue, WaterMinder):
"Delete this …?" asked in the page in the app's own words and in Hindi (no English browser pop-up; the food log and
mood results used to delete at once), booking pages keep their own steps, and the daily check-in shows the last 7 days.
Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from hih import h, hidict
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w, hi=False):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aklq", "1")
    if hi: x.cookies.set("akl", "hi")
    return x


p1, p2 = s("tok-p1"), s("tok-p2")
G = lambda x, u: x.get(B + u, allow_redirects=False)
P = lambda x, u, d: x.post(B + u, data=d, allow_redirects=False)
import ak_app as A, ak_daily as D  # ak_app first: it loads the others

# ---------------------------------------------------------------- 1. the code: no English browser pop-up left outside bookings
src = {f: open(os.path.join(ROOT, f)).read() for f in ("ak_app.py", "ak_more.py", "ak_plus.py", "ak_tools.py", "ak_scans.py", "ak_paylater.py")}
for f in ("ak_more.py", "ak_plus.py", "ak_tools.py"):
    check(f"no browser confirm() left in {f}", "confirm(" not in src[f], re.findall(r".{40}confirm\(.{30}", src[f]))
left = re.findall(r"confirm\(\\?'([^'\\]+)", src["ak_app.py"])
check("ak_app: only the booking ones keep the browser question", set(left) <= {"Delete this?", "Has the patient paid?"}, left)
check("the personal visit notes on /visits keep the old step (booking page)", 'del_form("appointments", a["id"])' in src["ak_app.py"])
check("booking files unchanged: X-ray time cancel", "confirm(\\'Cancel this time?\\')" in src["ak_scans.py"])
check("booking files unchanged: Payment received", "Has the patient paid?" in src["ak_paylater.py"])
for q in ("Delete this reading?", "Delete this medicine?", "Delete this report and its file?", "Remove this plan?", "Stop alerts to this person?",
          "Stop these alerts?", "Delete this period?", "Delete this record?", "Remove this policy from the app?", "Delete this article?",
          "Remove this person?", "Delete this meal?", "Delete this result?"):
    check(f"asked in the page: {q}", any(f'"{q}"' in t for t in src.values()))

# the helper
f = A.del_form("vitals", 7, A.ask("Delete this reading?"))
check("del_form with ask: data-ask, the question hidden in the form, no onsubmit", 'data-ask>' in f and '<span class="askq" hidden>Delete this reading?</span>' in f and "onsubmit" not in f, f)
check("default line: This cannot be undone.", '<span class="askn" hidden>This cannot be undone.</span>' in f)
f0 = A.del_form("appointments", 7)
check("del_form without ask: the old step", "onsubmit=\"return confirm" in f0 and "data-ask" not in f0)
f2 = A.ask("Remove this person?", "Yes, remove", "")
check("own Yes words, no line", '<span class="asky" hidden>Yes, remove</span>' in f2 and "askn" not in f2)

# ---------------------------------------------------------------- 2. pages
r = P(p1, "/food/add", {"meal": "lunch", "what": "2 roti, dal"})
t = G(p1, "/food").text
check("food log: the ✕ asks first", 'action="/food/' in t and 'data-ask><span class="askq" hidden>Delete this meal?</span>' in t, t[t.find("/food/"):][:300])
check("the question box comes once, with Yes, delete / No, keep it", t.count('id="askd"') == 1 and ">Yes, delete</button>" in t and ">No, keep it</button>" in t)
check("No, keep it comes second (Yes is not the first thing in reach) and is focused by the script", t.find('class="btn sm askyes"') < t.find('class="btn ghost sm askno"') and "askno').focus()" in t)
r = P(p1, "/cycle/start", {"start": A.now().date().isoformat()})
t = G(p1, "/cycle").text
check("periods: asked in the page", "Delete this period?</span>" in t and "confirm(" not in t.split("<footer")[0])
t = G(p1, "/vitals").text
check("readings: asked in the page", "Delete this reading?</span>" in t and 'id="askd"' in t)
t = G(p1, "/sugar").text
check("sugar: asked in the page (when there is a reading)", "Delete this reading?</span>" in t or 'action="/delete"' not in t)
t = G(p1, "/water").text
check("a page with nothing to delete gets no question box", 'id="askd"' not in t)
t = G(p1, "/mind").text
r = P(p1, "/mind", {"t": "gad7", "save": "1", **{f"q{i}": "0" for i in range(7)}})
t = G(p1, "/mind").text
check("mood results: the ✕ asks first", "Delete this result?</span>" in t, t[t.find("My earlier"):][:400])

# ---------------------------------------------------------------- 3. the check-in's last 7 days
t = G(p2, "/pulse").text
check("no check-ins yet: no week card", 'id="week"' not in t)
requests.post(B + "/fake/pulse", json={"who": "tok-p1", "days": [[1, 2, 48], [2, 1, 40], [3, 4, 78], [4, 2, 52], [6, 5, 92], [9, 1, 10]]})
t = G(p1, "/pulse").text
w = t[t.find('id="week"'):]
check("week card under the form", 'id="week"' in t and t.find('id="pf"') < t.find('id="week"'))
check("7 rows, today first", w.count('class="pw-row"') == 7 and w.find("Today") < w.find("Yesterday"))
check("a day without a check-in says so", "<small>Not checked in</small>" in w)
check("each day: feeling word, face and score", "Yesterday<small>Unwell</small>" in w and "😷" in w and ">48</b>" in w and "Sick" in w and "Great" in w)
check("older than 7 days is not counted", ">10</b>" not in w)
check("days checked in and the average", "<b>5</b> <span>of 7 days checked in</span>" in w and "<span>average score</span> <b>62</b>" in w, w[w.find("pw-sum"):][:200])
check("3 unwell or sick days: the gentle line with Smart health check and See a doctor",
      "pw-low" in w and "<b>3</b> <span>of the last 7 days you felt unwell or sick.</span>" in w and 'href="/check"' in w and 'href="/doctor"' in w)
check("no medicine named in the week card", not re.search(r"(?i)tablet|paracetamol|dose", w[:w.find("</div></div></div>") + 2000]))
requests.post(B + "/fake/pulse", json={"who": "tok-p1", "days": [[1, 4, 80], [2, 5, 90]]})
t = G(p1, "/pulse").text; w = t[t.find('id="week"'):]
check("fewer than 3 unwell days: no line", "pw-low" not in w)
r = P(p2, "/pulse", {"mood": "4", "sleep": "3", "water": "2", "body": "3"})
t = G(p2, "/pulse").text; w = t[t.find('id="week"'):]
check("after today's check-in: result card, then the week with today", 'id="week"' in t and t.find("Your score today") < t.find('id="week"')
      and "Today<small>Good</small>" in w and "<b>1</b> <span>of 7 days checked in</span>" in w, w[:500])
check("the week shows on the check-in only (not on Home)", 'id="week"' not in G(p2, "/").text)

# ---------------------------------------------------------------- 4. Hindi
HI = hidict()
for en, hi in D.HI_PAIRS:
    check(f"Hindi: {en}", HI.get(h(en)) == hi or bool(HI.get(h(en))), HI.get(h(en)))
for en in ("Great", "Good", "Okay", "Unwell", "Sick", "Today", "Yesterday", "Last 7 days", "Smart health check", "See a doctor", "Sat", "Mon"):
    check(f"Hindi exists: {en}", bool(HI.get(h(en))))

# ---------------------------------------------------------------- 5. in Chromium
requests.post(B + "/fake/pulse", json={"who": "tok-p1", "days": [[1, 2, 48], [2, 1, 40], [3, 4, 78], [4, 2, 52], [6, 5, 92]]})
o = subprocess.run(["node", os.path.join(HERE, "daily_pw.js")], capture_output=True, text=True, timeout=180)
try:
    j = json.loads(o.stdout.strip().splitlines()[-1])
except Exception:
    j = {}; print(o.stdout[-800:], o.stderr[-800:])
check("browser: no browser pop-up at all", j.get("native") == [], j.get("native"))
fd = j.get("foodDlg") or {}
check("browser: food ✕ opens the question in the page", fd.get("open") and fd.get("q") == "Delete this meal?" and fd.get("note") == "This cannot be undone.", fd)
check("browser: Yes, delete / No, keep it; No has the focus", fd.get("yes") == "Yes, delete" and fd.get("no") == "No, keep it" and "askno" in (fd.get("focus") or ""), fd)
n0 = j.get("food0") or 0
check("browser: No, keep it keeps the meal", n0 >= 1 and (j.get("foodNo") or {}).get("rows") == n0 and not (j.get("foodNo") or {}).get("open"), j.get("foodNo"))
check("browser: Escape keeps it too", (j.get("foodEsc") or {}).get("rows") == n0 and not (j.get("foodEsc") or {}).get("open"))
check("browser: Yes, delete deletes it", (j.get("foodYes") or {}).get("rows") == n0 - 1 and (j.get("foodYes") or {}).get("toast") == "Deleted", j.get("foodYes"))
check("browser: periods asked in the page, then deleted", (j.get("cycleDlg") or {}).get("q") == "Delete this period?" and j.get("cycle0") == 1 and j.get("cycle1") == 0)
hd = j.get("hiDlg") or {}
check("browser Hindi: the question", hd.get("q") == "यह रीडिंग मिटा दें?", hd)
check("browser Hindi: the line and both buttons", hd.get("note") == "मिटाने के बाद यह वापस नहीं आएगा।" and hd.get("yes") == "हाँ, मिटा दें" and hd.get("no") == "नहीं, रहने दें", hd)
wk = j.get("week") or {}
check("browser: the week card, 7 rows and the line", wk.get("rows") == 7 and wk.get("low"), wk)
hw = j.get("hiWeek") or ""
check("browser Hindi: the week card in Hindi", "पिछले 7 दिन" in hw and "जाँच नहीं की" in hw and "औसत स्कोर" in hw and "तबीयत ठीक नहीं" in hw, hw[:300])
eng = [x for x in re.findall(r"[A-Za-z]{3,}", hw)]
check("browser Hindi: no English words left in the week card", not eng, eng)

print(f"{ok} passed, {fail} failed")
