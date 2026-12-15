"""Kapoor Clinic: what the clinic has and how to get there (/clinic, public, no sign-in).

Improvement run 2026-12-15 2:43 AM. The owner's Hindi guide video (14 Dec) tells patients "एके हेल्थकेयर में बहुत सारी
सुविधाएँ उपलब्ध हैं, जैसे कि एक्स-रे, अल्ट्रासाउंड", but the app said nothing about the clinic's X-ray and
ultrasound. Hospital apps compared the same night (Medanta, myAster, Max MyHealth, NH Care, Halodoc's hospital pages)
all show the place's services with the address and the way there. Facts only from the clinic's registration board
(CLAUDE.md "The clinic"): allopathic OPD (general and dental), X-ray and ultrasound.
Owner 2026-12-15 ("Add these in the app"): X-ray and ultrasound times are booked in the app (ak_scans, /scans; pay at
the clinic) and the clinic may have a WhatsApp number. Both come from the owners' "Clinic settings" (/clinic/settings,
app_settings key 'clinic': X-ray price, ultrasound price, WhatsApp number; empty = "ask at the clinic" / no button).

Also used by: the front page section (front_section), the /doctor hub row, /about, /contact, the doctor page and the
"Directions to the clinic" button on a confirmed clinic-visit booking (ak_visit.booking_extras).
"""
import json
import time
from urllib.parse import quote

import ak_app as A
import ak_doctors as D
import ak_home as H
from ak_app import app
from ak_plus import maybe_user
from flask import g, request

I_HOSP = "M3 21h18M5 21V8l7-5 7 5v13M10 10h4M12 8v4M9 21v-5h6v5"
I_TOOTH = ("M7 3C4.5 3 3 5 3 7.5c0 3 1.5 4.5 2 7.5.4 2.6 1 6 2.5 6s1.8-4 2.5-6c.3-.8.7-1 2-1s1.7.2 2 1c.7 2 1 6 2.5 6"
           "s2.1-3.4 2.5-6c.5-3 2-4.5 2-7.5C21 5 19.5 3 17 3c-2 0-3 1.2-5 1.2S9 3 7 3z")
I_XRAY = "M4 3h16v18H4zM12 6v12M8.5 8.5h7M8 11.5h8M8.5 14.5h7"
I_SCAN = "M4 11a8 8 0 0 1 16 0M7.5 11a4.5 4.5 0 0 1 9 0M11 11a1 1 0 0 1 2 0M12 11v10M9 21h6"

MAP_URL = D.MAP_URL


def services():
    """(icon, title, line, link or None) for each thing the clinic has. Lines are plain English with Hindi pairs."""
    anil = D.facts_line("anil")
    return (
        (H.I_DOCTOR, "Doctor's check-up", f'<span>Dr. Anil Kapoor</span>{" · " + anil if anil else ""}', "For adults and children", "/doctors/anil"),
        (I_TOOTH, "Teeth", "<span>Dr. Siddharth Kapoor</span>", "Tooth pain and dental care", "/doctors/sid"),
        (I_XRAY, "X-ray", "", "Book a time at the clinic", "/scans?kind=xray#book"),
        (I_SCAN, "Ultrasound", "", "Book a time at the clinic", "/scans?kind=ultrasound#book"),
    )


def _tile(icon, title, who, line, href):
    inner = (f'<span class="cl-i">{H.ico(icon)}</span><b>{title}</b>'
             + (f'<small class="cl-who">{who}</small>' if who else "") + f'<small>{line}</small>')
    return f'<a class="cl-t" href="{href}">{inner}</a>' if href else f'<div class="cl-t">{inner}</div>'


def tiles():
    return '<div class="cl-grid">' + "".join(_tile(*s) for s in services()) + "</div>"


CLINIC_CSS = """
.cl-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.cl-t{display:flex;flex-direction:column;gap:4px;background:#fff;border:1px solid var(--line);border-radius:18px;padding:14px;color:var(--ink);text-decoration:none;min-height:124px}
a.cl-t:hover{border-color:#D9B8C4}
.cl-t b{font-size:16px;line-height:1.25;margin-top:4px}.cl-t small{color:var(--muted);font-size:13.5px;line-height:1.35}
.cl-t small.cl-who{color:#5C1029;font-weight:700}
.cl-i{width:42px;height:42px;border-radius:13px;background:#FBEEF2;color:#8E1C42;display:grid;place-items:center}.cl-i svg{width:23px;height:23px}
.cl-addr{font-size:16px;line-height:1.5}
@media (min-width:760px){.cl-grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
"""
A.CSS_PARTS.append(CLINIC_CSS)
A.PAGE_ICONS.setdefault("/clinic", I_HOSP)
A.PAGE_SUBS.setdefault("/clinic", "Our clinic in Palia Kalan: what we have and how to get there.")

