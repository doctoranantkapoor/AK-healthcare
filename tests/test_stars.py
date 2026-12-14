"""Doctor stars (owner 2026-12-14: "Yes, there should be stars. 5 out of 5", "as soon as the first patient rates, you
show"). Patients rate a consultation they paid for, after its time, once (visit_ratings). Doctor cards then show the
real average and how many ratings, from the first rating on; nothing shows before anyone has rated. Only the average
and the count leave the database (doctor_stars()): never who rated or what they wrote."""
import os, re, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app, ak_home, ak_doctors, ak_hisimple  # noqa: E402
B = "http://localhost:5056"; ok = fail = 0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


G = lambda x, u: x.get(B + u, allow_redirects=False)
flash = lambda r: requests.utils.unquote(r.cookies.get("flash", "") or "")
STARS = re.compile(r'<span class="dstars">.*?\)</span></span>', re.S)
anon, p1, o1 = s(), s("tok-p1"), s("tok-o1")

# ---------------------------------------------------------------- the database function gives only two numbers
sql = open(os.path.join(ROOT, "supabase/migrations/20261214140000_doctor_stars.sql")).read()
body = sql.split("as $function$")[1].split("$function$")[0]
check("doctor_stars returns only doctor, count and average", "returns table (doctor text, ratings integer, average numeric)" in sql)
check("it never selects who rated, the comment or the date", not re.search(r"user_id|comment|created_at|patient", body), body)
check("security definer with an empty search path", "security definer set search_path to ''" in sql)
check("anyone may read it (the front page is public)", "grant execute on function public.doctor_stars() to anon, authenticated" in sql)
check("only the two clinic doctors", "('Dr. Anil Kapoor', 'Dr. Siddharth Kapoor')" in sql)

# ---------------------------------------------------------------- the stars line
ak_doctors._STARS.update(t=9e18, rows={"anil": (4.8, 23), "sid": (4.4, 1)})
h = ak_doctors.stars_html("anil")
check("4.8 shows five filled stars, 4.8/5 and 23 ratings", "★★★★★" in h and "<b>4.8</b>" in h and "/5" in h
      and "<span>23</span> <span>ratings</span>" in h, h)
h = ak_doctors.stars_html("sid")
check("4.4 shows four filled stars and '1 rating'", "★★★★☆" in h and "<span>rating</span>" in h, h)
ak_doctors._STARS.update(rows={"anil": (4.5, 2)})
check("4.5 rounds up to five stars", "★★★★★" in ak_doctors.stars_html("anil"))
check("a doctor nobody rated shows nothing", ak_doctors.stars_html("sid") == "")
ak_doctors._STARS.update(t=0.0, rows={})

# ---------------------------------------------------------------- before anyone rates: no stars anywhere
pages = [("/doctors", anon), ("/doctors/sid", anon), ("/doctors/anil", anon), ("/", anon), ("/doctor", p1), ("/telehealth?doc=sid", p1)]
for u, who in pages:
    r = G(who, u)
    check(f"{u}: no stars before the first rating", r.status_code == 200 and "dstars" not in r.text, r.status_code)

# ---------------------------------------------------------------- the patient rates a finished, paid visit
r = G(p1, "/booking/5")
check("the booking page asks 'How was your consultation?'", "How was your consultation?" in r.text and 'id="rate"' in r.text, r.status_code)
check("it says the stars are shown to other patients",
      "Your stars are added to the doctor's rating that other patients see." in r.text.replace("&#x27;", "'").replace("&#39;", "'"))
check("the old 'only the clinic sees your rating' line is gone", "Only the clinic sees your rating" not in r.text)
r = p1.post(B + "/booking/5/rate", data={"stars": "4", "comment": "Kind doctor"}, allow_redirects=False)
check("rating saved", "Thank you for your rating" in flash(r), flash(r))

# ---------------------------------------------------------------- the first rating shows at once
r = G(anon, "/doctors/sid")
m = STARS.search(r.text)
check("Dr. Siddharth's page shows 4.0/5 (1 rating) right away", m and "<b>4.0</b>" in m.group(0) and "★★★★☆" in m.group(0)
      and "<span>1</span> <span>rating</span>" in m.group(0), m and m.group(0))
check("the comment and the patient's name are not shown", "Kind doctor" not in r.text and "Test Patient" not in r.text)
check("Dr. Anil still shows no stars (nobody rated him)", "dstars" not in G(anon, "/doctors/anil").text)
for u, who in [("/doctors", anon), ("/", anon), ("/doctor", p1), ("/telehealth?doc=sid", p1)]:
    r = G(who, u)
    check(f"{u}: Dr. Siddharth's stars are shown", r.text.count('class="dstars"') == 1, r.text.count('class="dstars"'))
