"""Small things that make the app easier, added 2026-12-02 after comparing it with Apollo 24|7, Practo, MyChart, Eka Care
and the NHS App:

- /family: people a patient books for (children, parents, partner). Private to that patient (table family_members,
  max 10). The booking forms ask "Who is this for?" (who_field / who_name) and the booking's patient name becomes e.g.
  "Riya Kapoor (7 years, child)" so the doctor knows who the patient is.
- /emergency-card: blood group, allergies, medicines and emergency contact on one screen, to print or keep as a
  lock-screen photo. Read from the patient's own private details; nothing new is stored.
- /bmi: BMI with the Asian (Indian) cut-offs, a healthy weight range and waist check. Nothing is stored; the height is
  remembered in a cookie on this phone. No medicine advice (no-blame rule).
- /call-test: try the camera and microphone before a video call. Nothing is recorded or sent.
- /share: share the app link (WhatsApp or the phone's share sheet).
"""
from datetime import date, datetime
from urllib.parse import quote

from flask import g, make_response, request

import ak_app as A
from ak_app import app, esc

RELATIONS = (("child", "Child"), ("spouse", "Husband or wife"), ("parent", "Parent"), ("sibling", "Brother or sister"),
             ("grandparent", "Grandparent"), ("other", "Other"))
SEXES = (("female", "Female"), ("male", "Male"), ("other", "Other"))
REL_WORDS = ("Grandchild", "Uncle", "Aunt", "Nephew", "Niece", "Cousin", "Father-in-law", "Mother-in-law", "Son-in-law",
             "Daughter-in-law", "Brother-in-law", "Sister-in-law", "Friend", "Caregiver", "Neighbour")


def rel_word(m):
    """A family member's relation in words: the typed one for "Other"."""
    return (m.get("relation_other") if m.get("relation") == "other" else None) or dict(RELATIONS).get(m.get("relation"), "")


def age_of(bd):
    try:
        b = date.fromisoformat(str(bd)[:10])
    except (TypeError, ValueError):
        return None
    t = A.now().date()
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))


def age_html(bd):
    """'7 <span>years</span>' so the word can be shown in Hindi."""
    t = age_txt(bd)
    n, _, word = t.partition(" ")
    return f"{n} <span>{word}</span>" if t else ""


def age_txt(bd):
    a = age_of(bd)
    if a is None:
        return ""
    if a >= 1:
        return f"{a} year" + ("s" if a != 1 else "")
    b = date.fromisoformat(str(bd)[:10])
    t = A.now().date()
    months = (t.year - b.year) * 12 + t.month - b.month - (t.day < b.day)
    return f"{max(months, 0)} month" + ("s" if months != 1 else "")


def members():
    try:
        return A.db_get("family_members", user_id=f"eq.{g.user['id']}", order="created_at")
    except A.Fail:
        return []


# ------------------------------------------------------------------ family
@app.get("/family")
@A.authed
def family_page():
    fam = members()
    rel = dict(RELATIONS)
    items = "".join(
        f'<div class="item"><div><b>{esc(m["name"])}</b><div class="muted sm"><span>{esc(rel_word(m))}</span>'
        + (f' · {age_html(m["birth_date"])}' if m.get("birth_date") else "") + '</div></div>'
        f'<form class="inline" method="post" action="/family/{m["id"]}/delete" onsubmit="return confirm(\'Remove this person?\')">'
        '<button class="btn ghost sm">Remove</button></form></div>' for m in fam)
    listing = f'<div class="card"><h3>Your family</h3>{items}</div>' if items else ""
    nxt = request.args.get("next", "")
    nxt = nxt if nxt in ("/visits", "/telehealth") else ""
    opts = "".join(f'<option value="{k}">{lab}</option>' for k, lab in RELATIONS)
    sx = "".join(f'<option value="{k}">{lab}</option>' for k, lab in SEXES)
    form = ("" if len(fam) >= 10 else
            '<form method="post" action="/family/add" class="card form"><h3>Add a family member</h3>'
            f'<input type="hidden" name="next" value="{nxt}">'
            '<label>Name<input name="name" required maxlength="80" autocomplete="off"></label>'
            f'<div class="two"><label>Relation<select name="relation" required data-other="relation_other">{opts}</select></label>'
            f'<label>Sex<select name="sex" data-other="sex_other"><option value="">Not set</option>{sx}</select></label></div>'
            + A.other_box("relation_other", "How are they related to you?", sugg=REL_WORDS, ph="For example: Grandchild")
            + A.other_box("sex_other", "Write it in your own words", sugg=A.SEX_WORDS, maxlen=30) +
            f'<label>Date of birth<input name="birth_date" type="date" max="{A.today()}"></label>'
            '<div class="muted sm">Only you can see this list. When you book for someone, the doctor sees their name and age.</div>'
            '<button class="btn">Add</button></form>')
    body = ("<h2>My family</h2><p class=\"muted\">Book appointments and video calls for your children, parents or partner from your own account.</p>"
            + listing + form)
    return A.page(body, "/account", True)


