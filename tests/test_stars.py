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

# ---------------------------------------------------------------- Hindi
x = requests.Session(); x.cookies.set("akl", "hi")
d = x.get(B + "/i18n/hi.json?v=1").json()
for en, hi in (("rating", "रेटिंग"), ("ratings", "रेटिंग"), ("⭐ Rate your doctor", "⭐ डॉक्टर को रेटिंग दें"),
               ("Your stars are added to the doctor's rating that other patients see. Your name and what you write stay private: only the clinic sees them.", None),
               ("Thank you. Your stars are added to the doctor's rating. Only the clinic sees what you wrote.", None),
               ("Patients see each doctor's average stars, never who rated or what they wrote.", None),
               ("How was your consultation?", "डॉक्टर से मिलना कैसा रहा?")):
    got = d.get(ak_home._hash(en))
    check(f"Hindi for {en[:40]!r}", got and (hi is None or got == hi), got)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
