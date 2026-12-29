"""Around a consultation: the doctor's notes and prescription, receipts, calendar files, the pre-visit form, private
ratings and follow-up reminders. Added 2026-12-02 after comparing the app with Apollo 24|7, Practo, MyChart and Eka Care.

Tables (supabase/migrations/20261202160000_visit_notes_family_ratings.sql):
- visit_notes: only the clinic doctors (owner accounts) write them, at /notes/<booking>/write. The database stamps the
  patient (from the booking), the doctor (from the signed-in account) and the times; only the doctor who wrote them can
  change them; the patient reads their own. This is the doctor's own prescription, not AI: the no-blame filter does not
  touch it, and the AI reads it (ak_ai.record_text) and never contradicts it.
- visit_intake: the patient's pre-visit form for a booking (why they come, since when, allergies, current medicines).
  Allergies and medicines are filled from the patient's own data and sent only if the patient sends the form.
  Only the clinic doctors read it (not reception).
- visit_ratings: one 1 to 5 star rating per finished consultation. Only the owners read each rating and its comment;
  patients see only each doctor's average and count (doctor_stars(), owner 2026-12-14).
- due_followups(): the cron (/api/cron/reminders) sends a push on the follow-up date the doctor wrote.
"""
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from flask import g, request

import ak_app as A
import ak_doctors
import ak_pad
import ak_rx
import ak_rxfmt
from ak_app import app, esc
from ak_calls import push_to, server_secret

DOC_NAMES = {k: v[0] for k, v in ak_doctors.DOCS.items()}
SLOTS = (("morning", "Morning", "08:00"), ("afternoon", "Afternoon", "14:00"), ("evening", "Evening", "20:00"),
         ("night", "Night", "22:00"), ("sos", "Only when needed", None))
FOOD = (("", "Any time"), ("after", "After food"), ("before", "Before food"), ("empty", "Empty stomach"))
SINCE = (("today", "Today"), ("days", "2 to 3 days"), ("week", "About a week"), ("month", "About a month"), ("longer", "Longer"))
MAX_MEDS = 12

VCSS = """<style>
.rx{background:#fff;border:1px solid var(--line);border-radius:18px;padding:18px;display:flex;flex-direction:column;gap:14px;box-shadow:var(--shadow)}
.rx-head{display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap;border-bottom:2px solid var(--brand);padding-bottom:12px}
.rx-brand{display:flex;gap:10px;align-items:center}.rx-brand svg{width:40px;height:40px;flex:none}
.rx-brand b,.rx-doc b{display:block;font-size:17px}.rx-brand small,.rx-doc small{display:block;color:var(--muted);font-size:12.5px}
.rx-doc{text-align:right}
.rx-pt{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px}
.rx-pt small,.rx-sec small{display:block;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:700}
.rx-sec p{margin:2px 0 0;white-space:pre-line}
.rx-meds{margin:6px 0 0;padding-left:22px;display:flex;flex-direction:column;gap:10px}
.rx-meds li b{font-size:16px}
.rxsym{font:700 24px/1 Georgia,serif;color:var(--brand);margin-right:6px}
.rx-sig{text-align:right;border-top:1px dashed var(--line);padding-top:10px}.rx-sig small{display:block;color:var(--muted)}
.rx-foot{display:flex;gap:10px;align-items:flex-start;border-top:2px solid var(--brand);padding-top:10px}.rx-pin{font-size:20px;line-height:1.2}
.rx-foot b{display:block}.rx-foot small{display:block;color:var(--muted);font-size:12.5px}.rx-foot a{display:inline-block;margin-top:4px;font-weight:700;color:var(--brand)}
.rx-ml{margin:0;padding-top:8px;border-top:1px dashed var(--line);text-align:center;font-size:12.5px;font-style:italic;color:var(--muted)}
.rx{position:relative;isolation:isolate}.rx-wm{position:absolute;z-index:-1;top:50%;left:50%;transform:translate(-50%,-50%) rotate(-24deg);
display:flex;flex-direction:column;align-items:center;gap:6px;opacity:.07;pointer-events:none;user-select:none;white-space:nowrap}
.rx-wm svg{width:min(220px,52vw);height:auto}.rx-wm b{font-size:clamp(30px,9vw,48px);font-weight:800;color:var(--brand);letter-spacing:.02em}
@media print{.rx-wm{opacity:.09;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.rx-btns{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:12px}.rx-btns .btn{width:100%;justify-content:center;font-size:17px;padding:14px}
.rx-btns .btn:only-child{grid-column:1/-1}.rx-share-note{margin:6px 2px 0}
.rxpad label{display:flex;flex-direction:column;gap:4px;font-weight:600}.rx-rx{display:flex;align-items:center;border-top:1px solid var(--line);padding-top:10px}
.rx-rx span:last-child{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:700}.rx-allergy b{color:var(--brand)}
.rxpad .rx-sig{text-align:right}
.rcpt{display:flex;flex-direction:column}.rcpt .item{display:flex;justify-content:space-between;gap:12px;padding:9px 0;border-bottom:1px solid var(--line)}
.rcpt .item span:first-child{color:var(--muted)}.rcpt .item b{text-align:right}
.rcpt .total b{font-size:20px;color:var(--brand)}
.paid-stamp{display:inline-block;border:2px solid var(--brand);color:var(--brand);border-radius:8px;padding:2px 10px;font-weight:800;letter-spacing:.12em;transform:rotate(-4deg)}
.acts{display:flex;flex-wrap:wrap;gap:8px}.acts details{position:relative}
.acts details>summary{list-style:none}.acts details>summary::-webkit-details-marker{display:none}
.acts .pop{position:absolute;z-index:5;top:calc(100% + 6px);left:0;background:#fff;border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);padding:6px;display:flex;flex-direction:column;min-width:220px}
.acts .pop a{padding:10px 12px;border-radius:10px;font-weight:600}.acts .pop a:hover{background:var(--brand-50)}
.medrow{border:1px solid var(--line);border-radius:14px;padding:12px;display:flex;flex-direction:column;gap:8px}
.medrow .slots{display:flex;flex-wrap:wrap;gap:6px 14px}.medrow .slots label{flex-direction:row;align-items:center;gap:6px;font-weight:600}
.stars{display:flex;flex-direction:row-reverse;justify-content:flex-end;gap:2px}
.stars input{position:absolute;opacity:0;width:1px;height:1px}
.stars label{display:inline-block!important;font-size:36px;line-height:1;color:#E8DCCB;cursor:pointer;padding:2px}
.stars input:checked~label,.stars label:hover,.stars label:hover~label{color:var(--brand)}
.stars input:focus-visible+label{outline:3px solid #6E1534;border-radius:6px}
.starline{color:var(--brand);letter-spacing:2px;font-size:18px}
.rvw{border-top:1px solid var(--line);padding:10px 0}.rvw p{margin:4px 0 8px}
.pubname{display:flex;flex-direction:column;gap:6px;margin:-4px 0 4px 32px}.pubname label{flex-direction:row;align-items:center;gap:8px;font-weight:600}.pubname input{width:auto}
@media print{header.bar,nav.tabs,.foot,.noprint,.toast,#akb,#akp{display:none!important}body{background:#fff!important}main{padding:0!important}
.rx{border:0;box-shadow:none;padding:0}.card{box-shadow:none}}
</style>"""


def _t(v, n):
    """One tidy piece of typed text, at most n characters (line breaks kept, extra blank lines dropped)."""
    rows = [" ".join(r.split()) for r in str(v or "").replace("\r", "").split("\n")]
    return "\n".join(r for r in rows if r).strip()[:n]


def _care():
    import ak_care  # noqa: PLC0415  (ak_care is imported after this module)
    return ak_care


def is_owner():
    return (g.user.get("email") or "").lower() in A.OWNER_EMAILS


def my_doc():
    import ak_chat
    return ak_chat.my_doctor()


def write_as(b, cur=None):
    """The doctor a prescription for booking `b` is written under by the signed-in account, or None when this account
    may not write (or change) it. A doctor writes as themselves and changes only their own. An owner who is not a doctor
    (Dr. Anant, Chandni; owner 2026-12-27: "सारे ओनर अकाउंट्स को अलाउ कर दो") writes in the booked doctor's name and may
    change it. The database has the same rule (visit_notes_stamp, migration 20261227120000)."""
    if not is_owner():
        return None
    me = my_doc()
    if me:
        return me if not cur or cur["doctor"] == me else None
    return cur["doctor"] if cur else doc_key_of(b)


SIG_SELF = "Your name and registration go on the prescription."
SIG_PROXY = "The doctor's name and registration go on the prescription."


def typed_by(n):
    """'Typed by Chandni Kapoor' for the clinic when someone other than the doctor typed the prescription (never shown
    to the patient)."""
    w = (n or {}).get("writer")
    if not w or w == DOC_NAMES.get(n.get("doctor")):
        return ""
    return f'<p class="muted sm noprint rx-typed"><span>Typed by</span> {esc(w)}. <span>Only the clinic sees this.</span></p>'


def doc_key_of(b):
    d = (b.get("doctor") or "").lower()
    return "sid" if "siddharth" in d else "anil"


