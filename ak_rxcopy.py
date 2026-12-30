"""📋 Copy the last prescription (improvement run 2026-12-30 6:43 PM, detail audit 18: the clinic's side).

Ideas from Cliniko ("copy previous note": the last note of the same kind for the same patient), Jane ("duplicate a
previous chart entry", the signature is not copied), Klin ("select drugs from previous consultation") and MediRecords
("edit and re-prescribe"). A returning patient (BP, sugar, thyroid, a long dental treatment) often gets the same
medicines again, and the doctor typed every line again by hand.

In the prescription writer (/notes/<booking>/write), on a NEW prescription only:
- "📋 Same as last time?" shows the same doctor's last prescription for the same person (the booking's patient name,
  without the "(7 years, child)" part, so a child's prescription is never offered for the parent), with
  "Copy the last prescription" (?copy=<that booking>).
- Copied: diagnosis, medicines (name, generic, dose, days, times, food, note), tests, advice, after-care steps, and from
  the details only sex, height and allergy (and the age when the last one is less than 6 months old). Not copied:
  readings (BP, pulse, temperature, SpO2, sugar, weight), the complaint (today's, from the pre-visit form), the
  follow-up date and the signature (the doctor sends it again in their own name). Nothing is sent until the doctor taps
  Send, so every line can be changed first.
- The earlier prescriptions list is called "Earlier prescriptions for this patient" and names the person when it is
  someone else on the same account.
Also from audit 18: Hindi for the clinic's own screens that a Hindi scan found in English (recordings, chats, shared
reports, the doctor-profile form's hints, "Age / Sex" on the prescription, the QR code's label).
Same visit_notes table, only reads: no database change.
"""
import re
from datetime import timedelta

import ak_app as A
import ak_home as H

esc = A.esc
KEEP = ("sex", "height", "allergy")  # details that stay the same from visit to visit
FRESH_AGE = 180  # days: the age is copied only from a prescription this new


def person(name):
    """The person a booking is for: "Riya Kapoor (7 years, child)" -> "riya kapoor"."""
    return " ".join(re.sub(r"\s*\([^)]*\)\s*$", "", str(name or "")).split()).lower()


def earlier(b, bid):
    """The patient's account's other prescriptions, newest first, each with the booking's patient name and time."""
    notes = [n for n in A.db_get("visit_notes", user_id=f"eq.{b['user_id']}", order="created_at.desc", limit="12",
                                 select="booking_id,doctor,diagnosis,medicines,tests,advice,care,details,created_at")
             if n["booking_id"] != bid][:8]
    if notes:
        ids = ",".join(str(n["booking_id"]) for n in notes)
        bk = {x["id"]: x for x in A.db_get("bookings", id=f"in.({ids})", select="id,patient_name,starts_at")}
        for n in notes:
            n["patient_name"] = (bk.get(n["booking_id"]) or {}).get("patient_name") or ""
            n["starts_at"] = (bk.get(n["booking_id"]) or {}).get("starts_at") or n["created_at"]
    return notes


def last_for(b, key, notes):
    """The same doctor's newest prescription for the same person, or None."""
    me = person(b.get("patient_name"))
    for n in notes:
        if n["doctor"] == key and person(n["patient_name"]) == me and (n.get("medicines") or n.get("diagnosis")):
            return n
    return None


def copied(n):
    """The writer's values taken from an earlier prescription (what is safe to repeat)."""
    d = n.get("details") or {}
    det = {k: d[k] for k in KEEP if d.get(k)}
    try:
        if d.get("age") and A.now() - A.parse_ts(n["created_at"]) < timedelta(days=FRESH_AGE):
            det["age"] = d["age"]
    except Exception:
        pass
    meds = [{k: m.get(k) for k in ("name", "generic", "dose", "when", "food", "days", "note")} for m in (n.get("medicines") or []) if m.get("name")]
    return {"diagnosis": n.get("diagnosis"), "medicines": meds, "tests": n.get("tests"), "advice": n.get("advice"),
            "care": n.get("care") or [], "details": det}


def _when(n, date_word):
    return date_word(A.parse_ts(n["starts_at"]).date().isoformat())


def _meds(n):
    c = len([m for m in (n.get("medicines") or []) if m.get("name")])
    if not c:
        return ""
    return f' · {c} <span>{"medicine" if c == 1 else "medicines"}</span>'


def offer(n, frame, doc, date_word):
    """The card above an empty writer: the last prescription and one button to copy it."""
    q = f"?frame=1&copy={n['booking_id']}" if frame else f"?copy={n['booking_id']}"
    names = ", ".join(esc(m["name"]) for m in (n.get("medicines") or [])[:4] if m.get("name"))
    more = len([m for m in (n.get("medicines") or []) if m.get("name")]) - 4
    return ('<div class="card rx-copy" id="rxcopy"><h3>📋 <span>Same as last time?</span></h3>'
            f'<div class="muted sm"><span>Last prescription from</span> {esc(doc)} · {_when(n, date_word)}</div>'
            + (f'<div class="sm"><b>{esc((n.get("diagnosis") or "")[:120])}</b>{_meds(n)}</div>' if n.get("diagnosis") else
               (f'<div class="sm">{_meds(n)[3:]}</div>' if _meds(n) else ""))
            + (f'<div class="muted sm">{names}' + (f' +{more}' if more > 0 else "") + '</div>' if names else "")
            + f'<a class="btn ghost" href="{q}">📋 <span>Copy the last prescription</span></a>'
            '<div class="muted sm">The medicines, diagnosis, tests, advice and after-care steps are filled in. '
            'You can change anything before you send it.</div></div>')


