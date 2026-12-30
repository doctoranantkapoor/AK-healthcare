"""Sleep log, walking and exercise log, and calm breathing (2026-12-06).

From the comparison with Samsung Health, Fitbit, Google Fit, Cult.fit, Ultrahuman, Wysa, Headspace and Calm:
- /sleep   hours slept each night and how it felt (`sleep_logs`, one row a day). Most adults need 7 to 9 hours.
- /move    active minutes (and steps, if the phone counts them) each day (`activity_logs`). WHO: 150 minutes a week.
- /breathe a guided slow-breathing exercise (in 4 s, out 6 s). Nothing is stored.
Migration: supabase/migrations/20261206170000_sleep_activity.sql. No medicine is ever named (no-blame rule).
"""
from datetime import timedelta

from flask import g, request

import ak_app as A
import ak_home as H
from ak_app import app

I_MOON = "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"
I_WALK = ("M4 16v-2.38C4 11.5 2.97 10.5 3 8c.03-2.72 1.49-6 4.5-6C9.37 2 10 3.8 10 5.5c0 3.11-2 5.66-2 8.68V16a2 2 0 1 1-4 0z"
          "M20 20v-2.38c0-2.12 1.03-3.12 1-5.62-.03-2.72-1.49-6-4.5-6C14.63 6 14 7.8 14 9.5c0 3.11 2 5.66 2 8.68V20a2 2 0 1 0 4 0zM16 17h4M4 13h4")
I_WIND = "M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2M9.6 4.6A2 2 0 1 1 11 8H2M12.6 19.4A2 2 0 1 0 14 16H2"
WEEK_GOAL = 150
QUALITY = {1: "Badly", 2: "Okay", 3: "Well"}


def uid():
    return g.user["id"]


def day_label(d, today):
    if d == today:
        return "Today"
    return "Yesterday" if d == today - timedelta(days=1) else f'<span>{d.strftime("%a")}</span> {d.day}'  # the day word alone, for Hindi


def hm(hours):
    """7.25 -> '7 h 15 min'."""
    mins = round(float(hours) * 60)
    h, m = divmod(mins, 60)
    return f"{h} <span>h</span>" + (f" {m} <span>min</span>" if m else "")


def last_days(table, n=7):
    since = (A.now().date() - timedelta(days=n - 1)).isoformat()
    rows = A.db_get(table, user_id=f"eq.{uid()}", day=f"gte.{since}", order="day.desc")
    return {r["day"]: r for r in rows}


def upsert(table, day, patch):
    cur = A.db_get(table, user_id=f"eq.{uid()}", day=f"eq.{day}", select="day")
    if cur:
        A.db("PATCH", table, {"user_id": f"eq.{uid()}", "day": f"eq.{day}"}, patch, "return=minimal")
    else:
        A.db("POST", table, body={"day": day, **patch}, prefer="return=minimal")


def week_rows(data, num, show, goal_of_bar, today):
    """The last 7 days, newest first: label, bar (num / goal_of_bar), shown value (or a dash when nothing was logged)."""
    out = ""
    for i in range(7):
        d = today - timedelta(days=i)
        r = data.get(d.isoformat())
        w = min(100, round(num(r) / goal_of_bar * 100)) if r else 0
        out += (f'<div class="wl-row"><span>{day_label(d, today)}</span><div class="wl-bar"><i style="width:{w}%"></i></div>'
                + (f'<b class="mono">{show(r)}</b>' if r else '<b class="mono muted">—</b>') + "</div>")
    return out


# ------------------------------------------------------------------ sleep
def sleep_msg(avg):
    if avg < 6:
        return "Less than 6 hours a night is too little for most adults. Try going to bed 30 minutes earlier."
    if avg < 7:
        return "A little short. Most adults need 7 to 9 hours of sleep."
    if avg <= 9.5:
        return "Good. Most adults need 7 to 9 hours of sleep."
    return "You sleep a lot. If you still feel tired after a long sleep, tell your doctor."