@app.post("/family/add")
@A.authed
def family_add():
    f = request.form
    name = " ".join(f.get("name", "").split())[:80]
    relation = f.get("relation") if f.get("relation") in dict(RELATIONS) else None
    bd = (f.get("birth_date") or "").strip()
    try:
        bdd = date.fromisoformat(bd) if bd else None
    except ValueError:
        bdd = None
        bd = "bad"
    if not name or not relation:
        return A.go("/family", "Write the name and choose the relation.", True)
    rel_other = A.other_val(f, "relation", "relation_other")
    if relation == "other" and not rel_other:
        return A.go("/family", "Write how they are related to you.", True)
    if bd and (not bdd or bdd > A.now().date() or bdd.year < 1900):
        return A.go("/family", "That date of birth is not valid.", True)
    row = {"name": name, "relation": relation, "birth_date": bdd.isoformat() if bdd else None,
           "sex": f.get("sex") if f.get("sex") in dict(SEXES) else None}
    if rel_other:
        row["relation_other"] = rel_other
    sex_other = A.other_val(f, "sex", "sex_other", 30)
    if sex_other:
        row["sex_other"] = sex_other
    r = A.http("POST", "/rest/v1/family_members", g.user["token"], data=A.json.dumps(row), headers={"Prefer": "return=minimal"})
    if not r.ok:
        return A.go("/family", "You can add up to 10 family members." if "10" in A.err_msg(r) else "Could not save. Try again.", True)
    nxt = f.get("next")
    if nxt in ("/visits", "/telehealth"):
        return A.go(nxt + ("#book" if nxt == "/visits" else ""), f"{name} added. Choose them under Who is this for?")
    return A.go("/family", "Added")


@app.post("/family/<int:fid>/delete")
@A.authed
def family_delete(fid):
    A.db("DELETE", "family_members", {"id": f"eq.{fid}", "user_id": f"eq.{g.user['id']}"}, prefer="return=minimal")
    return A.go("/family", "Removed")


def who_field(back="/visits"):
    """'Who is this for?' on the booking forms: me or a family member."""
    fam = members()
    if not fam:
        return (f'<div class="muted sm"><span>Booking for your child or parent?</span> '
                f'<a class="link" href="/family?next={back}">Add them to My family first</a></div>')
    rel = dict(RELATIONS)
    opts = "".join(f'<option value="{m["id"]}">{esc(m["name"])} ({esc(rel_word(m))})</option>' for m in fam)
    return (f'<label>Who is this for?<select name="who"><option value="me">Me ({esc(g.user.get("name") or "my account")})</option>{opts}</select></label>'
            f'<div class="muted sm"><a class="link" href="/family?next={back}">Add someone else</a></div>')


def who_name(form):
    """(patient name for the booking, error). None means the account holder."""
    w = form.get("who", "me")
    if w in ("", "me"):
        return None, None
    try:
        fid = int(w)
    except ValueError:
        return None, "Choose who the booking is for."
    m = next((x for x in members() if x["id"] == fid), None)
    if not m:
        return None, "Choose who the booking is for."
    bits = [b for b in (age_txt(m.get("birth_date")), rel_word(m).lower()) if b]
    return (m["name"] + (f" ({', '.join(bits)})" if bits else ""))[:120], None


# ------------------------------------------------------------------ emergency card
CARD_CSS = """<style>
.ecard{border-radius:22px;overflow:hidden;border:2px solid var(--brand);background:#fff;box-shadow:var(--shadow)}
.ecard .top{background:linear-gradient(145deg,#D32F2F,#B71C1C);color:#fff;padding:16px 18px;display:flex;justify-content:space-between;gap:10px;align-items:center}
.ecard .top b{font-size:20px;display:block}.ecard .top small{opacity:.9}
.ecard .top a{background:#fff;color:#B71C1C;border-radius:99px;padding:8px 14px;font-weight:800;text-decoration:none;white-space:nowrap}
.ecard .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:1px;background:var(--line)}
.ecard .cell{background:#fff;padding:12px 16px}.ecard .cell small{display:block;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:700}
.ecard .cell b{font-size:18px}.ecard .big b{font-size:28px;color:#B71C1C}
.ecard .wide{grid-column:1/-1}
@media print{header.bar,nav.tabs,.foot,.noprint,.toast,#dose-bn{display:none!important}body{background:#fff!important}}
</style>"""


