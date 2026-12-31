"""Features found missing when AK Healthcare was compared with 27 health apps (2026-12-03). Tables and rules are in
supabase/migrations/20261203100000_refills_buddies_trackers.sql; every table is private to its owner (RLS).

- Doses left (medicines.stock): ticking a dose counts one down, unticking counts it back (a database trigger). A morning
  push when about 3 days are left (due_refills). Like Medisafe / PharmEasy refill reminders.
- /buddies, "Family alerts": a family member (by the email they sign in with) gets a push when a dose is still not ticked
  an hour after its time (due_missed). The patient adds up to 3; the patient or the family member can stop it.
- /report, "Report for my doctor": a printable summary of the last 30 or 90 days (readings, estimated HbA1c, medicines
  and how many doses were ticked, check-ins, water, the clinic doctors' diagnoses). Made from the patient's own data.
- Estimated HbA1c on /sugar and in the report: (average mg/dL + 46.7) / 28.7, only with 14+ readings over 7+ days.
- "I've arrived" on the booking page of a confirmed clinic visit, from 3 hours before to 2 hours after (visit_arrivals);
  the booked doctor gets a push and /manage shows the time.
- /risk: the Indian Diabetes Risk Score (Madras Diabetes Research Foundation). Nothing is stored. Suggests a sugar test
  and a doctor visit, never a medicine (no-blame rule).
- /water: glasses of water today and the last 7 days.
- /cycle: period dates, the average cycle and the expected next period. Not a method of birth control.
- /vaccines: a record of vaccines already given to the patient and their family. Deliberately no schedule (no-blame rule).
"""
import json
from datetime import date, timedelta

from flask import g, request

import ak_app as A
import ak_chat
import ak_home
import ak_tools
import ak_visit
from ak_app import app, esc
from ak_calls import push_to, server_secret


def uid():
    return g.user["id"]