# PCPNDT Act: telling the sex of an unborn baby is a crime; every ultrasound centre shows this (also on /scans)
NO_SEX = "We never tell whether an unborn baby is a boy or a girl. That is a crime under Indian law."

# ------------------------------------------------------------------ clinic settings: scan prices, WhatsApp number
DEFAULTS = {"xray": None, "ultrasound": None, "whatsapp": None}
_S = {"t": 0.0, "v": dict(DEFAULTS)}


def settings(fresh=False):
    """The clinic settings (public row), kept for 30 seconds. Empty when the database can't be reached."""
    if not fresh and time.time() - _S["t"] < 30:
        return _S["v"]
    v = dict(DEFAULTS)
    try:
        r = A.http("GET", "/rest/v1/app_settings", params={"key": "eq.clinic", "select": "value"})
        rows = r.json() if r.ok else []
        if rows and isinstance(rows[0].get("value"), dict):
            v.update({k: rows[0]["value"].get(k) for k in DEFAULTS})
    except Exception:
        pass
    _S.update(t=time.time(), v=v)
    return v


def price(kind):
    """The price an owner set for 'xray' or 'ultrasound', or None ("ask at the clinic")."""
    p = settings().get(kind)
    return int(p) if isinstance(p, (int, float)) and p > 0 else None


def wa_number():
    """The clinic's WhatsApp number with the country code (digits only), or None. Never a doctor's own number."""
    n = str(settings().get("whatsapp") or "")
    if not n.isdigit() or n[-10:] in A.PRIVATE_PHONES:
        return None
    return n


def wa_button(text="Hello Kapoor Clinic, I have a question.", label="Message the clinic on WhatsApp", cls="btn ghost sm"):
    """A WhatsApp chat with the clinic's own number; nothing until an owner saves one in Clinic settings."""
    n = wa_number()
    if not n:
        return ""
    return (f'<a class="{cls} wa-btn" href="https://wa.me/{n}?text={quote(text, safe="")}" target="_blank" rel="noopener">'
            f'{WA_ICON}<span>{label}</span></a>')


def wa_share(text, label="Send on WhatsApp"):
    """Send a message (the patient's own booking, the way to the clinic) to anyone on WhatsApp. No number needed."""
    return (f'<a class="btn ghost sm wa-btn" href="https://wa.me/?text={quote(text, safe="")}" target="_blank" rel="noopener">'
            f'{WA_ICON}<span>{label}</span></a>')


WA_ICON = ('<svg viewBox="0 0 24 24" aria-hidden="true" class="wa-i"><path fill="currentColor" d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.9 11.9 0 0 0 4.6 4c1.7.7 2.3.8 3.2.7.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.2-1.2-.1-.1-.3-.2-.5-.3z"/></svg>')
A.CSS_PARTS.append(".wa-btn{gap:6px}.wa-i{width:18px;height:18px;color:#1F8F4E;flex:none}")


def wa_number_in(raw):
    """(digits with country code or None, error or None) for the WhatsApp box in Clinic settings."""
    if not (raw or "").strip():
        return None, None
    ph, foreign = A.parse_phone(raw)
    if not ph:
        return None, "Enter the clinic's WhatsApp number: 10 digits, or + and the country code."
    d = ph.lstrip("+") if foreign else "91" + ph
    if d[-10:] in A.PRIVATE_PHONES:
        return None, "That is a doctor's own number. Please use a separate clinic number: patients will message it."
    return d, None


def _price_in(raw):
    v = (raw or "").strip().replace(",", "")
    if not v:
        return None, True
    return (int(v), True) if v.isdigit() and 50 <= int(v) <= 50000 else (None, False)


def settings_row():
    s = settings()
    bits = [k for k in ("xray", "ultrasound") if s.get(k)]
    line = "X-ray and ultrasound prices, the clinic's WhatsApp number"
    return ("/clinic/settings", I_HOSP, "Clinic settings", line,
            '<span class="chip">WhatsApp on</span>' if wa_number() else ("" if bits else '<span class="chip">Not set</span>'))