@app.get("/emergency-card")
@A.authed
def emergency_card():
    import ak_plus  # ABHA and insurance lines (ak_plus is loaded after this module)
    p, meds = A.par(lambda: (A.db_get("profiles", user_id=f"eq.{g.user['id']}") or [{}])[0],
                    lambda: A.db_get("medicines", user_id=f"eq.{g.user['id']}", active="is.true", select="name,dose", order="created_at"))
    age = age_of(p.get("birth_date")) if p.get("birth_date") else None
    missing = [lab for k, lab in (("blood_group", "blood group"), ("allergies", "allergies"), ("emergency_phone", "emergency contact"))
               if not p.get(k)]
    meds_txt = ", ".join(esc(m["name"] + (f' {m["dose"]}' if m.get("dose") else "")) for m in meds) or '<span>None recorded</span>'
    ec = ""
    if p.get("emergency_phone"):
        ec = (f'<b>{esc(p.get("emergency_name") or "")}</b> <a class="link" href="tel:{esc(A.tel(p["emergency_phone"]))}">'
              f'{esc(A.fmt_phone(p["emergency_phone"]))}</a>')
    cell = lambda lab, val, cls="": f'<div class="cell {cls}"><small>{lab}</small><b>{val}</b></div>'
    card = (
        '<div class="ecard"><div class="top"><div><b>Emergency health card</b><small>AK Healthcare</small></div><a href="tel:112">Call 112</a></div><div class="grid">'
        + cell("Name", esc(g.user.get("name") or "—"), "wide")
        + cell("Blood group", esc(p.get("blood_group") or "—"), "big")
        + cell("Age", f"{age}" if age is not None else "—")
        + cell("Allergies", esc(p.get("allergies") or "None recorded"), "wide")
        + cell("Medicines", meds_txt, "wide")
        + cell("Emergency contact", ec or "—", "wide")
        + ak_plus.abha_cell() + ak_plus.insurance_cell()
        + "</div></div>"
    )
    hint = ""
    if missing:
        hint = ('<div class="card noprint"><b>Fill in your card</b><p class="muted sm">Some details are missing. Add your blood group, '
                'allergies and emergency contact on the Me page so helpers know what to do.</p><a class="btn sm" href="/account">Add my details</a></div>')
    body = ("<h2>Emergency card</h2><p class=\"muted\">Show this to a doctor or helper in an emergency.</p>" + card + hint
            + '<div class="card noprint"><h3>Keep it with you</h3><ul class="muted sm" style="margin:0;padding-left:18px">'
            "<li>Take a screenshot and keep it as your phone's lock-screen photo.</li>"
            "<li>Or print it and keep it in your wallet.</li></ul>"
            '<div class="row"><button class="btn ghost sm" onclick="print()">Print</button></div></div>')
    return A.page(CARD_CSS + body, "/health", True)


# ------------------------------------------------------------------ BMI
def bmi_band(b):
    """Asian (Indian consensus) cut-offs: lower than the WHO ones because the risk rises at a lower BMI."""
    if b < 18.5:
        return "Underweight", "warn", "Your weight is low for your height. Talk to your doctor about healthy ways to gain weight."
    if b < 23:
        return "Healthy weight", "good", "Your weight is healthy for your height. Keep up regular meals and activity."
    if b < 25:
        return "Overweight", "warn", "A little above the healthy range for Indian adults. More walking and fewer sweets and fried foods help."
    return "Obese", "bad", "Well above the healthy range. Talk to your doctor about a weight plan that is safe for you."


