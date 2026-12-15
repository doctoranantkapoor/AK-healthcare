"""'Will you come?' before a clinic visit (improvement run 2026-12-15 10:43; idea from Saudi Arabia's Sehhaty app,
which added "appointment attendance confirmation" in 2026).

- From 2 days before a confirmed clinic visit until its time, the booking page asks "Will you come?" with
  "Yes, I will come" and "I can't come". The answer can be changed until the visit starts.
- "I can't come" (or changing back to coming) pushes every owner account at once, so the clinic can give the time to
  someone else. The patient is pointed to "Change date or time" and the refund rules; nothing is cancelled for them.
- /manage shows "Will come" or "Can't come" on the booking for every clinic staff member (ak_visit.staff_extra).
- The day-before reminder asks the patient to answer (ak_visit.send_visit_reminders).
DB: visit_confirms (migration 20261215110000_visit_will_come): own rows or is_staff(); the patient may answer only for
an own confirmed clinic visit in the next 48 hours; the database stamps the time.
"""
import json
from datetime import timedelta

from flask import g, request

import ak_app as A
import ak_home as H
import ak_visit
from ak_app import app

WINDOW = timedelta(hours=48)


def can_answer(b):
    """A confirmed clinic visit that starts in the next 2 days (the same rule as the SQL policies)."""
    if b.get("kind") != "appointment" or b.get("status") != "confirmed":
        return False
    at = A.parse_ts(b["starts_at"])
    return at - WINDOW <= A.now() <= at


def card(b, conf, arrived=None):
    """The booking page card. Hidden once the patient has told the clinic they arrived."""
    if arrived or not can_answer(b):
        return ""
    act = f'/booking/{b["id"]}/coming'
    if conf and conf.get("coming"):
        return (f'<div class="card" id="coming"><h3>You will come ✓</h3>'
                '<p class="sm">Thank you. The clinic knows you will come.</p>'
                f'<form method="post" action="{act}"><button class="btn ghost sm" name="coming" value="no">I can\'t come after all</button></form></div>')
    if conf:
        return (f'<div class="card" id="coming"><h3>You can\'t come</h3>'
                '<p class="sm">The clinic knows. Please pick a new time under Change date or time, or cancel the booking.</p>'
                '<p class="sm"><a href="/refunds">Refund rules</a></p>'
                f'<form method="post" action="{act}"><button class="btn ghost sm" name="coming" value="yes">I can come after all</button></form></div>')
    return (f'<div class="card" id="coming"><h3>Will you come?</h3>'
            '<p class="muted sm">Please tell the clinic. If you can\'t come, the doctor can give this time to another patient.</p>'
            f'<form method="post" action="{act}" class="row">'
            '<button class="btn" name="coming" value="yes">✓ Yes, I will come</button>'
            '<button class="btn ghost" name="coming" value="no">I can\'t come</button></form></div>')


@app.post("/booking/<int:bid>/coming")
@A.authed
def booking_coming(bid):
    b = ak_visit.one("bookings", id=f"eq.{bid}")
    if not b or b["user_id"] != g.user["id"]:
        return A.go("/visits", "Booking not found.", True)
    if not can_answer(b):
        return A.go(f"/booking/{bid}", "You can answer this from 2 days before a confirmed clinic visit until it starts.", True)
    coming = request.form.get("coming") == "yes"
    old = ak_visit.one("visit_confirms", booking_id=f"eq.{bid}")
    prev = old.get("coming") if old else None  # read before saving: the row object may change with the save
    if old:
        if prev != coming:
            A.db("PATCH", "visit_confirms", params={"booking_id": f"eq.{bid}"}, body={"coming": coming}, prefer="return=minimal")
    else:
        A.db("POST", "visit_confirms", body={"booking_id": bid, "coming": coming}, prefer="return=minimal")
    changed = prev is None or prev != coming
    if changed and (not coming or prev is not None):  # "can't come", or back to "coming" after saying no: the clinic must know now
        who = b.get("patient_name") or "A patient"
        when = A.parse_ts(b["starts_at"]).astimezone(A.TZ).strftime("%a %d %b, %I:%M %p").replace(" 0", " ")
        try:
            A.push_to("owners", {"t": "remind", "tag": f"coming-{bid}",
                               "title": "📅 Patient can't come" if not coming else "📅 Patient will come after all",
                               "body": f"{who}: {b.get('doctor') or 'clinic visit'}, {when}." + (" The time may be free for someone else." if not coming else ""),
                               "url": "/manage"}, ttl=3600)
        except Exception:
            pass
    if coming:
        return A.go(f"/booking/{bid}#coming", "Thank you. The clinic knows you will come.")
    return A.go(f"/booking/{bid}#coming", "The clinic knows you can't come. Please pick a new time or cancel the booking.")


def staff_line(b, conf):
    """One line on a booking in /manage (every clinic staff member)."""
    if not conf or b.get("status") != "confirmed":
        return ""
    t = A.parse_ts(conf["answered_at"]).astimezone(A.TZ).strftime("%a %d %b, %I:%M %p").replace(" 0", " ")
    chip = '<span class="chip good">Will come</span>' if conf.get("coming") else '<span class="chip warn">Can\'t come</span>'
    return f'<div class="sm">{chip} <span class="muted"><span>Answered</span> {t}</span></div>'


for _t in (("visit_answers", "visit_confirms", "answered_at.desc"),):
    if _t not in A.EXPORT_TABLES:
        A.EXPORT_TABLES.append(_t)

HI_PAIRS = [
    ("Will you come?", "क्या आप आएँगे?"),
    ("Please tell the clinic. If you can't come, the doctor can give this time to another patient.",
     "क्लिनिक को बता दें। अगर आप नहीं आ पाएँगे, तो डॉक्टर यह समय किसी और मरीज़ को दे सकते हैं।"),
    ("✓ Yes, I will come", "✓ हाँ, आना पक्का"),
    ("I can't come", "आना नहीं हो पाएगा"),
    ("You will come ✓", "आप आ रहे हैं ✓"),
    ("Thank you. The clinic knows you will come.", "धन्यवाद। क्लिनिक को पता है कि आप आ रहे हैं।"),
    ("I can't come after all", "अब आना नहीं हो पाएगा"),
    ("You can't come", "आप नहीं आ पाएँगे"),
    ("The clinic knows. Please pick a new time under Change date or time, or cancel the booking.",
     "क्लिनिक को पता है। “दिन या समय बदलें” में नया समय चुनें, या बुकिंग रद्द करें।"),
    ("Refund rules", "पैसे वापसी के नियम"),
    ("I can come after all", "अब आना हो पाएगा"),
    ("The clinic knows you can't come. Please pick a new time or cancel the booking.",
     "क्लिनिक को पता है कि आप नहीं आ पाएँगे। नया समय चुनें या बुकिंग रद्द करें।"),
    ("You can answer this from 2 days before a confirmed clinic visit until it starts.",
     "यह आप पक्की क्लिनिक बुकिंग के 2 दिन पहले से उसके समय तक बता सकते हैं।"),
    ("Will come", "आएँगे"),
    ("Can't come", "नहीं आएँगे"),
    ("Answered", "जवाब दिया"),
]


def _merge_hi():
    H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))


_merge_hi()
