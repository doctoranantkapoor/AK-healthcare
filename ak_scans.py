"""X-ray and ultrasound at Kapoor Clinic: patients book a time in the app and pay at the clinic.

Owner 2026-12-15 ("Add these in the app", after the improvement run suggested it: Medanta, myAster and Max let patients
book scans in their apps). Rules (database: migration 20261215090000_scan_bookings_clinic_settings):
  * the same days and times as the doctors' bookings (ak_slots: today, tomorrow or the day after; 11 AM to 1 PM and
    3 to 5 PM India time); one person per time for X-ray and one for ultrasound; at most 3 times waiting per account
  * no online payment and no price in the app (owner 2026-12-15: "the doctor will tell the payment ... just click on
    cash on clinic visit"): every screen says "Pay in cash at the clinic. The doctor will tell you the price." and the
    booking button is "💵 Book · cash at the clinic"
  * the clinic (owners and staff) confirms, moves, cancels or marks it done on /manage (#m-scans); the patient gets a
    notification; the patient may cancel their own time
  * PCPNDT Act: pregnancy ultrasounds are marked for the clinic (Form F), and every screen says the sex of an unborn
    baby is never told. X-ray: "pregnant, or might be? Tell the clinic first".
No medicine advice anywhere (no-blame rule). The report stays the clinic's paper; the patient can add it to Reports.
"""
import json
from datetime import timedelta

import ak_app as A
import ak_clinic as C
import ak_home as H
import ak_slots as SL
import ak_scanprep as PREP
import ak_tools as T
from ak_app import app, esc
from ak_plus import maybe_user
from flask import g, request

KINDS = {"xray": "X-ray", "ultrasound": "Ultrasound"}
ASKED = (("anil", "Dr. Anil Kapoor"), ("sid", "Dr. Siddharth Kapoor"), ("other", "Another doctor"),
         ("none", "No one yet. I want to ask at the clinic."))
STATUS = {"requested": ("Waiting for the clinic", "warn"), "confirmed": ("Confirmed", "good"),
          "done": ("Done", "good"), "cancelled": ("Cancelled", "off")}
TAKEN = "That time is already taken. Please pick another time."
I_SCANS = C.I_XRAY

A.PAGE_ICONS.setdefault("/scans", I_SCANS)
A.PAGE_SUBS.setdefault("/scans", "Book a time at Kapoor Clinic. Pay at the clinic.")
A.TAB_GROUPS["/doctor"] = tuple(A.TAB_GROUPS["/doctor"]) + ("scans",)
if ("scans", "scan_bookings", "starts_at.desc") not in A.EXPORT_TABLES:
    A.EXPORT_TABLES.append(("scans", "scan_bookings", "starts_at.desc"))

SCAN_CSS = """
.sc-kinds{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:4px 0 2px}
.sc-kind{display:flex;flex-direction:column;gap:3px;border:1px solid var(--line);border-radius:16px;padding:12px 14px;background:#fff}
.sc-kind b{font-size:16px}.sc-kind small{color:var(--muted);font-size:13.5px}
.sc-law{display:flex;gap:10px;align-items:flex-start;background:#FFF8F4;border:1px solid #F0D9E0;border-radius:14px;padding:11px 13px;font-size:14.5px;font-weight:600;color:#5C1029}
.sc-law b{flex:none;width:24px;height:24px;border-radius:50%;background:#8E1C42;color:#fff;display:grid;place-items:center;font-size:13px}
.sc-item{border-top:1px solid var(--line);padding:12px 0}.sc-item:first-of-type{border-top:0;padding-top:4px}
.sc-item .acts{margin-top:8px}
.sc-from{background:#FBEEF2;border-radius:12px;padding:8px 11px;font-size:14px;margin-top:6px}
.sc-pay{display:flex;flex-direction:column;gap:3px;background:#FFF8F4;border:1.5px solid #E9A21E;border-radius:14px;padding:11px 13px}
.sc-pay b{font-size:16px}.sc-pay>span{color:var(--muted);font-size:14px}
"""
A.CSS_PARTS.append(SCAN_CSS + PREP.CSS)