def book_again_url(b):
    if b["kind"] == "video":
        return "/telehealth?doc=sid" if doc_key_of(b) == "sid" else "/telehealth?doc=anil"
    return f"/visits?service={doc_key_of(b)}#book"


def paid(b):
    """Money received: online, by UPI or at the clinic (cash at the clinic and phone-confirmed video calls count only once
    staff tap "Payment received"). Receipts, stars and the doctor chat use this."""
    return b["status"] != "cancelled" and bool(b.get("paid_at") or (b["status"] == "confirmed" and not b.get("pay_later")))


def booked(b):
    """The consultation is on: confirmed, or paid. The doctor may write visit notes."""
    return b["status"] != "cancelled" and bool(b.get("paid_at") or b["status"] == "confirmed")


def date_word(iso):
    try:
        d = datetime.fromisoformat(str(iso)[:10])
    except ValueError:
        return esc(iso)
    return d.strftime("%a %d %b %Y").replace(" 0", " ")


def one(table, **params):
    rows = A.db_get(table, **params)
    return rows[0] if rows else None


def stars_txt(n):
    n = int(n or 0)
    return f'<span class="starline" aria-label="{n} of 5 stars">{"★" * n}{"☆" * (5 - n)}</span>'


def when_line(m, html=False):
    """'Morning · Night · After food · 5 days'. html=True wraps each word in its own span so Hindi can swap it."""
    w = (lambda t: f"<span>{t}</span>") if html else (lambda t: t)
    bits = [w(lab) for key, lab, _ in SLOTS if key in (m.get("when") or [])]
    if m.get("food"):
        bits.append(w(dict(FOOD).get(m["food"], "")))
    if m.get("days"):
        bits.append(f'{m["days"]} ' + w("day" if int(m["days"]) == 1 else "days"))
    return " · ".join(bits)


# ------------------------------------------------------------------ the booking page and the clinic's bookings list
def booking_extras(b, finished):
    """Patient's booking page: (actions under the summary, cards below the main card)."""
    bid = b["id"]
    clinic = b["kind"] == "appointment" and b["status"] == "confirmed"
    notes, intake, rating, prof, meds, arrived, shared, conf = A.par(
        lambda: one("visit_notes", booking_id=f"eq.{bid}"),
        lambda: one("visit_intake", booking_id=f"eq.{bid}"),
        lambda: one("visit_ratings", booking_id=f"eq.{bid}"),
        lambda: one("profiles", user_id=f"eq.{g.user['id']}", select="allergies"),
        lambda: A.db_get("medicines", user_id=f"eq.{g.user['id']}", active="is.true", select="name,dose", limit="30"),
        lambda: one("visit_arrivals", booking_id=f"eq.{bid}") if clinic else None,
        lambda: A.db_get("reports", user_id=f"eq.{g.user['id']}", shared="eq.true", select="id", limit="50"),
        lambda: one("visit_confirms", booking_id=f"eq.{bid}") if clinic else None,
    )
    live = b["status"] != "cancelled"
    future = A.parse_ts(b["starts_at"]) > A.now()
    acts = []
    if live and future and (b["kind"] != "video" or b["status"] == "confirmed"):  # (e) owner 2026-12-21: a video call only once confirmed
        acts.append(cal_menu(b))
    if paid(b):
        acts.append(f'<a class="btn ghost sm" href="/booking/{bid}/receipt">Receipt</a>')
    if clinic and future:  # the way to Kapoor Clinic on a confirmed clinic visit (Doctolib/Zocdoc "Get directions")
        C = __import__("ak_clinic")
        acts.append(C.DIRECTIONS_BTN)
        acts.append(C.wa_share(f"My visit with {b['doctor']} at {A.CLINIC_NAME}: {__import__('ak_scans').when_txt(b['starts_at'])}. "
                               f"{A.CLINIC_ADDR}. Map: {C.MAP_URL}"))
    if live and b["kind"] == "video" and not finished:
        acts.append('<a class="btn ghost sm" href="/call-test">Test camera and microphone</a>')
    if finished and live:  # a cancelled booking has its own big "Book a new time" button (ak_bkchange)
        acts.append(f'<a class="btn ghost sm" href="{book_again_url(b)}">Book again</a>')
    top = f'<div class="acts noprint">{"".join(acts)}</div>' if acts else ""
    import ak_more  # noqa: PLC0415  (ak_more imports this module)
    cards = (__import__("ak_come").card(b, conf, arrived)  # "Will you come?" in the 2 days before a clinic visit
             + ak_more.arrival_card(b, arrived)) if clinic else ""  # "I've arrived" on the day of a clinic visit
    if notes:
        cards += notes_card(notes)
    elif finished:
        cards += ('<div class="card"><h3>Doctor\'s notes</h3><p class="muted sm">If the doctor writes notes or a prescription '
                  'for this consultation, they appear here and on the Doctor\'s notes page.</p></div>')
    cards += __import__("ak_ready").card(b, finished)  # "Get ready for your video call" checklist (ticks stay on the phone)
    if live and not finished:
        cards += intake_card(b, intake, prof, meds, len(shared))
    if finished and paid(b):
        cards += rating_card(b, rating)
    return top, VCSS + cards


def cal_menu(b):
    start = A.parse_ts(b["starts_at"]).astimezone(timezone.utc)
    end = start + timedelta(minutes=10 if b["kind"] == "video" else 30)
    title = ("Video call with " if b["kind"] == "video" else "Clinic visit with ") + (b.get("doctor") or "the doctor")
    link = request.host_url.rstrip("/") + f"/booking/{b['id']}"
    gcal = ("https://calendar.google.com/calendar/render?action=TEMPLATE&text=" + quote(title + " (AK Healthcare)")
            + "&dates=" + start.strftime("%Y%m%dT%H%M%SZ") + "/" + end.strftime("%Y%m%dT%H%M%SZ")
            + "&details=" + quote("Open AK Healthcare at the booked time: " + link))
    return ('<details><summary class="btn ghost sm">Add to calendar</summary><div class="pop">'
            f'<a href="{esc(gcal)}" target="_blank" rel="noopener">Google Calendar</a>'
            f'<a href="/booking/{b["id"]}/calendar.ics">iPhone, Outlook or other (.ics)</a></div></details>')


def notes_card(n):
    meds = n.get("medicines") or []
    bits = []
    if n.get("diagnosis"):
        bits.append(f'<p class="sm">{esc(n["diagnosis"][:160])}{"…" if len(n["diagnosis"]) > 160 else ""}</p>')
    small = []
    if meds:
        small.append(f'{len(meds)} <span>{"medicine" if len(meds) == 1 else "medicines"}</span>')
    if n.get("follow_up"):
        small.append(f'<span>Follow-up</span> {date_word(n["follow_up"])}')
    if n.get("care"):
        small.append(_care().card_line(n["care"]))
    line = f'<div class="muted sm">{" · ".join(small)}</div>' if small else ""
    return (f'<div class="card"><h3>Your prescription</h3><div class="muted sm">{DOC_NAMES.get(n["doctor"], "Your doctor")}</div>'
            f'{"".join(bits)}{line}<div class="row"><a class="btn" href="/notes/{n["booking_id"]}">Open prescription</a></div></div>')


def reports_line(n, bid=None):
    """Pre-visit card: reports the doctors can already see, and how to add more (like Max MyHealth and NH Care),
    plus "📷 Add a photo of the problem" (ak_photo, like Push Doctor)."""
    have = (f'<b>{n}</b> <span>{"report is" if n == 1 else "reports are"} shared with the clinic\'s doctors.</span> ' if n else "")
    return (f'<div class="sm" style="margin-top:8px">{have}<span>Have reports, X-rays or old prescriptions? Add them in My reports '
            'and keep “Let my doctors at AK Healthcare see this report” ticked, so the doctor can read them before your visit.</span> '
            '<a class="link" href="/reports">Add a report</a></div>' + (__import__("ak_photo").button(bid) if bid else ""))


def intake_card(b, it, prof, meds, nrep=0):
    bid = b["id"]
    allergies = (it or {}).get("allergies") if it else ((prof or {}).get("allergies") or "")
    cur = (it or {}).get("current_meds") if it else ", ".join(
        (m["name"] + (f' {m["dose"]}' if m.get("dose") else "")) for m in meds)
    since = "".join(f'<option value="{k}"{" selected" if (it or {}).get("since") == k else ""}>{lab}</option>' for k, lab in SINCE)
    form = (
        f'<form method="post" action="/booking/{bid}/intake" class="form" style="margin-top:8px">'
        f'<label>Why are you seeing the doctor?<input name="reason" maxlength="300" required value="{esc((it or {}).get("reason") or "")}" placeholder="For example: tooth pain on the left side"></label>'
        f'<label>Since when?<select name="since"><option value="">Not sure</option>{since}</select></label>'
        f'<label>Anything else the doctor should know<textarea name="details" maxlength="1500" rows="3" placeholder="Other problems, earlier treatment, questions you want to ask">{esc((it or {}).get("details") or "")}</textarea></label>'
        f'<label>Allergies<input name="allergies" maxlength="500" value="{esc(allergies or "")}" placeholder="None"></label>'
        f'<label>Medicines you take now<textarea name="current_meds" maxlength="1000" rows="2" placeholder="None">{esc(cur or "")}</textarea></label>'
        '<div class="muted sm">Only the clinic\'s doctors see this. Check the allergies and medicines before you send.</div>'
        f'<button class="btn">{"Save changes" if it else "Send to the doctor"}</button></form>'
    )
    if it:
        since_w = dict(SINCE).get(it.get("since") or "", "")
        return ('<div class="card" id="intake"><h3>Before your visit ✓</h3>'
                f'<p class="sm"><span>You told the doctor:</span> <b>{esc(it["reason"])}</b>' + (f' · <span>{since_w}</span>' if since_w else "") + '</p>'
                f'<details><summary class="link">Change what you sent</summary>{form}</details>{reports_line(nrep, bid)}</div>')
    return ('<div class="card" id="intake"><h3>Before your visit</h3><p class="muted sm">Tell the doctor why you are coming. '
            'It takes a minute and saves time in your consultation.</p>' + form + reports_line(nrep, bid) + '</div>')


