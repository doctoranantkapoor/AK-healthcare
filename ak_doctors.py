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
        return (("Video call", A.video_fee(), "/telehealth"), ("Clinic visit", A.SERVICES["anil"][3], "/visits?service=anil#book"))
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
                  f'<span class="muted sm">{short_line(key)}</span></div><span class="chev" aria-hidden="true">›</span></a>'
                  f'<div class="docbtns">{book_btns(key)}</div></div>')
    body = "<h2>Our doctors</h2>" + items
    return A.page(body, "/doctor", A._signed_in())


@app.get("/doctors/<key>")
def doctor_profile(key):
    if key not in DOCS:
        abort(404)
    name, role, _, _ = DOCS[key]
    p = prof(key)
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
    areas_card = ('<div class="card"><h3>Main areas of care</h3><div class="row">'
                  + "".join(f'<span class="chip">{esc(a)}</span>' for a in areas) + "</div></div>") if areas else ""
    about = (p.get("about") or "").strip()
    about_card = ('<div class="card"><h3>About</h3>' + "".join(f"<p>{esc(par)}</p>" for par in about.split("\n") if par.strip())
                  + "</div>") if about else ""
    owner = _viewer_is_owner()
    edit = ""
    if owner:
        hint = "" if facts or areas or about else '<p class="muted sm">Add your qualifications and experience so patients know who they are booking.</p>'
        edit = f'<div class="card">{hint}<a class="btn ghost" href="/doctors/{key}/edit">Edit profile</a></div>'
    body = (
        f'<div class="card dprof">{avatar(key, "dav big")}<div><h1>{name}</h1><div class="muted">{role}</div></div></div>'
        + facts_card + areas_card + about_card
        + f'<div class="card"><h3>Book</h3><div class="docbtns">{book_btns(key)}</div></div>'
        + edit
        + '<p class="muted sm"><a class="link" href="/doctors">All our doctors</a></p>'
    )
    return A.page(body, "/doctor", A._signed_in())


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