@app.get("/sleep")
@A.authed
def sleep_page():
    data = last_days("sleep_logs")
    today = A.now().date()
    cur = data.get(today.isoformat())
    hrs = float(cur["hours"]) if cur else 7.0
    h0, m0 = divmod(round(hrs * 60), 60)
    m0 = min((0, 15, 30, 45), key=lambda x: abs(x - m0))
    q0 = (cur or {}).get("quality")
    hsel = "".join(f'<option value="{h}"{" selected" if h == h0 else ""}>{h}</option>' for h in range(0, 15))
    msel = "".join(f'<option value="{m}"{" selected" if m == m0 else ""}>{m}</option>' for m in (0, 15, 30, 45))
    qbtn = "".join(f'<label class="wl-q"><input type="radio" name="q" value="{k}"{" checked" if q0 == k else ""}><span>{v}</span></label>'
                   for k, v in QUALITY.items())
    form = (
        '<form method="post" action="/sleep/save" class="card form"><h3>How long did you sleep?</h3>'
        f'<div class="two"><label>Hours<select name="h">{hsel}</select></label><label>Minutes<select name="m">{msel}</select></label></div>'
        f'<fieldset class="wl-qs"><legend>How did you sleep?</legend>{qbtn}</fieldset>'
        '<label>Which night?<select name="night"><option value="0">Last night</option><option value="1">The night before</option></select></label>'
        f'<button class="btn">{"Update" if cur else "Save"}</button></form>'
    )
    logged = [float(r["hours"]) for r in data.values()]
    summary = ""
    if logged:
        avg = sum(logged) / len(logged)
        good = sum(1 for x in logged if x >= 7)
        summary = (
            '<div class="card"><h3>Last 7 nights</h3>'
            f'<div class="wl-big"><b>{hm(avg)}</b> <span>a night on average</span></div>'
            f'<p class="sm">{good} <span>of</span> {len(logged)} <span>{"night" if len(logged) == 1 else "nights"} with 7 hours or more</span></p>'
            f'<p class="sm"><b>{sleep_msg(avg)}</b></p>'
            + week_rows(data, lambda r: float(r["hours"]), lambda r: hm(r["hours"]), 9, today)
            + "</div>")
    body = (
        "<h2>Sleep</h2>"
        + form + summary
        + '<details class="card"><summary><b>For better sleep</b></summary><ul class="muted sm wl-tips">'
        "<li>Go to bed and wake up at the same time every day, also on holidays.</li>"
        "<li>Put the phone and TV away 30 minutes before bed.</li>"
        "<li>No tea, coffee or cola after 4 PM.</li>"
        "<li>Eat dinner at least 2 hours before bed.</li>"
        "<li>Get some morning sunlight and move during the day.</li>"
        "<li>Keep the bedroom dark, quiet and cool.</li></ul></details>"
        '<div class="card"><h3>Tell your doctor if…</h3><ul class="sm wl-tips">'
        "<li>you snore loudly, or someone sees you stop breathing in your sleep</li>"
        "<li>you feel very sleepy in the day, even after a full night</li>"
        "<li>you cannot sleep most nights for more than 3 weeks</li></ul>"
        '<a class="btn ghost sm" href="/visits?service=anil#book">Book Dr. Anil Kapoor</a></div>'
        '<p class="muted sm">Most adults need 7 to 9 hours. Children and teenagers need more.</p>'
    )
    return A.page(body, "/health", True)


@app.post("/sleep/save")
@A.authed
def sleep_save():
    try:
        h, m = int(request.form.get("h", "")), int(request.form.get("m", "0"))
        night = int(request.form.get("night", "0"))
    except ValueError:
        return A.go("/sleep", "Please pick the hours.", True)
    if not (0 <= h <= 14 and m in (0, 15, 30, 45) and night in (0, 1)):
        return A.go("/sleep", "Please pick the hours.", True)
    q = request.form.get("q")
    quality = int(q) if q in ("1", "2", "3") else None
    day = (A.now().date() - timedelta(days=night)).isoformat()
    upsert("sleep_logs", day, {"hours": round(h + m / 60, 2), "quality": quality})
    return A.go("/sleep", "Sleep saved.")