def my_names(b):
    """(full name, first letters) of the person rating: the account's own name (a parent rating a child's visit
    shows the parent's name), else the booking's patient name without "(7 years, child)"."""
    full = " ".join(((g.user.get("name") if getattr(g, "user", None) else "") or (b.get("patient_name") or "").split("(")[0]).split())[:60]
    w = full.split()
    short = "" if not w else (w[0][0].upper() + "." if len(w) == 1 else w[0][0].upper() + ". " + w[-1][0].upper() + ".")
    return full, short


def rating_card(b, r):
    full, short = my_names(b)
    if r:
        if r.get("shown"):
            note = "Thank you. Your stars are added to the doctor's rating, and your words are on the doctor's page with your name."
        elif r.get("public_ok") and r.get("comment"):
            note = "Thank you. Your stars are added to the doctor's rating. The clinic reads your words first, then shows them on the doctor's page with your name."
        else:
            note = "Thank you. Your stars are added to the doctor's rating. Only the clinic sees what you wrote."
        return (f'<div class="card" id="rate"><h3>Your rating</h3><p>{stars_txt(r["stars"])}</p>'
                + (f'<p class="sm">“{esc(r["comment"])}”</p>' if r.get("comment") else "")
                + f'<p class="muted sm">{note}</p></div>')
    radios = "".join(f'<input type="radio" name="stars" value="{i}" id="st{i}" aria-label="{i} of 5"{" required" if i == 5 else ""}>'
                     f'<label for="st{i}" title="{i} of 5">★</label>' for i in range(5, 0, -1))
    return (f'<form method="post" action="/booking/{b["id"]}/rate" class="card form" id="rate"><h3>How was your consultation?</h3>'
            f'<div class="stars" role="radiogroup" aria-label="Rating">{radios}</div>'
            '<label>How did the doctor help you? (optional)<textarea name="comment" maxlength="1000" rows="3" '
            'placeholder="For example: the doctor listened well and explained everything."></textarea></label>'
            '<label style="flex-direction:row;align-items:flex-start;gap:10px;font-weight:500"><input type="checkbox" name="public_ok" value="1" '
            'style="width:auto;margin-top:3px"><span>Other patients may read what I wrote, with my name.</span></label>'
            + (f'<div class="pubname"><span class="muted sm">Show my name as:</span>'
               f'<label><input type="radio" name="name_as" value="full" checked> {esc(full)}</label>'
               f'<label><input type="radio" name="name_as" value="short"> {esc(short)} <span class="muted sm">(<span>only the first letters</span>)</span></label></div>'
               if full and short != full else "")
            + '<div class="muted sm">Your stars are added to the doctor\'s rating that other patients see. '
            'Without the tick, your name and what you wrote stay with the clinic.</div>'
            '<button class="btn">Send rating</button></form>')


def staff_bits(bookings):
    """/manage, owner accounts: pre-visit forms, notes and ratings for the listed bookings, in three queries."""
    ids = ",".join(str(b["id"]) for b in bookings)
    if not ids:
        return {}
    flt = f"in.({ids})"
    arr = lambda: A.db_get("visit_arrivals", booking_id=flt)  # every clinic staff member sees who has arrived
    come = lambda: A.db_get("visit_confirms", booking_id=flt)  # ... and who said they will come or can't come
    if not is_owner():
        ar, cm = A.par(arr, come)
        return {"arrived": {r["booking_id"]: r for r in ar}, "come": {r["booking_id"]: r for r in cm}}
    P = __import__("ak_photo")
    it, nt, rt, ar, cm, rp, lb = A.par(lambda: A.db_get("visit_intake", booking_id=flt),
                                       lambda: A.db_get("visit_notes", booking_id=flt, select="booking_id,doctor,follow_up"),
                                       lambda: A.db_get("visit_ratings", booking_id=flt), arr, come,
                                       lambda: P.staff_reports(bookings),  # photos and reports the patients shared (last 30 days)
                                       lambda: __import__("ak_lab").sent_for(bookings))  # lab reports the clinic sent
    return {"intake": {r["booking_id"]: r for r in it}, "notes": {r["booking_id"]: r for r in nt},
            "ratings": {r["booking_id"]: r for r in rt}, "arrived": {r["booking_id"]: r for r in ar},
            "come": {r["booking_id"]: r for r in cm}, "reports": rp, "labs": lb}


def staff_extra(b, bits):
    """Lines on one booking in /manage (owner accounts only)."""
    if not bits:
        return ""
    out = ""
    ar = bits.get("arrived", {}).get(b["id"])
    if ar and b["status"] != "cancelled":
        out += (f'<div class="sm"><span class="chip warn">At the clinic</span> <span>Arrived</span> '
                f'{A.parse_ts(ar["arrived_at"]).strftime("%I:%M %p").lstrip("0")}</div>')
    elif b["kind"] == "appointment":
        out += __import__("ak_come").staff_line(b, bits.get("come", {}).get(b["id"]))
    if "intake" not in bits:
        return out
    it = bits["intake"].get(b["id"])
    if it:
        since_w = dict(SINCE).get(it.get("since") or "", "")
        more = "".join(f'<div class="sm"><span class="muted">{lab}:</span> {esc(it[k])}</div>'
                       for k, lab in (("details", "More"), ("allergies", "Allergies"), ("current_meds", "Medicines now")) if it.get(k))
        out += (f'<div class="sm"><span class="muted">Reason:</span> <b>{esc(it["reason"])}</b>' + (f' · {since_w}' if since_w else "") + "</div>"
                + (f'<details><summary class="link sm">Pre-visit form</summary>{more}</details>' if more else ""))
    out += __import__("ak_photo").staff_line(b, bits.get("reports", {}).get(b.get("user_id")))
    rt = bits["ratings"].get(b["id"])
    if rt:
        tag = ('<a class="chip" href="#m-reviews">On the doctor\'s page</a>' if rt.get("shown") else
               '<a class="chip warn" href="#m-reviews">Patient wants this shown</a>' if rt.get("public_ok") and rt.get("comment") else "")
        out += (f'<div class="sm">{stars_txt(rt["stars"])}' + (f' <span class="muted">“{esc(rt["comment"])}”</span>' if rt.get("comment") else "")
                + (f" {tag}" if tag else "") + "</div>")
    return out


def staff_actions(b, bits):
    """The row of buttons on a booking (owner accounts), after "💵 Payment received" (ak_app.staff_card): ✍️ Write
    prescription and 🧪 Write lab report (owner 2026-12-29: "3 बटन डाल दो, लैब रिपोर्ट्स, पेमेंट रिसीव्ड, वाइट
    प्रिस्क्रिप्शन")."""
    if not bits or "notes" not in bits or b["status"] == "cancelled":
        return ""
    out = ""
    nt = bits["notes"].get(b["id"])
    if nt:
        out += (f'<a class="btn ghost sm" href="/notes/{b["id"]}">Prescription sent ✓</a>'
                + (f'<span class="muted sm"><span>Follow-up</span> {date_word(nt["follow_up"])}</span>' if nt.get("follow_up") else ""))
    elif booked(b):  # owner 2026-12-20: as soon as the booking is confirmed, not only from 1 hour before
        out += f'<a class="btn sm" href="/notes/{b["id"]}/write">✍️ Write prescription</a>'  # owner 2026-12-21: not "visit notes"
    return out + __import__("ak_lab").staff_btns(b, bits.get("labs", {}).get(b["id"]))


