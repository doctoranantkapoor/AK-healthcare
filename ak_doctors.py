"""Doctor profiles: who the doctors are, so patients can trust who they book.

- `/doctors` lists both doctors; `/doctors/<anil|sid>` is one doctor's profile (public: no sign-in needed).
- The details (qualifications, registration, experience, languages, areas of care, about) live in the
  `doctor_profiles` table (supabase/migrations/20261202100000_doctor_profiles.sql). Everyone can read it; only the
  owner accounts can change it, at `/doctors/<key>/edit`. Nothing is pre-filled and empty fields are hidden:
  never invent a doctor's qualifications or experience.
- Photos (sent by the owner 2026-12-13): `public/photos/<key>.jpg` (square, 480 px, face and white coat), listed in
  `PHOTOS`; `avatar()` shows them everywhere. A new photo: replace the file and bump `PHOTO_V`. (Vercel serves public/
  from its CDN and leaves it out of the app, so the app can't check whether the file is there.)
- Never show phone numbers or emails here.
"""
import os
import time

from flask import abort, g, request

import ak_app as A
from ak_app import app, esc

# key -> (name, role, initials, placeholder for qualifications)
DOCS = {
    "anil": ("Dr. Anil Kapoor", "Doctor", "AK", "For example: MBBS, MD (Medicine)"),
    "sid": ("Dr. Siddharth Kapoor", "Dentist", "SK", "For example: BDS, MDS"),
}
NAME_KEY = {v[0].lower(): k for k, v in DOCS.items()}
_HERE = os.path.dirname(os.path.abspath(__file__))
_CACHE = {"t": 0.0, "rows": {}}
CACHE_SECS = 60

# (column, label, max length, placeholder, multi-line)
FIELDS = (
    ("qualifications", "Qualifications", 200, None, False),
    ("registration", "Medical registration", 120, "Council and registration number", False),
    ("languages", "Languages spoken", 120, "For example: Hindi, English", False),
    ("focus", "Main areas of care", 300, "Separate with commas, for example: diabetes, blood pressure", False),
    ("about", "About you", 1200, "A few lines for patients: your work, your approach, the clinic", True),
)


def key_of(name):
    """'Dr. Anil Kapoor' -> 'anil' (None when it is not one of the clinic's doctors)."""
    return NAME_KEY.get((name or "").strip().lower())


def profiles():
    """Both doctors' profiles, read with the public key and kept for a minute. Never fails: {} when unreachable."""
    if time.time() - _CACHE["t"] < CACHE_SECS:
        return _CACHE["rows"]
    try:
        r = A.http("GET", "/rest/v1/doctor_profiles", params={"select": "*"})
        rows = {p["doctor"]: p for p in r.json()} if r.ok else None
    except Exception:
        rows = None
    if rows is None:
        return _CACHE["rows"]  # keep the last good copy
    _CACHE.update(t=time.time(), rows=rows)
    return rows


def prof(key):
    return profiles().get(key) or {}


# Stars (owner 2026-12-14: "Yes, there should be stars. 5 out of 5", shown from the first rating on). The database
# function doctor_stars() gives only each doctor's average and the number of ratings: never who rated or what they wrote.
# Patients can only rate a consultation they paid for, once its time has come, once (visit_ratings), so nothing is made up.
_STARS = {"t": 0.0, "rows": {}}


def stars():
    """{doctor key: (average, number of ratings)}, kept for a minute. Never fails: {} when unreachable."""
    if time.time() - _STARS["t"] < CACHE_SECS:
        return _STARS["rows"]
    try:
        r = A.http("POST", "/rest/v1/rpc/doctor_stars", None, data="{}")
        rows = None
        if r.ok:
            rows = {}
            for x in r.json():
                k = key_of(x.get("doctor"))
                if k and int(x.get("ratings") or 0) > 0:
                    rows[k] = (float(x["average"]), int(x["ratings"]))
    except Exception:
        rows = None
    if rows is None:
        return _STARS["rows"]  # keep the last good copy
    _STARS.update(t=time.time(), rows=rows)
    return rows