def _day(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def day_word(d):
    """'Wed 3 Dec' (and the year when it is not this year)."""
    return d.strftime("%a %-d %b") + (d.strftime(" %Y") if d.year != A.now().year else "")


def rpc(name):
    try:
        r = A.http("POST", f"/rest/v1/rpc/{name}", None, data=json.dumps({"p_secret": server_secret()}))
        d = r.json() if r.ok else []
        return d if isinstance(d, list) else []
    except Exception:
        return []


MORE_CSS = """<style>
.wbig{font-size:18px;font-weight:700}.wbig b{font-size:46px;color:var(--brand);line-height:1}
.wbar{height:12px;border-radius:99px;background:var(--brand-50,#FBEEF2);overflow:hidden;margin:10px 0}
.wbar i{display:block;height:100%;background:var(--brand);border-radius:99px}
.glasses{display:flex;gap:6px;flex-wrap:wrap;margin:4px 0 10px}
.glasses svg{width:26px;height:30px}
.wrow{display:grid;grid-template-columns:86px 1fr 36px;gap:10px;align-items:center;padding:6px 0;font-size:14px}
.wrow .wbar{margin:0;height:9px}
.bigbtns{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.bigbtns .btn{min-width:64px;font-size:20px}
.cyc{display:flex;align-items:center;gap:16px}
.cyc .ring{width:96px;height:96px;border-radius:50%;flex:none;display:grid;place-items:center}
.cyc .ring div{width:74px;height:74px;border-radius:50%;background:#fff;display:grid;place-items:center;text-align:center;line-height:1.05}
.cyc .ring b{font-size:26px;color:var(--brand)}.cyc .ring small{font-size:11px;color:var(--muted);font-weight:700;text-transform:uppercase}
.opts{display:flex;flex-direction:column;gap:8px}
.opts label{flex-direction:row!important;align-items:center;gap:10px;border:1.5px solid var(--line);border-radius:14px;padding:11px 12px;font-weight:600;background:#fff;cursor:pointer}
.opts label:has(input:checked){border-color:var(--brand);background:var(--brand-50,#FBEEF2)}
.opts input{width:auto!important;accent-color:#8E1C42}
.score{font-size:44px;font-weight:800;color:var(--brand);line-height:1}
.rtable{width:100%;border-collapse:collapse;font-size:14px}
.rtable th,.rtable td{padding:8px 6px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
.rtable th{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.rtable td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
.rep-top{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;border-bottom:2px solid var(--brand);padding-bottom:10px}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}
.facts small{display:block;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:700}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:12px;overflow:hidden;background:#fff}
.seg a{padding:8px 16px;font-weight:700;text-decoration:none;color:var(--ink)}.seg a.on{background:var(--brand);color:#fff}
.rd{display:flex;flex-direction:column;gap:3px;padding:10px 0;border-bottom:1px solid var(--line)}.rd:last-of-type{border-bottom:0}
.rd .big2{font-size:20px;font-variant-numeric:tabular-nums}
@media print{.rep .card{box-shadow:none;break-inside:avoid}}
</style>"""


# ------------------------------------------------------------------ doses left (medicines.stock)
def parse_stock(v):
    try:
        n = int(str(v or "").strip())
    except ValueError:
        return None
    return n if 0 <= n <= 10000 else None


def stock_field(m=None):
    v = (m or {}).get("stock")
    return ('<label><span>Doses left</span> <small class="muted">(optional)</small>'
            f'<input name="stock" type="number" min="0" max="10000" inputmode="numeric" placeholder="30" value="{"" if v is None else int(v)}"></label>'
            '<div class="muted sm">How many doses you have now. Ticking a dose counts one down, and you get a reminder when about 3 days are left.</div>')


def stock_bits(m):
    """' · 12 left · about 6 days' with a light-red chip when 3 days or fewer are left."""
    s = m.get("stock")
    if s is None:
        return ""
    per = max(1, len(m.get("times") or []))
    d = int(s) // per
    cls = "warn" if d <= 3 else "good"
    return (f' <span class="chip {cls}">{int(s)} <span>left</span></span>'
            + (f' <span class="muted sm"><span>about</span> {d} <span>{"day" if d == 1 else "days"}</span></span>' if m.get("times") else ""))


def send_refills():
    sent = 0
    for it in rpc("due_refills"):
        per = max(1, int(it.get("per_day") or 1))
        s = int(it.get("stock") or 0)
        d = s // per
        left = f"{s} left, about {d} day{'s' if d != 1 else ''}." if s else "None left."
        sent += push_to(it["user"], {"t": "remind", "tag": f"refill-{it['id']}", "title": f"💊 Running low: {it['name']}",
                                     "body": left + " Get more in time if your doctor wants you to keep taking it. Then update the count in the app.",
                                     "url": "/meds"}, ttl=43200)
    return sent


# ------------------------------------------------------------------ family alerts for missed doses
EMAIL_RE = __import__("re").compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@app.get("/buddies")
@A.authed
def buddies_page():
    me = (g.user.get("email") or "").lower()
    try:
        allr = A.db_get("med_buddies", order="created_at")
    except A.Fail:
        allr = []
    mine = [r for r in allr if r["user_id"] == uid()]
    others = [r for r in allr if r["buddy_email"] == me and r["user_id"] != uid()]
    items = "".join(
        f'<div class="item"><div><b class="mono">{esc(r["buddy_email"])}</b><div class="muted sm"><span>They see you as</span> '
        f'<b>{esc(r["my_name"])}</b></div></div><form class="inline" method="post" action="/buddies/remove" data-ask>{A.ask("Stop alerts to this person?", "Yes, stop", "They will no longer get a message when you miss a dose.")}'
        f'<input type="hidden" name="email" value="{esc(r["buddy_email"])}"><button class="btn ghost sm">Remove</button></form></div>' for r in mine)
    mine_card = (f'<div class="card"><h3>Who gets my alerts</h3>{items}</div>' if items else "")
    add = ("" if len(mine) >= 3 else
           '<form method="post" action="/buddies/add" class="card form"><h3>Add a family member</h3>'
           '<label>Their email<input name="email" type="email" required maxlength="200" autocomplete="off" placeholder="The email they sign in with"></label>'
           f'<label>Your name, as they know you<input name="my_name" required maxlength="80" value="{esc(g.user.get("name") or "")}" placeholder="For example Papa or Mum"></label>'
           '<button class="btn">Add</button>'
           '<div class="muted sm">They need AK Healthcare on their phone, signed in with this email, with reminders turned on.</div></form>')
    oth = "".join(
        f'<div class="item"><div><b>{esc(r["my_name"])}</b><div class="muted sm">You get an alert if they miss a dose.</div></div>'
        f'<form class="inline" method="post" action="/buddies/stop" data-ask>{A.ask("Stop these alerts?", "Yes, stop", "You will no longer get a message when they miss a dose.")}<input type="hidden" name="uid" value="{esc(r["user_id"])}">'
        '<button class="btn ghost sm">Stop</button></form></div>' for r in others)
    oth_card = f'<div class="card"><h3>You get alerts for</h3>{oth}</div>' if oth else ""
    body = (
        "<h2>Family alerts</h2><p class=\"muted\">If you miss a medicine dose, a family member gets an alert on their phone.</p>"
        + oth_card + mine_card + add
        + '<div class="card"><h3>How it works</h3><ul class="muted sm" style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:4px">'
        "<li>If a dose is still not ticked an hour after its time, they get an alert with the medicine's name and time.</li>"
        "<li>Nothing else is shared: not your readings, reports or other details.</li>"
        "<li>You can remove them, and they can stop the alerts, at any time.</li>"
        "<li>Up to 3 people.</li></ul>"
        '<div class="row"><a class="btn ghost sm" href="/meds">My medicines</a></div></div>'
    )
    return A.page(body, "/health", True)


@app.post("/buddies/add")
@A.authed
def buddies_add():
    f = request.form
    email = (f.get("email") or "").strip().lower()[:200]
    name = " ".join((f.get("my_name") or "").split())[:80]
    if not EMAIL_RE.match(email):
        return A.go("/buddies", "That email does not look right.", True)
    if email == (g.user.get("email") or "").lower():
        return A.go("/buddies", "Add a family member's email, not your own.", True)
    if not name:
        return A.go("/buddies", "Write your name as they know you.", True)
    try:
        A.db("POST", "med_buddies", body={"buddy_email": email, "my_name": name}, prefer="return=minimal")
    except A.Fail as e:
        if e.status == 401:
            raise
        msg = "This person is already added." if e.status == 409 or "duplicate" in e.msg else (
            "You can add up to 3 people." if "up to" in e.msg else "Could not add. Please try again.")
        return A.go("/buddies", msg, True)
    return A.go("/buddies", "Added. They will get an alert if you miss a dose.")


@app.post("/buddies/remove")
@A.authed
def buddies_remove():
    email = (request.form.get("email") or "").strip().lower()[:200]
    A.db("DELETE", "med_buddies", {"user_id": f"eq.{uid()}", "buddy_email": f"eq.{email}"}, prefer="return=minimal")
    return A.go("/buddies", "Removed")


@app.post("/buddies/stop")
@A.authed
def buddies_stop():
    who = (request.form.get("uid") or "").strip()
    me = (g.user.get("email") or "").lower()
    if len(who) != 36 or not me:
        return A.go("/buddies", "Not found.", True)
    A.db("DELETE", "med_buddies", {"user_id": f"eq.{who}", "buddy_email": f"eq.{me}"}, prefer="return=minimal")
    return A.go("/buddies", "You will not get these alerts any more")


def send_missed():
    sent = 0
    for it in rpc("due_missed"):
        who, name, slot = it.get("who") or "Your family member", it.get("name") or "a medicine", it.get("slot") or ""
        sent += push_to(it["buddy"], {"t": "remind", "tag": f"missed-{abs(hash((who, name, slot))) % 10 ** 8}",
                                      "title": f"⚠️ {who} may have missed a medicine",
                                      "body": f"{name} ({A.t12(slot)}) is not ticked as taken yet. You may want to check on them.",
                                      "url": "/buddies", "keep": True}, ttl=3600)  # kept in the family member's My notifications
    return sent


# ------------------------------------------------------------------ estimated HbA1c
def est_a1c(gl):
    """gl: glucose readings, newest first. (HbA1c %, readings used, average mg/dL) from the last 90 days, or None."""
    cut = A.now() - timedelta(days=90)
    pts = []
    for v in gl:
        try:
            t = A.parse_ts(v["measured_at"])
            x = float(v["value"])
        except (KeyError, TypeError, ValueError):
            continue
        if t >= cut and 20 <= x <= 600:
            pts.append((t, x))
    if len(pts) < 14 or (max(t for t, _ in pts) - min(t for t, _ in pts)).days < 7:
        return None
    avg = sum(x for _, x in pts) / len(pts)
    return round((avg + 46.7) / 28.7, 1), len(pts), avg


def a1c_band(a):
    if a < 5.7:
        return "Normal range", "good"
    if a < 6.5:
        return "Above normal", "warn"
    return "High", "bad"


def a1c_card(gl):
    """The /sugar card. Shown once there is at least one reading."""
    if not gl:
        return ""
    e = est_a1c(gl)
    if not e:
        recent = [v for v in gl if A.parse_ts(v["measured_at"]) >= A.now() - timedelta(days=90)]
        return ('<div class="card"><div class="lbl">Estimated HbA1c</div>'
                '<p class="muted sm">HbA1c shows your average sugar over about 3 months. Log at least 14 readings over a week or more, '
                'and the app estimates it for you.</p>'
                f'<div class="sm"><b>{min(len(recent), 14)}</b> <span>of 14 readings</span></div></div>')
    a, n, avg = e
    word, cls = a1c_band(a)
    return (f'<div class="card"><div class="between"><div><div class="lbl">Estimated HbA1c</div><b style="font-size:34px">{a}%</b></div>'
            f'<span class="chip {cls}">{word}</span></div>'
            f'<p class="sm"><span>Average of your last 3 months:</span> <b>{avg:.0f} mg/dL</b> · {n} <span>readings</span></p>'
            '<p class="muted sm">Only an estimate from your meter readings. The lab HbA1c test is the real number. Ask Dr. Anil Kapoor what your target is.</p></div>')


# ------------------------------------------------------------------ "I've arrived" for a clinic visit
def can_arrive(b):
    if b.get("kind") != "appointment" or b.get("status") != "confirmed":
        return False
    at = A.parse_ts(b["starts_at"])
    return at - timedelta(hours=3) <= A.now() <= at + timedelta(hours=2)


def arrival_card(b, arrived):
    if arrived:
        t = A.parse_ts(arrived["arrived_at"]).strftime("%I:%M %p").lstrip("0")
        return (f'<div class="card"><h3>At the clinic ✓</h3><p class="sm"><span>You told the clinic you arrived at</span> <b>{t}</b>. '
                '<span>Please wait to be called.</span></p></div>')
    if not can_arrive(b):
        return ""
    return (f'<form method="post" action="/booking/{b["id"]}/arrived" class="card"><h3>At the clinic?</h3>'
            '<p class="muted sm">Tap when you reach the clinic, so the doctor knows you are here.</p>'
            '<button class="btn">I have arrived</button></form>')


@app.post("/booking/<int:bid>/arrived")
@A.authed
def booking_arrived(bid):
    b = ak_visit.one("bookings", id=f"eq.{bid}")
    if not b or b["user_id"] != uid():
        return A.go("/visits", "Booking not found.", True)
    if not can_arrive(b):
        return A.go(f"/booking/{bid}", "You can tell the clinic you have arrived on the day of a confirmed clinic visit.", True)
    if ak_visit.one("visit_arrivals", booking_id=f"eq.{bid}", select="booking_id"):
        return A.go(f"/booking/{bid}", "The clinic already knows you are here.")
    A.db("POST", "visit_arrivals", body={"booking_id": bid}, prefer="return=minimal")
    at = A.parse_ts(b["starts_at"]).strftime("%I:%M %p").lstrip("0")
    try:
        ak_chat.push_doc(ak_visit.doc_key_of(b), {"t": "remind", "tag": f"arrived-{bid}", "title": "🏥 Patient has arrived",
                                                  "body": f"{b.get('patient_name') or 'Your patient'} is at the clinic for the {at} appointment.",
                                                  "url": "/manage"}, ttl=3600)
    except Exception:
        pass
    return A.go(f"/booking/{bid}", "The clinic knows you are here")


# ------------------------------------------------------------------ diabetes risk (IDRS)
ACTIVITY = (("0", "Hard exercise most days, or heavy physical work"), ("10", "Some exercise, or active work such as brisk walking or housework"),
            ("20", "Light activity only, such as slow walks"), ("30", "No exercise, and I sit most of the day"))
FAMILY = (("0", "Neither parent has diabetes"), ("10", "One parent has diabetes"), ("20", "Both parents have diabetes"))


def idrs(age, sex, waist, activity, family):
    a = 0 if age < 35 else 20 if age < 50 else 30
    w = (0 if waist < 80 else 10 if waist < 90 else 20) if sex == "female" else (0 if waist < 90 else 10 if waist < 100 else 20)
    return a + w + int(activity) + int(family)


def risk_band(s):
    if s >= 60:
        return ("High risk", "bad", "Your risk of diabetes is high. Get a sugar test (fasting sugar or HbA1c) soon and see Dr. Anil Kapoor.")
    if s >= 30:
        return ("Moderate risk", "warn", "Your risk is moderate. Walk briskly for 30 minutes most days, keep your waist in check, and get a sugar test once a year.")
    return ("Low risk", "good", "Your risk is low. Stay active and check again every year.")


@app.get("/risk")
@A.authed
def risk_page():
    a = request.args
    prof = {}
    try:
        prof = (A.db_get("profiles", user_id=f"eq.{uid()}", select="birth_date") or [{}])[0]
    except A.Fail:
        pass
    age_default = ak_tools.age_of(prof.get("birth_date")) if prof.get("birth_date") else None

    def fnum(name, lo, hi):
        try:
            v = float(a.get(name, "") or "x")
        except ValueError:
            return None
        return v if lo <= v <= hi else None
    age = fnum("age", 1, 120)
    sex = a.get("sex") if a.get("sex") in ("female", "male") else ""
    waist = fnum("waist", 40, 200) or (round(fnum("inch", 16, 80) * 2.54) if fnum("inch", 16, 80) else None)
    act = a.get("act") if a.get("act") in dict(ACTIVITY) else ""
    fam = a.get("fam") if a.get("fam") in dict(FAMILY) else ""
    result = ""
    if a:
        if age is not None and age < 20:
            result = '<div class="card"><p>This check is for adults aged 20 and over.</p></div>'
        elif None in (age, waist) or not (sex and act and fam):
            result = '<div class="card"><p class="muted">Answer every question to see your result.</p></div>'
        else:
            s = idrs(age, sex, waist, act, fam)
            word, cls, tip = risk_band(s)
            acts = ('<div class="row"><a class="btn sm" href="/visits?service=anil#book">Book Dr. Anil Kapoor</a>'
                    '<a class="btn ghost sm" href="/sugar">Log a sugar reading</a></div>') if s >= 60 else (
                '<div class="row"><a class="btn ghost sm" href="/sugar">Log a sugar reading</a></div>' if s >= 30 else "")
            result = (f'<div class="card"><div class="between"><div><div class="lbl">Your score</div><span class="score">{s}</span> '
                      f'<span class="muted">/ 100</span></div><span class="chip {cls}">{word}</span></div>'
                      f'<p>{tip}</p>{acts}'
                      '<p class="muted sm">Under 30 is low, 30 to 50 moderate, 60 or more high. A guide, not a diagnosis.</p></div>')

    def radios(name, opts, cur):
        return '<div class="opts">' + "".join(
            f'<label><input type="radio" name="{name}" value="{k}" required{" checked" if cur == k else ""}><span>{lab}</span></label>' for k, lab in opts) + "</div>"
    av = esc(a.get("age") or (age_default if age_default is not None else ""))
    body = (
        "<h2>Diabetes risk check</h2><p class=\"muted\">Four questions. Know your risk of type 2 diabetes in a minute.</p>"
        + result
        + '<form method="get" class="card form">'
        f'<label>Your age<input name="age" type="number" min="1" max="120" inputmode="numeric" required value="{av}"></label>'
        '<div class="lbl">You are</div>'
        + radios("sex", (("female", "A woman"), ("male", "A man")), sex)
        + f'<label><span>Waist in cm</span> <small class="muted">(around the belly, at the navel)</small><input name="waist" type="number" min="40" max="200" inputmode="numeric" value="{esc(a.get("waist") or "")}"></label>'
        f'<details><summary class="link sm">I know it in inches</summary><label style="margin-top:8px">Waist in inches<input name="inch" type="number" min="16" max="80" step="0.5" value="{esc(a.get("inch") or "")}"></label></details>'
        '<div class="lbl">How active are you?</div>' + radios("act", ACTIVITY, act)
        + '<div class="lbl">Do your parents have diabetes?</div>' + radios("fam", FAMILY, fam)
        + '<button class="btn">See my risk</button></form>'
        '<p class="muted sm">For adults who do not already have diabetes. Based on the Indian Diabetes Risk Score '
        '(Madras Diabetes Research Foundation). Nothing you enter here is saved.</p>'
    )
    return A.page(MORE_CSS + body, "/health", True)


# ------------------------------------------------------------------ water
GOAL = 8
GLASS = '<svg viewBox="0 0 24 28" aria-hidden="true"><path d="M4 3h16l-2 22H6z" fill="{f}" stroke="#8E1C42" stroke-width="1.8" stroke-linejoin="round"/></svg>'


def water_rows(days=7):
    since = (A.now().date() - timedelta(days=days - 1)).isoformat()
    rows = A.db_get("water_logs", user_id=f"eq.{uid()}", day=f"gte.{since}", order="day.desc")
    return {r["day"]: int(r["glasses"]) for r in rows}


@app.get("/water")
@A.authed
def water_page():
    w = water_rows(7)
    td = A.now().date()
    n = w.get(td.isoformat(), 0)
    pct = min(100, round(n / GOAL * 100))
    glasses = "".join(GLASS.format(f="#8E1C42" if i < n else "#fff") for i in range(max(GOAL, n)))
    if n == 0:
        msg = '<p class="sm">Start with a glass of water now.</p>'
    elif n < GOAL:
        msg = f'<p class="sm"><b>{GOAL - n}</b> <span>{"more glass to reach your goal" if GOAL - n == 1 else "more glasses to reach your goal"}</span></p>'
    else:
        msg = '<p class="sm"><b>Goal reached. Well done!</b></p>'
    week = ""
    for i in range(7):
        d = td - timedelta(days=i)
        k = w.get(d.isoformat(), 0)
        label = "Today" if i == 0 else "Yesterday" if i == 1 else f'<span>{d.strftime("%a")}</span> {d.day}'  # day word alone: Hindi
        week += (f'<div class="wrow"><span>{label}</span><div class="wbar"><i style="width:{min(100, round(k / GOAL * 100))}%"></i></div>'
                 f'<b class="mono">{k}</b></div>')
    body = (
        "<h2>Water</h2>"
        f'<div class="card"><div class="lbl">Today</div><div class="wbig"><b>{n}</b> <span>{"glass" if n == 1 else "glasses"}</span> · <span>goal</span> {GOAL}</div>'
        f'<div class="wbar" role="progressbar" aria-valuenow="{n}" aria-valuemin="0" aria-valuemax="{GOAL}" aria-label="Glasses today"><i style="width:{pct}%"></i></div>'
        f'<div class="glasses">{glasses}</div>{msg}'
        '<div class="bigbtns"><form class="inline" method="post" action="/water/add"><input type="hidden" name="d" value="-1">'
        f'<button class="btn ghost" aria-label="One glass less"{" disabled" if n == 0 else ""}>−</button></form>'
        '<form class="inline" method="post" action="/water/add"><input type="hidden" name="d" value="1">'
        '<button class="btn">+ <span>One glass</span></button></form></div></div>'
        f'<div class="card"><h3>Last 7 days</h3>{week}</div>'
        '<p class="muted sm">A glass is about 250 mL. 8 glasses (2 litres) a day suits most adults; you need more in hot weather '
        'or when you sweat a lot. If a doctor has told you to drink less, for example for kidney or heart problems, follow your doctor.</p>'
    )
    return A.page(MORE_CSS + body, "/health", True)


@app.post("/water/add")
@A.authed
def water_add():
    d = -1 if request.form.get("d") == "-1" else 1
    day = A.today()
    cur = A.db_get("water_logs", user_id=f"eq.{uid()}", day=f"eq.{day}")
    n = max(0, min(40, (int(cur[0]["glasses"]) if cur else 0) + d))
    if cur:
        A.db("PATCH", "water_logs", {"user_id": f"eq.{uid()}", "day": f"eq.{day}"}, {"glasses": n}, "return=minimal")
    elif n:
        A.db("POST", "water_logs", body={"day": day, "glasses": n}, prefer="return=minimal")
    return A.go("/water")


# ------------------------------------------------------------------ periods
def cycle_stats(logs):
    """logs newest first → (average cycle days, average period days, how many gaps were used)."""
    starts = [_day(l["start_date"]) for l in logs]
    gaps = [(x - y).days for x, y in zip(starts, starts[1:])]
    good = [x for x in gaps if 15 <= x <= 60][:6]
    lens = [(_day(l["end_date"]) - _day(l["start_date"])).days + 1 for l in logs if l.get("end_date")][:6]
    cyc = round(sum(good) / len(good)) if good else 28
    plen = round(sum(lens) / len(lens)) if lens else None
    return cyc, plen, len(good)


@app.get("/cycle")
@A.authed
def cycle_page():
    logs = A.db_get("cycle_logs", user_id=f"eq.{uid()}", order="start_date.desc", limit="24")
    td = A.now().date()
    cyc, plen, used = cycle_stats(logs)
    cur = logs[0] if logs else None
    s0 = _day(cur["start_date"]) if cur else None
    status = ""
    if not cur:
        status = ('<div class="card"><h3>Start here</h3><p class="muted sm">Save the first day of your last period. '
                  'After two periods the app learns your own cycle.</p></div>')
    else:
        day_n = (td - s0).days + 1
        on = not cur.get("end_date") and 0 <= (td - s0).days <= 14
        nxt = s0 + timedelta(days=cyc)
        left = (nxt - td).days
        ring = (f'<div class="ring" style="background:conic-gradient(var(--brand) {min(100, round(day_n / cyc * 100))}%,#F8E2E9 0)">'
                f'<div><small>{"Period day" if on else "Cycle day"}</small><b>{day_n}</b></div></div>')
        if on:
            line = '<b>Your period is on.</b>'
            act = (f'<form class="inline" method="post" action="/cycle/{cur["id"]}/end"><button class="btn sm">My period ended today</button></form>')
        elif left > 1:
            line = f'<span>Next period expected around</span> <b>{day_word(nxt)}</b> · {left} <span>days to go</span>'
            act = ""
        elif left in (0, 1):
            line = f'<span>Next period expected around</span> <b>{day_word(nxt)}</b>'
            act = ""
        else:
            line = (f'<b>{-left}</b> <span>{"day later than expected" if left == -1 else "days later than expected"}</span>. '
                    '<span>Periods often vary by a few days. If it is more than a week late, or you might be pregnant, talk to a doctor.</span>')
            act = ""
        status = (f'<div class="card"><div class="cyc">{ring}<div><p class="sm" style="margin:0">{line}</p>'
                  f'<p class="muted sm" style="margin:6px 0 0"><span>Your average cycle:</span> {cyc} <span>days</span>'
                  + (f' · <span>period</span> {plen} <span>days</span>' if plen else "") + "</p>"
                  + ("" if used else '<p class="muted sm" style="margin:4px 0 0">Using 28 days until you save two periods.</p>')
                  + f'</div></div>{f"<div class=row>{act}</div>" if act else ""}</div>')
    start_form = (
        '<form method="post" action="/cycle/start" class="card form"><h3>My period started</h3>'
        f'<label>First day<input name="start" type="date" required max="{td.isoformat()}" value="{td.isoformat()}"></label>'
        f'<details><summary class="link sm">It has already ended</summary><label style="margin-top:8px">Last day<input name="end" type="date" max="{td.isoformat()}"></label></details>'
        '<button class="btn">Save</button></form>')
    hist = ""
    for i, l in enumerate(logs):
        s = _day(l["start_date"])
        bits = []
        if l.get("end_date"):
            n = (_day(l["end_date"]) - s).days + 1
            bits.append(f'{n} <span>{"day" if n == 1 else "days"}</span>')
        if i + 1 < len(logs):
            gap = (s - _day(logs[i + 1]["start_date"])).days
            bits.append(f'<span>cycle</span> {gap} <span>days</span>')
        hist += (f'<div class="item"><div><b>{day_word(s)}</b><div class="muted sm">{" · ".join(bits)}</div></div>'
                 f'<form class="inline" method="post" action="/cycle/{l["id"]}/delete" data-ask>{A.ask("Delete this period?")}'
                 '<button class="btn ghost sm">Delete</button></form></div>')
    hist_card = f'<div class="card"><h3>Past periods</h3>{hist}</div>' if hist else ""
    body = (
        "<h2>Periods</h2><p class=\"muted\">Track your periods and see when the next one may come. Only you can see this.</p>"
        + status + start_form + hist_card
        + '<p class="muted sm">The dates are a guide from your own history. This is not a method of birth control. See a doctor if '
        'your periods are very heavy or painful, or come less than 21 or more than 35 days apart.</p>'
    )
    return A.page(MORE_CSS + body, "/health", True)


@app.post("/cycle/start")
@A.authed
def cycle_start():
    td = A.now().date()
    s, e = _day(request.form.get("start")), _day(request.form.get("end")) if request.form.get("end") else None
    if not s or s > td or s.year < 2000:
        return A.go("/cycle", "That date is not valid.", True)
    if e and not (s <= e <= min(td, s + timedelta(days=15))):
        return A.go("/cycle", "The last day must be after the first day, and not in the future.", True)
    if A.db_get("cycle_logs", user_id=f"eq.{uid()}", start_date=f"eq.{s.isoformat()}", select="id"):
        return A.go("/cycle", "That date is already saved.", True)
    try:
        A.db("POST", "cycle_logs", body={"start_date": s.isoformat(), "end_date": e.isoformat() if e else None}, prefer="return=minimal")
    except A.Fail as x:
        if x.status == 401:
            raise
        return A.go("/cycle", "Could not save. Please try again.", True)
    return A.go("/cycle", "Saved")


@app.post("/cycle/<int:cid>/end")
@A.authed
def cycle_end(cid):
    rows = A.db_get("cycle_logs", id=f"eq.{cid}", user_id=f"eq.{uid()}")
    td = A.now().date()
    if not rows or (td - _day(rows[0]["start_date"])).days > 15 or td < _day(rows[0]["start_date"]):
        return A.go("/cycle", "Save the last day with the date box instead.", True)
    A.db("PATCH", "cycle_logs", {"id": f"eq.{cid}", "user_id": f"eq.{uid()}"}, {"end_date": td.isoformat()}, "return=minimal")
    return A.go("/cycle", "Saved")


@app.post("/cycle/<int:cid>/delete")
@A.authed
def cycle_delete(cid):
    A.db("DELETE", "cycle_logs", {"id": f"eq.{cid}", "user_id": f"eq.{uid()}"}, prefer="return=minimal")
    return A.go("/cycle", "Deleted")


# ------------------------------------------------------------------ vaccines given (a record only, no schedule)
COMMON_VACCINES = ("BCG", "Hepatitis B", "Polio (OPV or IPV)", "Pentavalent (DPT, Hep B, Hib)", "Rotavirus", "Pneumococcal (PCV)",
                   "Measles and rubella (MR)", "MMR", "DPT booster", "Typhoid", "Hepatitis A", "Chickenpox (varicella)",
                   "Japanese encephalitis", "HPV", "Tetanus (Td)", "Influenza (flu)", "COVID-19", "Rabies", "Shingles")
DOSES = ("1st dose", "2nd dose", "3rd dose", "Booster", "Single dose")


@app.get("/vaccines")
@A.authed
def vaccines_page():
    rows, fam = A.par(lambda: A.db_get("vaccinations", user_id=f"eq.{uid()}", order="given_on.desc", limit="300"), ak_tools.members)
    people = ["Me"] + [m["name"] for m in fam]
    groups = {}
    for r in rows:
        groups.setdefault(r["person"], []).append(r)
    order = [p for p in people if p in groups] + [p for p in groups if p not in people]
    cards = ""
    for p in order:
        items = "".join(
            f'<div class="item"><div><b>{esc(r["vaccine"])}</b>' + (f' <span class="muted sm">· {esc(r["dose"])}</span>' if r.get("dose") else "")
            + f'<div class="muted sm">{day_word(_day(r["given_on"]))}' + (f' · {esc(r["note"])}' if r.get("note") else "") + "</div></div>"
            f'<form class="inline noprint" method="post" action="/vaccines/{r["id"]}/delete" data-ask>{A.ask("Delete this record?")}'
            '<button class="btn ghost sm">Delete</button></form></div>' for r in groups[p])
        cards += f'<div class="card"><h3>{esc(p)}</h3>{items}</div>'
    who = "".join(f'<option value="{esc(p)}">{esc(p)}</option>' for p in people)
    vl = "".join(f'<option value="{esc(v)}">' for v in COMMON_VACCINES)
    dl = "".join(f'<option value="{esc(v)}">' for v in DOSES)
    form = (
        f'<details class="card noprint" id="addvac"{"" if rows else " open"}><summary><h3>Add a vaccine</h3></summary>'
        '<form method="post" action="/vaccines/add" class="form">'
        f'<label>Who got it?<select name="person">{who}</select></label>'
        f'<label>Vaccine<input name="vaccine" list="vacs" required maxlength="80" placeholder="Start typing, or write any name"></label><datalist id="vacs">{vl}</datalist>'
        f'<div class="two"><label>Dose<input name="dose" list="vdoses" maxlength="40" placeholder="1st dose"></label><datalist id="vdoses">{dl}</datalist>'
        f'<label>Date given<input name="given_on" type="date" required max="{A.today()}"></label></div>'
        '<label>Note <small class="muted">(optional)</small><input name="note" maxlength="300" placeholder="Hospital, batch number or anything else"></label>'
        '<button class="btn">Save</button></form>'
        + ('' if fam else '<p class="muted sm"><span>Keeping records for your children or parents?</span> <a class="link" href="/family">Add them to My family first</a></p>')
        + "</details>")
    body = (
        "<h2>Vaccines</h2><p class=\"muted\">A record of vaccines you and your family have had, ready to show a doctor or school.</p>"
        + form + cards
        + ('<div class="row noprint"><button class="btn ghost sm" onclick="print()">Print</button></div>' if rows else "")
        + '<p class="muted sm">This is a record of vaccines already given. To know which vaccines are due, ask your doctor.</p>'
    )
    return A.page(body, "/health", True)


@app.post("/vaccines/add")
@A.authed
def vaccines_add():
    f = request.form
    clean = lambda k, n: " ".join((f.get(k) or "").split())[:n]
    person, vaccine, dose, note = clean("person", 80) or "Me", clean("vaccine", 80), clean("dose", 40), clean("note", 300)
    d = _day(f.get("given_on"))
    if not vaccine:
        return A.go("/vaccines", "Write the vaccine's name.", True)
    if not d or d > A.now().date() or d.year < 1900:
        return A.go("/vaccines", "That date is not valid.", True)
    if person != "Me" and person not in [m["name"] for m in ak_tools.members()]:
        person = "Me"
    try:
        A.db("POST", "vaccinations", body={"person": person, "vaccine": vaccine, "dose": dose or None, "given_on": d.isoformat(),
                                           "note": note or None}, prefer="return=minimal")
    except A.Fail as x:
        if x.status == 401:
            raise
        return A.go("/vaccines", "You can keep up to 300 records." if "up to" in x.msg else "Could not save. Please try again.", True)
    return A.go("/vaccines", "Saved")


@app.post("/vaccines/<int:vid>/delete")
@A.authed
def vaccines_delete(vid):
    A.db("DELETE", "vaccinations", {"id": f"eq.{vid}", "user_id": f"eq.{uid()}"}, prefer="return=minimal")
    return A.go("/vaccines", "Deleted")


# ------------------------------------------------------------------ report for my doctor
DEC = {"temperature": 1, "weight": 1}


def fmt_v(kind, x):
    d = DEC.get(kind, 0)
    return f"{x:.{d}f}" if d else f"{round(x)}"


def adherence(meds, logs, days=14):
    """(ticked, due) for each active medicine over the last `days` days, counting only times already passed today."""
    nowl = A.now()
    td = nowl.date()
    hm = nowl.strftime("%H:%M")
    have = {(l["medicine_id"], l["slot"], str(l["taken_on"])[:10]) for l in logs}
    out = {}
    for m in meds:
        if not m.get("active") or not m.get("times"):
            continue
        start = max(td - timedelta(days=days - 1), A.parse_ts(m["created_at"]).date() if m.get("created_at") else td)
        due = ok = 0
        d = start
        while d <= td:
            for t in m["times"]:
                if d == td and t > hm:
                    continue
                if d == start and m.get("created_at") and d == A.parse_ts(m["created_at"]).date() and t < A.parse_ts(m["created_at"]).strftime("%H:%M"):
                    continue
                due += 1
                ok += (m["id"], t, d.isoformat()) in have
            d += timedelta(days=1)
        out[m["id"]] = (ok, due)
    return out


@app.get("/report")
@A.authed
def doctor_report():
    from ak_plus import abha_fmt  # loaded after this module
    days = 90 if request.args.get("days") == "90" else 30
    nowl = A.now()
    since = nowl - timedelta(days=days)
    since90 = (nowl - timedelta(days=90)).isoformat()
    d14 = (nowl.date() - timedelta(days=13)).isoformat()
    sday = since.date().isoformat()
    me = uid()
    prof, vit, meds, logs, pulse, water, notes = A.par(
        lambda: (A.db_get("profiles", user_id=f"eq.{me}") or [{}])[0],
        lambda: A.db_get("vitals", user_id=f"eq.{me}", measured_at=f"gte.{since90}", order="measured_at.desc", limit="1500"),
        lambda: A.db_get("medicines", user_id=f"eq.{me}", order="created_at"),
        lambda: A.db_get("medicine_logs", user_id=f"eq.{me}", taken_on=f"gte.{d14}", select="medicine_id,slot,taken_on", limit="3000"),
        lambda: A.db_get("pulse_logs", user_id=f"eq.{me}", day=f"gte.{sday}", select="day,score"),
        lambda: A.db_get("water_logs", user_id=f"eq.{me}", day=f"gte.{sday}"),
        lambda: A.db_get("visit_notes", user_id=f"eq.{me}", order="created_at.desc", limit="3", select="doctor,diagnosis,created_at"),
    )
    inr = [v for v in vit if A.parse_ts(v["measured_at"]) >= since]
    age = ak_tools.age_of(prof.get("birth_date")) if prof.get("birth_date") else None
    fact = lambda lab, val: f'<div><small>{lab}</small><b>{val}</b></div>'
    top = (
        f'<div class="rep-top"><div><b style="font-size:20px">{esc(g.user.get("name") or "Patient")}</b>'
        f'<div class="muted sm"><span>Health summary</span> · {day_word(since.date())} – {day_word(nowl.date())}</div></div>'
        f'<div class="muted sm">AK Healthcare · <span>Made on</span> {day_word(nowl.date())}</div></div>'
        '<div class="facts" style="margin-top:10px">'
        + fact("Age", f"{age}" if age is not None else "—")
        + fact("Blood group", esc(prof.get("blood_group") or "—"))
        + fact("Allergies", esc(prof.get("allergies") or "None recorded"))
        + (fact("Medical conditions", esc(prof["conditions"])) if prof.get("conditions") else "")
        + (fact("ABHA", f'<span class="mono">{esc(abha_fmt(prof.get("abha_number")) or prof.get("abha_address") or "")}</span>')
           if prof.get("abha_number") or prof.get("abha_address") else "")
        + "</div>")
    # readings
    trs = ""
    for k, (lab, unit) in A.KINDS.items():
        vs = [v for v in inr if v["kind"] == k]
        if not vs:
            continue
        if k == "blood_pressure":
            pairs = [(float(v["value"]), float(v.get("value2") or 0)) for v in vs]
            avg = (sum(p[0] for p in pairs) / len(pairs), sum(p[1] for p in pairs) / len(pairs))
            hi = max(pairs)
            lo = min(pairs)
            st = A.status(k, avg[0], avg[1])
            cell = lambda p: f"{round(p[0])}/{round(p[1])}"
            avg_s, lo_s, hi_s, last_s = cell(avg), cell(lo), cell(hi), cell(pairs[0])
        else:
            xs = [float(v["value"]) for v in vs]
            av = sum(xs) / len(xs)
            st = A.status(k, av)
            avg_s, lo_s, hi_s, last_s = (fmt_v(k, x) for x in (av, min(xs), max(xs), xs[0]))
        chip = f' <span class="chip {st[1]}">{st[0]}</span>' if st else ""
        when = day_word(A.parse_ts(vs[0]["measured_at"]).date())
        trs += (f'<div class="rd"><div class="between"><div><b>{lab}</b> <span class="muted sm">{unit}</span></div>'
                f'<div class="muted sm">{len(vs)} <span>{"reading" if len(vs) == 1 else "readings"}</span></div></div>'
                f'<div><span class="muted sm">Average</span> <b class="big2">{avg_s}</b>{chip}</div>'
                f'<div class="muted sm"><span>Lowest – highest</span> <b>{lo_s} – {hi_s}</b> · <span>Latest</span> <b>{last_s}</b> ({when})</div></div>')
    extra = ""
    wt = [v for v in inr if v["kind"] == "weight"]
    if len(wt) >= 2:
        ch = float(wt[0]["value"]) - float(wt[-1]["value"])
        extra += f'<p class="sm"><span>Weight change:</span> <b>{"+" if ch > 0 else ""}{ch:.1f} kg</b></p>'
    a1 = est_a1c([v for v in vit if v["kind"] == "glucose"])
    if a1:
        extra += (f'<p class="sm"><span>Estimated HbA1c (last 3 months):</span> <b>{a1[0]}%</b> <span class="muted">'
                  f'({a1[1]} <span>readings</span>)</span></p>')
    read_card = ('<div class="card"><h3>Readings</h3>'
                 + (f'{trs}{extra}'
                    if trs else '<p class="muted sm">No readings saved in this time.</p>') + "</div>")
    # medicines
    adh = adherence(meds, logs)
    mrows = ""
    for m in meds:
        if not m.get("active"):
            continue
        ok, due = adh.get(m["id"], (0, 0))
        pct = f'{round(ok / due * 100)}%' if due else "—"
        times = ", ".join(A.t12(t) for t in m.get("times") or []) or "When needed"
        mrows += (f'<tr><td><b>{esc(m["name"])}</b><div class="muted sm">{esc(m.get("dose") or "")}</div></td><td>{times}</td>'
                  f'<td class="n">{pct}<div class="muted sm">{ok}/{due}</div></td></tr>')
    med_card = ('<div class="card"><h3>Medicines</h3>'
                + (f'<div style="overflow-x:auto"><table class="rtable"><thead><tr><th>Medicine</th><th>Times</th><th>Doses ticked, last 14 days</th></tr></thead>'
                   f'<tbody>{mrows}</tbody></table></div><p class="muted sm">Ticked in the app by the patient. A dose not ticked may still have been taken.</p>'
                   if mrows else '<p class="muted sm">No medicines on the list.</p>') + "</div>")
    # check-ins and water
    more = ""
    if pulse:
        more += (f'<p class="sm"><span>Daily check-ins:</span> <b>{len(pulse)}</b> · <span>average score</span> '
                 f'<b>{round(sum(int(p.get("score") or 0) for p in pulse) / len(pulse))}</b>/100</p>')
    if water:
        more += (f'<p class="sm"><span>Water:</span> <b>{sum(int(w["glasses"]) for w in water) / len(water):.1f}</b> '
                 f'<span>glasses a day on average</span> ({len(water)} <span>{"day logged" if len(water) == 1 else "days logged"}</span>)</p>')
    try:
        import ak_well  # loaded after this module
        more += ak_well.report_lines(me, sday)
    except Exception:
        pass
    more_card = f'<div class="card"><h3>Daily habits</h3>{more}</div>' if more else ""
    try:  # Smart health checks the patient saved for themselves (ak_chkhist, 2026-12-28)
        hc_card = __import__("ak_chkhist").report_card(me, since.isoformat())
    except Exception:
        hc_card = ""
    dn = {k: v[0] for k, v in ak_visit.ak_doctors.DOCS.items()}
    nrows = "".join(
        f'<div class="item"><div><b>{esc(n.get("diagnosis") or "Consultation")}</b><div class="muted sm">{esc(dn.get(n["doctor"], ""))} · '
        f'{day_word(A.parse_ts(n["created_at"]).date())}</div></div></div>' for n in notes)
    notes_card = f'<div class="card"><h3>Notes from AK Healthcare doctors</h3>{nrows}</div>' if nrows else ""
    seg = (f'<div class="seg noprint" role="group" aria-label="Time"><a href="/report?days=30" class="{"on" if days == 30 else ""}"'
           f'{" aria-current=true" if days == 30 else ""}>30 days</a>'
           f'<a href="/report?days=90" class="{"on" if days == 90 else ""}"{" aria-current=true" if days == 90 else ""}>90 days</a></div>')
    body = (
        "<h2>Report for my doctor</h2><p class=\"muted noprint\">Your readings and medicines on one page. Print it, or save it as a PDF, "
        "and show it to any doctor.</p>"
        + f'<div class="row noprint" style="justify-content:space-between">{seg}<button class="btn sm" onclick="print()">Print or save as PDF</button></div>'
        + f'<div class="rep"><div class="card">{top}</div>{read_card}{med_card}{more_card}{hc_card}{notes_card}'
        '<p class="muted sm">Made by AK Healthcare from readings and ticks the patient entered or a device sent. It is not a diagnosis.</p></div>'
    )
    return A.page(MORE_CSS + body, "/health", True)


# ------------------------------------------------------------------ menus, page headers
ICONS = {
    "/water": "M5 3h14l-2 18H7zM6 9h12",
    "/cycle": "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4M12 13.5c.8-1 2.5-.6 2.5.8 0 1.3-2.5 2.7-2.5 2.7s-2.5-1.4-2.5-2.7c0-1.4 1.7-1.8 2.5-.8z",
    "/vaccines": "M18 2l4 4M17 7l3-3M19 9l-8.7 8.7a2 2 0 0 1-2.8 0l-1.2-1.2a2 2 0 0 1 0-2.8L15 5M9 11l4 4M5 19l-3 3M14 4l6 6",
    "/risk": "M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11zM9.5 14l2 2 3.5-3.5",
    "/report": "M6 3h8l4 4v14H6zM14 3v4h4M9 17v-3M12 17v-6M15 17v-4",
    "/buddies": ak_home.I_TEAM,
}
SUBS = {
    "/water": "How much water you drink each day.",
    "/cycle": "Track your periods and see when the next one may come.",
    "/vaccines": "Vaccines you and your family have had.",
    "/risk": "Know your risk of type 2 diabetes in a minute.",
    "/report": "Your readings and medicines on one page, for any doctor.",
    "/buddies": "A family member is told if you miss a dose.",
}
for _p, _d in ICONS.items():
    A.PAGE_ICONS.setdefault(_p, _d)
for _p, _s in SUBS.items():
    A.PAGE_SUBS.setdefault(_p, _s)
A.TAB_GROUPS["/health"] = tuple(A.TAB_GROUPS["/health"]) + ("water", "cycle", "vaccines", "risk", "report", "buddies")
for _t in (("water", "water_logs", "day.desc"), ("periods", "cycle_logs", "start_date.desc"), ("vaccines", "vaccinations", "given_on.desc"),
           ("family_alerts", "med_buddies", "created_at"), ("clinic_arrivals", "visit_arrivals", "arrived_at.desc")):
    if _t not in A.EXPORT_TABLES:
        A.EXPORT_TABLES.append(_t)