@app.route("/clinic/settings", methods=["GET", "POST"])
@A.authed
def clinic_settings():
    if (g.user.get("email") or "").lower() not in A.OWNER_EMAILS:
        return A.go("/account", "Only the clinic's owner accounts can change the clinic settings.", True)
    if request.method == "POST":
        f = request.form
        xr, ok1 = _price_in(f.get("xray"))
        us, ok2 = _price_in(f.get("ultrasound"))
        if not (ok1 and ok2):
            return A.go("/clinic/settings", "Please check the prices: 50 to 50000 rupees, or leave the box empty.", True)
        wa, err = wa_number_in(f.get("whatsapp"))
        if err:
            return A.go("/clinic/settings", err, True)
        try:
            saved = A.db("PATCH", "app_settings", {"key": "eq.clinic"}, {"value": {"xray": xr, "ultrasound": us, "whatsapp": wa}},
                         "return=representation")
        except A.Fail as e:
            return A.go("/clinic/settings", e.msg, True)
        if not saved:
            return A.go("/clinic/settings", "This could not be saved. Sign in with an owner account and try again.", True)
        settings(fresh=True)
        return A.go("/clinic/settings", "Saved. Patients see this now.")
    s = settings(fresh=True)
    val = lambda k: "" if s.get(k) is None else str(s[k])
    wa = s.get("whatsapp") or ""
    show = ("+" + wa[:2] + " " + wa[2:]) if wa.startswith("91") and len(wa) == 12 else (("+" + wa) if wa else "")
    body = (
        "<h2>Clinic settings</h2>"
        '<p class="muted">Prices for X-ray and ultrasound, and the clinic\'s WhatsApp number.</p>'
        '<form method="post" class="card form"><h3>X-ray and ultrasound prices</h3>'
        '<p class="muted sm">Patients pay at the clinic. Leave a box empty and patients see "Ask the clinic for the price".</p>'
        f'<label>X-ray (₹)<input name="xray" type="number" inputmode="numeric" min="50" max="50000" value="{val("xray")}"></label>'
        f'<label>Ultrasound (₹)<input name="ultrasound" type="number" inputmode="numeric" min="50" max="50000" value="{val("ultrasound")}"></label>'
        '<h3>Clinic WhatsApp number</h3>'
        '<p class="muted sm">Patients see a "Message the clinic on WhatsApp" button. Use a separate clinic number, never a doctor\'s own number. Leave it empty and there is no button.</p>'
        f'<label>WhatsApp number<input name="whatsapp" inputmode="tel" maxlength="20" value="{A.esc(show)}" placeholder="10 digit number"></label>'
        '<button class="btn">Save</button></form>'
        '<p class="muted sm"><a class="link" href="/scans">See the X-ray and ultrasound page as patients see it</a></p>'
    )
    return A.page(body, "/account", True)


@app.get("/clinic")
@maybe_user
def clinic_page():
    signed = bool(g.user)
    book = "/visits#book" if signed else "/login?mode=up"
    body = (
        f"<h2>{A.CLINIC_NAME}</h2>"
        '<p class="muted">Our clinic in Palia Kalan: what we have and how to get there.</p>'
        '<div class="card"><h3>What we have at the clinic</h3>' + tiles()
        + '<p class="muted sm" style="margin-top:12px">Book a time for an X-ray or ultrasound in the app. Pay at the clinic.</p>'
        f'<div class="row"><a class="btn" href="{book}">Book a clinic visit</a>'
        '<a class="btn ghost" href="/scans#book">Book an X-ray or ultrasound</a></div>'
        f'<p class="muted sm">{NO_SEX}</p></div>'
        '<div class="card"><h3>How to get there</h3>'
        f'<p class="cl-addr"><b>{A.CLINIC_NAME}</b><br><span>{A.CLINIC_ADDR}</span></p>'
        f'<div class="row"><a class="btn ghost sm" href="{MAP_URL}" target="_blank" rel="noopener">Open in Google Maps</a>'
        '<button type="button" class="btn ghost sm" id="dshare" hidden>Share the clinic</button>' + wa_button() + '</div>'
        f'<p class="muted sm">{A.ak_slots.TIMES_LINE}</p></div>'
        '<div class="card"><h3>Your reports</h3>'
        '<p class="muted sm">Got an X-ray or ultrasound report? Keep it in the app, so your doctor can see it.</p>'
        f'<div class="row"><a class="btn ghost sm" href="{"/reports" if signed else "/login?mode=up"}">Add a report</a></div></div>'
        '<div class="card"><h3>Registration</h3><p class="muted sm">'
        f'<span>Clinic registration</span> <span class="mono">{A.CLINIC_REG}</span><br>'
        f'<span>ABDM facility ID (HFR)</span> <span class="mono">{A.CLINIC_HFR}</span></p></div>'
        '<div class="fr-sos"><div><b>Emergency?</b><div class="muted sm">In an emergency, call 112. Do not wait for an appointment.</div></div>'
        '<a class="btn emergency" href="tel:112">Call 112</a></div>'
        + D.SHARE_JS
    )
    return A.page(body, "/doctor", signed)