def stars_fresh():
    """After a patient rates: the next page shows the new average at once."""
    _STARS["t"] = 0.0


def stars_html(key):
    """'★★★★★ 4.8/5 (23 ratings)' for a doctor card, or "" while nobody has rated this doctor yet."""
    s = stars().get(key)
    if not s:
        return ""
    avg, n = s
    full = max(0, min(5, int(avg + 0.5)))
    return (f'<span class="dstars"><span class="ds-st" aria-hidden="true">{"★" * full}{"☆" * (5 - full)}</span>'
            f'<b>{avg:.1f}</b><span class="ds-of">/5</span> '
            f'<span class="ds-n">(<span>{n}</span> <span>{"rating" if n == 1 else "ratings"}</span>)</span></span>')


# What patients say (owner 2026-12-14: "ask the patients to also give comments after they meet the doctor").
# Only comments a patient chose to share (visit_ratings.public_ok) AND an owner then showed (shown). doctor_reviews()
# gives the stars, the words, the name the patient picked ("Riya Sharma" or "R. S.") and the month: never the date or
# the booking. Owner 2026-12-14: "there should be the patient's name also"; the patient's tick is the consent.
_REVIEWS = {"t": 0.0, "rows": {}}


def reviews():
    """{doctor key: [review, ...]} newest first, kept for a minute. Never fails."""
    if time.time() - _REVIEWS["t"] < CACHE_SECS:
        return _REVIEWS["rows"]
    try:
        r = A.http("POST", "/rest/v1/rpc/doctor_reviews", None, data="{}")
        rows = None
        if r.ok:
            rows = {}
            for x in r.json():
                k = key_of(x.get("doctor"))
                if k and x.get("comment"):
                    rows.setdefault(k, []).append(x)
    except Exception:
        rows = None
    if rows is None:
        return _REVIEWS["rows"]
    _REVIEWS.update(t=time.time(), rows=rows)
    return rows


def reviews_fresh():
    _REVIEWS["t"] = 0.0


def reviews_card(key, limit=6):
    """'What patients say' on the doctor's page, or "" while there is no shown comment."""
    rs = reviews().get(key) or []
    if not rs:
        return ""
    li = lambda x: (f'<li><div class="rv-top"><span class="ds-st" aria-label="{int(x["stars"])} of 5">'
                    f'{"★" * int(x["stars"])}{"☆" * (5 - int(x["stars"]))}</span><span class="muted sm">'
                    + (f'<b class="rv-name">{A.esc(x["name"])}</b> · ' if x.get("name") else "")
                    + f'<span>Verified visit</span> · {A.esc(x.get("month") or "")}</span></div><p>{A.esc(x["comment"])}</p></li>')
    items = "".join(li(x) for x in rs[:limit])
    more = (f'<details><summary class="link sm"><span>Show all comments</span> ({len(rs)})</summary><ul class="revs">'
            + "".join(li(x) for x in rs[limit:]) + "</ul></details>") if len(rs) > limit else ""
    return ('<div class="card" id="reviews"><h3>What patients say</h3><ul class="revs">' + items + "</ul>" + more
            + '<p class="muted sm">Written by patients after a paid visit or video call with this doctor. '
            'Each patient chose to share these words and how their name is shown.</p></div>')


PHOTOS = {"anil", "sid"}  # public/photos/anil.jpg and sid.jpg (owner 2026-12-13)
PHOTO_V = "1"  # bump when a photo file changes, so phones fetch the new one


def photo(key):
    """Web address of the doctor's photo, or None while there is none."""
    return f"/photos/{key}.jpg?v={PHOTO_V}" if key in PHOTOS else None


