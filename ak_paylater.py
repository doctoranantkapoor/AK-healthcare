"""Pay later (owner 2026-12-15).

1. Cash at the clinic ("in appointments there should be cash on clinic visit"; later the same day "Delete online payment
   from appointment of clinic visit"): a clinic visit is NEVER paid in the app (CLINIC_CASH_ONLY). Booking one calls the
   database function choose_cash() at once (auto_cash), which confirms it and marks it pay_later; the patient pays at
   reception and staff tap "Payment received" on /manage. If that fails, the booking page shows "✓ Confirm my
   appointment" (the same function). The online pay routes refuse clinic visits and phone-confirmed video calls.
2. Video calls confirmed on the phone: after booking a video call the patient is NOT sent to pay. The booking page shows
   the clinic's number 94152 32231 with a Call button (the owner asked for this number here, although it is one of
   A.PRIVATE_PHONES everywhere else) and says: tell them the doctor, date and time and say "Please confirm my video call".
   "I have called" -> waiting for the clinic (awaiting_confirmation) and every owner gets a push. Staff confirm on
   /manage ("Confirm video call"): confirmed + pay_later, and the patient gets a push.
3. Video calls are paid ONLINE, never in cash (owner 2026-12-15, later the same day): once the patient has called, the
   booking page shows "💳 Online payment" (qr_card): the patient's WhatsApp number (from the booking, can be changed),
   then one button that opens WhatsApp to the same clinic number with the message already written: doctor, date and
   time, fee, patient, their number, booking number and "please send me the QR code". The clinic sends a UPI QR code;
   staff tap "Payment received" on /manage. WhatsApp only lets an app type the message; the patient presses Send.
A pay_later booking counts as paid (doctor chat, stars, receipt) only once staff tap "Payment received" (paid_at).
DB: migration 20261215130000_pay_later_cash_and_phone (bookings.pay_later; patients can't set it; choose_cash()).
"""
import json
from urllib.parse import quote

from flask import g

import ak_app as A
import ak_home as H
import ak_calls
import ak_slots
from ak_app import app, esc

VIDEO_BY_PHONE = True  # video calls: call the clinic to confirm, no paying in the app (owner 2026-12-15)
CLINIC_CASH_ONLY = True  # clinic visits: no online payment, cash at the clinic only (owner 2026-12-15: "Delete online payment from appointment of clinic visit")
NO_ONLINE_MSG = "This booking is not paid in the app. Clinic visit: pay in cash at the clinic. Video call: call the clinic to confirm, then tap Online payment for the QR code."
PHONE = "9415232231"  # shown ONLY on the video-call booking page, at the owner's request
PHONE_SHOW = "94152 32231"
PHONE_TEL = "+91" + PHONE
WA_URL = "https://wa.me/91" + PHONE  # the same clinic number on WhatsApp, for the video-call QR code (owner 2026-12-15)
CALLED_LATE = "Someone else booked this time before you called. Please pick a new time under Change date or time, then call the clinic."


def by_phone(b):
    return VIDEO_BY_PHONE and b.get("kind") == "video"


def cash_only(b):
    """A clinic visit: confirmed at once when booked, paid in cash at the clinic reception. Never paid in the app."""
    return CLINIC_CASH_ONLY and b.get("kind") == "appointment"


def no_online(b):
    """No paying in the app for this booking: cash at the clinic, or a video call confirmed on the phone."""
    return cash_only(b) or by_phone(b)


def auto_cash(b):
    """A new clinic visit: confirm it at once, to be paid in cash at the clinic (choose_cash() in the database checks it
    is the patient's own, in the future and the time is free). Returns its answer: ok / taken / past / no."""
    try:
        return ak_calls.rpc("choose_cash", p_booking=int(b["id"]))
    except A.Fail:
        return "no"


def new_visit_push(b):
    push_owners(b, "📅 New clinic visit", f"{b.get('patient_name') or 'A patient'}: {b['doctor']}, {short_when(b)}. "
                                         f"Will pay {A.rupees(b['amount'])} in cash at reception.")


def money_in(b):
    """Money received: online, by UPI, or at the clinic. Mirrors the SQL: paid_at, or confirmed without pay_later."""
    return b.get("status") != "cancelled" and bool(b.get("paid_at") or (b.get("status") == "confirmed" and not b.get("pay_later")))


def owes(b):
    """Confirmed, but the patient still pays at the clinic (cash) or as the clinic said on the phone."""
    return b.get("status") == "confirmed" and bool(b.get("pay_later")) and not b.get("paid_at")


def told_called(b):
    """The patient tapped "I have called" (an old UPI booking waiting for confirmation has a UTR instead)."""
    return by_phone(b) and b.get("status") == "awaiting_confirmation" and not b.get("utr") and not b.get("paid_at")


