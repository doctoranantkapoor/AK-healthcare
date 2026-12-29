"""My notifications: every message to a patient is also kept in the app (improvement run 2026-12-30, detail audit 16;
ak_notif.py, migration 20261230090000). Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
B = "http://localhost:5056"; ok = fail = 0
P1 = "11111111-1111-4111-8111-111111111111"


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:400])


def s(tok=None, hi=False):
    x = requests.Session(); x.cookies.set("aklq", "1")
    if tok: x.cookies.set("who", tok); x.cookies.set("at", "x")
    if hi: x.cookies.set("akl", "hi")
    return x


import ak_app as A, ak_home as H, ak_notif as N, ak_calls as C, ak_store  # ak_app first: it loads the others
main = lambda t: t.split("<main>", 1)[1].split("</main>", 1)[0] if "<main>" in t else t
p1, p2 = s("tok-p1"), s("tok-p2")
count = lambda x: x.get(B + "/api/notifs/new").json().get("n")
run = lambda **d: requests.post(B + "/fake/run", json=d).json()
REFILL = lambda stock: [{"user": P1, "id": 3, "name": "Metformin", "stock": stock, "per_day": 2}]
MISSED = [{"buddy": "patient@example.com", "who": "Asha", "name": "Amlodipine", "slot": "20:00"}]

# ---------------------------------------------------------------- empty, the bell, the Me row
p1.post(B + "/notifications/clear"); p2.post(B + "/notifications/clear")
t = p2.get(B + "/notifications").text
check("page opens (empty): plain words, what will appear here", "No notifications yet." in t and "a lab report or a change to your booking" in t, main(t)[:300])
check("empty: says how long messages stay and that medicine reminders are elsewhere", "Messages stay here for 60 days" in t
      and "Medicine reminders are not kept here" in t and 'href="/meds"' in t and 'href="/account#rem-card"' in t)
check("empty: no Remove all / Mark all", 'id="nclear"' not in t and 'id="nreadall"' not in t)
check("back link to Me", "← <span>Me</span>" in t, main(t)[:200])
check("signed out: sent to sign in", s().get(B + "/notifications", allow_redirects=False).headers.get("Location", "").endswith("/login"))
check("count API: 0, and needs a sign-in", count(p2) == 0 and s().get(B + "/api/notifs/new").status_code == 401)
home = p1.get(B + "/").text
check("the bell is in the header on Home (Home has no 🔍)", 'class="fbtn nbell"' in home and 'href="/notifications"' in home.split("</header>")[0]
      and 'href="/find"' not in home.split("</header>")[0])
meds = p1.get(B + "/meds").text.split("</header>")[0]
check("the bell sits before 🔍 on other pages", 'class="fbtn nbell"' in meds and meds.find("nbell") < meds.find('href="/find"'))
check("the bell's count loads after the page (not on the server)", "/api/notifs/new" in p1.get(B + "/meds").text and 'class="ndot" hidden' in meds)
check("signed out: no bell", "nbell" not in s().get(B + "/login").text)
o1 = s("tok-o1").get(B + "/meds").text.split("</header>")[0]
check("clinic accounts: no bell (their messages go to the whole clinic and are not kept), 🔍 still there",
      "nbell" not in o1 and 'href="/find"' in o1)
for pth in ("/doctors/sid", "/clinic"):
    check(f"clinic accounts: no bell on public pages too ({pth}); patients have it",
          "nbell" not in s("tok-o1").get(B + pth).text.split("</header>")[0] and "nbell" in p1.get(B + pth).text.split("</header>")[0])
me = main(p1.get(B + "/account").text)
check("Me: 'My notifications' under My account, after My bookings", 'href="/notifications"' in me
      and me.find(">My account<") < me.find("My bookings") < me.find("My notifications") < me.find(">My records<"))
fnd = p1.get(B + "/find").text
check("Find anything lists it", 'href="/notifications"' in fnd and "My notifications" in fnd)
check("search words (bell, नोटिफ़िकेशन)", "bell" in N.ak_find.KEYS["/notifications"] and "नोटिफ़िकेशन" in N.ak_find.KEYS["/notifications"])

# ---------------------------------------------------------------- messages are kept (the real senders, through the test push recorder)
r = run(due_refills=REFILL(2), due_missed=MISSED)
check("two messages sent", r["n"]["refills"] == 1 and r["n"]["missed"] == 1, r)
check("count: 2 new", count(p1) == 2, count(p1))
t = p1.get(B + "/notifications").text
m = main(t)
check("both listed, newest first, with New", m.count('class="nrow new"') == 2 and m.count(">New<") == 2
      and m.find("may have missed a medicine") < m.find("Running low: Metformin"), m[:600])
check("the time on the patient's clock", re.search(r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{1,2} [A-Z][a-z]{2}, \d{1,2}:\d\d [AP]M", m))
check("'2 new' and Mark all as read", "<b>2</b> <span>new</span>" in m and 'id="nreadall"' in m)
check("Remove all asks first, in the page", 'action="/notifications/clear" data-ask' in m and "Remove all notifications?" in m and "Yes, remove all" in m)
check("a family member's missed-dose alert is kept for them (their email)", "Asha may have missed a medicine" in m)
check("the other patient sees none", count(p2) == 0 and "nrow" not in main(p2.get(B + "/notifications").text))
run(due_refills=REFILL(1))
m = main(p1.get(B + "/notifications").text)
check("the same message again replaces the older one (like the phone)", m.count("Running low: Metformin") == 1 and "1 left" in m and count(p1) == 2, m[:500])

# ---------------------------------------------------------------- open, read, remove
ids = re.findall(r'href="/notifications/(\d+)"', m)
refill_id = re.search(r'href="/notifications/(\d+)"><span class="nx"><span class="nt">💊 Running low', m).group(1)
r = p2.get(B + f"/notifications/{refill_id}", allow_redirects=False)
check("someone else's message: not found", r.status_code == 303 and r.headers["Location"].endswith("/notifications"))
r = p1.get(B + f"/notifications/{refill_id}", allow_redirects=False)
check("tap a message: opens its page", r.status_code == 303 and r.headers["Location"].endswith("/meds"), r.headers.get("Location"))
check("…and it is read", count(p1) == 1 and main(p1.get(B + "/notifications").text).count('class="nrow new"') == 1)
r = p1.post(B + "/notifications/read-all", allow_redirects=False)
check("Mark all as read", r.status_code == 303 and count(p1) == 0 and "All read" in p1.get(B + "/notifications").text)
r = p1.post(B + "/notifications/clear", allow_redirects=False)
check("Remove all", r.status_code == 303 and "No notifications yet." in p1.get(B + "/notifications").text)

# ---------------------------------------------------------------- what is not kept, and safe links (the keep() filter itself)
sent = []
old_http, old_secret = A.http, A.PAY_SECRET


class _R:
    ok = True


A.http = lambda m, path, tok=None, **kw: (sent.append(json.loads(kw["data"])), _R())[1]
A.PAY_SECRET = "test-secret"
try:
    N.keep("owners", {"t": "remind", "title": "x"})
    N.keep(P1, {"t": "dose", "title": "💊 Riya, medicine time"})
    N.keep(P1, {"t": "call", "title": "📹 Join a video call"})
    N.keep(P1, {"t": "remind", "title": "test", "test": 1})
    N.keep("doctor@example.com", {"t": "chat", "title": "💬 Patient → Dr. Anil Kapoor"})
    check("not kept: owners' messages, medicine alarms, call rings, test messages, doctors' chats", sent == [], sent)
    N.keep(P1, {"t": "remind", "tag": "x-1", "title": "T", "body": "B", "url": "https://evil.example/x"})
    N.keep(P1, {"t": "remind", "tag": "x-2", "title": "T", "url": "//evil.example"})
    check("a link that leaves the app becomes Home", [x["p_url"] for x in sent] == ["/", "/"], sent)
    check("the server secret goes with it", all(x["p_secret"] == "test-secret" for x in sent))
    sent.clear()
    N.keep("fam@example.com", {"t": "remind", "tag": "missed-1", "title": "⚠️ Asha may have missed a medicine", "keep": True})
    check("an email is kept only when the message says so (family alerts)", len(sent) == 1 and sent[0]["p_who"] == "fam@example.com")
    A.http = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down"))
    check("a copy that can't be kept never stops the message", N.keep(P1, {"t": "remind", "title": "T"}) is None)
finally:
    A.http, A.PAY_SECRET = old_http, old_secret
check("the real sender keeps a copy first (ak_calls.push_to → KEEP)", C.KEEP is N.keep
      and "if KEEP:" in open(os.path.join(ROOT, "ak_calls.py")).read())
check("family missed-dose alerts say keep", '"url": "/buddies", "keep": True' in open(os.path.join(ROOT, "ak_more.py")).read())

# ---------------------------------------------------------------- elsewhere: download, delete, privacy
check("Download my data includes them", ("notifications", "notifications", "created_at.desc") in A.EXPORT_TABLES)
check("Delete my account lists them", "The messages kept in My notifications" in ak_store.GONE and ak_store.GONE[-1].startswith("Your sign-in"))
pv = s().get(B + "/privacy").text
check("Privacy says they are kept for 60 days, only you see them", "Notifications are kept for you." in pv and "60 days" in pv)

# ---------------------------------------------------------------- the database rules (the migration)
sql = open(os.path.join(ROOT, "supabase/migrations/20261230090000_notifications_inbox.sql")).read()
check("SQL: row level security, own rows only", "enable row level security" in sql and sql.count("user_id = (select auth.uid())") >= 3)
check("SQL: patients may only mark as read (no insert, no other columns)", "grant select, delete on public.notifications to authenticated" in sql
      and "grant update (read_at)" in sql and "revoke all on public.notifications from anon, authenticated" in sql
      and "grant insert" not in sql)
check("SQL: only the server adds (secret), same tag replaces, 60 days / 200", "server_ok(p_secret)" in sql and "on conflict (user_id, tag)" in sql
      and "interval '60 days'" in sql and "limit 200" in sql)
check("SQL: links stay inside the app", "url not like '//%'" in sql and "p_url not like '//%'" in sql)
prev = open(os.path.join(ROOT, "supabase/migrations/20261228090000_health_check_history.sql")).read()
grab = lambda x: re.search(r"create or replace function public\.delete_my_account\(\).*?\$function\$;", x, re.S).group(0)
new_lines, old_lines = grab(sql).splitlines(), grab(prev).splitlines()
check("SQL: delete my account = the previous one + one line for notifications",
      [l for l in new_lines if l not in old_lines] == ["  delete from public.notifications where user_id = uid;"] and all(l in new_lines for l in old_lines))

# ---------------------------------------------------------------- Hindi
d = json.loads(A.hi_json())
miss = [en for en, hi in N.HI_PAIRS if H._hash(en) not in d]
check("Hindi: every new line has Hindi", not miss, miss)
check("Hindi: the page title", d.get(H._hash("My notifications")) == "मेरे नोटिफ़िकेशन")
run(due_refills=REFILL(2), due_missed=MISSED)
msg_words = ("Asha may have missed a medicine", "Amlodipine", "Running low: Metformin", "left, about", "Get more in time")
env = dict(os.environ, HI_PAGES=json.dumps([["/notifications", "tok-p1"], ["/notifications", "tok-p2"]]))
r = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180, env=env)
left = {}
for line in r.stdout.splitlines():
    pth, _, js = line.partition(" ")
    try: left[pth] = [x for x in json.loads(js) if not any(w in x for w in msg_words)]
    except ValueError: pass
check("Hindi scan: no English left on the page (the messages' own words aside)", left and all(v == [] for v in left.values()), r.stdout[-600:] + r.stderr[-300:])

# ---------------------------------------------------------------- Chromium: the bell's count on a 360 px phone
r = subprocess.run(["node", os.path.join(HERE, "notif_pw.js")], capture_output=True, text=True, timeout=180)
try: pw = json.loads(r.stdout.strip().splitlines()[-1])
except Exception: pw = {}
en, hi = pw.get("en", {}), pw.get("hi", {})
check("Chromium: the count shows on Home and other pages (2)", en.get("/", {}).get("dot") == "2" and en.get("/meds", {}).get("dot") == "2", pw)
check("Chromium: the header fits a 360 px phone, bell in view (English and Hindi)",
      all(x.get(p, {}).get("overflow") is False and x.get(p, {}).get("inView") for x in (en, hi) for p in ("/", "/meds")), pw)
check("Chromium: Home has the bell and no 🔍; other pages have both", en.get("/", {}).get("find") is False and en.get("/meds", {}).get("find") is True)
check("Chromium: My notifications remembers the count and marks the bell", en.get("cache") and json.loads(en["cache"]).get("n") == 2 and en.get("current") == "page", pw)
check("Chromium: tapping a message opens its page; the count goes down", en.get("after", {}).get("url") in ("/buddies", "/meds") and en["after"].get("dot") == "1", pw)
check("Chromium: Hindi count, and the bell's words are in Hindi", hi.get("/meds", {}).get("dot") == "1" and "नोटिफ़िकेशन" in hi.get("/meds", {}).get("label", ""), pw)
check("Chromium: signed out, no bell", pw.get("signedOut") is False, pw)
check("Chromium: 'AK Healthcare' / 'एके हेल्थकेयर' is shown in full next to the bell on a 360 px phone",
      all(x.get(p, {}).get("nameCut") is False for x in (en, hi) for p in ("/", "/meds")), pw)
lg = pw.get("langs", {})
check("Chromium: in Malayalam, Russian and Tamil the bar still fits a 360 px phone (the name shortens with …)",
      len(lg) == 3 and all(v.get("over", 9) <= 0 and v.get("bell") for v in lg.values()), lg)
p1.post(B + "/notifications/clear")

print(f"test_notif.py: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