def avatar(key, cls="dav"):
    ini = DOCS[key][2] if key in DOCS else "Dr"
    src = photo(key) if key in DOCS else None
    if src:
        return f'<img class="{cls}" src="{src}" alt="" width="48" height="48" loading="lazy">'
    return f'<span class="{cls}" aria-hidden="true">{ini}</span>'


def years(n, short=False):
    word = ("year" if n == 1 else "years") + ("" if short else " of experience")
    return f'{n} <span>{word}</span>'


def facts_line(key):
    """Qualifications and experience from the profile, or "" while the doctor has not filled them in."""
    p = prof(key)
    bits = []
    if p.get("qualifications"):
        bits.append(f'<span>{esc(p["qualifications"])}</span>')
    if p.get("experience_years") is not None:
        bits.append(years(p["experience_years"]))
    return " · ".join(bits)


def short_line(key):
    """One plain line under a doctor's name: qualifications and experience, or just the role."""
    return facts_line(key) or f'<span>{DOCS[key][1]}</span>'


def book_opts(key):
    if key == "anil":
        return (("Video call", A.video_fee(), "/telehealth?doc=anil"), ("Clinic visit", A.SERVICES["anil"][3], "/visits?service=anil#book"))
    return (("Clinic visit", A.SERVICES["sid"][3], "/visits?service=sid#book"), ("Video call", A.video_fee(doc="sid"), "/telehealth?doc=sid"))


def book_btns(key):
    return "".join(f'<a class="btn sm{" ghost" if i else ""}" href="{h}"><span>{lab}</span>&nbsp;· {A.rupees(fee)}</a>'
                   for i, (lab, fee, h) in enumerate(book_opts(key)))


def _viewer_is_owner():
    """For showing the Edit button only; the edit pages check again and the database enforces it."""
    u = getattr(g, "user", None)
    email = (u or {}).get("email") or ((A.claims(request.cookies.get("at") or "") or {}).get("email") or "")
    return email.lower() in A.OWNER_EMAILS


@app.get("/doctors")
def doctors_list():
    items = ""
    for key, (name, role, _, _) in DOCS.items():
        items += (f'<div class="card docpro"><a class="dochead" href="/doctors/{key}">{avatar(key)}<div class="bk-who"><b>{name}</b>'
                  f'<span class="muted sm">{short_line(key)}</span>{stars_html(key)}{A.ak_slots.next_free_html(key)}</div><span class="chev" aria-hidden="true">›</span></a>'
                  f'<div class="docbtns">{book_btns(key)}</div></div>')
    body = "<h2>Our doctors</h2>" + items
    return A.page(body, "/doctor", A._signed_in())


# What patients book each doctor for, when the doctor has not written their own "Main areas of care" yet.
# The same problems the /doctor hub's "What do you need help with?" sends to each doctor (ak_front.PROBLEMS).
def _helps(key):
    import ak_front
    return [(k, lab) for k, lab, d in ak_front.PROBLEMS if d == key]


def faqs(key):
    """Plain answers that are true for this app (fees, refunds and chat days come from the app's own rules)."""
    import ak_chat
    pay = ("The booking is confirmed as soon as the payment goes through." if (A.ONLINE or A.CF_ON)
           else "The clinic confirms it once your payment is checked.")
    return (
        ("How do I book this doctor?", f"<span>Tap a free day and time above, then choose a video call or a clinic visit and pay in the app.</span> <span>{pay}</span>"
         if not __import__("ak_paylater").VIDEO_BY_PHONE else
         "<span>Tap a free day and time above, then choose a video call or a clinic visit.</span> "
         "<span>Clinic visit: confirmed at once, pay in cash at the clinic when you come. Video call: after booking, call the clinic to confirm it, then pay online.</span>"),
        ("How does the video call work?", "At your time, open the booking and tap Start video call. The doctor answers inside this app, "
                                          "so you don't need WhatsApp or a phone line. A consultation is 10 minutes."),
        ("Where is the clinic?", f"<span>{A.CLINIC_NAME}</span>, <span>{A.CLINIC_ADDR}</span>."),
        ("Can I change or cancel my booking?", "Yes. You can move it to another free time at no cost. If you cancel 24 hours or more "
                                               "before, you get your money back in full."),
        ("Can I ask the doctor something after my visit?", f"Yes. After a paid appointment, you can write or send a voice message to "
                                                           f"the doctor in the app for {ak_chat.SEND_DAYS} days."),
        ("What if it is an emergency?", "Do not wait for a booking. Call 108 now."),
    )