def when_txt(t):
    """'Wed 16 Dec, 11:30 AM' (India time), plain text for notifications and WhatsApp."""
    t = A.parse_ts(t) if isinstance(t, str) else t
    t = t.astimezone(A.TZ)
    return f"{t.strftime('%a')} {t.day} {t.strftime('%b')}, {t.strftime('%I:%M %p').lstrip('0')}"


PAY_LINE = "Pay in cash at the clinic. The doctor will tell you the price."


def price_txt(kind=None):
    """No prices in the app: cash at the clinic, the doctor tells the price (owner 2026-12-15)."""
    return f'<span aria-hidden="true">💵</span> <span>{PAY_LINE}</span>'


def busy_rows():
    """{'X-ray': [times], 'Ultrasound': [times]} taken by anyone (scan_busy gives only the kind and the time)."""
    out = {name: [] for name in KINDS.values()}
    try:
        r = A.http("POST", "/rest/v1/rpc/scan_busy", None, data="{}")
        for x in (r.json() if r.ok else []):
            if x.get("kind") in KINDS:
                out[KINDS[x["kind"]]].append(A.parse_ts(x["starts_at"]))
    except Exception:
        pass
    return out


def mine():
    try:
        return A.db_get("scan_bookings", user_id=f"eq.{g.user['id']}", order="starts_at.desc", limit="30")
    except A.Fail:
        return []


def chip(status):
    word, cls = STATUS.get(status, (status, "off"))
    return f'<span class="chip {cls}">{word}</span>'


def share_text(r):
    return (f"{KINDS[r['kind']]} at {A.CLINIC_NAME}: {when_txt(r['starts_at'])}. {A.CLINIC_ADDR}. "
            f"Map: {C.MAP_URL}")


def item(r):
    """One of the patient's own X-ray or ultrasound times."""
    t = A.parse_ts(r["starts_at"])
    live = r["status"] in ("requested", "confirmed") and t > A.now()
    bits = [f'<span>{esc(r["part"])}</span>' if r.get("part") else "", f'<span>For:</span> {esc(r["patient_name"])}']
    acts = []
    if live:
        acts.append(C.DIRECTIONS_BTN)
        acts.append(C.wa_share(share_text(r)))
        acts.append(f'<form method="post" action="/scans/{int(r["id"])}/cancel" class="inline" '
                    'onsubmit="return confirm(\'Cancel this time?\')"><button class="btn ghost sm">Cancel this time</button></form>')
    wait = ('<p class="muted sm">The clinic will confirm this time. You will get a notification.</p>'
            if r["status"] == "requested" and live else "")
    prep = PREP.booking_html(r) if live else ""  # how to get ready for this test (owner 2026-12-29)
    note = (f'<div class="sc-from"><b>From the clinic:</b> {esc(r["clinic_note"])}</div>' if r.get("clinic_note") else "")
    return (f'<div class="sc-item"><div class="between"><b>{KINDS[r["kind"]]}</b>{chip(r["status"])}</div>'
            f'<div>{SL.nice(t)}</div><div class="muted sm">{" · ".join(b for b in bits if b)}</div>'
            + (f'<div class="muted sm">{price_txt(r["kind"])}</div>' if live else "")
            + wait + prep + note + (f'<div class="acts">{"".join(acts)}</div>' if acts else "") + "</div>")


def form():
    kind = request.args.get("kind", "xray")
    kind = kind if kind in KINDS else "xray"
    opts = "".join(f'<option value="{k}"{" selected" if k == kind else ""}>{v}</option>' for k, v in KINDS.items())
    asked = "".join(f'<option value="{k}">{v}</option>' for k, v in ASKED)
    return (
        '<form method="post" action="/scans" class="form" id="scanform">'
        f'<label>What do you need?<select name="kind" id="sckind">{opts}</select></label>'
        + T.who_field("/scans")
        + '<label>Which part of the body? <small class="muted">(if you know)</small>'
          '<input name="part" maxlength="120" placeholder="For example: chest, knee, tummy"></label>'
          '<label id="scpreg" style="flex-direction:row;align-items:center;gap:10px;font-weight:500"><input type="checkbox" name="pregnancy" value="1" style="width:auto"> <span>This is a pregnancy ultrasound</span></label>'
          f'<label>Who asked for this test?<select name="asked">{asked}</select></label>'
        + SL.picker({k: v for k, v in KINDS.items()}, docsel="kind", busy_rows=busy_rows())
        + PREP.form_link()
        + A.phone_label()
        + '<label>Anything the clinic should know? <small class="muted">(optional)</small>'
          '<textarea name="note" maxlength="500" rows="2"></textarea></label>'
          '<div class="sc-pay"><b><span aria-hidden="true">💵</span> <span>Cash at the clinic</span></b>'
          '<span>The doctor will tell you the price. Nothing to pay in the app.</span></div>'
          '<button class="btn"><span aria-hidden="true">💵</span>&nbsp;<span>Book · cash at the clinic</span></button>'
          '<p class="muted sm">The clinic will confirm your time. You will get a notification.</p>'
          '</form>' + PRICE_JS
    )