@app.get("/bmi")
@A.authed
def bmi_page():
    a = request.args
    vit = [v for v in A.load_vitals() if v["kind"] == "weight"]
    w_default = A.num(vit[0]["value"]) if vit else ""
    h_cookie = request.cookies.get("akh", "")

    def f(name, lo, hi):
        try:
            v = float(a.get(name, "") or 0)
        except ValueError:
            return None
        return v if lo <= v <= hi else None
    cm = f("cm", 50, 250)
    if not cm and (a.get("ft") or a.get("in")):
        ft, inch = f("ft", 1, 8) or 0, f("in", 0, 11.99) or 0
        cm = round((ft * 12 + inch) * 2.54, 1) if ft else None
    kg = f("kg", 2, 350)
    waist = f("waist", 30, 250)
    sex = a.get("sex", "")
    result = ""
    if a and (not cm or not kg):
        result = '<div class="card"><p class="muted">Enter your height and weight.</p></div>'
    elif cm and kg:
        b = kg / (cm / 100) ** 2
        word, cls, tip = bmi_band(b)
        lo, hi = 18.5 * (cm / 100) ** 2, 22.9 * (cm / 100) ** 2
        w_line = ""
        if waist and sex in ("male", "female"):
            limit = 90 if sex == "male" else 80
            w_line = (f'<p class="sm"><b><span>Waist</span> {A.num(waist)} cm</b> · <span>The healthy limit is</span> {limit} cm. ' + (
                '<span>Fat around the belly raises the risk of diabetes and heart disease. Ask your doctor at your next visit.</span>'
                if waist >= limit else '<span>Within the healthy limit. Good.</span>') + "</p>")
        result = (f'<div class="card"><div class="between"><div><div class="lbl">Your BMI</div><b style="font-size:34px">{b:.1f}</b></div>'
                  f'<span class="chip {cls}">{word}</span></div>'
                  f'<p class="sm">{tip}</p>'
                  f'<p class="muted sm"><span>A healthy weight for your height:</span> <b>{lo:.0f} to {hi:.0f} kg</b></p>{w_line}'
                  '<p class="muted sm">BMI does not apply to children, pregnant women or very muscular people. It is a guide, not a diagnosis.</p>'
                  f'<a class="btn ghost sm" href="/vitals">Save my weight as a reading</a></div>')
    sx = "".join(f'<option value="{k}"{" selected" if sex == k else ""}>{lab}</option>' for k, lab in SEXES[:2])
    body = (
        "<h2>BMI and healthy weight</h2>"
        + result
        + '<form method="get" class="card form"><h3>Check your BMI</h3>'
        f'<div class="two"><label>Height in cm<input name="cm" type="number" inputmode="decimal" step="0.1" min="50" max="250" value="{esc(a.get("cm") or h_cookie)}"></label>'
        f'<label>Weight in kg<input name="kg" type="number" inputmode="decimal" step="0.1" min="2" max="350" value="{esc(a.get("kg") or w_default)}" required></label></div>'
        '<details><summary class="link sm">I know my height in feet and inches</summary><div class="two" style="margin-top:8px">'
        f'<label>Feet<input name="ft" type="number" min="1" max="8" value="{esc(a.get("ft") or "")}"></label>'
        f'<label>Inches<input name="in" type="number" min="0" max="11" value="{esc(a.get("in") or "")}"></label></div></details>'
        '<details><summary class="link sm">Also check my waist (optional)</summary><div class="two" style="margin-top:8px">'
        f'<label>Waist in cm<input name="waist" type="number" min="30" max="250" value="{esc(a.get("waist") or "")}"></label>'
        f'<label>Sex<select name="sex"><option value="">Choose</option>{sx}</select></label></div></details>'
        '<button class="btn">Check</button></form>'
        '<p class="muted sm">Uses the Indian cut-offs for adults: healthy is 18.5 to 22.9, overweight 23 to 24.9, obese 25 or more.</p>'
    )
    resp = make_response(A.page(body, "/health", True))
    if cm:
        resp.set_cookie("akh", A.num(cm), max_age=60 * 60 * 24 * 365, httponly=True, samesite="Lax", secure=True)
    return resp