MAP_URL = "https://www.google.com/maps/search/?api=1&query=" + "Kapoor+Clinic+Nighasan+Road+Palia+Kalan+Kheri"

SHARE_JS = """<script>(function(){var b=document.getElementById('dshare');if(!b)return;b.hidden=false;b.onclick=function(){
var u=location.href.split('?')[0].split('#')[0],t=document.title;
if(navigator.share){navigator.share({title:t,url:u}).catch(function(){});return}
if(navigator.clipboard){navigator.clipboard.writeText(u).then(function(){b.textContent='Link copied'})}}})();</script>"""
LINK_COPIED = "Link copied"  # the share button's words (kept here so other languages get them)


@app.get("/doctors/<key>")
def doctor_profile(key):
    if key not in DOCS:
        abort(404)
    name, role, _, _ = DOCS[key]
    p = prof(key)
    S = A.ak_slots
    facts = []
    if p.get("qualifications"):
        facts.append(("Qualifications", esc(p["qualifications"])))
    if p.get("experience_years") is not None:
        facts.append(("Experience", years(p["experience_years"], short=True)))
    if p.get("languages"):
        facts.append(("Languages", esc(p["languages"])))
    if p.get("registration"):
        facts.append(("Medical registration", esc(p["registration"])))
    facts_card = ('<div class="card facts">' + "".join(
        f'<div class="item"><span class="muted sm">{lab}</span><b>{val}</b></div>' for lab, val in facts) + "</div>") if facts else ""
    areas = [a.strip() for a in (p.get("focus") or "").split(",") if a.strip()]
    if areas:
        areas_card = ('<div class="card"><h3>Main areas of care</h3><div class="row">'
                      + "".join(f'<span class="chip">{esc(a)}</span>' for a in areas) + "</div></div>")
    else:
        areas_card = ('<div class="card"><h3>Book this doctor for</h3><div class="dhelp">'
                      + "".join(f'<a class="chip" href="/doctor?for={k}#need">{lab}</a>' for k, lab in _helps(key)) + "</div></div>")
    about = (p.get("about") or "").strip()
    about_card = ('<div class="card"><h3>About</h3>' + "".join(f"<p>{esc(par)}</p>" for par in about.split("\n") if par.strip())
                  + "</div>") if about else ""
    opts = book_opts(key)
    go = [(lab, A.rupees(fee), h if "#" in h else h + "#book") for lab, fee, h in opts]
    import ak_chat
    perks = (
        ("📹", "Video call inside this app", "10 minutes, from your phone or computer. No WhatsApp or phone line needed."),
        ("🏥", "Clinic visit", f"{A.CLINIC_NAME}, Palia Kalan."),
        ("💬", f"Free chat for {ak_chat.SEND_DAYS} days after your visit", "Write or send a voice message to the doctor."),
        ("📄", "Your prescription in the app", "Its medicines go into My medicines by themselves, with a reminder for each dose."),
    )
    book_card = (
        '<div class="card dbook" id="times"><h3>Book a time</h3>'
        + S.picker({key: name}, go=go)
        + '<noscript><div class="docbtns">' + book_btns(key) + '</div></noscript>'
        + '<ul class="dperks">' + "".join(f'<li><span aria-hidden="true">{i}</span><div><b>{t}</b><small>{d}</small></div></li>' for i, t, d in perks) + '</ul>'
        + '</div>'
    )
    clinic_card = (
        f'<div class="card"><h3>Clinic</h3><p><b>{A.CLINIC_NAME}</b><br><span>{A.CLINIC_ADDR}</span></p>'
        f'<div class="row"><a class="btn ghost sm" href="{MAP_URL}" target="_blank" rel="noopener">Open in Google Maps</a>'
        '<button type="button" class="btn ghost sm" id="dshare" hidden>Share this doctor</button></div>'
        f'<p class="muted sm">{A.ak_slots.TIMES_LINE}</p>'
        '<a class="link" href="/clinic">X-ray, ultrasound and more at the clinic</a></div>'
    )
    faq_card = ('<div class="card"><h3>Questions</h3>' + "".join(
        f'<details class="dfaq"><summary>{q}</summary><p>{a}</p></details>' for q, a in faqs(key)) + "</div>")
    owner = _viewer_is_owner()
    edit = ""
    if owner:
        hint = "" if facts and areas and about else '<p class="muted sm">Add your qualifications, experience, languages and a few lines about you, so patients know who they are booking.</p>'
        edit = f'<div class="card">{hint}<a class="btn ghost" href="/doctors/{key}/edit">Edit profile</a></div>'
    head = (f'<div class="card dprof">{avatar(key, "dav big")}<div><h1>{name}</h1><div class="muted">{role}</div>'
            + (f'<div class="muted sm">{facts_line(key)}</div>' if facts_line(key) else "")
            + '<div class="dfees">' + "".join(f'<span><span>{lab}</span> <b>{A.rupees(fee)}</b></span>' for lab, fee, _ in opts) + '</div>'
            + stars_html(key) + S.next_free_html(key) + '</div></div>')
    body = (head + book_card + reviews_card(key) + facts_card + areas_card + about_card + clinic_card + faq_card + edit
            + '<p class="muted sm"><a class="link" href="/doctors">All our doctors</a></p>')
    return A.page(body, "/doctor", A._signed_in(), SHARE_JS)