# ------------------------------------------------------------------ walking and exercise
@app.get("/move")
@A.authed
def move_page():
    data = last_days("activity_logs")
    today = A.now().date()
    cur = data.get(today.isoformat()) or {}
    mins = int(cur.get("minutes") or 0)
    steps = cur.get("steps")
    week = sum(int(r["minutes"]) for r in data.values())
    pct = min(100, round(week / WEEK_GOAL * 100))
    if week >= WEEK_GOAL:
        msg = "<b>You reached 150 minutes this week. Well done!</b>"
    else:
        msg = f'<b>{WEEK_GOAL - week}</b> <span>more minutes to reach 150. A 20-minute walk every day gets you there.</span>'
    body = (
        "<h2>Walking and exercise</h2>"
        '<div class="card"><div class="lbl">Today</div>'
        f'<div class="wl-big"><b>{mins}</b> <span>{"minute" if mins == 1 else "minutes"}</span>'
        + (f' · <b class="wl-steps">{int(steps):,}</b> <span>steps</span>' if steps else "") + "</div>"
        '<div class="wl-btns">'
        + "".join(f'<form class="inline" method="post" action="/move/add"><input type="hidden" name="d" value="{d}">'
                  f'<button class="btn{" ghost" if d < 30 else ""}">+ {d} <span>min</span></button></form>' for d in (10, 30))
        + "</div>"
        '<details><summary class="sm"><b>Type the exact minutes and steps</b></summary>'
        '<form method="post" action="/move/save" class="form" style="margin-top:10px">'
        f'<div class="two"><label>Minutes today<input name="minutes" type="number" inputmode="numeric" min="0" max="720" value="{mins}" required></label>'
        f'<label>Steps today (optional)<input name="steps" type="number" inputmode="numeric" min="0" max="100000" value="{steps if steps else ""}"></label></div>'
        '<button class="btn sm">Save</button></form>'
        '<p class="muted sm">Many phones count steps in their own health app. Copy the number here.</p></details></div>'
        '<div class="card"><h3>Last 7 days</h3>'
        f'<div class="wl-big"><b>{week}</b> <span>of</span> {WEEK_GOAL} <span>minutes</span></div>'
        f'<div class="wl-bar wl-bar-lg" role="progressbar" aria-valuenow="{week}" aria-valuemin="0" aria-valuemax="{WEEK_GOAL}" '
        f'aria-label="Active minutes in the last 7 days"><i style="width:{pct}%"></i></div><p class="sm">{msg}</p>'
        + week_rows(data, lambda r: int(r["minutes"]), lambda r: int(r["minutes"]), 30, today) + "</div>"
        '<div class="card"><h3>What counts</h3><p class="sm">Anything that makes you breathe a little faster but still lets you talk: '
        "brisk walking, cycling, dancing, yoga, swimming, climbing stairs, sports, or heavy housework.</p>"
        '<p class="muted sm">Adults: at least 150 minutes a week (WHO). Children and teenagers: about 60 minutes every day.</p></div>'
        '<p class="muted sm">If you have a heart or lung problem, are pregnant, or are just starting after a long break, ask your doctor what is safe. '
        "Stop and call 108 if you get chest pain, feel faint or are very short of breath.</p>"
    )
    return A.page(body, "/health", True)


def _today_row():
    cur = A.db_get("activity_logs", user_id=f"eq.{uid()}", day=f"eq.{A.today()}")
    return cur[0] if cur else {}


@app.post("/move/add")
@A.authed
def move_add():
    d = 30 if request.form.get("d") == "30" else 10
    cur = _today_row()
    upsert("activity_logs", A.today(), {"minutes": min(720, int(cur.get("minutes") or 0) + d), "steps": cur.get("steps")})
    return A.go("/move", f"Added {d} minutes.")


@app.post("/move/save")
@A.authed
def move_save():
    try:
        mins = int(request.form.get("minutes", ""))
        st = request.form.get("steps", "").strip()
        steps = int(st) if st else None
    except ValueError:
        return A.go("/move", "Please type numbers only.", True)
    if not (0 <= mins <= 720) or (steps is not None and not 0 <= steps <= 100000):
        return A.go("/move", "Please check the numbers.", True)
    upsert("activity_logs", A.today(), {"minutes": mins, "steps": steps})
    return A.go("/move", "Saved.")