# ------------------------------------------------------------------ camera and microphone test
TEST_JS = r"""<script>(function(){
var v=document.getElementById('tv'),bar=document.getElementById('lvl'),cs=document.getElementById('cst'),ms=document.getElementById('mst'),go=document.getElementById('tgo'),st=null,ctx=null,raf=0,heard=false;
function put(el,ok,txt){el.textContent=txt;el.className='chip '+(ok?'good':'bad');}
go.onclick=function(){go.disabled=true;
navigator.mediaDevices.getUserMedia({video:{facingMode:'user'},audio:true}).then(function(s){st=s;v.srcObject=s;v.play();
put(cs,s.getVideoTracks().length>0,s.getVideoTracks().length?'Camera works':'No camera found');
try{ctx=new (window.AudioContext||window.webkitAudioContext)();var src=ctx.createMediaStreamSource(s),an=ctx.createAnalyser();an.fftSize=512;src.connect(an);var buf=new Uint8Array(an.fftSize);
(function tick(){an.getByteTimeDomainData(buf);var m=0;for(var i=0;i<buf.length;i++){m=Math.max(m,Math.abs(buf[i]-128));}var p=Math.min(100,m*1.6);bar.style.width=p+'%';
if(p>18&&!heard){heard=true;put(ms,true,'Microphone works');}raf=requestAnimationFrame(tick);})();}catch(e){}
ms.textContent='Say something…';go.hidden=true;document.getElementById('tstop').hidden=false;})
.catch(function(e){go.disabled=false;put(cs,false,'Camera blocked');put(ms,false,'Microphone blocked');
document.getElementById('thelp').hidden=false;});};
document.getElementById('tstop').onclick=function(){if(st)st.getTracks().forEach(function(t){t.stop();});cancelAnimationFrame(raf);v.srcObject=null;this.hidden=true;go.hidden=false;go.disabled=false;};
if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia){go.disabled=true;document.getElementById('thelp').hidden=false;}
})();</script>"""


@app.get("/call-test")
@A.authed
def call_test():
    body = (
        "<h2>Test camera and microphone</h2><p class=\"muted\">Check everything works before your video call. Nothing is recorded or sent.</p>"
        '<div class="card"><video id="tv" playsinline muted style="width:100%;max-height:320px;background:#231213;border-radius:16px;transform:scaleX(-1)"></video>'
        '<div class="row"><span class="chip" id="cst">Camera</span><span class="chip" id="mst">Microphone</span></div>'
        '<div style="height:10px;border-radius:99px;background:var(--brand-50);overflow:hidden"><div id="lvl" style="height:100%;width:0;background:var(--brand);transition:width .08s"></div></div>'
        '<div class="row"><button class="btn" id="tgo" type="button">Start the test</button><button class="btn ghost" id="tstop" type="button" hidden>Stop</button></div>'
        '<div class="muted sm" id="thelp" hidden>The browser did not allow the camera or microphone. Tap the lock or camera sign next to the web address, '
        'choose Allow, and try again. On iPhone use Safari.</div></div>'
        '<div class="card"><h3>For a good call</h3><ul class="muted sm" style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:4px">'
        "<li>Sit facing a window or a light, not with the light behind you.</li>"
        "<li>Use Wi-Fi or a strong mobile signal. Close other apps.</li>"
        "<li>Earphones help the doctor hear you clearly.</li>"
        "<li>Keep your reports and medicine strips near you.</li>"
        "<li>Keep the app open at your booked time. The doctor answers inside the app.</li></ul></div>"
    )
    return A.page(body, "/doctor", True, TEST_JS)


# ------------------------------------------------------------------ share the app
@app.get("/share")
@A.authed
def share_page():
    url = request.host_url.rstrip("/")
    msg = f"I use AK Healthcare for my readings, medicine reminders and doctor visits with Dr. Anil Kapoor and Dr. Siddharth Kapoor. {url}"
    body = (
        "<h2>Share AK Healthcare</h2><p class=\"muted\">Send the app to family and friends.</p>"
        f'<div class="card"><p class="sm">{esc(msg)}</p><div class="row">'
        f'<a class="btn" target="_blank" rel="noopener" href="https://wa.me/?text={quote(msg)}">WhatsApp</a>'
        '<button class="btn ghost" type="button" id="shr" hidden>More ways to share</button>'
        '<button class="btn ghost" type="button" id="cpy">Copy the link</button></div><div class="sm" id="shm" role="status"></div></div>'
    )
    js = ("<script>(function(){var u=" + A.json.dumps(url) + ",t=" + A.json.dumps(msg) + ",s=document.getElementById('shr'),c=document.getElementById('cpy'),m=document.getElementById('shm');"
          "if(navigator.share){s.hidden=false;s.onclick=function(){navigator.share({title:'AK Healthcare',text:t,url:u}).catch(function(){});};}"
          "c.onclick=function(){(navigator.clipboard?navigator.clipboard.writeText(u):Promise.reject()).then(function(){m.textContent='Link copied.';}).catch(function(){m.textContent=u;});};})();</script>")
    return A.page(body, "/account", True, js)