A.CSS_PARTS.append("""
.dprof .nextfree{margin:8px auto 0}
.dstars{display:flex;align-items:center;gap:4px;font-size:13px;color:var(--ink);margin-top:3px;flex-wrap:wrap}
.dstars .ds-st{color:#8E1C42;letter-spacing:1px;font-size:14px}.dstars b{font-size:13.5px}.dstars .ds-of,.dstars .ds-n{color:var(--muted)}
.dprof .dstars{justify-content:center;font-size:14.5px;margin-top:6px}.dprof .dstars .ds-st{font-size:17px}.dprof .dstars b{font-size:15px}
.dfees{display:flex;gap:6px 14px;justify-content:center;flex-wrap:wrap;margin-top:8px;font-size:14px}.dfees b{color:#5C1029}
.dbook .between{align-items:center;gap:8px;flex-wrap:wrap}
.dperks{list-style:none;margin:14px 0 0;padding:12px 0 0;border-top:1px solid var(--line);display:grid;gap:10px}
.dperks li{display:flex;gap:10px;align-items:flex-start}.dperks li>span{font-size:18px;line-height:1.2}
.dperks b{display:block;font-size:14px}.dperks small{display:block;color:var(--muted);font-size:13px}
.dhelp{display:flex;flex-wrap:wrap;gap:8px}.dhelp .chip{text-decoration:none;color:#5C1029;background:#FFF8F4;border:1px solid #EEDFE0;padding:6px 12px}
.revs{list-style:none;margin:0;padding:0}.revs li{border-top:1px solid var(--line);padding:10px 0}.revs li:first-child{border-top:0;padding-top:2px}
.revs .rv-top{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.revs .rv-name{color:var(--ink)}.revs .ds-st{color:#8E1C42;letter-spacing:1px}.revs p{margin:4px 0 0}
.dfaq{border-top:1px solid var(--line);padding:10px 0}.dfaq:first-of-type{border-top:0}
.dfaq summary{cursor:pointer;font-weight:600;list-style:none;display:flex;justify-content:space-between;gap:8px}
.dfaq summary::after{content:"›";transform:rotate(90deg);color:var(--muted);font-size:20px;line-height:1}
.dfaq[open] summary::after{transform:rotate(-90deg)}.dfaq p{margin:8px 0 0;color:var(--muted)}
""")