def reviews_manage():
    """/manage, owner accounts: comments that patients want other patients to read. An owner shows each one on the
    doctor's page (and can hide it again). Until then, nobody but the clinic sees it."""
    if not is_owner():
        return ""
    rs = A.db_get("visit_ratings", public_ok="is.true", order="created_at.desc", limit="200")
    if not rs:
        return ""
    ids = ",".join(str(r["booking_id"]) for r in rs)
    bk = {b["id"]: b for b in A.db_get("bookings", id=f"in.({ids})", select="id,doctor,patient_name")}

    def row(r):
        b, on = bk.get(r["booking_id"]) or {}, bool(r.get("shown"))
        btn = ('<input type="hidden" name="show" value="0"><button class="btn ghost sm">Hide from the doctor\'s page</button>' if on else
               '<input type="hidden" name="show" value="1"><button class="btn sm">Show on the doctor\'s page</button>')
        return (f'<div class="rvw"><div class="sm">{stars_txt(r["stars"])} <b>{esc(b.get("patient_name") or "A patient")}</b> · '
                f'{esc(b.get("doctor") or "")}</div><p>“{esc(r.get("comment") or "")}”</p>'
                + (f'<div class="muted sm"><span>Name shown:</span> {esc(r["public_name"])}</div>' if r.get("public_name") else "")
                + f'<form method="post" action="/manage/review/{r["booking_id"]}">{btn}</form></div>')
    waiting = [r for r in rs if not r.get("shown")]
    shown = [r for r in rs if r.get("shown")]
    return (f'<div class="card" id="m-reviews"><h3><span>Comments for the doctor\'s page</span> ({len(waiting)} <span>waiting</span>)</h3>'
            '<p class="muted sm">These patients want other patients to read what they wrote, with their name as they picked it. '
            'Please show fair comments even when they are not good: patients trust honest pages. '
            'Leave out a comment only if it has a phone number, a medicine name or rude words.</p>'
            + ("".join(row(r) for r in waiting) or '<p class="muted sm">None waiting.</p>')
            + (f'<details><summary class="link sm"><span>On the doctor\'s page now</span> ({len(shown)})</summary>'
               + "".join(row(r) for r in shown) + "</details>" if shown else "") + "</div>")


def ratings_summary(bits):
    rs = list((bits or {}).get("ratings", {}).values())
    if not rs:
        return ""
    avg = sum(r["stars"] for r in rs) / len(rs)
    return (f'<div class="card"><div class="between"><div><div class="lbl">Patient ratings</div><b style="font-size:22px">{avg:.1f}</b> '
            f'{stars_txt(round(avg))}</div><div class="muted sm">{len(rs)} <span>{"rating" if len(rs) == 1 else "ratings"}</span></div></div>'
            '<div class="muted sm">Patients see each doctor\'s average stars, never who rated or what they wrote.</div></div>')


# ------------------------------------------------------------------ pre-visit form and rating (patient)
def _own_booking(bid):
    b = one("bookings", id=f"eq.{bid}")
    return b if b and b["user_id"] == g.user["id"] else None


@app.post("/booking/<int:bid>/intake")
@A.authed
def intake_save(bid):
    b = _own_booking(bid)
    if not b or b["status"] == "cancelled":
        return A.go("/visits", "Booking not found.", True)
    f = request.form
    row = {"reason": _t(f.get("reason"), 300), "since": f.get("since") if f.get("since") in dict(SINCE) else None,
           "details": _t(f.get("details"), 1500) or None, "allergies": _t(f.get("allergies"), 500) or None,
           "current_meds": _t(f.get("current_meds"), 1000) or None}
    if not row["reason"]:
        return A.go(f"/booking/{bid}", "Write why you are seeing the doctor.", True)
    if one("visit_intake", booking_id=f"eq.{bid}", select="booking_id"):
        A.db("PATCH", "visit_intake", {"booking_id": f"eq.{bid}"}, row, "return=minimal")
    else:
        A.db("POST", "visit_intake", body={"booking_id": bid, **row}, prefer="return=minimal")
    return A.go(f"/booking/{bid}", "Sent to the doctor")


@app.post("/booking/<int:bid>/rate")
@A.authed
def rate_save(bid):
    b = _own_booking(bid)
    try:
        stars = int(request.form.get("stars", "0"))
    except ValueError:
        stars = 0
    if not b or not paid(b):
        return A.go("/visits", "Booking not found.", True)
    if not 1 <= stars <= 5:
        return A.go(f"/booking/{bid}", "Tap a star to rate.", True)
    if A.parse_ts(b["starts_at"]) > A.now():
        return A.go(f"/booking/{bid}", "You can rate after your consultation.", True)
    comment = _t(request.form.get("comment"), 1000) or None
    share = bool(comment) and request.form.get("public_ok") == "1"
    full, short = my_names(b)
    name = (short if request.form.get("name_as") == "short" else full) if share else None
    r = A.http("POST", "/rest/v1/visit_ratings", g.user["token"], data=json.dumps(
        {"booking_id": bid, "stars": stars, "comment": comment, "public_ok": share, "public_name": name or None}),
        headers={"Prefer": "return=minimal"})
    if r.status_code == 409:
        return A.go(f"/booking/{bid}", "You have already rated this consultation.")
    if not r.ok:
        raise A.Fail(A.err_msg(r), r.status_code)
    ak_doctors.stars_fresh()
    if share:  # an owner reads the words first and decides whether they go on the doctor's page
        try:
            push_to("owners", {"t": "remind", "tag": f"review-{bid}", "title": f"⭐ {stars} of 5 for {b.get('doctor') or 'a doctor'}",
                               "body": "A patient wants other patients to read their comment. Tap to read it and show it on the doctor's page.",
                               "url": "/manage#m-reviews"}, ttl=86400)
        except Exception:
            pass
    return A.go(f"/booking/{bid}", "Thank you for your rating")


@app.post("/manage/review/<int:bid>")
@A.authed
def review_show(bid):
    """Owners: show a patient's shared comment on the doctor's page, or hide it again."""
    if not is_owner():
        return A.go("/", "Only the clinic owners can do this.", True)
    show = request.form.get("show") == "1"
    A.db("PATCH", "visit_ratings", {"booking_id": f"eq.{bid}", "public_ok": "is.true"}, {"shown": show}, "return=minimal")
    ak_doctors.reviews_fresh()
    return A.go("/manage#m-reviews", "Shown on the doctor's page" if show else "Hidden from the doctor's page")


# ------------------------------------------------------------------ receipt, calendar file, payments
@app.get("/booking/<int:bid>/receipt")
@A.authed
def receipt(bid):
    b = one("bookings", id=f"eq.{bid}")  # the patient's own, or any for clinic staff (row-level security)
    if not b or not paid(b):
        return A.go("/visits", "There is no receipt for this booking yet.", True)
    s = A.svc_of(b)
    when_paid = b.get("paid_at") or b.get("updated_at") or b["created_at"]
    how = "<span>Paid to the clinic</span>" if b.get("pay_later") and not b.get("pay_id") else (
        "<span>Online payment</span>" + (f' · <span class="mono">{esc(b["pay_id"])}</span>' if b.get("pay_id") else "")) if b.get("pay_id") or b.get("paid_at") else (
        f'UPI · <span class="mono">{esc(b["utr"])}</span>' if b.get("utr") else "<span>Confirmed by the clinic</span>")
    items = (
        ("Receipt number", f'<span class="mono">AK-{bid:06d}</span>'),
        ("Date paid", A.fmt_dt(when_paid)),
        ("Received from", esc(b.get("patient_name") or g.user.get("name") or "Patient")),
        ("For", esc(s[2])),
        ("Appointment", A.fmt_dt(b["starts_at"])),
        ("Paid by", how),
        ("Status", "Cancelled" if b["status"] == "cancelled" else "Paid"),
    )
    rows_html = "".join(f'<div class="item"><span>{k}</span><b>{v}</b></div>' for k, v in items)
    body = (
        '<div class="row noprint" style="justify-content:space-between"><a class="btn ghost sm" href="/booking/' + str(bid) + '">Back to booking</a>'
        '<button class="btn sm" onclick="print()">Print or save as PDF</button></div>'
        '<h2>Payment receipt</h2>'
        f'<div class="rx"><div class="rx-head"><div class="rx-brand">{A.LOGO}<div><b>AK Healthcare</b><small>akhealthcare.site</small></div></div>'
        f'<div class="rx-doc"><span class="paid-stamp">PAID</span></div></div>'
        f'<div class="rcpt">{rows_html}<div class="item total"><span>Amount</span><b>{A.rupees(b["amount"])}</b></div></div>'
        f'<p class="muted sm"><span>Received by</span> <b>{A.LEGAL_NAME}</b> <span>(operator of AK Healthcare).</span> '
        '<span>This receipt is made by the computer and needs no signature.</span> '
        '<a class="link" href="/refunds">Refund and cancellation policy</a></p></div>'
    )
    return A.page(VCSS + body, "/visits", True)


def _ics(s):
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


@app.get("/booking/<int:bid>/calendar.ics")
@A.authed
def booking_ics(bid):
    b = _own_booking(bid)
    if not b or b["status"] == "cancelled":
        return A.go("/visits", "Booking not found.", True)
    start = A.parse_ts(b["starts_at"]).astimezone(timezone.utc)
    end = start + timedelta(minutes=10 if b["kind"] == "video" else 30)
    link = request.host_url.rstrip("/") + f"/booking/{bid}"
    title = ("Video call with " if b["kind"] == "video" else "Clinic visit with ") + (b.get("doctor") or "the doctor")
    fmt = lambda d: d.strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AK Healthcare//Bookings//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "BEGIN:VEVENT", f"UID:booking-{bid}@{request.host}", f"DTSTAMP:{fmt(datetime.now(timezone.utc))}",
             f"DTSTART:{fmt(start)}", f"DTEND:{fmt(end)}", f"SUMMARY:{_ics(title + ' (AK Healthcare)')}",
             f"DESCRIPTION:{_ics('Open AK Healthcare at the booked time: ' + link)}",
             f"LOCATION:{_ics('Video call in the AK Healthcare app' if b['kind'] == 'video' else 'At the clinic')}",
             f"URL:{link}", "BEGIN:VALARM", "TRIGGER:-PT15M", "ACTION:DISPLAY", f"DESCRIPTION:{_ics(title)}", "END:VALARM",
             "END:VEVENT", "END:VCALENDAR"]
    r = app.response_class("\r\n".join(lines) + "\r\n", mimetype="text/calendar")
    r.headers["Content-Disposition"] = f'attachment; filename="ak-healthcare-booking-{bid}.ics"'
    r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/payments")
