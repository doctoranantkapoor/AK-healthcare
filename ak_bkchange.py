"""Changing or cancelling a booking (detail audit, journey 1; the owner said yes on 2026-12-20: "आप ऐड कर दो").
Compared with Zocdoc, the NHS App, Doctolib, MyChart and HotDoc:
- The clinic hears (push) when a patient cancels or moves a booking, and the patient hears when the clinic does.
- Once a booking's time has passed the patient can no longer move or cancel it (Zocdoc and the NHS App do the same);
  the clinic still can on /manage.
- Cancelling is a step inside the page (so it is in Hindi too, unlike the old browser pop-up). It says what happens to
  the money for THIS booking (the /refunds rules) and asks for an optional reason, which only goes to the clinic in the
  alert. Nothing new is stored: no database change.
- A cancelled booking's page has a clear "Book a new time" button.
"""
import json
from datetime import timedelta

from flask import g

import ak_app as A
import ak_home as H

esc = A.esc
REASONS = (("better", "I feel better now"), ("time", "This time does not suit me"),
           ("other_doc", "I will see another doctor"), ("mistake", "I booked by mistake"), ("other", "Another reason"))
PAST_MSG = "This time has passed, so the booking can't be changed now. You can book a new time."
GONE_MSG = "This booking is already cancelled."
REFUND_BEFORE = timedelta(hours=24)  # /refunds: full refund when cancelled at least 24 hours before


def is_past(b, now=None):
    return A.parse_ts(b["starts_at"]) <= (now or A.now())


def by_patient(b):
    return b.get("user_id") == g.user["id"]


def has_paid(b):
    """Money reached the clinic, or the patient says it did (a UPI reference or "I have paid" on WhatsApp)."""
    return bool(__import__("ak_visit").paid(b) or b.get("pay_id") or b.get("utr"))


def refund_due(b, now=None):
    return A.parse_ts(b["starts_at"]) - (now or A.now()) >= REFUND_BEFORE


def _price(b):
    return __import__("ak_place").price(b["amount"])


def money_box(b):
    """What happens to the money if the patient cancels this booking now (the /refunds rules)."""
    if not has_paid(b):
        return '<div class="bkc-money"><span>You have not paid anything for this booking, so you lose nothing.</span></div>'
    rule = ("You get all of it back within 5 to 7 working days, because you are cancelling 24 hours or more before your time."
            if refund_due(b) else
            "This is less than 24 hours before your time, so the money is not returned. Instead, you can move the "
            "booking to another time without paying again.")
    return (f'<div class="bkc-money"><div><span>Amount you paid:</span> <b>{_price(b)}</b></div>'
            f'<div class="sm"><span>{rule}</span> <a class="link" href="/refunds">Refund rules</a></div></div>')


KEEP = ('<button type="button" class="btn ghost sm" onclick="this.closest(\'details\').removeAttribute(\'open\')">'
        'No, keep this booking</button>')


def cancel_box(b, nxt=""):
    """The in-page "Cancel booking" step (patient on the booking page, reception on /manage)."""
    n = f'<input type="hidden" name="next" value="{esc(nxt)}">' if nxt else ""
    who = (f'<div class="muted sm"><span>{esc(b["doctor"])}</span> · <span>{A.fmt_dt(b["starts_at"])}</span></div>')
    if nxt == "/manage":
        money = ""
        if has_paid(b):
            money = (f'<div class="bkc-money"><div><span>Amount the patient paid:</span> <b>{A.rupees(b["amount"])}</b></div>'
                     '<div class="sm"><span>When the clinic cancels, the patient gets all of it back.</span></div></div>')
        inner = ('<div class="muted sm"><span>The patient gets a message on their phone.</span></div>' + money
                 + f'<form method="post" action="/booking/{b["id"]}/cancel" class="row">{n}'
                 f'<button class="btn sm">Yes, cancel this booking</button>{KEEP}</form>')
    else:
        opts = '<option value="">Choose a reason</option>' + "".join(f'<option value="{k}">{t}</option>' for k, t in REASONS)
        inner = (money_box(b)
                 + f'<form method="post" action="/booking/{b["id"]}/cancel" class="form">{n}'
                 f'<label>Why are you cancelling? (you can skip this)<select name="reason">{opts}</select></label>'
                 '<div class="muted sm">Only the clinic sees your reason.</div>'
                 f'<div class="row"><button class="btn sm">Yes, cancel this booking</button>{KEEP}</div></form>')
    return (f'<details class="bkc" id="cancel{b["id"]}"><summary class="btn ghost sm">Cancel booking</summary>'
            f'<div class="bkc-box"><h4>Cancel this booking?</h4>{who}{inner}</div></details>')


