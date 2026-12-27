"""Check your booking before a clinic visit is confirmed, and "come 10 minutes early" (owner 2026-12-21: "Make all four
booking changes", A1 and A4 of detail audit 2).

- A1: tapping "Book this time" for a clinic visit no longer books it at once. It opens **Check your booking**: the doctor,
  Clinic visit, date, time, who it is for, the mobile number, the clinic's address, the fee and "pay in cash at the clinic
  reception", then **✓ Confirm booking** (books and confirms, as before) or **Change** (back to the form with the doctor and
  time still picked). Nothing is booked until Confirm. Like Zocdoc's "Review and book", the NHS App's "Check your
  appointment details" and Doctolib's last step. Video calls are unchanged (their page says "call the clinic" first).
- A4: `COME_LINE` on the check page and on a confirmed, upcoming clinic visit's booking page (Practo, HotDoc).
No database change: the confirm form sends the same fields again with ok=1 and book() does what it did before.
"""
from flask import g, request

import ak_app as A
import ak_doctors
import ak_member
import ak_slots

COME_LINE = "Please come 10 minutes early. Bring your old prescriptions and reports."


def wanted(sv):
    """True when this POST /book is a clinic visit that has not been checked yet."""
    return sv[0] == "appointment" and request.form.get("ok") != "1"


def page(key, sv, d, ph, for_name, back):
    """The Check your booking page (or back to the form when someone took the time meanwhile)."""
    if ak_slots.taken(d, ak_slots.busy().get(sv[1], [])):
        return A.go(back, A.TAKEN_MSG, True)
    dk = ak_doctors.key_of(sv[1]) or "anil"
    india = d.astimezone(A.TZ)
    date, _, time_ = A.fmt_dt(india.isoformat()).partition(", ")
    import ak_place
    tiles = ((A.I_CAL, "Date", date), (A.I_CLOCK, "Time", time_), (A.I_CLINIC, "Type", "Clinic visit"),
             (A.I_RUPEE, "Fee", ak_place.price(sv[3])))
    grid = "".join(f'<div class="bk-t"><span class="ic">{A.ico(i)}</span><div><small>{lab}</small><b>{val}</b></div></div>'
                   for i, lab, val in tiles)
    role = "Dentist" if dk == "sid" else "Doctor"
    who = for_name or g.user.get("name") or ""
    keep = "".join(f'<input type="hidden" name="{A.esc(k)}" value="{A.esc(v)}">'
                   for k, v in request.form.items(multi=True) if k != "ok")
    change = f'/visits?service={A.esc(request.form.get("service", ""))}&slot={india.strftime("%Y-%m-%dT%H:%M")}#book'
    body = (
        "<h2>Check your booking</h2>"
        '<p class="muted">Look at the details. Nothing is booked until you tap Confirm booking.</p>'
        f'<div class="card bk" id="bkcheck"><div class="bk-top">{ak_doctors.avatar(dk)}<div class="bk-who"><b>{A.esc(sv[1])}</b>'
        f'<span class="muted sm"><span>{role}</span> · <span>Clinic visit</span></span></div></div>'
        f'<div class="bk-grid">{grid}</div><div data-at="{A.esc(india.isoformat())}"></div>'
        '<dl class="bkc-dl">'
        + (f'<div><dt>For</dt><dd>{A.esc(who)}</dd></div>' if who else "")
        + f'<div><dt>Mobile number</dt><dd class="mono">{A.esc(ph)}</dd></div>'
        f'<div><dt>Where</dt><dd><span>{A.CLINIC_NAME}</span>, <span>{A.CLINIC_ADDR}</span></dd></div></dl>'
        '<div class="bkc-pay">💵 <span>Pay in cash at the clinic reception when you come. Nothing to pay in the app.</span></div>'
        + ak_member.price_note()
        + f'<div class="bkc-come">🕘 <span>{COME_LINE}</span></div></div>'
        '<form method="post" action="/book" class="card form" onsubmit="var b=this.querySelector(\'button\');if(b)b.disabled=true">'
        f'{keep}<input type="hidden" name="ok" value="1">'
        '<button class="btn">✓ Confirm booking</button>'
        f'<a class="btn ghost" href="{change}">Change</a>'
        '<p class="muted sm">You can change the time or cancel it later on your booking page.</p></form>'
    )
    return A.page(body, "/visits", True)


A.PAGE_ICONS["/book"] = A.PAGE_ICONS.get("/booking/") or A.I_CAL
A.PAGE_SUBS["/book"] = "Look at the details, then tap Confirm booking."