@A.authed
def payments_page():
    mine = A.db_get("bookings", user_id=f"eq.{g.user['id']}", order="starts_at.desc", limit="60")
    done = [b for b in mine if paid(b) or (b["status"] == "cancelled" and (b.get("paid_at") or b.get("pay_id")))]
    if not done:
        listing = '<div class="card"><p class="muted">No payments yet. When you pay for a booking, its receipt appears here.</p></div>'
    else:
        total = sum(b["amount"] for b in done if b["status"] != "cancelled")
        listing = (f'<div class="card"><div class="lbl">Paid in total</div><b style="font-size:22px">{A.rupees(total)}</b></div><div class="card">'
                   + "".join(f'<a class="item rowlink" href="/booking/{b["id"]}/receipt"><div><b>{esc(A.svc_of(b)[2])}</b>'
                             f'<div class="muted sm">{A.fmt_dt(b["starts_at"])} · {A.rupees(b["amount"])}</div></div>'
                             f'<span class="chip{" bad" if b["status"] == "cancelled" else ""}">{"Cancelled" if b["status"] == "cancelled" else "Receipt"}</span></a>'
                             for b in done) + "</div>")
    body = "<h2>Payments and receipts</h2>" + listing + '<p class="muted sm"><span>Questions about a payment?</span> <a class="link" href="/feedback">Send the clinic a message with the receipt number</a></p>'
    return A.page(body, "/account", True)


# ------------------------------------------------------------------ visit notes: list, view, write
def _meds_from_form(f):
    out = []
    for i in range(MAX_MEDS):
        name = _t(f.get(f"m{i}_name"), 80)
        if not name:
            continue
        when = [k for k, _, _ in SLOTS if f.get(f"m{i}_{k}")]
        try:
            days = int(f.get(f"m{i}_days") or 0)
        except ValueError:
            days = 0
        out.append({"name": name, "generic": _t(f.get(f"m{i}_gen"), 80) or None, "dose": _t(f.get(f"m{i}_dose"), 60), "when": when,
                    "food": f.get(f"m{i}_food") if f.get(f"m{i}_food") in dict(FOOD) else "",
                    "days": days if 0 < days <= 365 else None, "note": _t(f.get(f"m{i}_note"), 120)})
    return out


def med_rows(meds):
    shown = max(len(meds) + 1, 2)
    out = ""
    for i in range(MAX_MEDS):
        m = meds[i] if i < len(meds) else {}
        slots = "".join(f'<label><input type="checkbox" name="m{i}_{k}" value="1"{" checked" if k in (m.get("when") or []) else ""}>{lab}</label>' for k, lab, _ in SLOTS)
        food = "".join(f'<option value="{k}"{" selected" if (m.get("food") or "") == k else ""}>{lab}</option>' for k, lab in FOOD)
        out += (f'<div class="medrow"{" hidden" if i >= shown else ""} data-med>'
                f'<label><span class="mnum"><span>Medicine</span> {i + 1}</span><input name="m{i}_name" maxlength="80" value="{esc(m.get("name") or "")}" placeholder="Name and strength"></label>'
                f'<label><span>Generic name</span> <small class="muted">(optional)</small><input name="m{i}_gen" maxlength="80" value="{esc(m.get("generic") or "")}" placeholder="For example: Paracetamol"></label>'
                f'<div class="two"><label>Dose<input name="m{i}_dose" maxlength="60" value="{esc(m.get("dose") or "")}" placeholder="1 tablet"></label>'
                f'<label>Days<input name="m{i}_days" type="number" min="1" max="365" value="{m.get("days") or ""}" placeholder="Ongoing"></label></div>'
                f'<div class="slots">{slots}</div>'
                f'<label>Food<select name="m{i}_food">{food}</select></label>'
                f'<label>Note<input name="m{i}_note" maxlength="120" value="{esc(m.get("note") or "")}"></label></div>')
    return out


MORE_JS = """<script>(function(){var b=document.getElementById('moremed');if(!b)return;b.onclick=function(){
var h=document.querySelector('[data-med][hidden]');if(h){h.hidden=false;var i=h.querySelector('input');if(i)i.focus();}
if(!document.querySelector('[data-med][hidden]'))b.hidden=true;};})();</script>"""