def banner(n, frame, date_word):
    """The line on top of a copied writer."""
    return ('<div class="card rx-copied" id="rxcopied" role="status"><b>📋 <span>Copied from the last prescription</span></b> '
            f'<span class="muted sm">({_when(n, date_word)})</span>'
            '<div class="muted sm">Check every medicine, dose and number of days before you send it. '
            'The readings, complaint and follow-up date are not copied.</div>'
            f'<a class="link sm" href="{"?frame=1" if frame else "?"}">Start empty instead</a></div>')


def history(notes, b, doc_names, date_word):
    """The folded list of the account's other prescriptions (names the person when it is someone else)."""
    if not notes:
        return ""
    me = person(b.get("patient_name"))
    rows = ""
    for n in notes[:5]:
        who = "" if person(n["patient_name"]) == me else f'{esc(re.sub(r"\s*\([^)]*\)\s*$", "", n["patient_name"]))} · '
        rows += (f'<a class="item rowlink" href="/notes/{n["booking_id"]}"><div><b>{_when(n, date_word)}</b>'
                 f'<div class="muted sm">{who}{doc_names.get(n["doctor"], "")} · {esc((n.get("diagnosis") or "")[:80])}</div></div></a>')
    return f'<details class="card"><summary><h3>Earlier prescriptions for this patient</h3></summary>{rows}</details>'


def writer_start(b, bid, key, cur, args, doc_names, date_word):
    """(values for the writer or None, card HTML, history HTML) for /notes/<bid>/write."""
    notes = earlier(b, bid)
    frame = bool(args.get("frame"))
    card, vals = "", None
    if not cur:
        last = last_for(b, key, notes)
        want = args.get("copy", "")
        if want:
            src = next((n for n in notes if str(n["booking_id"]) == want and n["doctor"] == key
                        and person(n["patient_name"]) == person(b.get("patient_name"))), None)
            if src:
                vals, card = copied(src), banner(src, frame, date_word)
        elif last:
            card = offer(last, frame, doc_names.get(key, "the doctor"), date_word)
    return vals, card, history(notes, b, doc_names, date_word)


CSS = """.rx-copy{border:1.5px dashed var(--accent,#8E1C42);background:#FFF8F4}.rx-copy h3{margin:0 0 4px}
.rx-copy .btn{margin:10px 0 6px}.rx-copied{border-left:4px solid #2E7D32;background:#F1F8F1}.rx-copied .link{display:inline-block;margin-top:6px}"""
A.CSS_PARTS.append(CSS)

HI_PAIRS = (
    ("Same as last time?", "पिछली बार जैसा?"),
    ("Last prescription from", "पिछला पर्चा:"),
    ("medicine", "दवा"),
    ("medicines", "दवाएँ"),
    ("Copy the last prescription", "पिछला पर्चा कॉपी करें"),
    ("The medicines, diagnosis, tests, advice and after-care steps are filled in. You can change anything before you send it.",
     "दवाएँ, बीमारी, जाँचें, सलाह और घर पर देखभाल के कदम भर दिए जाते हैं। भेजने से पहले आप कुछ भी बदल सकते हैं।"),
    ("Copied from the last prescription", "पिछले पर्चे से कॉपी किया गया"),
    ("Check every medicine, dose and number of days before you send it. The readings, complaint and follow-up date are not copied.",
     "भेजने से पहले हर दवा, खुराक और दिनों की गिनती जाँच लें। रीडिंग, तकलीफ़ और दोबारा दिखाने की तारीख कॉपी नहीं होती।"),
    ("Start empty instead", "खाली पर्चे से शुरू करें"),
    ("Earlier prescriptions for this patient", "इस मरीज़ के पहले के पर्चे"),
    # the clinic's own screens that the Hindi scan of audit 18 found in English (not the Bookings list: owner's rule)
    ("Video calls and recordings", "वीडियो कॉल और रिकॉर्डिंग"),
    ("of about 1 GB on the free plan.", "(मुफ़्त प्लान में लगभग 1 GB में से)।"),
    ("No video calls yet.", "अभी कोई वीडियो कॉल नहीं।"),
    ("No messages yet", "अभी कोई मैसेज नहीं"),
    ("Reports patients chose to share with the doctors. Open one to read it and write a note.",
     "मरीज़ों ने जो रिपोर्ट डॉक्टरों को दिखाने के लिए चुनी हैं। पढ़ने और नोट लिखने के लिए कोई एक खोलें।"),
    ("Council and registration number", "काउंसिल और रजिस्ट्रेशन नंबर"),
    ("For example: Hindi, English", "जैसे: हिंदी, अंग्रेज़ी"),
    ("Separate with commas, for example: diabetes, blood pressure", "कॉमा लगाकर लिखें, जैसे: शुगर, बीपी"),
    ("A few lines for patients: your work, your approach, the clinic", "मरीज़ों के लिए कुछ लाइनें: आपका काम, आपका तरीका, क्लिनिक"),
    ("Age / Sex", "उम्र / लिंग"),
    ("Check this prescription", "यह पर्चा जाँचें"),
)


def _merge():
    import json
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