r = p1.post(B + "/booking/5/rate", data={"stars": "1"}, allow_redirects=False)
check("one rating per visit", "already rated" in flash(r), flash(r))
check("still 1 rating", "<span>1</span> <span>rating</span>" in G(anon, "/doctors/sid").text)
r = G(p1, "/booking/5")
check("after rating: 'Your rating' with the thank-you line", "Your rating" in r.text and "Only the clinic sees what you wrote." in r.text)

# ---------------------------------------------------------------- the owners still see each rating
r = G(o1, "/manage")
check("owners: the summary says what patients see", "Patients see each doctor" in r.text.replace("&#x27;", "'").replace("&#39;", "'"), r.status_code)

# ---------------------------------------------------------------- after a video call: a button to rate
calls = open(os.path.join(ROOT, "ak_calls.py")).read()
check("the end-of-call screen has 'Rate your doctor'", "#rate\">⭐ Rate your doctor</a>" in calls)

# ---------------------------------------------------------------- comments other patients may read (owner 2026-12-14)
sql2 = open(os.path.join(ROOT, "supabase/migrations/20261214160000_rate_asks_public_reviews.sql")).read()
fn = sql2.split("function public.doctor_reviews()")[1]
check("doctor_reviews gives only doctor, stars, words, the name the patient picked and month",
      "returns table (doctor text, stars smallint, comment text, name text, month text)" in fn
      and "coalesce(nullif(btrim(r.public_name), ''), " in fn)
check("only words the patient shared AND an owner showed", "where r.shown and r.public_ok and r.comment is not null" in fn)
check("patients cannot set 'shown'; only owners change it", "grant insert (public_ok, public_name) on public.visit_ratings" in sql2
      and "grant update (shown) on public.visit_ratings" in sql2 and "for update to authenticated using ((select public.is_owner()))" in sql2)
check("the database refuses 'shown' without the patient's tick", "check (not shown or (public_ok and comment is not null))" in sql2)
ra = sql2.split("function public.due_rate_asks(p_secret text)")[1].split("$function$")[1]
check("rate reminder: server secret, once per booking, 9 AM to 9 PM, paid, within 2 days, video only if a doctor answered",
      all(x in ra for x in ("server_ok(p_secret)", "'rate'", "between 9 and 20", "paid_at is not null", "'48 hours'",
                            "answered_at is not null", "not exists (select 1 from public.visit_ratings")), ra[:200])

r = G(p1, "/booking/5")
check("the booking page (already rated, no tick) shows what was written, kept private", "Kind doctor" in r.text
      and "Only the clinic sees what you wrote." in r.text)