# ------------------------------------------------------------------ calm breathing (nothing stored)
@app.get("/breathe")
@A.authed
def breathe_page():
    body = (
        "<h2>Calm breathing</h2>"
        '<div class="card wl-br"><div class="wl-ring" aria-hidden="true"><div class="wl-ball" id="brb"></div></div>'
        '<div class="wl-say" role="status" aria-live="polite"><span id="br-ready">Sit comfortably and press Start.</span>'
        '<span id="br-in" hidden>Breathe in…</span><span id="br-out" hidden>Breathe out slowly…</span>'
        '<span id="br-done" hidden>Well done. Notice how you feel now.</span></div>'
        '<div class="wl-left mono" id="brt" aria-hidden="true"></div>'
        '<fieldset class="wl-qs"><legend>How long?</legend>'
        + "".join(f'<label class="wl-q"><input type="radio" name="brm" value="{n}"{" checked" if n == 2 else ""}><span>{n} <span>min</span></span></label>'
                  for n in (1, 2, 5))
        + '</fieldset><div class="row" style="justify-content:center"><button class="btn" id="brgo" type="button">Start</button>'
        '<button class="btn ghost" id="brstop" type="button" hidden>Stop</button></div>'
        '<label class="tick-row wl-vib"><input type="checkbox" id="brvib"><span>Vibrate when it changes (for closed eyes)</span></label></div>'
        '<div class="card"><h3>How to do it</h3><ul class="sm wl-tips">'
        "<li>Breathe in gently through your nose while the circle grows (4 seconds).</li>"
        "<li>Breathe out slowly through your mouth while it shrinks (6 seconds).</li>"
        "<li>Let your shoulders drop. If you feel dizzy, stop and breathe normally.</li></ul></div>"
        + H.rows((("/mind", H.I_MIND, "Mood and stress check", "Private questions doctors use, 2 minutes"),
                  ("/pulse", H.I_SMILE, "Daily check-in", "How you feel today, in four taps")))
        + '<p class="muted sm">Feeling very low or thinking of harming yourself? Call Tele-MANAS on <b>14416</b> (free, any time) or <b>108</b>.</p>'
    )
    return A.page(body, "/health", True, BREATHE_JS)


BREATHE_JS = """<script>(function(){
var ball=document.getElementById('brb'),go=document.getElementById('brgo'),stop=document.getElementById('brstop'),left=document.getElementById('brt'),
vib=document.getElementById('brvib'),IN=4000,OUT=6000,t=null,tick=null,end=0,lock=null;
function say(id){['br-ready','br-in','br-out','br-done'].forEach(function(k){document.getElementById(k).hidden=k!==id;});}
function buzz(){if(vib.checked&&navigator.vibrate)navigator.vibrate(40);}
function phase(inhale){if(Date.now()>=end){finish(true);return;}
 ball.style.transitionDuration=(inhale?IN:OUT)+'ms';ball.className='wl-ball '+(inhale?'big':'');say(inhale?'br-in':'br-out');buzz();
 t=setTimeout(function(){phase(!inhale);},inhale?IN:OUT);}
function show(){var s=Math.max(0,Math.round((end-Date.now())/1000));left.textContent=Math.floor(s/60)+':'+('0'+s%60).slice(-2);}
function finish(done){clearTimeout(t);clearInterval(tick);ball.style.transitionDuration='800ms';ball.className='wl-ball';
 go.hidden=false;stop.hidden=true;left.textContent='';say(done?'br-done':'br-ready');if(lock){lock.release().catch(function(){});lock=null;}}
go.onclick=function(){var m=+(document.querySelector('input[name=brm]:checked')||{value:2}).value;end=Date.now()+m*60000;
 go.hidden=true;stop.hidden=false;show();tick=setInterval(show,1000);
 if(navigator.wakeLock)navigator.wakeLock.request('screen').then(function(l){lock=l;}).catch(function(){});phase(true);};
stop.onclick=function(){finish(false);};
})();</script>"""


# ------------------------------------------------------------------ hub rows, report, export, styles
def hub_rows():
    return (("/sleep", I_MOON, "Sleep", "How many hours you slept"),
            ("/move", I_WALK, "Walking and exercise", "Active minutes, goal 150 a week"),
            ("/breathe", I_WIND, "Calm breathing", "Two minutes to slow down and relax"))