A.CSS_PARTS.append("""
.bkc-dl{margin:10px 0 0;display:flex;flex-direction:column;gap:6px}.bkc-dl>div{display:flex;gap:10px;flex-wrap:wrap}
.bkc-dl dt{min-width:118px;color:#6C5960;font-size:14px}.bkc-dl dd{margin:0;font-weight:600;flex:1;min-width:160px}
.bkc-pay,.bkc-come{margin-top:10px;padding:10px 12px;border-radius:12px;font-size:15px}
.bkc-pay{background:#F1F8F2;border:1px solid #CFE6D3}.bkc-come{background:#FFF8F4;border:1px solid #EEDFE0}
#bkcheck+form .btn{width:100%}
""")

HI_PAIRS = (
    ("Check your booking", "अपनी बुकिंग जाँच लें"),
    ("Look at the details. Nothing is booked until you tap Confirm booking.",
     "जानकारी देख लें। ‘बुकिंग पक्की करें’ दबाने तक कुछ बुक नहीं होगा।"),
    ("Look at the details, then tap Confirm booking.", "जानकारी देख लें, फिर ‘बुकिंग पक्की करें’ दबाएँ।"),
    ("✓ Confirm booking", "✓ बुकिंग पक्की करें"),
    ("Change", "बदलें"),
    ("For", "किसके लिए"),
    ("Mobile number", "मोबाइल नंबर"),
    ("Where", "कहाँ"),
    ("Pay in cash at the clinic reception when you come. Nothing to pay in the app.",
     "पैसे क्लिनिक आने पर रिसेप्शन पर कैश में दें। ऐप में कुछ नहीं देना है।"),
    ("You can change the time or cancel it later on your booking page.",
     "बाद में अपनी बुकिंग के पेज पर समय बदल सकते हैं या कैंसल कर सकते हैं।"),
    (COME_LINE, "कृपया 10 मिनट पहले आ जाएँ। अपने पुराने पर्चे और रिपोर्ट साथ लाएँ।"),
    # A2: one name, "Clinic visit" (क्लिनिक विज़िट), everywhere a clinic booking is named
    ("Clinic visit with Dr. Anil Kapoor", "डॉ. अनिल कपूर से क्लिनिक विज़िट"),
    ("Clinic visit with Dr. Siddharth Kapoor", "डॉ. सिद्धार्थ कपूर से क्लिनिक विज़िट"),
    ("Choose the doctor and tap a free time. Check the details on the next page, then confirm. Pay in cash at the clinic when you come. You can change the time later.",
     "डॉक्टर चुनें और खाली समय दबाएँ। अगले पेज पर जानकारी देख लें, फिर पक्का करें। पैसे क्लिनिक आने पर कैश में दें। समय बाद में बदल सकते हैं।"),
    ("✓ Confirm my clinic visit", "✓ मेरी क्लिनिक विज़िट पक्की करें"),
    ("Your clinic visit is confirmed", "आपकी क्लिनिक विज़िट पक्की है"),
    ("Your clinic visit is confirmed. Pay in cash at the clinic reception.", "आपकी क्लिनिक विज़िट पक्की है। पैसे क्लिनिक के रिसेप्शन पर कैश में दें।"),
    ("Tap below to confirm your clinic visit.", "अपनी क्लिनिक विज़िट पक्की करने के लिए नीचे दबाएँ।"),
    ("Tap below and your clinic visit is confirmed at once.", "नीचे दबाएँ, आपकी क्लिनिक विज़िट तुरंत पक्की हो जाएगी।"),
    ("Book a clinic visit on the Visits page, or a video call with Dr. Anil Kapoor from Video call on the Home page.",
     "विज़िट वाले पेज पर क्लिनिक विज़िट बुक करें, या होम पेज पर ‘वीडियो कॉल’ से डॉ. अनिल कपूर से वीडियो कॉल बुक करें।"),
    ("Dr. Anil Kapoor: clinic visits and video calls.", "डॉ. अनिल कपूर: क्लिनिक विज़िट और वीडियो कॉल।"),
    ("Dr. Siddharth Kapoor (dentist): clinic visits and video calls.", "डॉ. सिद्धार्थ कपूर (दाँतों के डॉक्टर): क्लिनिक विज़िट और वीडियो कॉल।"),
    ("You meet the doctor at the clinic", "आप क्लिनिक पर डॉक्टर से मिलते हैं"),
    ("Clinic visits", "क्लिनिक विज़िट"),
    ("A clinic visit takes place at the clinic at the date and time you booked.", "क्लिनिक विज़िट आपके बुक किए दिन और समय पर क्लिनिक में होती है।"),
    # owner 2026-12-21: the last line of every prescription
    ("This prescription is not valid for medico-legal purposes.", "यह पर्चा मेडिको-लीगल (कानूनी) काम के लिए मान्य नहीं है।"),
)


def _merge():
    import json
    import ak_home as H
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