def call_btn(label):
    return f'<a class="btn" href="tel:{PHONE_TEL}">{label}</a>'


def abroad_line():
    try:
        far = A.abroad() or __import__("ak_place").acct_abroad()
    except Exception:
        far = False
    return f'<p class="muted sm"><span>From outside India, call</span> <b class="mono">+91 {PHONE_SHOW}</b></p>' if far else ""


AFTER_S = 180  # "I have called" shows 3 minutes after the patient taps the number (owner 2026-12-15: "after 3 to 5 minutes")

# Hides "I have called" until AFTER_S seconds after the number was tapped (remembered per booking on this phone, so it
# survives the trip to the phone app and a reload). Without scripts the button simply shows.
AFTER_JS = r"""<script>(function(){var id="__ID__",k="akcall-"+id,W=__MS__,a=document.getElementById("plafter"+id),
h=document.getElementById("plhint"+id),t=document.getElementById("pltel"+id),m=0;if(!a||!h||!t)return;
function get(){try{return +localStorage.getItem(k)||m}catch(e){return m}}
function put(v){m=v;try{localStorage.setItem(k,String(v))}catch(e){}}
function chk(){var s=get();if(s&&Date.now()-s>=W){a.hidden=false;h.hidden=true;return}
a.hidden=true;h.hidden=false;if(s)setTimeout(chk,Math.min(s+W-Date.now()+250,20000))}
t.addEventListener("click",function(){if(!get())put(Date.now());chk()});
document.addEventListener("visibilitychange",function(){if(!document.hidden)chk()});chk()})();</script>"""


def call_card(b):
    """Video call, just booked: call the clinic to confirm it. No paying in the app.
    Owner 2026-12-15: only ONE thing to tap at first, the number; "I have called" comes 3 minutes after tapping it."""
    when = A.fmt_dt(b["starts_at"])
    bid = int(b["id"])
    return (
        '<div class="card plc" id="callnow"><h3>📞 Call the clinic to confirm</h3>'
        '<p class="sm"><span>Your video call is booked, but it is not confirmed yet.</span> <b>You do not pay now.</b></p>'
        '<ol class="plsteps">'
        '<li>Tap the number below. Your phone will call the clinic.</li>'
        '<li><span>Tell them the doctor, the date and the time:</span>'
        f'<div class="plsay"><b>{esc(b["doctor"])}</b> · <span data-at="{esc(b["starts_at"])}">{when}</span></div></li>'
        '<li><span>And say:</span> <b>“Please confirm my video call.”</b></li></ol>'
        f'<a class="btn pltel" id="pltel{bid}" href="tel:{PHONE_TEL}">📞 <span class="mono">{PHONE_SHOW}</span></a>{abroad_line()}'
        f'<p class="muted sm" id="plhint{bid}" hidden>The “I have called” button comes here 3 minutes after you tap the number.</p>'
        f'<div class="plafter" id="plafter{bid}"><p class="sm"><b>Have you called the clinic?</b> <span>Then tap here:</span></p>'
        f'<form method="post" action="/booking/{bid}/called"><button class="btn">✓ I have called</button></form></div>'
        '<p class="muted sm">Please call within 30 minutes, or someone else may book this time.</p></div>'
        + AFTER_JS.replace("__ID__", str(bid)).replace("__MS__", str(AFTER_S * 1000))
    )


def wait_card(b):
    """Video call: the patient says they called. Wait for the clinic."""
    return (
        '<div class="card plc"><h3>⏳ Please wait for the clinic</h3>'
        '<p class="sm">You told us you called the clinic. Please wait until the clinic confirms your video call. '
        'You will get a message on this phone when it is confirmed.</p>'
        f'<div class="row">{call_btn("📞 Call 94152 32231 again")}</div>{abroad_line()}</div>'
    )


def qr_message(b, phone=None, hindi=False):
    """The WhatsApp message to the clinic, written for the patient (owner 2026-12-15: "automatically ... date, time of
    the video call, to which doctor ... can you give me the QR code for the payment of video call")."""
    when = short_when(b)
    who = (b.get("patient_name") or "").strip()
    ph = (phone if phone is not None else b.get("contact_phone")) or ""
    no = f"AK-{int(b['id']):06d}"
    if hindi:
        lines = ["नमस्ते कपूर क्लिनिक। मुझे अपनी वीडियो कॉल के पैसे ऑनलाइन देने हैं। कृपया पैसे देने के लिए QR कोड भेज दीजिए।", "",
                 f"डॉक्टर: {b['doctor']}", f"दिन और समय: {when} (भारत का समय)", f"फ़ीस: {A.rupees(b['amount'])}"]
        lines += [f"मरीज़: {who}"] if who else []
        lines += [f"मेरा नंबर: {ph}", f"बुकिंग: {no}"]
    else:
        lines = ["Hello Kapoor Clinic. I want to pay online for my video call. Please send me the QR code for the payment.", "",
                 f"Doctor: {b['doctor']}", f"Date and time: {when} (India time)", f"Fee: {A.rupees(b['amount'])}"]
        lines += [f"Patient: {who}"] if who else []
        lines += [f"My number: {ph}", f"Booking: {no}"]
    return "\n".join(lines)