PRICE_JS = """<script>(function(){var k=document.getElementById('sckind'),pg=document.getElementById('scpreg');if(!k)return;
function upd(){var u=k.value==='ultrasound';if(pg){pg.hidden=!u;if(!u){var c=pg.querySelector('input');if(c)c.checked=false}}}
k.addEventListener('change',upd);upd()})();</script>"""


def before_card():
    return (
        '<div class="card"><h3>Before you come</h3><ul class="mperks">'
        '<li><span>Bring a photo ID, for example your Aadhaar card.</span></li>'
        "<li><span>Bring your doctor's slip if you have one.</span></li>"
        '<li><span>Pregnant, or might be? Tell the clinic before an X-ray.</span></li>'
        '<li><span>For a pregnancy ultrasound, the clinic fills in a government form. Bring your ID.</span></li>'
        '</ul>'
        f'<div class="sc-law" style="margin-top:12px"><b>!</b><span>{C.NO_SEX}</span></div>'
        + PREP.section() + "</div>"
    )


@app.get("/scans")
@maybe_user
def scans_page():
    signed = bool(g.user)
    rows = mine() if signed else []
    n = A.now()
    upcoming = [r for r in rows if r["status"] in ("requested", "confirmed") and A.parse_ts(r["starts_at"]) > n - timedelta(hours=2)]
    older = [r for r in rows if r not in upcoming][:10]
    kinds = ('<div class="sc-kinds">'
             + "".join(f'<div class="sc-kind"><b>{v}</b><small>{price_txt(k)}</small></div>' for k, v in KINDS.items())
             + "</div>")
    mylist = ""
    if upcoming:
        mylist = '<div class="card"><h3>My X-ray and ultrasound times</h3>' + "".join(item(r) for r in upcoming) + "</div>"
    if older:
        mylist += ('<details class="card"><summary><h3>Earlier times</h3></summary>' + "".join(item(r) for r in older) + "</details>")
    if signed:
        book = f'<div class="card" id="book"><h3>Book a time</h3>{kinds}{form()}</div>'
    else:
        book = (f'<div class="card" id="book"><h3>Book a time</h3>{kinds}'
                '<p class="muted">Make a free account to book an X-ray or ultrasound time at the clinic.</p>'
                '<div class="row"><a class="btn" href="/login?mode=up">Make a free account</a>'
                '<a class="btn ghost" href="/login">Sign in</a></div></div>')
    report = ('<div class="card"><h3>Your report</h3>'
              '<p class="muted sm">The clinic gives you the report. Add a photo of it in the app, so your doctor can see it.</p>'
              f'<div class="row"><a class="btn ghost sm" href="{"/reports" if signed else "/login?mode=up"}">Add a report</a>'
              + C.wa_button("Hello Kapoor Clinic, I have a question about an X-ray or ultrasound.") + "</div></div>")
    body = (
        "<h2>X-ray and ultrasound</h2>"
        '<p class="muted">Book a time at Kapoor Clinic. Pay at the clinic.</p>'
        + mylist + book + before_card() + report
        + f'<div class="card"><h3>Where</h3><p class="cl-addr"><b>{A.CLINIC_NAME}</b><br><span>{A.CLINIC_ADDR}</span></p>'
          f'<div class="row">{C.DIRECTIONS_BTN}<a class="btn ghost sm" href="/clinic">See the clinic</a></div></div>'
          '<div class="fr-sos"><div><b>Emergency?</b><div class="muted sm">In an emergency, call 108. Do not wait for an appointment.</div></div>'
          '<a class="btn emergency" href="tel:108">Call 108</a></div>'
    )
    return A.page(body, "/doctor", signed)


