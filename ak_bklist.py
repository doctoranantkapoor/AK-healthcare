"""Clearer booking list (improvement run 2026-12-16 10:43; ideas from HotDoc, Patient Access and MyChart).

- Status chips say what is true now: a confirmed booking whose time has passed shows "Past" (it used to keep saying
  "Confirmed" for ever); an unconfirmed booking whose time passed shows "Not confirmed"; an unconfirmed clinic visit
  shows "Not confirmed yet" (it said "Pay to confirm", but clinic visits are never paid in the app since 2026-12-15).
  HotDoc's reviews show patients get unsure when a booking's state is not clear.
- My bookings (/visits): a past booking that has the doctor's notes gets a "📝 Doctor's notes" link straight to them.
- The doctor's notes (prescriptions) are also listed under My records (My health and Me), where Patient Access, the NHS
  App and MyChart keep them, not only on the Doctor tab.
No database change.
"""
import json
from datetime import timedelta

import ak_app as A
import ak_home as H

esc = A.esc
PAST_AFTER = timedelta(hours=2)  # a video call can run until 70 minutes after its time; a clinic visit can run late
NOTES_ROW = ("/notes", H.I_DOC, "Doctor's notes", "Notes and prescriptions from your consultations")  # same row as the Doctor tab


def is_past(b, now=None):
    try:
        return A.parse_ts(b["starts_at"]) + PAST_AFTER < (now or A.now())
    except (KeyError, TypeError, ValueError):
        return False


def chip(b):
    """(label, class) when the plain status word would be wrong or out of date, else None."""
    st = b.get("status")
    if st == "cancelled":
        return None
    if is_past(b):
        if st == "confirmed":
            return ("Past", "off")
        if st == "awaiting_payment":
            return ("Not confirmed", "off")
        return None
    if st == "awaiting_payment" and __import__("ak_paylater").cash_only(b):
        return ("Not confirmed yet", "warn")
    return None


def note_ids(uid):
    """Booking ids (as a set) of this patient's bookings that have the doctor's notes."""
    try:
        return {r["booking_id"] for r in A.db_get("visit_notes", user_id=f"eq.{uid}", select="booking_id", limit="60")}
    except Exception:
        return set()


def notes_link(bid):
    return f'<a class="bk-notes" href="/notes/{int(bid)}">📝 <span>Doctor\'s notes</span><span aria-hidden="true"> ›</span></a>'


A.CSS_PARTS.append(
    ".bk-notes{display:block;margin:-4px 0 8px;padding:6px 10px;border-radius:10px;background:var(--tint);"
    "color:var(--brand,#8E1C42);font-weight:700;font-size:14px;text-decoration:none}"
    ".bk-notes:hover{text-decoration:underline}"
)

HI_NAMES = {"Dr. Anil Kapoor": "डॉ. अनिल कपूर", "Dr. Siddharth Kapoor": "डॉ. सिद्धार्थ कपूर"}
HI_PAIRS = (
    # "Past" already has "पिछली" in ak_home.HI_PAIRS (also used for the Past list label)
    ("Not confirmed", "पक्की नहीं हुई"),
    ("Not confirmed yet", "अभी पक्की नहीं"),
    ("Your doctor's notes", "आपके डॉक्टर का पर्चा"),  # heading of the notes card on a booking page (had no Hindi)
) + tuple(  # the doctor choices on /visits ("Dr. Anil Kapoor · ₹1,000"): one text node inside <option>, so made from the real fees
    (f'{v[2].replace("Appointment with ", "")} · {A.rupees(v[3])}', f'{HI_NAMES[v[2].replace("Appointment with ", "")]} · {A.rupees(v[3])}')
    for v in A.SERVICES.values() if v[0] == "appointment" and v[2].replace("Appointment with ", "") in HI_NAMES
)
H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))