# a video call: no rating box until the consultation really happened
from datetime import datetime, timedelta, timezone  # noqa: E402
requests.post(B + "/fake/booking/1", json={"starts_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()})
r = G(p1, "/booking/1")
check("video call nobody answered: no rating box", 'action="/booking/1/rate"' not in r.text)
requests.post(B + "/fake/call", json={"booking": 1})
r = G(p1, "/booking/1")
check("a doctor answered (nobody pressed End) and the call time is over: the rating box shows",
      'action="/booking/1/rate"' in r.text and 'name="public_ok"' in r.text
      and "Other patients may read what I wrote, with my name." in r.text, r.status_code)
check("the patient picks how the name shows: full name (ticked first) or first letters",
      '<input type="radio" name="name_as" value="full" checked> Test Patient</label>' in r.text
      and '<input type="radio" name="name_as" value="short"> T. P. ' in r.text, r.text[r.text.find("pubname"):][:400])
r = p1.post(B + "/booking/1/rate", data={"stars": "5", "comment": "Listened well and explained everything", "public_ok": "1"}, allow_redirects=False)
check("rating with 'other patients may read it' saved", "Thank you for your rating" in flash(r), flash(r))
w = [x for x in requests.get(B + "/fake/writes").json() if x["table"] == "visit_ratings"]
check("the app sends public_ok and the full name, never 'shown'", w and w[-1]["body"].get("public_ok") is True
      and w[-1]["body"].get("public_name") == "Test Patient" and "shown" not in w[-1]["body"], w[-1:])
pu = [x for x in requests.get(B + "/fake/pushes").json()["pushes"] if x.get("tag") == "review-1"]
check("owners get a push to read it first", pu and pu[0]["who"] == "owners" and pu[0]["url"] == "/manage#m-reviews", pu)
r = G(p1, "/booking/1")
check("the patient is told the clinic reads it first", "The clinic reads your words first" in r.text.replace("&#x27;", "'"))
r = G(anon, "/doctors/anil")
check("not on the doctor's page before an owner shows it", "Listened well" not in r.text and "What patients say" not in r.text)

r = G(o1, "/manage")
t = r.text.replace("&#x27;", "'")
check("owners: 'Comments for the doctor's page' with the words and a Show button", 'id="m-reviews"' in t and "Listened well and explained everything" in t
      and 'action="/manage/review/1"' in t and "Show on the doctor's page" in t)
check("owners: a private comment (no tick) is not offered for the doctor's page", 'action="/manage/review/5"' not in t)
r = p1.post(B + "/manage/review/1", data={"show": "1"}, allow_redirects=False)
check("a patient cannot show a comment", "Only the clinic owners" in flash(r), flash(r))
check("still hidden", "Listened well" not in G(anon, "/doctors/anil").text)
r = o1.post(B + "/manage/review/5", data={"show": "1"}, allow_redirects=False)
check("an owner cannot show words the patient kept private", "Kind doctor" not in G(anon, "/doctors/sid").text, r.status_code)
r = o1.post(B + "/manage/review/1", data={"show": "1"}, allow_redirects=False)
check("owner shows it", "Shown on the doctor's page" in flash(r), flash(r))
r = G(anon, "/doctors/anil")
m = re.search(r'<div class="card" id="reviews">.*?how their name is shown\.</p></div>', r.text, re.S)
card = m.group(0) if m else ""
check("doctor's page: 'What patients say' with the words, 5 stars, the patient's name and 'Verified visit'",
      "What patients say" in card and "Listened well and explained everything" in card and "★★★★★" in card
      and '<b class="rv-name">Test Patient</b> · ' in card and "<span>Verified visit</span>" in card, card[:400])
m = STARS.search(r.text)
check("Dr. Anil now also has stars (5.0, 1 rating)", bool(m) and "<b>5.0</b>" in m.group(0), m and m.group(0))
check("Dr. Siddharth's page has no comments (his only rating is private)", "What patients say" not in G(anon, "/doctors/sid").text)
check("the patient sees that the words are on the doctor's page", "your words are on the doctor" in G(p1, "/booking/1").text.replace("&#x27;", "'"))
r = o1.post(B + "/manage/review/1", data={"show": "0"}, allow_redirects=False)
check("owner can hide it again", "Hidden from the doctor's page" in flash(r) and "Listened well" not in G(anon, "/doctors/anil").text, flash(r))

# the reminder push after the consultation
r = requests.post(B + "/fake/run", json={"due_rate_asks": [{"booking": 4, "user": "11111111-1111-4111-8111-111111111111", "bkind": "video",
                                                            "doctor": "Dr. Anil Kapoor", "starts_at": ak_app.now().isoformat()}]}).json()
pu = [x for x in r["pushes"] if str(x.get("tag", "")).startswith("rate-")]
check("rate reminder: '⭐ How was your video call with Dr. Anil Kapoor?' opens the rating box",
      r["n"]["rate"] == 1 and pu and pu[0]["title"] == "⭐ How was your video call with Dr. Anil Kapoor?" and pu[0]["url"] == "/booking/4#rate", r)
check("the cron calls the rate reminder", "ak_visit.send_rate_asks()" in open(os.path.join(ROOT, "ak_calls.py")).read())

# ---------------------------------------------------------------- Hindi
x = requests.Session(); x.cookies.set("akl", "hi")
d = x.get(B + "/i18n/hi.json?v=1").json()
for en, hi in (("rating", "रेटिंग"), ("ratings", "रेटिंग"), ("⭐ Rate your doctor", "⭐ डॉक्टर को रेटिंग दें"),
               ("Your stars are added to the doctor's rating that other patients see. Without the tick, your name and what you wrote stay with the clinic.", None),
               ("Other patients may read what I wrote, with my name.", None), ("Show my name as:", None), ("only the first letters", None),
               ("What patients say", "मरीज़ क्या कहते हैं"), ("Verified visit", None), ("How did the doctor help you? (optional)", None),
               ("For example: the doctor listened well and explained everything.", None),
               ("Written by patients after a paid visit or video call with this doctor. Each patient chose to share these words and how their name is shown.", None),
               ("Thank you. Your stars are added to the doctor's rating. The clinic reads your words first, then shows them on the doctor's page with your name.", None),
               ("Thank you. Your stars are added to the doctor's rating, and your words are on the doctor's page with your name.", None),
               ("Show on the doctor's page", None), ("Comments for the doctor's page", None),
               ("Thank you. Your stars are added to the doctor's rating. Only the clinic sees what you wrote.", None),
               ("Patients see each doctor's average stars, never who rated or what they wrote.", None),
               ("How was your consultation?", "डॉक्टर से मिलना कैसा रहा?")):
    got = d.get(ak_home._hash(en))
    check(f"Hindi for {en[:40]!r}", got and (hi is None or got == hi), got)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