@app.route("/notes/<int:bid>/write", methods=["GET", "POST"])
@A.authed
def notes_write(bid):
    if not is_owner():
        return A.go("/", "Only the clinic's doctors can write prescriptions.", True)
    b, cur, it = A.par(lambda: one("bookings", id=f"eq.{bid}"), lambda: one("visit_notes", booking_id=f"eq.{bid}"),
                       lambda: one("visit_intake", booking_id=f"eq.{bid}"))
    if b:  # the patient's reports they shared with the doctors (row-level security shows only shared ones)
        reps = [r for r in A.db_get("reports", user_id=f"eq.{b['user_id']}", shared="eq.true", order="created_at.desc", limit="6")]
    if not b:
        return A.go("/manage", "Booking not found.", True)
    key = write_as(b, cur)  # the doctor whose name goes on it
    if not key:
        return A.go(f"/notes/{bid}", f"Only {DOC_NAMES.get(cur['doctor'])} can change this prescription.", True)
    if request.method == "POST":
        f = request.form
        fu = (f.get("follow_up") or "").strip()
        try:
            fud = datetime.fromisoformat(fu).date() if fu else None
        except ValueError:
            return A.go(f"/notes/{bid}/write", "That follow-up date is not valid.", True)
        if fud and not (A.now().date() <= fud <= A.now().date() + timedelta(days=730)):
            return A.go(f"/notes/{bid}/write", "Choose a follow-up date from today up to 2 years ahead.", True)
        row = {"complaint": _t(f.get("complaint"), 500) or None, "diagnosis": _t(f.get("diagnosis"), 1000) or None,
               "medicines": _meds_from_form(f), "tests": _t(f.get("tests"), 600) or None,
               "advice": _t(f.get("advice"), 1500) or None, "follow_up": fud.isoformat() if fud else None,
               "care": _care().clean(f.getlist("care")), "details": ak_rxfmt.from_form(f)}
        frame = "?frame=1" if f.get("frame") else ""
        if not any(v for v in row.values()):
            return A.go(f"/notes/{bid}/write{frame}", "Write at least one thing before saving.", True)
        if cur:
            A.db("PATCH", "visit_notes", {"booking_id": f"eq.{bid}"}, row, "return=minimal")
        else:
            A.db("POST", "visit_notes", body={"booking_id": bid, **row}, prefer="return=minimal")
        doc = DOC_NAMES.get(key, "Your doctor")
        push_to(b["user_id"], {"t": "notes", "tag": f"notes-{bid}", "title": f"📝 {doc} " + ("changed your prescription" if cur else "sent your prescription"),
                               "body": ak_rxfmt.alert_text(row, b, lambda iso: date_word(iso)) + (" After-care steps too." if row["care"] else "") + " Tap to open.",
                               "url": f"/notes/{bid}"}, ttl=86400)
        if frame:  # written inside the video call: stay in the call's prescription panel
            return A.go(f"/notes/{bid}/write?frame=1", "Prescription sent. The patient can see it now.")
        return A.go(f"/notes/{bid}", "Prescription sent. The patient can see it now.")
    earlier = [n for n in A.db_get("visit_notes", user_id=f"eq.{b['user_id']}", order="created_at.desc", limit="6",
                                   select="booking_id,doctor,diagnosis,created_at") if n["booking_id"] != bid][:5]
    v = cur or {}
    intake = ""
    if it:
        since_w = dict(SINCE).get(it.get("since") or "", "")
        intake = ('<div class="card"><h3>What the patient wrote</h3>'
                  f'<div><b>{esc(it["reason"])}</b>' + (f' · {since_w}' if since_w else "") + "</div>"
                  + "".join(f'<div class="sm"><span class="muted">{lab}:</span> {esc(it[k])}</div>'
                            for k, lab in (("details", "More"), ("allergies", "Allergies"), ("current_meds", "Medicines now")) if it.get(k))
                  + "</div>")
    hist = ""
    if earlier:
        hist = ('<details class="card"><summary><h3>Earlier notes for this patient</h3></summary>'
                + "".join(f'<a class="item rowlink" href="/notes/{n["booking_id"]}"><div><b>{A.fmt_dt(n["created_at"])}</b>'
                          f'<div class="muted sm">{DOC_NAMES.get(n["doctor"], "")} · {esc((n.get("diagnosis") or "")[:80])}</div></div></a>' for n in earlier)
                + "</details>")
    shared = ""
    if b and reps:
        shared = ('<details class="card" open><summary><h3>Reports the patient shared</h3></summary>'
                  + "".join(A.rcard(r) for r in reps) + "</details>")
    complaint = v.get("complaint") or (it or {}).get("reason") or ""
    # owner 2026-12-21: "राइट विजिट नोट्स मत रखो, उसकी जगह रखो राइट प्रिस्क्रिप्शन ... प्रिस्क्रिप्शन फॉर्मेट आना चाहिए कि डॉक्टर उसके
    # लिए प्रिस्क्रिप्शन लिख के उस पेशेंट को भेज सके": the writer is a prescription pad laid out like the prescription the
    # patient gets (rx_html): clinic and doctor at the top, patient, date, consultation, allergies, then complaint,
    # diagnosis, ℞ medicines, tests, advice, follow-up and the doctor's name at the bottom. Same fields as before.
    p = ak_doctors.prof(key)
    proxy = not my_doc()  # an owner who is not a doctor writes for the booked doctor
    allergy = (it or {}).get("allergies")
    body = (
        f"<h2>{'Change prescription' if cur else 'Write prescription'}</h2>"
        '<p class="muted">Write it like your paper prescription. The patient gets it on their phone at once.</p>'
        + (f'<div class="card rx-for"><b><span>You are writing for</span> {DOC_NAMES.get(key, "the doctor")}.</b>'
           '<div class="muted sm">It goes to the patient in the doctor\'s name. The clinic keeps a note that you typed it.</div></div>'
           if proxy else "")
        + (typed_by(cur) if cur else "")
        + intake
        + f'<form method="post" class="rx rxpad form{" pad-form" if ak_pad.on(key) else ""}{" dpad-form" if key == "sid" else ""}" id="rxpad"'
        + (' action="?frame=1"><input type="hidden" name="frame" value="1">' if request.args.get("frame") else ">")
        + (ak_pad.top(key) if ak_pad.on(key) else  # owner 2026-12-27/28: Dr. Anil and Dr. Siddharth write on their own clinic pads
           f'<div class="rx-head"><div class="rx-brand">{A.LOGO}<div><b>AK Healthcare</b><small>{A.CLINIC_NAME}</small></div></div>'
           f'<div class="rx-doc"><b>{DOC_NAMES.get(key, "Doctor")}</b>'
           + (f'<small>{esc(p["qualifications"])}</small>' if p.get("qualifications") else "")
           + (f'<small><span>Reg.</span> {esc(p["registration"])}</small>' if p.get("registration") else "") + "</div></div>")
        + '<div class="rx-pt">'
        f'<div><small>Patient</small><b>{esc(b.get("patient_name") or "Patient")}</b></div>'
        f'<div><small>Date</small><b>{date_word(A.parse_ts(b["starts_at"]).date().isoformat())}</b></div>'
        f'<div><small>Consultation</small><b>{A.kind_label(b)}</b></div>'
        f'<div><small>Rx No.</small><b>{ak_rxfmt.rx_no(bid)}</b></div></div>'
        + ak_rxfmt.writer_fields(v.get("details") or {}, b, allergy)
        + f'<label>Complaint<input name="complaint" maxlength="500" value="{esc(complaint)}"></label>'
        f'<label>Findings and diagnosis<textarea name="diagnosis" maxlength="1000" rows="3">{esc(v.get("diagnosis") or "")}</textarea></label>'
        '<div class="rx-rx"><span class="rxsym">℞</span> <span>Medicines</span></div>'
        + med_rows(v.get("medicines") or [])
        + '<button type="button" class="btn ghost sm" id="moremed">+ Add another medicine</button>'
        + ak_rx.writer_box((it or {}).get("current_meds"))
        + f'<label>Tests to do<input name="tests" maxlength="600" value="{esc(v.get("tests") or "")}" placeholder="For example: CBC, fasting sugar, X-ray"></label>'
        f'<label>Advice<textarea name="advice" maxlength="1500" rows="3" placeholder="Food, rest, care at home, when to come back sooner">{esc(v.get("advice") or "")}</textarea></label>'
        f'<label>Follow-up date<input name="follow_up" type="date" min="{A.today()}" value="{esc(v.get("follow_up") or "")}"></label>'
        + _care().writer_field(v.get("care"), key)
        + f'<div class="rx-sig"><b>{DOC_NAMES.get(key, "Doctor")}</b><small>{SIG_PROXY if proxy else SIG_SELF}</small></div>'
        + RX_ML
        + '<div class="muted sm">The patient gets a notification and sees this prescription at once. They can print it, add the medicines to their reminders and, on the follow-up date, get a reminder to book.</div>'
        f'<button class="btn">{"📤 Save and send again" if cur else "📤 Send prescription to the patient"}</button>'
        + (ak_pad.foot(key) if ak_pad.on(key) else "") + '</form>'
        + shared + hist
    )
    if request.args.get("frame"):  # inside the video call (ak_calls): no header, tabs or footer
        body = ak_rxfmt.FRAME_ON + body + (f'<p class="muted sm" style="text-align:center"><a href="/notes/{bid}?frame=1">See the prescription as the patient sees it</a></p>' if cur else "")
    return A.page(VCSS + body, "/", True, MORE_JS + ak_rx.WRITER_JS + _care().WRITER_JS)


def rx_html(n, b, photo=False):
    """photo=True: a paper prescription the patient photographed, typed onto its doctor's pad (ak_papers): no Rx No., no
    QR check and no signature, and a line that the paper is the real one.
    The whole prescription (owner 2026-12-28: "फुल प्रिस्क्रिप्शन फॉर्मेशन"; layout in ak_rxfmt). On the clinic's pads for
    Dr. Anil (Kapoor Clinic) and Dr. Siddharth (Kapoor Dental Clinic), else on the AK Healthcare sheet."""
    key = n["doctor"]
    p = ak_doctors.prof(key)
    d = n.get("details") or {}
    F = ak_rxfmt
    sec = lambda lab, val: f'<div class="rx-sec"><small>{lab}</small><p>{esc(val)}</p></div>' if val else ""
    fu = f'<div class="rx-sec"><small>Follow-up</small><p><b>{date_word(n["follow_up"])}</b></p></div>' if n.get("follow_up") else ""
    doc = DOC_NAMES.get(key, "Doctor")
    inner = (F.tele_line(b) + F.vitals_html(d) + F.allergy_html(d.get("allergy"))
             + sec("Complaint", n.get("complaint")) + sec("Findings and diagnosis", n.get("diagnosis"))
             + F.med_table(n.get("medicines") or [], F.start_day(n), SLOTS, FOOD)
             + sec("Tests to do", n.get("tests")) + sec("Advice", n.get("advice")) + fu
             + (__import__("ak_papers").PAD_NOTE if photo else F.sign_block(n, b, doc, p.get("qualifications"), p.get("registration"))
                + '<p class="muted sm">Written by your doctor after your consultation. Take medicines only as written here. '
                'If you feel worse, contact the clinic, and in an emergency call 108.</p>') + RX_ML)
    if photo:
        date_txt = date_word(n["paper_date"]) if n.get("paper_date") else ""
        return ak_pad.sheet(key, date_txt, b, d, "", "", inner, "" if key == "sid" else RX_WM)
    date_txt = date_word(A.parse_ts(b["starts_at"]).date().isoformat())
    if ak_pad.on(key):  # the clinic's own pads; Dr. Siddharth's has the dental chair as its watermark (owner 2026-12-28)
        return ak_pad.sheet(key, date_txt, b, d, A.kind_label(b), F.rx_no(b["id"]), inner, "" if key == "sid" else RX_WM)
    pt = ([f'<div><small>Patient</small><b>{esc(b.get("patient_name") or "Patient")}</b></div>']
          + ([f'<div><small>Age / Sex</small><b>{F.age_sex(d)}</b></div>'] if F.age_sex(d) else [])
          + ([f'<div><small>Weight</small><b>{F.val("weight", d["weight"])}</b></div>'] if d.get("weight") else [])
          + [f'<div><small>Date</small><b>{date_txt}</b></div>', f'<div><small>Consultation</small><b>{A.kind_label(b)}</b></div>',
             f'<div class="rx-no"><small>Rx No.</small><b>{F.rx_no(b["id"])}</b></div>'])
    return (
        f'<div class="rx" id="rxsheet">{RX_WM}<div class="rx-head"><div class="rx-brand">{RX_LOGO}<div><b>AK Healthcare</b><small>akhealthcare.site</small></div></div>'
        f'<div class="rx-doc"><b>{doc}</b>' + (f'<small>{esc(p["qualifications"])}</small>' if p.get("qualifications") else "")
        + (f'<small><span>Reg.</span> {esc(p["registration"])}</small>' if p.get("registration") else "") + '</div></div>'
        f'<div class="rx-pt">{"".join(pt)}</div>' + inner + RX_FOOT + '</div>'
    )


# owner 2026-12-21: "नीचे क्लिनिक कहाँ पे है, मतलब उसका एड्रेस आना चाहिए": the clinic's name and address at the foot of
# every prescription (on screen and on paper), with a Google Maps link on screen.
RX_FOOT = (f'<div class="rx-foot"><span class="rx-pin" aria-hidden="true">📍</span><div><b>{A.CLINIC_NAME}</b>'
           f'<small>{A.CLINIC_ADDR}</small><small><span>Clinic registration</span> {A.CLINIC_REG} · akhealthcare.site</small>'
           f'<a class="noprint sm" href="{ak_doctors.MAP_URL}" target="_blank" rel="noopener">Open in Google Maps</a></div></div>')