def report_lines(me, sday):
    """Lines for the report for my doctor: sleep and activity in the chosen time."""
    sl, ac = A.par(lambda: A.db_get("sleep_logs", user_id=f"eq.{me}", day=f"gte.{sday}", select="hours"),
                   lambda: A.db_get("activity_logs", user_id=f"eq.{me}", day=f"gte.{sday}", select="minutes,steps"))
    out = ""
    if sl:
        avg = sum(float(r["hours"]) for r in sl) / len(sl)
        out += (f'<p class="sm"><span>Sleep:</span> <b>{hm(avg)}</b> <span>a night on average</span> '
                f'({len(sl)} <span>{"night logged" if len(sl) == 1 else "nights logged"}</span>)</p>')
    if ac:
        avg = sum(int(r["minutes"]) for r in ac) / len(ac)
        st = [int(r["steps"]) for r in ac if r.get("steps")]
        out += (f'<p class="sm"><span>Active minutes:</span> <b>{round(avg)}</b> <span>a day on average</span> '
                f'({len(ac)} <span>{"day logged" if len(ac) == 1 else "days logged"}</span>)'
                + (f' · <span>steps</span> <b>{round(sum(st) / len(st)):,}</b> <span>a day</span>' if st else "") + "</p>")
    return out


def ai_lines(sleep, moves):
    """For the AI's patient record (no names)."""
    L = []
    if sleep:
        L.append("Sleep logged in the last 7 days (hours a night): " + ", ".join(f"{r['day']}: {float(r['hours']):g}" for r in sleep))
    if moves:
        L.append("Active minutes logged in the last 7 days: " + ", ".join(f"{r['day']}: {r['minutes']}" for r in moves))
    return L


for _p, _d in (("/sleep", I_MOON), ("/move", I_WALK), ("/breathe", I_WIND)):
    A.PAGE_ICONS.setdefault(_p, _d)
A.PAGE_SUBS.setdefault("/sleep", "How many hours you sleep, night by night.")
A.PAGE_SUBS.setdefault("/move", "Your active minutes. The goal is 150 a week.")
A.PAGE_SUBS.setdefault("/breathe", "Slow breathing to calm your body and mind.")
A.TAB_GROUPS["/health"] = tuple(A.TAB_GROUPS["/health"]) + ("sleep", "move", "breathe")
for _t in (("sleep", "sleep_logs", "day.desc"), ("activity", "activity_logs", "day.desc")):
    if _t not in A.EXPORT_TABLES:
        A.EXPORT_TABLES.append(_t)
A.CSS_PARTS.append(
    ".wl-big{font-size:18px;font-weight:700}.wl-big b{font-size:42px;color:var(--brand);line-height:1}.wl-big .wl-steps{font-size:26px}"
    ".wl-bar{height:9px;border-radius:99px;background:#FBEEF2;overflow:hidden}.wl-bar i{display:block;height:100%;background:#8E1C42;border-radius:99px}"
    ".wl-bar-lg{height:12px;margin:10px 0}"
    ".wl-row{display:grid;grid-template-columns:86px 1fr auto;gap:10px;align-items:center;padding:6px 0;font-size:14px}"
    ".wl-row b{min-width:36px;text-align:right}"
    ".wl-btns{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}.wl-btns .btn{min-width:110px;font-size:18px}"
    ".wl-qs{border:0;padding:0;margin:0;display:flex;flex-wrap:wrap;gap:8px}.wl-qs legend{font-weight:700;font-size:14px;color:#6C5960;margin-bottom:6px;padding:0}"
    ".wl-q{display:inline-flex}.wl-q input{position:absolute;opacity:0;width:1px;height:1px}"
    ".wl-q>span{border:1.5px solid #EEDFE0;border-radius:99px;padding:9px 18px;font-weight:700;cursor:pointer;background:#fff}"
    ".wl-q input:checked+span{background:#8E1C42;border-color:#8E1C42;color:#fff}"
    ".wl-q input:focus-visible+span{outline:3px solid #6E1534;outline-offset:2px}"
    ".wl-tips{margin:8px 0 0;padding-left:18px;display:grid;gap:6px}"
    ".wl-br{display:grid;justify-items:center;text-align:center;gap:14px}"
    ".wl-ring{width:220px;height:220px;border-radius:50%;background:#FFF8F4;border:2px solid #EEDFE0;display:grid;place-items:center}"
    ".wl-ball{width:200px;height:200px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#B5386A,#6E1534);"
    "transform:scale(.45);transition:transform 800ms ease-in-out}"
    ".wl-ball.big{transform:scale(1)}"
    ".wl-say{font:800 22px/1.3 var(--display);min-height:30px}.wl-left{color:#6C5960;font-size:15px;min-height:20px}"
    ".wl-vib{flex-direction:row;align-items:center;gap:8px;font-size:14px}"
    "@media (prefers-reduced-motion:reduce){.wl-ball{transition:none!important}}"
)