def wants_qr(b):
    """A video call the patient has called about (or the clinic confirmed) and that is not paid yet."""
    return by_phone(b) and (told_called(b) or owes(b))


# Builds the WhatsApp link from the number box on the phone, so the message has the number the patient typed.
QR_JS = r"""<script>(function(){var id="__ID__",i=document.getElementById("plqrph"+id),a=document.getElementById("plqrgo"+id),
e=document.getElementById("plqrerr"+id),T=__MSG__,U="__URL__";if(!i||!a)return;
function link(){var v=(i.value||"").replace(/[^\d+]/g,"");a.href=U+"?text="+encodeURIComponent(T.replace("__PH__",v));return v}
i.addEventListener("input",function(){link();if(e)e.hidden=true});
a.addEventListener("click",function(ev){var v=link();if(v.replace(/\D/g,"").length<10){ev.preventDefault();if(e)e.hidden=false;i.focus()}});link()})();</script>"""


def qr_card(b):
    """Video call: pay online. The patient's WhatsApp number first, then one button that opens WhatsApp to the clinic
    with the message already written. Nothing is stored; the number is used only in that message."""
    bid = int(b["id"])
    hindi = A.cur_lang() == "hi"
    ph = b.get("contact_phone") or ""
    url = f"{WA_URL}?text={quote(qr_message(b, hindi=hindi), safe='')}"
    tmpl = qr_message(b, phone="__PH__", hindi=hindi)
    return (
        f'<div class="card plc plqr" id="payqr"><h3>💳 Online payment</h3>'
        f'<p class="sm"><span>Video calls are paid online, not in cash.</span> <b>{A.rupees(b["amount"])}</b></p>'
        '<ol class="plsteps">'
        '<li>Check your WhatsApp number.</li>'
        '<li>Tap the green button. WhatsApp opens with your message already written. Just press Send.</li>'
        '<li>The clinic sends you a QR code. Pay with any UPI app (Google Pay, PhonePe, Paytm).</li></ol>'
        f'<label>Your WhatsApp number<input id="plqrph{bid}" inputmode="tel" maxlength="20" value="{esc(ph)}" '
        'placeholder="10 digit number" autocomplete="tel"></label>'
        f'<p class="sp-err sm" id="plqrerr{bid}" role="alert" hidden>Please write your WhatsApp number first.</p>'
        f'<a class="btn plwa" id="plqrgo{bid}" href="{esc(url)}" target="_blank" rel="noopener">'
        '<span aria-hidden="true">💳</span>&nbsp;<span>Online payment · get the QR code on WhatsApp</span></a>'
        '<p class="muted sm">When the clinic gets your payment, this page shows “Paid”.</p></div>'
        + QR_JS.replace("__ID__", str(bid)).replace("__MSG__", json.dumps(tmpl)).replace("__URL__", WA_URL)
    )


def cash_card(b):
    """Clinic visit, not confirmed yet (normally a clinic visit is confirmed the moment it is booked: auto_cash)."""
    if cash_only(b):
        return (
            '<div class="card plc" id="cash"><h3>💵 Pay at the clinic</h3>'
            '<p class="muted sm"><span>Tap below to confirm your appointment.</span> '
            f'<span>Pay in cash at the clinic reception when you come:</span> <b>{A.rupees(b["amount"])}</b></p>'
            f'<form method="post" action="/booking/{b["id"]}/cash"><button class="btn">✓ Confirm my appointment</button></form></div>'
        )
    return (
        '<div class="card plc" id="cash"><h3>💵 Or pay cash at the clinic</h3>'
        '<p class="muted sm"><span>Tap below and your appointment is confirmed at once.</span> '
        f'<span>Pay in cash at the clinic reception when you come:</span> <b>{A.rupees(b["amount"])}</b></p>'
        f'<form method="post" action="/booking/{b["id"]}/cash"><button class="btn ghost">💵 Pay cash at the clinic</button></form></div>'
    )