# owner 2026-12-21: "प्रिस्क्रिप्शन के नीचे एक लाइन लिखी होनी चाहिए, जैसे कि दिस पेपर इज नॉट फॉर मेडिको लीगल पर्पस": the last
# line of every prescription (on screen, on paper, in the Share text and on the doctor's writing pad).
NOT_ML = "This prescription is not valid for medico-legal purposes."
RX_ML = f'<p class="rx-ml">{NOT_ML}</p>'
# owner 2026-12-21: "प्रिस्क्रिप्शन के ऊपर AK हेल्थ केयर का वाटर मार्क भी बना दो": a faint AK Healthcare logo and name in the
# middle of the sheet, behind the writing (on screen and on paper; an inline picture, so printers keep it).
# The logo with its own colour id: the page header (hidden on paper) holds the first id="lg", and a hidden one paints
# nothing when printed, so on paper the logo lost its wine square.
RX_LOGO = A.LOGO.replace('id="lg"', 'id="lgrx"').replace("url(#lg)", "url(#lgrx)")
RX_WM = f'<div class="rx-wm" aria-hidden="true">{RX_LOGO}<b>AK Healthcare</b></div>'


def share_text(n, b):
    """The whole prescription as plain text, for the patient's Share button (WhatsApp, SMS, email ... to family)."""
    key = n["doctor"]
    p = ak_doctors.prof(key)
    doc = DOC_NAMES.get(key, "Doctor") + "".join(f", {v}" for v in (p.get("qualifications"), ("Reg. " + p["registration"]) if p.get("registration") else None) if v)
    out = (ak_pad.share_head(key) if ak_pad.on(key) else ["Prescription · AK Healthcare", doc]) + [
           f'Patient: {b.get("patient_name") or "Patient"}',
           f'Date: {date_word(A.parse_ts(b["starts_at"]).date().isoformat())} · {A.kind_label(b)} · Rx No. {ak_rxfmt.rx_no(b["id"])}']
    d = n.get("details") or {}
    facts = [f"{lab}: {d[k]}" for k, lab in (("age", "Age"), ("sex", "Sex"), ("weight", "Weight"), ("bp", "BP"), ("pulse", "Pulse"),
                                              ("temp", "Temperature"), ("spo2", "SpO2"), ("sugar", "Sugar")) if d.get(k)]
    if facts:
        out.append(" · ".join(facts))
    if d.get("allergy"):
        out.append(f'Known allergies: {d["allergy"]}')
    for lab, k in (("Complaint", "complaint"), ("Findings and diagnosis", "diagnosis")):
        if n.get(k):
            out.append(f"{lab}: {n[k]}")
    meds = n.get("medicines") or []
    if meds:
        out.append("Medicines:")
        for i, m in enumerate(meds, 1):
            bits = [m["name"] + (f' ({m["generic"]})' if m.get("generic") else "")] + [x for x in (m.get("dose"), when_line(m), m.get("note")) if x]
            out.append(f"{i}. " + " · ".join(bits))
    for lab, k in (("Tests to do", "tests"), ("Advice", "advice")):
        if n.get(k):
            out.append(f"{lab}: {n[k]}")
    if n.get("follow_up"):
        out.append(f'Follow-up: {date_word(n["follow_up"])}')
    out += ["", f"{A.CLINIC_NAME}, {A.CLINIC_ADDR}", ak_doctors.MAP_URL, "", NOT_ML]
    return "\n".join(out)


# Share: the phone's own share sheet when it has one (WhatsApp, SMS, email ...), else WhatsApp with the text typed in.
SHARE_JS = """<script>(function(){var b=document.getElementById('rxshare'),d=document.getElementById('rxtext');if(!b||!d)return;
var t=JSON.parse(d.textContent);b.onclick=function(){if(navigator.share){navigator.share({title:'Prescription',text:t}).catch(function(){});}
else{window.open('https://wa.me/?text='+encodeURIComponent(t),'_blank','noopener');}};})();</script>"""


@app.get("/notes/<int:bid>")
@A.authed
def notes_view(bid):
    n, b = A.par(lambda: one("visit_notes", booking_id=f"eq.{bid}"), lambda: one("bookings", id=f"eq.{bid}"))
    if not n or not b:
        return A.go("/notes", "That prescription was not found.", True)
    mine = b["user_id"] == g.user["id"]
    frame = bool(request.args.get("frame"))  # inside the video call
    # owner 2026-12-28: every owner account prints it; patients print it and share it with family; "जब भी कोई भी
    # प्रिस्क्रिप्शन शेयर करे तो पूरा प्रिस्क्रिप्शन PDF ... चली जानी चाहिए": Share sends the whole prescription as a PDF file
    fname = f'Prescription-{ak_rxfmt.rx_no(bid)}.pdf'
    big = ('<div class="rx-btns noprint"><button type="button" class="btn" onclick="print()">🖨️ Print</button>'
           f'<button type="button" class="btn ghost" id="rxpdf" data-file="{fname}">📤 Share PDF</button></div>'
           '<p class="muted sm noprint rx-pdfnote" id="rxpdfmsg" role="status" hidden></p>'
           '<p class="muted sm noprint rx-share-note">Share PDF sends the whole prescription as a PDF file, exactly as you see it. '
           'You choose WhatsApp, email or another app, and who gets it.</p>')
    meds_mine = []
    if mine:  # what the app added by itself from this prescription (the database does it when the doctor sends it)
        meds_mine = A.db_get("medicines", user_id=f"eq.{g.user['id']}", select="id,name,active,rx_booking,until")
    acts = []
    if mine and n.get("medicines") and not any(m.get("rx_booking") == bid for m in meds_mine):
        have = {str(m.get("name") or "").strip().lower() for m in meds_mine if m.get("active")}
        if any(str(m.get("name") or "").strip().lower() not in have for m in n["medicines"]):  # an older prescription
            acts.append(f'<form class="inline" method="post" action="/notes/{bid}/to-meds"><button class="btn ghost sm">Add these medicines to my reminders</button></form>')
    if mine and n.get("follow_up") and not frame:
        acts.append(f'<a class="btn ghost sm" href="{book_again_url(b)}">Book the follow-up</a>')
    if mine and not frame:
        acts.append(f'<a class="btn ghost sm" href="/helper?rx={bid}">Ask AI about this prescription</a>')  # owner 2026-12-28
        acts.append(f'<a class="btn ghost sm" href="/chat/d/{n["doctor"]}">Ask the doctor</a>')
    if write_as(b, n):
        acts.append(f'<a class="btn ghost sm" href="/notes/{bid}/write{"?frame=1" if frame else ""}">Change prescription</a>')
    back = "/reports" if mine else "/notes"  # a patient's prescriptions are in My reports (owner 2026-12-28)
    body = ((ak_rxfmt.FRAME_ON if frame else "")
            + f'<div class="row noprint rx-backrow"><a class="btn ghost sm" href="{back}">Back</a></div>'
            "<h2>Prescription</h2>"
            + rx_html(n, b) + big
            + (ak_rxfmt.added_card(n, b, meds_mine, date_word) if mine else "")
            + ("" if mine else typed_by(n))
            + (__import__("ak_world").rx_note(b, n) if mine else "")
            + _care().sheets_html(n.get("care"))
            + (f'<div class="acts noprint" style="margin-top:12px">{"".join(acts)}</div>' if acts else ""))
    return A.page(VCSS + body, "/doctor" if mine else "/", True, ak_rxfmt.RXPDF_JS + ak_rxfmt.TT_JS)


def followup_card():
    """My reports (where a patient's prescriptions are): the next follow-up a doctor asked for, with Book."""
    today = A.now().date().isoformat()
    due = A.db_get("visit_notes", user_id=f"eq.{g.user['id']}", follow_up=f"gte.{today}", select="booking_id,doctor,follow_up",
                   order="follow_up.asc", limit="1")
    if not due:
        return ""
    n = due[0]
    bk = one("bookings", id=f"eq.{n['booking_id']}")
    return (f'<div class="card"><h3>Follow-up due</h3><p><b>{date_word(n["follow_up"])}</b> · {DOC_NAMES.get(n["doctor"], "")}</p>'
            + (f'<a class="btn" href="{book_again_url(bk)}">Book the follow-up</a>' if bk else "") + "</div>")