def front_section():
    """The clinic on the signed-out front page, after "Meet your doctors"."""
    return ('<section class="fr-sec"><span class="fr-eye">Our clinic</span><h2>At Kapoor Clinic</h2>'
            + tiles()
            + f'<div class="row"><a class="btn ghost" href="/clinic">See the clinic</a>'
            f'<a class="btn ghost" href="{MAP_URL}" target="_blank" rel="noopener">Open in Google Maps</a></div></section>')


HUB_ROW = ("/clinic", I_HOSP, "Our clinic", "X-ray, ultrasound, teeth, check-ups and the way there")
FACILITIES_LINE = "At the clinic: doctor's check-ups, teeth, X-ray and ultrasound."
ABOUT_CLINIC = (A.CLINIC_CARD + f'<br><span>{FACILITIES_LINE}</span> <a class="link" href="/clinic">See the clinic</a>')
DIRECTIONS_BTN = f'<a class="btn ghost sm" href="{MAP_URL}" target="_blank" rel="noopener">Directions to the clinic</a>'

HI_PAIRS = (
    ("Our clinic in Palia Kalan: what we have and how to get there.", "पलिया कलाँ में हमारा क्लिनिक: यहाँ क्या-क्या है और कैसे पहुँचें।"),
    ("What we have at the clinic", "क्लिनिक में क्या-क्या है"),
    ("Doctor's check-up", "डॉक्टर से जाँच"),
    ("For adults and children", "बड़ों और बच्चों के लिए"),
    ("Teeth", "दाँत"),
    ("Tooth pain and dental care", "दाँत का दर्द और दाँतों का इलाज"),
    ("X-ray", "एक्स-रे"),
    ("Ultrasound", "अल्ट्रासाउंड"),
    ("At the clinic", "क्लिनिक में"),
    ("Book a time for an X-ray or ultrasound in the app. Pay at the clinic.",
     "एक्स-रे या अल्ट्रासाउंड का समय ऐप में बुक करें। पैसे क्लिनिक पर दें।"),
    ("Book a time at the clinic", "क्लिनिक में समय बुक करें"),
    ("Book an X-ray or ultrasound", "एक्स-रे या अल्ट्रासाउंड बुक करें"),
    # Clinic settings (owners)
    ("Clinic settings", "क्लिनिक की सेटिंग"),
    ("Prices for X-ray and ultrasound, and the clinic's WhatsApp number.", "एक्स-रे और अल्ट्रासाउंड के दाम, और क्लिनिक का व्हाट्सऐप नंबर।"),
    ("X-ray and ultrasound prices", "एक्स-रे और अल्ट्रासाउंड के दाम"),
    ('Patients pay at the clinic. Leave a box empty and patients see "Ask the clinic for the price".',
     'मरीज़ पैसे क्लिनिक पर देते हैं। खाना खाली छोड़ें तो मरीज़ों को दिखेगा "दाम क्लिनिक पर पूछें"।'),
    ("X-ray (₹)", "एक्स-रे (₹)"),
    ("Ultrasound (₹)", "अल्ट्रासाउंड (₹)"),
    ("Clinic WhatsApp number", "क्लिनिक का व्हाट्सऐप नंबर"),
    ("Patients see a \"Message the clinic on WhatsApp\" button. Use a separate clinic number, never a doctor's own number. Leave it empty and there is no button.",
     "मरीज़ों को \"क्लिनिक को व्हाट्सऐप पर मैसेज करें\" बटन दिखेगा। क्लिनिक का अलग नंबर डालें, किसी डॉक्टर का अपना नंबर नहीं। खाली छोड़ें तो बटन नहीं दिखेगा।"),
    ("WhatsApp number", "व्हाट्सऐप नंबर"),
    ("See the X-ray and ultrasound page as patients see it", "एक्स-रे और अल्ट्रासाउंड पेज वैसे देखें जैसे मरीज़ देखते हैं"),
    ("X-ray and ultrasound prices, the clinic's WhatsApp number", "एक्स-रे और अल्ट्रासाउंड के दाम, क्लिनिक का व्हाट्सऐप नंबर"),
    ("WhatsApp on", "व्हाट्सऐप चालू"),
    ("Not set", "अभी नहीं भरा"),
    ("Saved. Patients see this now.", "सेव हो गया। मरीज़ों को अब यह दिखेगा।"),
    ("Please check the prices: 50 to 50000 rupees, or leave the box empty.", "दाम जाँचें: 50 से 50000 रुपये, या खाना खाली छोड़ें।"),
    ("Enter the clinic's WhatsApp number: 10 digits, or + and the country code.", "क्लिनिक का व्हाट्सऐप नंबर लिखें: 10 अंक, या + और देश का कोड।"),
    ("That is a doctor's own number. Please use a separate clinic number: patients will message it.",
     "यह किसी डॉक्टर का अपना नंबर है। क्लिनिक का अलग नंबर डालें: मरीज़ इसी पर मैसेज करेंगे।"),
    ("Book a clinic visit", "क्लिनिक में दिखाने की बुकिंग करें"),
    ("How to get there", "कैसे पहुँचें"),
    ("Share the clinic", "क्लिनिक शेयर करें"),
    ("Your reports", "आपकी रिपोर्ट"),
    ("Got an X-ray or ultrasound report? Keep it in the app, so your doctor can see it.",
     "एक्स-रे या अल्ट्रासाउंड की रिपोर्ट मिली? उसे ऐप में रखें, ताकि डॉक्टर उसे देख सकें।"),
    ("Registration", "रजिस्ट्रेशन"),
    ("Emergency?", "इमरजेंसी?"),
    ("At Kapoor Clinic", "कपूर क्लिनिक में"),
    ("See the clinic", "क्लिनिक देखें"),
    ("X-ray, ultrasound, teeth, check-ups and the way there", "एक्स-रे, अल्ट्रासाउंड, दाँत, जाँच और क्लिनिक का रास्ता"),
    (FACILITIES_LINE, "क्लिनिक में: डॉक्टर से जाँच, दाँतों का इलाज, एक्स-रे और अल्ट्रासाउंड।"),
    ("Directions to the clinic", "क्लिनिक का रास्ता"),
    ("Dr. Anil Kapoor and Dr. Siddharth Kapoor, our dentist, see patients at the clinic and by video call.",
     "डॉ. अनिल कपूर और दाँतों के डॉक्टर डॉ. सिद्धार्थ कपूर, क्लिनिक में भी देखते हैं और वीडियो कॉल पर भी।"),
    ("Dr. Siddharth Kapoor (dentist): appointments and video calls.", "डॉ. सिद्धार्थ कपूर (दाँतों के डॉक्टर): अपॉइंटमेंट और वीडियो कॉल।"),
    ("X-ray, ultrasound and more at the clinic", "क्लिनिक में एक्स-रे, अल्ट्रासाउंड और भी बहुत कुछ"),
    # booking page lines that were half English in Hindi (found by this run's Hindi scan)
    ("Please arrive a little early.", "थोड़ा पहले पहुँच जाएँ।"),
    ("chat opens after your appointment.", "चैट आपकी अपॉइंटमेंट के बाद खुलेगी।"),
    # /contact had no Hindi at all
    ("We are happy to help.", "हम आपकी मदद के लिए हैं।"),
    ("Business", "कारोबार"),
    ("Sign in and send us a message from the", "साइन इन करें और हमें मैसेज भेजें:"),
    ("Feedback page", "फ़ीडबैक पेज"),
    (". Only the clinic reads these messages, and we usually reply within 1 to 2 working days.",
     "। ये मैसेज सिर्फ़ क्लिनिक पढ़ता है, और हम आमतौर पर 1 से 2 कामकाजी दिनों में जवाब देते हैं।"),
    ("Talk to your doctor", "अपने डॉक्टर से बात करें"),
    ("After you book and pay for a consultation, you can chat with your doctor inside the app, or join your video call from your booking page.",
     "डॉक्टर की बुकिंग करके पैसे देने के बाद, आप ऐप में ही डॉक्टर से चैट कर सकते हैं, या अपनी बुकिंग के पेज से वीडियो कॉल पर जुड़ सकते हैं।"),
    ("Doctors", "डॉक्टर"),
    ("Dr. Anil Kapoor: appointments and video calls.", "डॉ. अनिल कपूर: अपॉइंटमेंट और वीडियो कॉल।"),
    ("Bookings, payments and refunds", "बुकिंग, पैसे और पैसे वापसी"),
    ("Send us a message from the Feedback page with your booking number. See our",
     "अपना बुकिंग नंबर लिखकर फ़ीडबैक पेज से हमें मैसेज भेजें। यह भी देखें:"),
    ("Do not wait for a reply. Call", "जवाब का इंतज़ार न करें। एम्बुलेंस या पुलिस के लिए"),
    ("for an ambulance or police.", "पर कॉल करें।"),
)


def _merge_hi():
    H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))


_merge_hi()