def _one_line(v, n):
    return " ".join(str(v or "").split())[:n]


def _lines(v, n):
    rows = [" ".join(r.split()) for r in str(v or "").replace("\r", "").split("\n")]
    out, blank = [], False
    for r in rows:
        if r or not blank:
            out.append(r)
        blank = not r
    return "\n".join(out).strip()[:n]


def _owner_or_home(key):
    if key not in DOCS:
        abort(404)
    if (g.user.get("email") or "").lower() not in A.OWNER_EMAILS:
        return A.go("/doctors/" + key, "Only the clinic's owner accounts can change doctor profiles.", True)
    return None


@app.get("/doctors/<key>/edit")
@A.authed
def doctor_edit(key):
    stop = _owner_or_home(key)
    if stop is not None:
        return stop
    _CACHE["t"] = 0  # show the newest copy
    p = prof(key)
    name = DOCS[key][0]
    inputs = ""
    for col, label, n, ph, multi in FIELDS:
        ph = ph or DOCS[key][3]
        val = esc(p.get(col) or "")
        if multi:
            inputs += f'<label>{label}<textarea name="{col}" rows="5" maxlength="{n}" placeholder="{esc(ph)}">{val}</textarea></label>'
        else:
            inputs += f'<label>{label}<input name="{col}" maxlength="{n}" placeholder="{esc(ph)}" value="{val}"></label>'
        if col == "qualifications":
            ex = p.get("experience_years")
            inputs += ('<label>Years of experience<input name="experience_years" type="number" min="0" max="70" inputmode="numeric" '
                       f'value="{"" if ex is None else int(ex)}"></label>')
    body = (
        f"<h2>Edit {name}'s profile</h2>"
        '<p class="muted">Patients see this on the doctor\'s profile and when they book. Leave a box empty to hide it. Do not add phone numbers or emails.</p>'
        f'<form method="post" class="card form">{inputs}<button class="btn">Save profile</button></form>'
        f'<p class="muted sm"><a class="link" href="/doctors/{key}">See the profile as patients see it</a></p>'
    )
    return A.page(body, "/doctor", True)


@app.post("/doctors/<key>/edit")
@A.authed
def doctor_edit_save(key):
    stop = _owner_or_home(key)
    if stop is not None:
        return stop
    f = request.form
    patch = {}
    for col, _, n, _, multi in FIELDS:
        patch[col] = _lines(f.get(col), n) if multi else _one_line(f.get(col), n)
    ex = (f.get("experience_years") or "").strip()
    if ex and not (ex.isdigit() and 0 <= int(ex) <= 70):
        return A.go(f"/doctors/{key}/edit", "Years of experience must be a number from 0 to 70.", True)
    patch["experience_years"] = int(ex) if ex else None
    saved = A.db("PATCH", "doctor_profiles", {"doctor": f"eq.{key}"}, patch, "return=representation")
    if not saved:
        return A.go(f"/doctors/{key}/edit", "This profile could not be saved. Sign in with an owner account and try again.", True)
    _CACHE["t"] = 0
    return A.go(f"/doctors/{key}", "Profile saved.")


for _p in ("/doctors", "/doctors/"):
    A.PAGE_ICONS.setdefault(_p, A.PAGE_ICONS.get("/doctor", ""))
A.PAGE_SUBS.setdefault("/doctors", "Meet the doctors who look after you.")