def owes_line(b):
    """The pay line in the booking summary of a pay-later booking."""
    if not b.get("pay_later") or b.get("status") == "cancelled":
        return ""
    if b.get("paid_at"):
        return '<div class="muted sm">Paid to the clinic ✓</div>'
    if b["kind"] == "video":
        return (f'<div class="sm"><span>💳 Pay online:</span> <b>{A.rupees(b["amount"])}</b> '
                '<a class="link" href="#payqr">Get the QR code on WhatsApp</a></div>')
    return f'<div class="sm"><span>💵 Pay in cash at the clinic reception:</span> <b>{A.rupees(b["amount"])}</b></div>'


def chat_note(b):
    if owes(b) and __import__("ak_chat").doc_of(b):
        return '<p class="muted sm">💬 Chat with the doctor opens once the clinic has your payment.</p>'
    return ""


def steps(b, finished):
    """Booking progress for the two pay-later ways. None = the normal Booked → Paid → Confirmed → Visit."""
    st = b["status"]
    if by_phone(b) and not b.get("paid_at") and not b.get("utr"):
        return [("Booked", True), ("Called", st in ("awaiting_confirmation", "confirmed")), ("Confirmed", st == "confirmed"), ("Video call", finished)]
    if b.get("pay_later") and b["kind"] != "video":
        return [("Booked", True), ("Confirmed", st == "confirmed"), ("Visit", finished), ("Paid", bool(b.get("paid_at")))]
    return None


def chip(b):
    if by_phone(b) and b["status"] == "awaiting_payment":
        return ("Call to confirm", "warn")
    if told_called(b):
        return ("Waiting for the clinic", "warn")
    return None


def push_owners(b, title, body):
    try:
        A.push_to("owners", {"t": "remind", "tag": f"pl-{b['id']}", "title": title, "body": body, "url": "/manage#m-confirm"}, ttl=3600)
    except Exception:
        pass


def short_when(b):
    return A.parse_ts(b["starts_at"]).astimezone(A.TZ).strftime("%a %d %b, %I:%M %p").replace(" 0", " ")


@app.post("/booking/<int:bid>/called")
@A.authed
def booking_called(bid):
    b = A.own_booking(bid)
    if not b or not by_phone(b):
        return A.go("/visits", "Booking not found.", True)
    if b["status"] == "awaiting_confirmation":
        return A.go(f"/booking/{bid}", "Thank you. Please wait until the clinic confirms your video call.")
    if b["status"] != "awaiting_payment":
        return A.go(f"/booking/{bid}")
    if A.parse_ts(b["starts_at"]) <= A.now():
        return A.go(f"/booking/{bid}", "This time has passed. Please pick a new time under Change date or time.", True)
    if ak_slots.clash(b):
        return A.go(f"/booking/{bid}", CALLED_LATE, True)
    A.db_update("bookings", bid, {"status": "awaiting_confirmation"})
    push_owners(b, "📹 Video call to confirm", f"{b.get('patient_name') or 'A patient'}: {b['doctor']}, {short_when(b)}. "
                                              "They say they called the clinic. Confirm it in Bookings.")
    return A.go(f"/booking/{bid}", "Thank you. Please wait until the clinic confirms your video call.")


@app.post("/booking/<int:bid>/cash")
@A.authed
def booking_cash(bid):
    b = A.own_booking(bid)
    if not b or b["kind"] != "appointment":
        return A.go("/visits", "Booking not found.", True)
    was = b["status"]
    try:
        res = ak_calls.rpc("choose_cash", p_booking=bid)
    except A.Fail:
        res = "no"
    if res == "taken":
        return A.go(f"/booking/{bid}", A.LATE_MSG, True)
    if res == "past":
        return A.go(f"/booking/{bid}", "This time has passed. Please pick a new time under Change date or time.", True)
    if res != "ok":
        return A.go(f"/booking/{bid}", "This booking can't be changed to cash now.", True)
    if was == "awaiting_payment":
        push_owners(b, "💵 Cash at the clinic", f"{b.get('patient_name') or 'A patient'}: {b['doctor']}, {short_when(b)}. "
                                                f"Will pay {A.rupees(b['amount'])} at reception.")
    return A.go(f"/booking/{bid}", "Your appointment is confirmed. Pay in cash at the clinic reception.")


@app.post("/booking/<int:bid>/money-in")
@A.authed
def booking_money_in(bid):
    """Staff: the patient paid at the clinic (or as agreed on the phone). Opens the doctor chat, stars and the receipt."""
    if not is_clinic():
        return A.go("/", "Only clinic staff can do this.", True)
    try:
        A.db("PATCH", "bookings", {"id": f"eq.{int(bid)}", "pay_later": "is.true", "paid_at": "is.null"},
             {"paid_at": A.datetime.now(A.timezone.utc).isoformat()}, "return=minimal")
    except A.Fail:
        return A.go("/manage", "Only clinic staff can do this.", True)
    return A.go("/manage", "Payment saved")