def new_time_btn(b):
    return f'<a class="btn" href="{__import__("ak_visit").book_again_url(b)}">Book a new time</a>'


def stop_change(b):
    """A redirect when this booking can't be moved or cancelled any more, else None."""
    if not b:
        return A.go("/visits", "Booking not found.", True)
    if b["status"] == "cancelled":
        return A.go(f"/booking/{b['id']}", GONE_MSG, True)
    if by_patient(b) and is_past(b):  # the clinic may still tidy up past bookings on /manage
        return A.go(f"/booking/{b['id']}", PAST_MSG, True)
    return None


def _when(b, at=None):
    return __import__("ak_paylater").short_when(dict(b, starts_at=at) if at else b)


def _push(who, title, body, url, bid):
    try:
        A.push_to(who, {"t": "remind", "tag": f"bk-{bid}", "title": title, "body": body, "url": url}, ttl=86400)
    except Exception:
        pass


def after_cancel(b, reason=""):
    """Tell the other side. Call with the booking as it was before it was cancelled."""
    if by_patient(b):
        why = dict(REASONS).get(reason or "")
        money = ""
        if has_paid(b):
            money = f" Paid {A.rupees(b['amount'])}: " + ("full refund due (cancelled 24+ hours before)." if refund_due(b)
                                                         else "no refund (less than 24 hours before).")
        _push("owners", "❌ Patient cancelled a booking",
              f"{b.get('patient_name') or 'A patient'} · {b['doctor']}, {_when(b)}." + (f" Reason: {why}." if why else "") + money,
              "/manage#m-past", b["id"])
        return "Booking cancelled. The clinic has been told."
    _push(b["user_id"], "❌ Your booking was cancelled",
          f"{b['doctor']}, {_when(b)}. The clinic cancelled it." + (" You get all your money back." if has_paid(b) else "")
          + " Tap to book a new time.", f"/booking/{b['id']}", b["id"])
    return "Booking cancelled. The patient has been told."


def after_move(b, new_at):
    """Tell the other side about the new time (b = the booking before the move, new_at = the new datetime)."""
    new = new_at.isoformat()
    if by_patient(b):
        _push("owners", "📅 Patient moved a booking",
              f"{b.get('patient_name') or 'A patient'} · {b['doctor']}: from {_when(b)} to {_when(b, new)}.",
              "/manage#m-upcoming", b["id"])
        return "New time saved. The clinic has been told."
    _push(b["user_id"], "📅 New time for your booking", f"{b['doctor']}: now {_when(b, new)}. Tap to see it.",
          f"/booking/{b['id']}", b["id"])
    return "New time saved. The patient has been told."


A.CSS_PARTS.append(
    ".bkc{display:inline-block;margin-top:8px}"
    ".bkc[open]{display:block}"
    ".bkc>summary{list-style:none;display:inline-flex;cursor:pointer}"
    ".bkc>summary::-webkit-details-marker{display:none}"
    ".bkc-box{margin-top:10px;padding:12px 14px;border:1px solid var(--line);border-radius:14px;background:var(--tint,#FBEEF2)}"
    ".bkc-box h4{margin:0 0 4px}"
    ".bkc-money{margin:10px 0;padding:10px 12px;border-radius:12px;background:#fff;border:1px solid var(--line)}"
    ".bkc-box .row{flex-wrap:wrap;gap:8px;margin-top:8px}"
)