def _push(who, data):
    try:
        A.push_to(who, data, ttl=86400)
    except Exception:
        pass


@app.post("/scans")
@A.authed
def scans_book():
    f = request.form
    kind = f.get("kind", "")
    if kind not in KINDS:
        return A.go("/scans#book", "Choose X-ray or ultrasound.", True)
    d = SL.when()
    if not d:
        return A.go(f"/scans?kind={kind}#book", SL.why(), True)
    for_name, err = T.who_name(f)
    if err:
        return A.go(f"/scans?kind={kind}#book", err, True)
    ph, _foreign = A.parse_phone(f.get("phone", ""))
    if not ph:
        return A.go(f"/scans?kind={kind}#book", "Enter your mobile number so the clinic can reach you. Outside India, start with + and your country code.", True)
    asked = f.get("asked", "none")
    row = {
        "patient_name": (for_name or g.user.get("name") or "Patient")[:120],
        "kind": kind,
        "part": (f.get("part") or "").strip()[:120] or None,
        "pregnancy": kind == "ultrasound" and f.get("pregnancy") == "1",
        "asked_by": asked if asked in dict(ASKED) else "none",
        "note": (f.get("note") or "").strip()[:500] or None,
        "contact_phone": ph,
        "starts_at": d.isoformat(),
    }
    try:
        saved = A.db("POST", "scan_bookings", body=row, prefer="return=representation")
    except A.Fail as e:
        msg = TAKEN if ("duplicate" in e.msg or "one_per_time" in e.msg) else e.msg
        return A.go(f"/scans?kind={kind}#book", msg, True)
    r = (saved or [row])[0]
    what = KINDS[kind] + (" (pregnancy)" if row["pregnancy"] else "")
    _push("owners", {"t": "scan", "tag": f"scan-{r.get('id', 0)}", "title": f"🩻 {what}: {row['patient_name']}",
                     "body": when_txt(d) + (f" · {row['part']}" if row["part"] else "") + ". Tap to confirm.",
                     "url": "/manage#m-scans"})
    return A.go("/scans", "Sent. The clinic will confirm your time. You will get a notification.")


@app.post("/scans/<int:sid>/cancel")
@A.authed
def scans_cancel(sid):
    try:
        rows = A.db("PATCH", "scan_bookings", {"id": f"eq.{sid}", "user_id": f"eq.{g.user['id']}"},
                    {"status": "cancelled"}, "return=representation")
    except A.Fail as e:
        return A.go("/scans", e.msg, True)
    if not rows:
        return A.go("/scans", "That time could not be cancelled.", True)
    r = rows[0]
    _push("owners", {"t": "scan", "tag": f"scan-{sid}", "title": f"Cancelled: {KINDS[r['kind']]} for {r['patient_name']}",
                     "body": when_txt(r["starts_at"]) + ". The patient cancelled.", "url": "/manage#m-scans"})
    return A.go("/scans", "Cancelled. The time is free again.")


