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
NOTES_ROW = ("/notes", H.I_DOC, "Doctor's prescription", "Prescriptions from your doctor after each visit")  # same row as the Doctor tab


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
    return f'<a class="bk-notes" href="/notes/{int(bid)}">📝 <span>Doctor\'s prescription</span><span aria-hidden="true"> ›</span></a>'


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
    # owner 2026-12-21: "Write visit notes" became "Write prescription"; "Doctor's notes" became "Doctor's prescription"
    ("Doctor's prescription", "डॉक्टर का पर्चा"),
    ("That prescription was not found.", "वह पर्चा नहीं मिला।"),
    ("Prescriptions from your doctor after each visit", "हर विज़िट के बाद डॉक्टर का लिखा पर्चा"),
    ("Prescriptions from your doctor after each visit.", "हर विज़िट के बाद डॉक्टर का लिखा पर्चा।"),
    ("Prescription", "पर्चा"),
    ("Your prescription", "आपका पर्चा"),
    ("Open prescription", "पर्चा खोलें"),
    ("Write prescription", "पर्चा लिखें"),
    ("✍️ Write prescription", "✍️ पर्चा लिखें"),
    ("Change prescription", "पर्चा बदलें"),
    ("Prescription sent ✓", "पर्चा भेज दिया ✓"),
    ("Prescriptions you wrote", "आपके लिखे पर्चे"),
    ("Every prescription you sent to patients.", "आपने मरीज़ों को जो पर्चे भेजे, वे सब।"),
    ("No prescriptions yet. On the Bookings list, tap Write prescription on a confirmed booking.",
     "अभी कोई पर्चा नहीं। बुकिंग लिस्ट में पक्की बुकिंग पर ‘पर्चा लिखें’ दबाएँ।"),
    ("No prescriptions yet. After a consultation, your doctor's prescription appears here.",
     "अभी कोई पर्चा नहीं। डॉक्टर को दिखाने के बाद उनका पर्चा यहाँ दिखेगा।"),
    ("Write it like your paper prescription. The patient gets it on their phone at once.",
     "जैसे कागज़ पर पर्चा लिखते हैं, वैसे ही लिखें। मरीज़ को यह तुरंत फ़ोन पर मिल जाएगा।"),
    ("+ Add another medicine", "+ एक और दवा जोड़ें"),
    ("Your name and registration go on the prescription.", "पर्चे पर आपका नाम और रजिस्ट्रेशन नंबर आएगा।"),
    ("The patient gets a notification and sees this prescription at once. They can print it, add the medicines to their reminders and, on the follow-up date, get a reminder to book.",
     "मरीज़ को नोटिफ़िकेशन मिलेगा और वे पर्चा तुरंत देख सकेंगे। वे इसे प्रिंट कर सकते हैं, दवाओं को अपनी याद दिलाने वाली लिस्ट में जोड़ सकते हैं, और दोबारा दिखाने की तारीख पर बुकिंग की याद मिलेगी।"),
    ("📤 Send prescription to the patient", "📤 पर्चा मरीज़ को भेजें"),
    ("📤 Save and send again", "📤 सेव करके फिर से भेजें"),
    ("Prescription sent. The patient can see it now.", "पर्चा भेज दिया। मरीज़ अब इसे देख सकते हैं।"),
    ("Only the clinic's doctors can write prescriptions.", "पर्चा सिर्फ़ क्लिनिक के डॉक्टर लिख सकते हैं।"),
    ("Only Dr. Anil Kapoor can change this prescription.", "यह पर्चा सिर्फ़ डॉ. अनिल कपूर बदल सकते हैं।"),
    ("Only Dr. Siddharth Kapoor can change this prescription.", "यह पर्चा सिर्फ़ डॉ. सिद्धार्थ कपूर बदल सकते हैं।"),
    ("to write the patient a prescription and send it to them.", "दबाकर मरीज़ का पर्चा लिखें और उन्हें भेजें।"),
    ("🖨️ Print", "🖨️ प्रिंट करें"),
    ("📤 Share", "📤 शेयर करें"),
    ("Share sends the whole prescription and the clinic address. You choose WhatsApp, SMS or email, and who gets it.",
     "शेयर करने पर पूरा पर्चा और क्लिनिक का पता जाता है। व्हाट्सऐप, SMS या ईमेल, और किसे भेजना है, यह आप चुनें।"),
    ("Clinic registration", "क्लिनिक रजिस्ट्रेशन"),
    ("medicine", "दवा"),
    ("Name and strength", "दवा का नाम और ताकत"),
    ("1 tablet", "1 गोली"),
    ("Ongoing", "चलती रहेगी"),
    ("For example: CBC, fasting sugar, X-ray", "जैसे: CBC, खाली पेट शुगर, एक्स-रे"),
    ("Food, rest, care at home, when to come back sooner", "खाना, आराम, घर पर देखभाल, कब जल्दी वापस आएँ"),
    ("Allergies", "एलर्जी"),
) + tuple(  # the doctor choices on /visits ("Dr. Anil Kapoor · ₹1,000"): one text node inside <option>, so made from the real fees
    (f'{v[2].replace("Clinic visit with ", "")} · {A.rupees(v[3])}', f'{HI_NAMES[v[2].replace("Clinic visit with ", "")]} · {A.rupees(v[3])}')
    for v in A.SERVICES.values() if v[0] == "appointment" and v[2].replace("Clinic visit with ", "") in HI_NAMES
)
H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))