HI_PAIRS = (
    ("Cancel this booking?", "यह बुकिंग कैंसल करें?"),
    ("You have not paid anything for this booking, so you lose nothing.",
     "इस बुकिंग के लिए आपने कोई पैसे नहीं दिए हैं, इसलिए आपका कोई नुकसान नहीं है।"),
    ("Amount you paid:", "आपने जो पैसे दिए:"),
    ("You get all of it back within 5 to 7 working days, because you are cancelling 24 hours or more before your time.",
     "आपको पूरे पैसे 5 से 7 कामकाजी दिनों में वापस मिलेंगे, क्योंकि आप अपने समय से 24 घंटे या उससे पहले कैंसल कर रहे हैं।"),
    ("This is less than 24 hours before your time, so the money is not returned. Instead, you can move the booking to "
     "another time without paying again.",
     "आपके समय में 24 घंटे से कम बचे हैं, इसलिए पैसे वापस नहीं मिलेंगे। इसकी जगह आप बुकिंग को किसी और समय पर बदल सकते हैं, दोबारा पैसे नहीं लगेंगे।"),
    ("Refund rules", "पैसे वापसी के नियम"),
    ("Why are you cancelling? (you can skip this)", "आप कैंसल क्यों कर रहे हैं? (चाहें तो छोड़ दें)"),
    ("Choose a reason", "वजह चुनें"),
    ("I feel better now", "अब मैं ठीक हूँ"),
    ("This time does not suit me", "यह समय मेरे लिए ठीक नहीं है"),
    ("I will see another doctor", "मैं किसी और डॉक्टर को दिखाऊँगा"),
    ("I booked by mistake", "गलती से बुकिंग हो गई"),
    ("Another reason", "कोई और वजह"),
    ("Only the clinic sees your reason.", "आपकी वजह सिर्फ़ क्लिनिक देखेगा।"),
    ("Yes, cancel this booking", "हाँ, यह बुकिंग कैंसल करें"),
    ("No, keep this booking", "नहीं, बुकिंग रहने दें"),
    ("Cancel booking", "बुकिंग कैंसल करें"),
    ("The patient gets a message on their phone.", "मरीज़ के फ़ोन पर मैसेज जाएगा।"),
    ("Amount the patient paid:", "मरीज़ ने जो पैसे दिए:"),
    ("When the clinic cancels, the patient gets all of it back.", "क्लिनिक कैंसल करे तो मरीज़ को पूरे पैसे वापस मिलते हैं।"),
    ("Book a new time", "नया समय बुक करें"),
    ("Booking cancelled. The clinic has been told.", "बुकिंग कैंसल हो गई। क्लिनिक को बता दिया गया है।"),
    ("Booking cancelled. The patient has been told.", "बुकिंग कैंसल हो गई। मरीज़ को बता दिया गया है।"),
    ("New time saved. The clinic has been told.", "नया समय सेव हो गया। क्लिनिक को बता दिया गया है।"),
    ("New time saved. The patient has been told.", "नया समय सेव हो गया। मरीज़ को बता दिया गया है।"),
    (PAST_MSG, "यह समय निकल चुका है, इसलिए अब बुकिंग बदली नहीं जा सकती। आप नया समय बुक कर सकते हैं।"),
    (GONE_MSG, "यह बुकिंग पहले ही कैंसल हो चुकी है।"),
    # the cancelled booking's card had no Hindi at all (found by this audit's Hindi scan)
    ("This booking is cancelled", "यह बुकिंग कैंसल हो गई है"),
    ("If you already paid, send the clinic a message and we will sort out your payment.",
     "अगर आपने पैसे दे दिए थे, तो क्लिनिक को मैसेज भेजें। हम आपके पैसों का हिसाब ठीक कर देंगे।"),
    ("Back to visits", "मेरी बुकिंग पर वापस"),
)
H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))