# ------------------------------------------------------------------ clinic side (/manage)
def is_clinic():
    """Owners and clinic staff (the same test as /manage; the database checks again)."""
    if (g.user.get("email") or "").lower() in A.OWNER_EMAILS:
        return True
    try:
        return bool(A.db_get("staff", select="email", limit="1"))
    except A.Fail:
        return False


def staff_confirm_label(b):
    if no_online(b) and not b.get("utr") and not b.get("paid_at"):
        return "✓ Confirm video call" if by_phone(b) else "✓ Confirm appointment"
    return "Confirm payment received"


def staff_pay_line(b):
    """What the clinic sees about the money on a booking card, or None for the usual lines."""
    if b["status"] == "cancelled":
        return None
    if b.get("pay_later"):
        if b.get("paid_at"):
            return '<div class="sm muted">Paid at the clinic ✓</div>'
        if b["kind"] == "video":
            return f'<div class="sm"><span>💳 Pays online (QR code on WhatsApp) ·</span> <b>{A.rupees(b["amount"])}</b> <span>not paid yet</span></div>'
        return f'<div class="sm"><span>💵 Pays cash at the clinic ·</span> <b>{A.rupees(b["amount"])}</b> <span>not paid yet</span></div>'
    if told_called(b):
        return '<div class="sm"><b>📞 The patient says they called the clinic.</b> <span>Confirm it when you have spoken to them.</span></div>'
    if by_phone(b) and b["status"] == "awaiting_payment" and not b.get("utr"):
        return f'<div class="sm muted"><span>Not called yet. The patient was asked to call</span> <span class="mono">{PHONE_SHOW}</span></div>'
    if cash_only(b) and b["status"] == "awaiting_payment" and not b.get("utr") and not b.get("paid_at"):
        return f'<div class="sm muted"><span>Not confirmed yet · pays cash at the clinic:</span> <b>{A.rupees(b["amount"])}</b></div>'
    return None


def staff_money_btn(b):
    if not owes(b):
        return ""
    return (f'<form class="inline" method="post" action="/booking/{b["id"]}/money-in" '
            "onsubmit=\"return confirm('Has the patient paid?')\"><button class=\"btn sm\">💵 Payment received</button></form>")


def confirmed_push(b, by_phone_=False):
    """The patient's phone: the clinic confirmed the booking."""
    what = "video call" if b["kind"] == "video" else "appointment"
    try:
        A.push_to(b["user_id"], {"t": "remind", "tag": f"ok-{b['id']}", "title": f"✅ Your {what} is confirmed",
                                 "body": f"{b['doctor']}, {short_when(b)}." + (" Open the app at this time." if b["kind"] == "video" else ""),
                                 "url": f"/booking/{b['id']}"}, ttl=86400)
    except Exception:
        pass


A.CSS_PARTS.append(
    ".plsteps{margin:4px 0 2px;padding-left:22px;display:flex;flex-direction:column;gap:8px}"
    ".plsay{margin-top:6px;padding:8px 12px;border-radius:12px;background:var(--tint,#FBEEF2);border:1px solid var(--line)}"
    ".plc .row{flex-wrap:wrap}"
    ".plc [hidden]{display:none!important}"
    ".pltel{display:flex;justify-content:center;align-items:center;gap:10px;width:100%;margin:12px 0 4px;"
    "font-size:1.35rem;font-weight:700;letter-spacing:.5px;padding:14px 16px}"
    ".plafter{margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}"
    ".plwa{display:flex;justify-content:center;align-items:center;width:100%;margin:10px 0 4px;background:#1F8F4E;border-color:#1F8F4E;text-align:center}"
    ".plwa:hover{background:#18753F;border-color:#18753F}"
)