@app.get("/notes")
@A.authed
def notes_list():
    # owner 2026-12-28: every owner account can open and print every prescription the clinic wrote
    clinic = is_owner()
    if not clinic:  # a patient's prescriptions are in My reports (owner 2026-12-28: "कोई भी डुप्लीकेट चीज़ मत रखो ऐप में")
        return A.redirect("/reports")
    pick = request.args.get("doc") if request.args.get("doc") in DOC_NAMES else None
    if clinic:
        notes = A.db_get("visit_notes", order="created_at.desc", limit="60", **({"doctor": f"eq.{pick}"} if pick else {}))
    else:
        notes = A.db_get("visit_notes", user_id=f"eq.{g.user['id']}", order="created_at.desc", limit="40")
    bks = {}
    if notes:
        ids = ",".join(str(n["booking_id"]) for n in notes)
        bks = {b["id"]: b for b in A.db_get("bookings", id=f"in.({ids})", select="id,patient_name,starts_at,kind,doctor")}
    today = A.now().date().isoformat()
    due = [n for n in notes if n.get("follow_up") and n["follow_up"] >= today]
    top = ""
    if due and not clinic:
        n = min(due, key=lambda x: x["follow_up"])
        bk = bks.get(n["booking_id"])
        top = (f'<div class="card"><h3>Follow-up due</h3><p><b>{date_word(n["follow_up"])}</b> · {DOC_NAMES.get(n["doctor"], "")}</p>'
               + (f'<a class="btn" href="{book_again_url(bk)}">Book the follow-up</a>' if bk else "") + "</div>")
    chips = ""
    if clinic:
        chips = ('<div class="chips noprint" style="margin-bottom:10px">'
                 + "".join(f'<a class="chip{" on" if pick == k else ""}" href="/notes{("?doc=" + k) if k else ""}">{lab}</a>'
                           for k, lab in ((None, "All"), *((k, v) for k, v in DOC_NAMES.items()))) + "</div>")
    items = ""
    for n in notes:
        bk = bks.get(n["booking_id"], {})
        who = (esc(bk.get("patient_name") or "Patient") + f' <span class="muted sm">· {DOC_NAMES.get(n["doctor"], "")}</span>') if clinic else DOC_NAMES.get(n["doctor"], "")
        when = A.fmt_dt(bk["starts_at"]) if bk.get("starts_at") else A.fmt_dt(n["created_at"])
        meds = len(n.get("medicines") or [])
        line = esc((n.get("diagnosis") or n.get("complaint") or "")[:90])
        items += (f'<a class="item rowlink" href="/notes/{n["booking_id"]}"><div><b>{who}</b><div class="muted sm">{when} · {ak_rxfmt.rx_no(n["booking_id"])}'
                  + (f' · {meds} <span>{"medicine" if meds == 1 else "medicines"}</span>' if meds else "") + "</div>"
                  + (f'<div class="sm">{line}</div>' if line else "") + "</div></a>")
    listing = f'<div class="card">{items}</div>' if items else (
        '<div class="card"><p class="muted">No prescriptions yet. On the Bookings list, tap Write prescription on a confirmed booking.</p></div>' if clinic else
        '<div class="card"><p class="muted">No prescriptions yet. After a consultation, your doctor\'s prescription appears here.</p></div>')
    body = ('<h2>Clinic prescriptions</h2><p class="muted">Every prescription the clinic sent. Open one to print it or share it as a PDF.</p>' + chips if clinic
            else "<h2>Doctor's prescription</h2>") + top + listing
    return A.page(body, "/" if clinic else "/doctor", True)


@app.post("/notes/<int:bid>/to-meds")
@A.authed
def notes_to_meds(bid):
    n = one("visit_notes", booking_id=f"eq.{bid}")
    if not n or n["user_id"] != g.user["id"]:
        return A.go("/notes", "That prescription was not found.", True)
    have = {str(m.get("name") or "").strip().lower() for m in A.db_get("medicines", user_id=f"eq.{g.user['id']}", active="is.true", select="name")}
    doc = DOC_NAMES.get(n["doctor"], "your doctor")
    on = date_word(n["updated_at"][:10])
    new = []
    for m in n.get("medicines") or []:
        if m["name"].strip().lower() in have:
            continue
        times = [t for k, _, t in SLOTS if t and k in (m.get("when") or [])]
        bits = [f"Prescribed by {doc} on {on}"]
        if m.get("food"):
            bits.append(dict(FOOD)[m["food"]].lower())
        if m.get("days"):
            bits.append(f'for {m["days"]} days')
        if "sos" in (m.get("when") or []):
            bits.append("only when needed")
        if m.get("note"):
            bits.append(m["note"])
        t = ak_rxfmt.till(m, ak_rxfmt.start_day(n))
        new.append({"name": m["name"][:80], "dose": (m.get("dose") or "")[:60] or None, "times": times,
                    "notes": ", ".join(bits)[:300], "active": True, "rx_booking": bid, "until": t.isoformat() if t else None})
    if not new:
        return A.go(f"/notes/{bid}", "These medicines are already in My medicines.")
    A.db("POST", "medicines", body=new, prefer="return=minimal")
    return A.go("/meds", "Added to My medicines")


# ------------------------------------------------------------------ follow-up reminders (called by the cron)
def send_followups():
    try:
        r = A.http("POST", "/rest/v1/rpc/due_followups", None, data=json.dumps({"p_secret": server_secret()}))
        due = r.json() if r.ok else []
    except Exception:
        return 0
    sent = 0
    for it in due:
        doc = DOC_NAMES.get(it.get("doctor"), "Your doctor")
        sent += push_to(it["user"], {"t": "followup", "tag": f"followup-{it['booking']}", "title": "📅 Follow-up due",
                                     "body": f"{doc} asked you to come back for a follow-up. Tap to book it.",
                                     "url": f"/notes/{it['booking']}"}, ttl=86400)
    return sent


def send_visit_reminders():
    """About 24 hours before every confirmed booking, and 1 hour before a clinic visit (due_visit_reminders in SQL)."""
    try:
        r = A.http("POST", "/rest/v1/rpc/due_visit_reminders", None, data=json.dumps({"p_secret": server_secret()}))
        due = r.json() if r.ok else []
    except Exception:
        return 0
    sent = 0
    for it in due:
        doc = it.get("doctor") or "the doctor"
        at = A.parse_ts(it["starts_at"]).strftime("%I:%M %p").lstrip("0")
        video = it.get("bkind") == "video"
        url = f"/booking/{it['booking']}"
        if it["kind"] == "day" and not video:  # ask "Will you come?" (ak_come), so a free time can go to someone else
            title, body, url = "📅 Tomorrow: clinic visit", f"With {doc} at {at}. Will you come? Tap to tell the clinic.", url + "#coming"
            if it.get("form") is False:
                body += " You can also tell the doctor why you are coming."
        else:
            if it["kind"] == "day":
                title, body = "📅 Tomorrow: video call", f"With {doc} at {at}. Open AK Healthcare at that time to start the call."
            else:
                title, body = "🏥 Clinic visit in 1 hour", f"With {doc} at {at}. Please come a little early."
            if it.get("form") is False:  # the pre-visit form is not filled in yet
                body += " Tap to tell the doctor why you are coming: it saves time in your consultation."
        sent += push_to(it["user"], {"t": "remind", "tag": f"visit-{it['booking']}-{it['kind']}", "title": title, "body": body,
                                     "url": url}, ttl=3600)
    return sent


def send_rate_asks():
    """One push per finished consultation asking for stars (owner 2026-12-14): 70 minutes after the booked time of a
    video call the doctor answered (no new call can start then), 2 hours after a clinic visit, only 9 AM to 9 PM on the patient's clock, only once (due_rate_asks in SQL)."""
    try:
        r = A.http("POST", "/rest/v1/rpc/due_rate_asks", None, data=json.dumps({"p_secret": server_secret()}))
        due = r.json() if r.ok else []
    except Exception:
        return 0
    sent = 0
    for it in due:
        doc = it.get("doctor") or "your doctor"
        what = "video call" if it.get("bkind") == "video" else "visit"
        sent += push_to(it["user"], {"t": "remind", "tag": f"rate-{it['booking']}", "title": f"⭐ How was your {what} with {doc}?",
                                     "body": "Tap to give stars. It takes a few seconds and helps other patients.",
                                     "url": f"/booking/{it['booking']}#rate"}, ttl=86400)
    return sent


# ------------------------------------------------------------------ what the AI may read (ak_ai.record_text)
def record_lines(uid):
    """The doctors' visit notes for the AI, newest first (the AI must follow them and never contradict them)."""
    try:
        notes = A.db_get("visit_notes", user_id=f"eq.{uid}", order="created_at.desc", limit="4")
    except Exception:
        return []
    out = []
    for n in notes:
        meds = "; ".join(f'{m["name"]} {m.get("dose") or ""} {when_line(m)}'.strip() for m in n.get("medicines") or [])
        line = f'- {DOC_NAMES.get(n["doctor"], "Doctor")} on {A.fmt_dt(n["created_at"])}'
        for lab, k in (("complaint", "complaint"), ("diagnosis", "diagnosis"), ("tests", "tests"), ("advice", "advice")):
            if n.get(k):
                line += f"; {lab}: {n[k][:300]}"
        if meds:
            line += f"; prescribed: {meds[:400]}"
        if n.get("follow_up"):
            line += f"; follow-up on {n['follow_up']}"
        if n.get("care"):
            line += "; " + _care().ai_line(n["care"])
        out.append(line)
    return out


def prescribed_names(uid):
    try:
        notes = A.db_get("visit_notes", user_id=f"eq.{uid}", select="medicines", order="created_at.desc", limit="10")
    except Exception:
        return []
    return [str(m.get("name") or "").lower().strip() for n in notes for m in (n.get("medicines") or [])]
