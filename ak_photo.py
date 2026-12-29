"""A photo of the problem for the doctor (improvement run 2026-12-16 2:43 AM).

Idea from Push Doctor (UK: "use the camera on your phone to photograph visible symptoms" for the GP), Halodoc and
Practo (attach photos before an online consultation): for a rash, a wound, a swelling, an eye or a tooth, a clear
photo sent before the visit helps the doctor, most of all on a video call, where the camera is small and the light
is often poor.

- The pre-visit card on the booking page ("Before your visit", `ak_visit.reports_line`) has
  **📷 Add a photo of the problem** → `/reports?photo=1&next=/booking/<id>`.
- `/reports?photo=1` opens the normal report page ready for a photo: tips (good light, close and sharp, one close
  and one from a little further away, circle the spot with the drawing tools), title and type "Photo of the problem"
  (type Other, so no database change), "Let my doctors at AK Healthcare see this report" ticked. After saving it goes
  back to the booking (`safe_next`: only `/booking/<digits>`), with "Saved. The clinic's doctors can see it before
  your visit." (or "Only you can see it." when the tick was taken off).
- Owners' /manage booking cards show the patient's reports and photos shared in the last 30 days
  (`staff_reports` + `staff_line`, "📎 Shared with the doctors: …", up to 3 links to /reports/<id>), so the doctor
  can look before or during the call. Row-level security already lets clinic staff read only shared reports.
"""
import json
import re
from datetime import timedelta, timezone

import ak_app as A
import ak_home as H

esc = A.esc

KIND = "Photo of the problem"
KIND_HI = "तकलीफ़ की फ़ोटो"
TIPS = ("Take the photo in daylight or good light, close and sharp.",
        "Take one photo close up and one from a little further away.",
        "After you take it, you can draw a circle around the spot with your finger.",
        "Keep the last tick on, so the doctor can see the photo.")
DAYS = 30  # /manage shows reports shared in the last 30 days
_NEXT = re.compile(r"/booking/\d{1,12}")


def safe_next(v):
    """Where to go after saving: only a booking page of this app (never another site)."""
    v = (v or "").strip()
    return v if _NEXT.fullmatch(v) else None


def kind_word():
    """The title and type typed in for the patient (Hindi users get the Hindi words; both fit the 60-letter box)."""
    return KIND_HI if A.cur_lang() == "hi" else KIND


def button(bid):
    """On the pre-visit card of a booking."""
    return (f'<div class="phb"><a class="btn ghost sm" href="/reports?photo=1&amp;next=/booking/{int(bid)}">📷 Add a photo of the problem</a>'
            '<div class="muted sm">A rash, a wound, a swelling, an eye or a tooth? A clear photo helps the doctor, most of all on a video call.</div></div>')


def start_card():
    """The top card of /reports?photo=1 (instead of "Add a report")."""
    tips = "".join(f"<li>{t}</li>" for t in TIPS)
    return ('<div class="card" id="rstart"><h3>Add a photo of the problem</h3>'
            f'<ul class="phtips sm">{tips}</ul>'
            '<div class="row"><label class="btn" style="cursor:pointer">Take a photo<input id="rcam" type="file" accept="image/*" capture="environment" hidden></label>'
            '<label class="btn ghost" style="cursor:pointer">Choose a photo<input id="rpick" type="file" accept="image/*,application/pdf" hidden></label></div></div>')


def saved_msg(shared):
    return "Saved. The clinic's doctors can see it before your visit." if shared else "Saved. Only you can see it."


def staff_reports(bookings):
    """Owners' /manage: shared reports of the patients in the list, newest first, from the last 30 days (one query)."""
    uids = sorted({b["user_id"] for b in bookings if b.get("user_id") and b.get("status") != "cancelled"})
    if not uids:
        return {}
    since = (A.now() - timedelta(days=DAYS)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    rows = A.db_get("reports", user_id=f"in.({','.join(uids)})", shared="eq.true", created_at=f"gte.{since}",
                    select="id,user_id,title,kind,kind_other,created_at,lab_booking", order="created_at.desc", limit="200")
    out = {}
    for r in rows:
        if r.get("lab_booking"):  # a lab report the clinic sent shows as its own 🧪 button (ak_lab), not here
            continue
        out.setdefault(r["user_id"], []).append(r)
    return out


def staff_line(b, reps):
    """One booking card on /manage: links to what the patient shared with the doctors."""
    if not reps or b.get("status") == "cancelled" or A.parse_ts(b["starts_at"]) < A.now() - timedelta(days=1):
        return ""
    links = " · ".join(
        f'<a class="link" href="/reports/{int(r["id"])}">{"📷 " if A.rkind(r) in (KIND, KIND_HI) else ""}{esc(r["title"])}</a> '
        f'<span class="muted">{A.parse_ts(r["created_at"]).strftime("%d %b").lstrip("0")}</span>'
        for r in reps[:3])
    more = f' · <a class="link" href="/reports/all">+{len(reps) - 3}</a>' if len(reps) > 3 else ""
    return f'<div class="sm phst"><span class="muted">📎 <span>Shared with the doctors:</span></span> {links}{more}</div>'


A.CSS_PARTS.append(".phb{margin-top:10px;display:flex;flex-direction:column;gap:4px;align-items:flex-start}"
                   ".phtips{margin:6px 0 10px;padding-left:20px;display:grid;gap:4px}.phst{margin-top:4px}")

HI_PAIRS = [
    ("📷 Add a photo of the problem", "📷 तकलीफ़ की फ़ोटो जोड़ें"),
    ("A rash, a wound, a swelling, an eye or a tooth? A clear photo helps the doctor, most of all on a video call.",
     "दाने, घाव, सूजन, आँख या दाँत की तकलीफ़ है? साफ़ फ़ोटो से डॉक्टर को समझने में मदद मिलती है, ख़ासकर वीडियो कॉल पर।"),
    ("Add a photo of the problem", "तकलीफ़ की फ़ोटो जोड़ें"),
    (TIPS[0], "दिन की रोशनी या अच्छी रोशनी में, पास से साफ़ फ़ोटो लें।"),
    (TIPS[1], "एक फ़ोटो पास से लें, और एक थोड़ी दूर से।"),
    (TIPS[2], "फ़ोटो लेने के बाद, उंगली से उस जगह पर गोला बना सकते हैं।"),
    (TIPS[3], "आख़िरी टिक लगा रहने दें, ताकि डॉक्टर फ़ोटो देख सकें।"),
    ("Choose a photo", "फ़ोटो चुनें"),
    ("Saved. The clinic's doctors can see it before your visit.", "सेव हो गया। क्लिनिक के डॉक्टर इसे आपकी बुकिंग से पहले देख सकते हैं।"),
    ("Saved. Only you can see it.", "सेव हो गया। इसे सिर्फ़ आप देख सकते हैं।"),
    ("Shared with the doctors:", "डॉक्टरों के साथ शेयर:"),
    (KIND, KIND_HI),
]
H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))