# ------------------------------------------------------------------ the clinic: /manage section
def staff_item(r):
    t = A.parse_ts(r["starts_at"])
    sid = int(r["id"])
    asked = dict(ASKED).get(r.get("asked_by") or "none", "")
    ph = r.get("contact_phone") or ""
    lines = [f'<span>For:</span> {esc(r["patient_name"])}']
    if r.get("part"):
        lines.append(f'<span>Part:</span> {esc(r["part"])}')
    lines.append(f'<span>Asked by:</span> <span>{asked}</span>')
    if ph:
        lines.append(f'<a class="link" href="tel:{esc(ph)}">{esc(ph)}</a>')
    preg = ('<div class="sc-law"><b>!</b><span>Pregnancy ultrasound: fill in Form F. Never tell the sex of the baby.</span></div>'
            if r.get("pregnancy") else "")
    note = f'<div class="sc-from"><b>Patient:</b> {esc(r["note"])}</div>' if r.get("note") else ""
    mine_note = f'<div class="sc-from"><b>Your note:</b> {esc(r["clinic_note"])}</div>' if r.get("clinic_note") else ""
    btns = ""
    if r["status"] == "requested":
        btns = '<button class="btn sm" name="act" value="confirm">Confirm</button>'
    if r["status"] in ("requested", "confirmed"):
        btns += ('<button class="btn ghost sm" name="act" value="done">Done</button>' if r["status"] == "confirmed" else "")
        btns += '<button class="btn ghost sm" name="act" value="cancel">Cancel</button>'
    actions = ""
    if btns:
        actions = (f'<form method="post" action="/manage/scan/{sid}" class="form" style="margin-top:8px">'
                   '<label>Note for the patient <small class="muted">(optional)</small><input name="clinic_note" maxlength="300"></label>'
                   f'<div class="row">{btns}</div>'
                   '<details><summary class="link sm">Move to another time</summary>'
                   '<label>New time<input type="datetime-local" name="when"></label>'
                   '<button class="btn ghost sm" name="act" value="move">Move</button></details></form>')
    return (f'<div class="card"><div class="between"><b>{KINDS[r["kind"]]}</b>{chip(r["status"])}</div>'
            f'<div>{SL.nice(t)}</div><div class="muted sm">{" · ".join(lines)}</div>{preg}{note}{mine_note}{actions}</div>')


def manage_section():
    try:
        rows = A.db_get("scan_bookings", order="starts_at.asc", limit="300")
    except A.Fail:
        return ""
    recent = A.now() - timedelta(hours=2)
    wait = [r for r in rows if r["status"] == "requested"]
    up = [r for r in rows if r["status"] == "confirmed" and A.parse_ts(r["starts_at"]) >= recent]
    past = [r for r in rows if r not in wait and r not in up][::-1][:20]
    out = (f'<h3 id="m-scans"><span>X-ray and ultrasound</span> ({len(wait)} <span>to confirm</span>)</h3>'
           + ("".join(staff_item(r) for r in wait + up) if wait or up else '<p class="muted sm">None.</p>'))
    if past:
        out += (f'<details class="card"><summary><h3><span>Past and cancelled X-ray and ultrasound</span> ({len(past)})</h3></summary>'
                + "".join(staff_item(r) for r in past) + "</details>")
    return out


def waiting_count():
    try:
        return len(A.db_get("scan_bookings", status="eq.requested", select="id"))
    except Exception:
        return 0


@app.post("/manage/scan/<int:sid>")
@A.authed
def manage_scan(sid):
    f = request.form
    act = f.get("act", "")
    note = (f.get("clinic_note") or "").strip()[:300]
    patch = {"confirm": {"status": "confirmed"}, "done": {"status": "done"}, "cancel": {"status": "cancelled"}}.get(act)
    if act == "move":
        d = A.valid_when(f.get("when", ""))
        if not d:
            return A.go("/manage#m-scans", "Pick the new date and time.", True)
        patch = {"starts_at": d.isoformat()}
    if patch is None:
        return A.go("/manage#m-scans", "Choose what to do.", True)
    if note:
        patch["clinic_note"] = note
    clinic = request.cookies.get("akstaff") or (g.user.get("email") or "").lower() in A.OWNER_EMAILS
    back = "/manage#m-scans" if clinic else "/scans"   # a patient never lands on the staff page
    try:
        rows = A.db("PATCH", "scan_bookings", {"id": f"eq.{sid}"}, patch, "return=representation")
    except A.Fail as e:
        msg = TAKEN if ("duplicate" in e.msg or "one_per_time" in e.msg) else e.msg
        return A.go(back, msg, True)
    if not rows:
        return A.go(back, "Only clinic staff can change this.", True)
    r = rows[0]
    k = KINDS[r["kind"]]
    when = when_txt(r["starts_at"])
    extra = f" {note}" if note else ""
    msgs = {
        "confirm": (f"✓ Your {k} time is confirmed", f"{when} at {A.CLINIC_NAME}. {PAY_LINE}{extra}{PREP.CONFIRM_LINE}"),
        "move": (f"🕒 New time for your {k}", f"{when} at {A.CLINIC_NAME}.{extra}"),
        "cancel": (f"Your {k} time was cancelled by the clinic", (note or "Please pick another time in the app.")),
    }
    if act in msgs:
        title, body = msgs[act]
        _push(r["user_id"], {"t": "scan", "tag": f"scan-{sid}", "title": title, "body": body, "url": "/scans"})
    done = {"confirm": "Confirmed. The patient gets a notification.", "move": "Moved. The patient gets a notification.",
            "cancel": "Cancelled. The patient gets a notification.", "done": "Marked as done."}[act]
    return A.go("/manage#m-scans", done)