HI_PAIRS = [
    ("📞 Call the clinic to confirm", "📞 पक्का करने के लिए क्लिनिक को फ़ोन करें"),
    ("Your video call is booked, but it is not confirmed yet.", "आपकी वीडियो कॉल बुक हो गई है, पर अभी पक्की नहीं हुई है।"),
    ("You do not pay now.", "अभी पैसे नहीं देने हैं।"),
    ("Tap the number below. Your phone will call the clinic.", "नीचे दिया नंबर दबाएँ। आपका फ़ोन क्लिनिक को कॉल करेगा।"),
    ("Tell them the doctor, the date and the time:", "उन्हें डॉक्टर का नाम, दिन और समय बताएँ:"),
    ("And say:", "और कहें:"),
    ("“Please confirm my video call.”", "“आप मेरी वीडियो कॉल कंफर्म कर लीजिए।”"),
    ("The “I have called” button comes here 3 minutes after you tap the number.",
     "नंबर दबाने के 3 मिनट बाद यहाँ “मैंने फ़ोन कर दिया” बटन आएगा।"),
    ("Have you called the clinic?", "क्या आपने क्लिनिक को फ़ोन कर दिया?"),
    ("Then tap here:", "तो यहाँ दबाएँ:"),
    ("📞 Call 94152 32231 again", "📞 94152 32231 पर फिर से फ़ोन करें"),
    ("From outside India, call", "भारत के बाहर से फ़ोन करें:"),
    ("✓ I have called", "✓ मैंने फ़ोन कर दिया"),
    ("Please call within 30 minutes, or someone else may book this time.", "30 मिनट के अंदर फ़ोन करें, नहीं तो यह समय कोई और बुक कर सकता है।"),
    ("⏳ Please wait for the clinic", "⏳ क्लिनिक के जवाब का इंतज़ार करें"),
    ("You told us you called the clinic. Please wait until the clinic confirms your video call. You will get a message on this phone when it is confirmed.",
     "आपने बताया कि आपने क्लिनिक को फ़ोन कर दिया है। क्लिनिक के वीडियो कॉल पक्की करने तक इंतज़ार करें। पक्की होते ही इस फ़ोन पर मैसेज आएगा।"),
    ("💵 Or pay cash at the clinic", "💵 या क्लिनिक पर कैश दें"),
    ("Tap below and your appointment is confirmed at once.", "नीचे दबाते ही आपकी बुकिंग पक्की हो जाएगी।"),
    ("Pay in cash at the clinic reception when you come:", "क्लिनिक आने पर रिसेप्शन पर कैश में दें:"),
    ("💵 Pay cash at the clinic", "💵 क्लिनिक पर कैश दूँगा/दूँगी"),
    ("💵 Pay at the clinic", "💵 पैसे क्लिनिक पर दें"),
    ("✓ Confirm appointment", "✓ अपॉइंटमेंट पक्की करें"),
    ("Appointment confirmed", "अपॉइंटमेंट पक्की हो गई"),
    ("Not confirmed yet · pays cash at the clinic:", "अभी पक्की नहीं · क्लिनिक पर कैश देंगे:"),
    ("Tap below to confirm your appointment.", "अपॉइंटमेंट पक्की करने के लिए नीचे दबाएँ।"),
    ("✓ Confirm my appointment", "✓ मेरी अपॉइंटमेंट पक्की करें"),
    ("Booking started. Please confirm it below.", "बुकिंग शुरू हो गई। नीचे दबाकर पक्की करें।"),
    ("Clinic visit: confirmed at once, pay in cash at the clinic when you come. Video call: after booking, call the clinic to confirm it, then pay online.", "क्लिनिक विज़िट: तुरंत पक्की, पैसे क्लिनिक आने पर कैश में दें। वीडियो कॉल: बुकिंग के बाद पक्का करने के लिए क्लिनिक को फ़ोन करें, फिर पैसे ऑनलाइन दें।"),
    ("Clinic visit: pay in cash at the clinic. Video call: call the clinic to confirm, then pay online.", "क्लिनिक विज़िट: पैसे क्लिनिक पर कैश में दें। वीडियो कॉल: पक्का करने के लिए क्लिनिक को फ़ोन करें, फिर पैसे ऑनलाइन दें।"),
    ("Choose the doctor and tap a free time. Your appointment is confirmed at once. Pay in cash at the clinic when you come. You can change the time later.",
     "डॉक्टर चुनें और कोई खाली समय दबाएँ। आपकी अपॉइंटमेंट तुरंत पक्की हो जाएगी। पैसे क्लिनिक आने पर कैश में दें। समय बाद में बदल सकते हैं।"),
    (NO_ONLINE_MSG,
     "इस बुकिंग के पैसे ऐप में नहीं देने हैं। क्लिनिक विज़िट: पैसे क्लिनिक पर कैश में दें। वीडियो कॉल: पक्का करने के लिए क्लिनिक को फ़ोन करें, फिर QR कोड के लिए “ऑनलाइन पेमेंट” दबाएँ।"),
    ("Book a doctor", "डॉक्टर की बुकिंग"),
    ("Book clinic visits and video calls in a few taps.", "कुछ ही टैप में क्लिनिक विज़िट और वीडियो कॉल बुक करें।"),
    ("Open Doctor, pick a doctor and a free time. A clinic visit is confirmed at once and you pay in cash at the clinic. For a video call, call the clinic to confirm it, then pay online with the QR code the clinic sends you on WhatsApp.",
     "डॉक्टर वाले टैब में डॉक्टर और खाली समय चुनें। क्लिनिक विज़िट तुरंत पक्की हो जाती है और पैसे क्लिनिक पर कैश में देने हैं। वीडियो कॉल के लिए क्लिनिक को फ़ोन करके पक्का कराएँ, फिर क्लिनिक व्हाट्सऐप पर जो QR कोड भेजेगा, उससे पैसे ऑनलाइन दें।"),
    ("Clinic visits: pay in cash at the clinic reception when you come. Video calls: call the clinic to confirm your call, then pay online: tap Online payment on your booking and the clinic sends you a QR code on WhatsApp.",
     "क्लिनिक विज़िट: क्लिनिक आने पर रिसेप्शन पर कैश में पैसे दें। वीडियो कॉल: कॉल पक्की कराने के लिए क्लिनिक को फ़ोन करें, फिर पैसे ऑनलाइन दें: अपनी बुकिंग पर “ऑनलाइन पेमेंट” दबाएँ, क्लिनिक व्हाट्सऐप पर QR कोड भेजेगा।"),
    ("Fees are shown before you book and are listed on the Pricing page. Clinic visits are paid in cash at the clinic. Video calls are paid online with a QR code that the clinic sends you on WhatsApp. Cancellations and refunds follow our Refund and Cancellation Policy. If something goes wrong with a payment, send us a message from the Feedback page with your booking number.",
     "फ़ीस बुकिंग से पहले दिखती है और Pricing पेज पर लिखी है। क्लिनिक विज़िट के पैसे क्लिनिक पर कैश में दिए जाते हैं। वीडियो कॉल के पैसे ऑनलाइन दिए जाते हैं, उस QR कोड से जो क्लिनिक आपको व्हाट्सऐप पर भेजता है। बुकिंग रद्द करने और पैसे वापसी के नियम हमारी Refund and Cancellation Policy में हैं। पैसों में कोई दिक्कत हो तो Feedback पेज से अपनी बुकिंग का नंबर लिखकर मैसेज भेजें।"),
    ("Paid to the clinic ✓", "क्लिनिक को पैसे दे दिए ✓"),
    ("💳 Pay online:", "💳 ऑनलाइन पैसे दें:"),
    ("Get the QR code on WhatsApp", "व्हाट्सऐप पर QR कोड लें"),
    ("💳 Online payment", "💳 ऑनलाइन पेमेंट"),
    ("Video calls are paid online, not in cash.", "वीडियो कॉल के पैसे ऑनलाइन देने हैं, कैश में नहीं।"),
    ("Check your WhatsApp number.", "अपना व्हाट्सऐप नंबर देख लें।"),
    ("Tap the green button. WhatsApp opens with your message already written. Just press Send.",
     "हरा बटन दबाएँ। व्हाट्सऐप खुलेगा, आपका मैसेज पहले से लिखा होगा। बस भेज दें।"),
    ("The clinic sends you a QR code. Pay with any UPI app (Google Pay, PhonePe, Paytm).",
     "क्लिनिक आपको QR कोड भेजेगा। किसी भी UPI ऐप (Google Pay, PhonePe, Paytm) से पैसे दें।"),
    ("Your WhatsApp number", "आपका व्हाट्सऐप नंबर"),
    ("10 digit number", "10 अंकों का नंबर"),
    ("Please write your WhatsApp number first.", "पहले अपना व्हाट्सऐप नंबर लिखें।"),
    ("Online payment · get the QR code on WhatsApp", "ऑनलाइन पेमेंट · व्हाट्सऐप पर QR कोड लें"),
    ("When the clinic gets your payment, this page shows “Paid”.", "क्लिनिक को पैसे मिलते ही इस पेज पर “पैसे दिए” दिखेगा।"),
    ("💵 Pay in cash at the clinic reception:", "💵 क्लिनिक रिसेप्शन पर कैश में दें:"),
    ("💬 Chat with the doctor opens once the clinic has your payment.", "💬 क्लिनिक को पैसे मिलने के बाद डॉक्टर से चैट खुलेगी।"),
    ("Called", "फ़ोन किया"),
    ("Paid", "पैसे दिए"),
    ("Call to confirm", "फ़ोन करके पक्का करें"),
    ("Waiting for the clinic", "क्लिनिक के जवाब का इंतज़ार"),
    ("Thank you. Please wait until the clinic confirms your video call.", "धन्यवाद। क्लिनिक के वीडियो कॉल पक्की करने तक इंतज़ार करें।"),
    ("This time has passed. Please pick a new time under Change date or time.", "यह समय निकल गया। “दिन या समय बदलें” में नया समय चुनें।"),
    (CALLED_LATE, "आपके फ़ोन करने से पहले यह समय किसी और ने बुक कर लिया। “दिन या समय बदलें” में नया समय चुनें, फिर क्लिनिक को फ़ोन करें।"),
    ("This booking can't be changed to cash now.", "यह बुकिंग अब कैश में नहीं बदली जा सकती।"),
    ("Your appointment is confirmed. Pay in cash at the clinic reception.", "आपकी बुकिंग पक्की हो गई। क्लिनिक रिसेप्शन पर कैश में पैसे दें।"),
    ("Booking started. Call the clinic to confirm it.", "बुकिंग हो गई। पक्का करने के लिए क्लिनिक को फ़ोन करें।"),
    ("Booking started. Pay online or choose cash at the clinic.", "बुकिंग हो गई। ऑनलाइन पैसे दें या क्लिनिक पर कैश चुनें।"),
    ("📞 Call to confirm", "📞 फ़ोन करके पक्का करें"),
    ("Book the video call", "वीडियो कॉल बुक करें"),
    ("Book this time", "यह समय बुक करें"),
    ("Pay online now", "अभी ऑनलाइन पैसे दें"),
    ("Choose the doctor and tap a free time. Then pay online, or choose to pay cash at the clinic. You can change the time later.",
     "डॉक्टर चुनें और खाली समय दबाएँ। फिर ऑनलाइन पैसे दें, या क्लिनिक पर कैश देना चुनें। समय बाद में बदल सकते हैं।"),
    ("After booking, call the clinic and ask them to confirm your video call. Then tap Online payment and the clinic sends you a QR code on WhatsApp.",
     "बुकिंग के बाद क्लिनिक को फ़ोन करके वीडियो कॉल पक्की करवाएँ। फिर “ऑनलाइन पेमेंट” दबाएँ, क्लिनिक व्हाट्सऐप पर QR कोड भेजेगा।"),
    ("The clinic confirms it, and you get a message on this phone.", "क्लिनिक कॉल पक्की करता है, और इस फ़ोन पर मैसेज आता है।"),
    ("Clinic visit: pay online, or pay cash at the clinic. Video call: after booking, call the clinic to confirm it.",
     "क्लिनिक विज़िट: ऑनलाइन पैसे दें, या क्लिनिक पर कैश दें। वीडियो कॉल: बुकिंग के बाद क्लिनिक को फ़ोन करके पक्की करवाएँ।"),
    ("Tap a free day and time above, then choose a video call or a clinic visit.", "ऊपर खाली दिन और समय दबाएँ, फिर वीडियो कॉल या क्लिनिक विज़िट चुनें।"),
    ("Confirm", "पक्का करें"),
    ("Clinic visit: pay online or cash at the clinic. Video call: call the clinic to confirm.",
     "क्लिनिक विज़िट: ऑनलाइन या क्लिनिक पर कैश। वीडियो कॉल: क्लिनिक को फ़ोन करके पक्की करवाएँ।"),
    # clinic side
    ("✓ Confirm video call", "✓ वीडियो कॉल पक्की करें"),
    ("Paid at the clinic ✓", "क्लिनिक पर पैसे मिल गए ✓"),
    ("💳 Pays online (QR code on WhatsApp) ·", "💳 ऑनलाइन देंगे (व्हाट्सऐप पर QR कोड) ·"),
    ("not paid yet", "अभी पैसे नहीं मिले"),
    ("💵 Pays cash at the clinic ·", "💵 क्लिनिक पर कैश देंगे ·"),
    ("📞 The patient says they called the clinic.", "📞 मरीज़ कहते हैं कि उन्होंने क्लिनिक को फ़ोन किया।"),
    ("Confirm it when you have spoken to them.", "उनसे बात करके पक्का करें।"),
    ("Not called yet. The patient was asked to call", "अभी फ़ोन नहीं आया। मरीज़ को इस नंबर पर फ़ोन करने को कहा गया है:"),
    ("💵 Payment received", "💵 पैसे मिल गए"),
    ("Payment saved", "पैसे मिलना सेव हो गया"),
    ("Only clinic staff can do this.", "यह सिर्फ़ क्लिनिक स्टाफ़ कर सकता है।"),
    ("Video call confirmed", "वीडियो कॉल पक्की हो गई"),
    ("To confirm", "पक्का करना है"),
    ("Waiting for the patient", "मरीज़ का इंतज़ार"),
    ("Cash at the clinic", "क्लिनिक पर कैश"),
    ("Paid to the clinic", "क्लिनिक को पैसे दिए"),
]


def _merge_hi():
    H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))


_merge_hi()