HUB_ROW = ("/scans", I_SCANS, "X-ray and ultrasound", "Book a time at the clinic. Pay there.")
CLINIC_ROW_LINE = "Times patients asked for at the clinic"

HI_PAIRS = (
    ("Book a time at Kapoor Clinic. Pay at the clinic.", "कपूर क्लिनिक में समय बुक करें। पैसे क्लिनिक पर दें।"),
    ("X-ray and ultrasound", "एक्स-रे और अल्ट्रासाउंड"),
    ("My X-ray and ultrasound times", "मेरे एक्स-रे और अल्ट्रासाउंड के समय"),
    ("Earlier times", "पहले के समय"),
    ("Book a time", "समय बुक करें"),
    (PAY_LINE, "क्लिनिक पर कैश में पैसे दें। कितने पैसे लगेंगे, यह डॉक्टर बताएँगे।"),
    ("Cash at the clinic", "क्लिनिक पर कैश"),
    ("The doctor will tell you the price. Nothing to pay in the app.", "कितने पैसे लगेंगे, यह डॉक्टर बताएँगे। ऐप में कुछ नहीं देना है।"),
    ("Book · cash at the clinic", "बुक करें · क्लिनिक पर कैश"),
    ("Make a free account to book an X-ray or ultrasound time at the clinic.", "क्लिनिक में एक्स-रे या अल्ट्रासाउंड का समय बुक करने के लिए फ़्री अकाउंट बनाएँ।"),
    ("Make a free account", "फ़्री अकाउंट बनाएँ"),
    ("What do you need?", "आपको क्या चाहिए?"),
    ("Which part of the body?", "शरीर का कौन सा हिस्सा?"),
    ("(if you know)", "(अगर पता हो)"),
    ("This is a pregnancy ultrasound", "यह गर्भ (प्रेगनेंसी) का अल्ट्रासाउंड है"),
    ("Who asked for this test?", "यह जाँच किसने लिखी?"),
    ("Another doctor", "कोई और डॉक्टर"),
    ("No one yet. I want to ask at the clinic.", "अभी किसी ने नहीं। मैं क्लिनिक पर पूछूँगा/पूछूँगी।"),
    ("Anything the clinic should know?", "क्लिनिक को कुछ बताना है?"),
    ("(optional)", "(चाहें तो)"),
    ("The clinic will confirm your time. You will get a notification.", "क्लिनिक आपका समय पक्का करेगा। आपको नोटिफ़िकेशन आएगा।"),
    ("The clinic will confirm this time. You will get a notification.", "क्लिनिक यह समय पक्का करेगा। आपको नोटिफ़िकेशन आएगा।"),
    ("Before you come", "आने से पहले"),
    ("Bring a photo ID, for example your Aadhaar card.", "फ़ोटो वाला पहचान पत्र लाएँ, जैसे आधार कार्ड।"),
    ("Bring your doctor's slip if you have one.", "डॉक्टर की पर्ची हो तो साथ लाएँ।"),
    ("Pregnant, or might be? Tell the clinic before an X-ray.", "गर्भ से हैं, या हो सकता है? एक्स-रे से पहले क्लिनिक को बताएँ।"),
    ("For a pregnancy ultrasound, the clinic fills in a government form. Bring your ID.", "गर्भ के अल्ट्रासाउंड के लिए क्लिनिक एक सरकारी फ़ॉर्म भरता है। अपना पहचान पत्र लाएँ।"),
    (C.NO_SEX, "पेट में बच्चा लड़का है या लड़की, यह हम कभी नहीं बताते। यह क़ानून के ख़िलाफ़ अपराध है।"),
    ("Your report", "आपकी रिपोर्ट"),
    ("The clinic gives you the report. Add a photo of it in the app, so your doctor can see it.", "रिपोर्ट क्लिनिक आपको देगा। उसकी फ़ोटो ऐप में डालें, ताकि डॉक्टर उसे देख सकें।"),
    ("Where", "कहाँ"),
    ("Waiting for the clinic", "क्लिनिक के जवाब का इंतज़ार"),
    ("Confirmed", "पक्का"),
    ("Done", "हो गया"),
    ("Cancelled", "रद्द"),
    ("For:", "किसके लिए:"),
    ("Cancel this time", "यह समय रद्द करें"),
    ("From the clinic:", "क्लिनिक से:"),
    ("Book a time at the clinic. Pay there.", "क्लिनिक में समय बुक करें। पैसे वहीं दें।"),
    ("Sent. The clinic will confirm your time. You will get a notification.", "भेज दिया। क्लिनिक आपका समय पक्का करेगा। आपको नोटिफ़िकेशन आएगा।"),
    ("Cancelled. The time is free again.", "रद्द हो गया। यह समय अब खाली है।"),
    ("Choose X-ray or ultrasound.", "एक्स-रे या अल्ट्रासाउंड चुनें।"),
    (TAKEN, "यह समय कोई और ले चुका है। कोई दूसरा समय चुनें।"),
    ("That time could not be cancelled.", "यह समय रद्द नहीं हो सका।"),
    ("Enter your mobile number so the clinic can reach you. Outside India, start with + and your country code.",
     "अपना मोबाइल नंबर लिखें, ताकि क्लिनिक आपसे बात कर सके। भारत से बाहर हैं तो + और देश का कोड लगाएँ।"),
    ("You already have 3 times waiting for the clinic. Please wait until the clinic confirms them.",
     "आपके 3 समय पहले से क्लिनिक के जवाब का इंतज़ार कर रहे हैं। क्लिनिक के पक्का करने तक रुकें।"),
    ("Send on WhatsApp", "व्हाट्सऐप पर भेजें"),
    ("Message the clinic on WhatsApp", "क्लिनिक को व्हाट्सऐप पर मैसेज करें"),
    # the clinic's side (owners and reception)
    ("Times patients asked for at the clinic", "मरीज़ों के माँगे हुए समय"),
    ("to confirm", "पक्का करने हैं"),
    ("Part:", "हिस्सा:"),
    ("Asked by:", "किसने लिखी:"),
    ("Patient:", "मरीज़:"),
    ("Your note:", "आपका नोट:"),
    ("Pregnancy ultrasound: fill in Form F. Never tell the sex of the baby.", "गर्भ का अल्ट्रासाउंड: फ़ॉर्म F भरें। बच्चे का लिंग कभी न बताएँ।"),
    ("Note for the patient", "मरीज़ के लिए नोट"),
    ("Confirm", "पक्का करें"),
    ("Move to another time", "दूसरे समय पर करें"),
    ("New time", "नया समय"),
    ("Move", "बदलें"),
    ("Past and cancelled X-ray and ultrasound", "पुराने और रद्द एक्स-रे और अल्ट्रासाउंड"),
    ("Pick the new date and time.", "नई तारीख़ और समय चुनें।"),
    ("Choose what to do.", "चुनें कि क्या करना है।"),
    ("Only clinic staff can change this.", "इसे सिर्फ़ क्लिनिक का स्टाफ़ बदल सकता है।"),
    ("Confirmed. The patient gets a notification.", "पक्का हो गया। मरीज़ को नोटिफ़िकेशन जाएगा।"),
    ("Moved. The patient gets a notification.", "समय बदल गया। मरीज़ को नोटिफ़िकेशन जाएगा।"),
    ("Cancelled. The patient gets a notification.", "रद्द हो गया। मरीज़ को नोटिफ़िकेशन जाएगा।"),
    ("Marked as done.", "हो गया लिख दिया।"),
)


def _merge_hi():
    H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))


_merge_hi()
