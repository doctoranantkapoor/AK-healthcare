"""The simple layout for patients (1 Dec 2026): a one-screen home and two hub pages.

- Bottom menu: Home · Doctor · My health · Ask AI · Me (TABS / tab_of() in ak_app.py).
- Home: greeting + 112, health alerts (only when there are any), the next booking, four big buttons
  (see a doctor, ask a question, medicines, readings) and doctor messages only when there are some.
  Owner accounts and clinic staff get their clinic tools at the top.
- /doctor: everything about seeing a doctor (book, bookings, chat, doctor checks, care team).
- /health: everything about the patient's own health (readings, sugar, medicines, check-in, reports, checks).
"""
import json

from flask import g

import ak_app as A
import ak_chat

app = A.app
esc = A.esc
ico = A.ico

I_DOCTOR = "M6 3H5v6a4 4 0 0 0 8 0V3h-1M9 13v2a6 6 0 0 0 12 0v-3M19 10a2 2 0 1 0 4 0 2 2 0 1 0-4 0"
I_HEART = "M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 0 0 0-7.8z"
I_CHAT = "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12zM9 11h.01M12 11h.01M15 11h.01"
I_ME = "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z"
I_PULSE = "M3 12h4l3-8 4 16 3-8h4"
I_PILL = "M10.5 3.5l10 10a4.2 4.2 0 0 1-6 6l-10-10a4.2 4.2 0 0 1 6-6zM8 8l8 8"
I_DROP = "M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z"
I_SMILE = "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM8 14s1.5 2 4 2 4-2 4-2M9 9h.01M15 9h.01"
I_DOC = "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6"
I_FLAG = "M5 21V4M5 4h11l-2 4 2 4H5"
I_BULB = "M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0 0 12 3z"
I_CLIP = "M9 4h6a1 1 0 0 1 1 1v1H8V5a1 1 0 0 1 1-1zM8 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-2M12 11v6M9 14h6"
I_BODY = "M12 6a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM5 8l7 1 7-1M12 9v5M9 22l3-8 3 8"
I_PIN = "M12 21s7-6.2 7-11.5a7 7 0 0 0-14 0C5 14.8 12 21 12 21zM12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z"
I_DOWN = "M12 3v12M7 10l5 5 5-5M5 21h14"
I_CAL = "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4"
I_SHIELD = "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10zM9 12l2 2 4-4"
I_TEAM = "M16 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2M9.5 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM21 20v-2a4 4 0 0 0-3-3.9M16 3.1a3.5 3.5 0 0 1 0 6.8"
I_VIDEO = "M15 10l5-3v10l-5-3M4 6h11a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1z"
I_HELP = "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01"
I_MAIL = "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"
I_GLOBE = "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20"
I_LOCK ="M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4"
I_CLINIC = "M9 4h6a1 1 0 0 1 1 1v1H8V5a1 1 0 0 1 1-1zM8 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-2M9 13l2 2 4-4"


def rows(items):
    """A card of tappable rows: icon, title, one plain line, arrow. items = (href, icon, title, line[, tag])."""
    out = ""
    for it in items:
        href, d, title, line = it[:4]
        tag = it[4] if len(it) > 4 and it[4] else ""
        out += (f'<a class="mrow" href="{href}"><span class="mi">{ico(d)}</span>'
                f'<span class="mt"><b>{title}</b><small>{line}</small></span>{tag}<span class="chev" aria-hidden="true"></span></a>')
    return f'<div class="card mlist">{out}</div>'


def sec(title):
    return f'<div class="hsec">{title}</div>'


def med_counts():
    meds, logs = A.par(lambda: A.db_get("medicines", order="created_at"), lambda: A.db_get("medicine_logs", taken_on=f"eq.{A.today()}"))
    slots = [(m, t) for m in meds if m["active"] for t in m["times"]]
    done = sum(1 for m, t in slots if any(l["medicine_id"] == m["id"] and l["slot"] == t for l in logs))
    return done, len(slots)


def reading_line(vitals):
    """The newest important reading in a few words, for the home button."""
    for k in ("blood_pressure", "glucose", "heart_rate", "spo2", "temperature", "weight"):
        l = A.latest(vitals, k)
        if l:
            word = A.status(k, l["value"], l.get("value2"))[0]
            return f'{A.KINDS[k][0]} {A.fmt_v(l)} · {word}'
    return "Add your first reading"


def big_buttons(done, nslots, vitals):
    """Home: the four things patients do most, as big buttons."""
    meds = f"{done} of {nslots} doses taken today" if nslots else "Add your medicines"
    items = (
        ("/doctor", I_DOCTOR, "See a doctor", "Video call or clinic visit"),
        ("/helper", I_CHAT, "Ask a health question", "The AI answers in seconds"),
        ("/meds", I_PILL, "My medicines", meds),
        ("/vitals", I_PULSE, "My readings", reading_line(vitals)),
    )
    return '<div class="bigs">' + "".join(
        f'<a class="bigb" href="{h}"><span class="bi">{ico(d)}</span><b>{t}</b><small>{esc(s)}</small></a>' for h, d, t, s in items
    ) + "</div>"


def clinic_tools(staff_rows):
    """Home, owner accounts and clinic staff only: the clinic's work in one card."""
    email = (g.user.get("email") or "").lower()
    owner = email in A.OWNER_EMAILS
    if not (owner or staff_rows):
        return ""
    doc = ak_chat.my_doctor()

    def unread():
        try:
            return sum(r["unread"] for r in ak_chat.doctor_threads(doc)) if doc else 0
        except Exception:
            return 0
    pend, new, waiting = A.par(
        lambda: len(A.db_get("bookings", status="eq.awaiting_confirmation", select="id")),
        unread,
        lambda: len(A.db_get("doctor_checks", doctor=f"eq.{doc}", status="eq.waiting", select="id")) if doc else 0,
    )
    chip = lambda n, word: f'<span class="chip bad">{n} <span>{word}</span></span>' if n else ""
    items = [("/manage", I_CLINIC, "Bookings list", "Bookings, payments and video calls", chip(pend, "to confirm"))]
    if doc:
        items += [("/chat", I_CHAT, "Patient chats", "Messages from your patients", chip(new, "new")),
                  ("/checks", I_SHIELD, "AI answers to check", "Patients ask you to check an AI answer or their teeth photos.", chip(waiting, "waiting"))]
    if owner:
        items += [("/doctors", I_DOCTOR, "Doctor profiles", "Qualifications and experience that patients see"),
                  ("/recordings", I_VIDEO, "Call recordings", "Watch or delete recorded calls"),
                  ("/dose", I_PILL, "Child dose calculator", "Doses by weight and age, and medicines for common illnesses")]
    return sec("Clinic") + rows(items)


def health_score(pct, vitals, nslots):
    """My health: a score from today's doses and the latest readings, with today's tip."""
    good = seen = 0
    for k in A.KINDS:
        l = A.latest(vitals, k)
        st = A.status(k, l["value"], l.get("value2")) if l else None
        if st:
            seen += 1
            good += 1 if st[1] == "good" else 0
    tip = A.TIPS[A.now().toordinal() % len(A.TIPS)]
    tipline = f'<div class="tipline"><span class="lbl">Today\'s tip</span><span>{esc(tip)}</span></div>'
    if not seen and not nslots:
        return ('<div class="card"><div class="lbl">Your health score</div><p class="muted">Add a reading or a medicine to see your health score.</p>'
                f'{tipline}</div>')
    score = min(100, 50 + round(25 * pct / 100 if nslots else 12) + (round(25 * good / seen) if seen else 12))
    word = "Looking great" if score >= 80 else "On track" if score >= 60 else "Needs attention"
    return ('<div class="card"><div class="row" style="flex-wrap:nowrap;gap:16px;align-items:center">' + A.pulse_ring(score)
            + f'<div><div class="lbl">Your health score</div><h2 style="margin:2px 0">{word}</h2>'
            '<div class="muted sm">Based on today\'s medicines and your latest readings. Not a diagnosis.</div></div></div>'
            f'{tipline}</div>')


@app.get("/doctor")
@A.authed
def doctor_hub():
    n = A.now()
    mine = A.db_get("bookings", user_id=f"eq.{g.user['id']}", status="neq.cancelled",
                    starts_at=f"gte.{(n - A.timedelta(hours=1)).isoformat()}", order="starts_at.asc", limit="3")
    body = (
        "<h2>See a doctor</h2>"
        + (A.upcoming_card(mine) if mine else "")
        + A.doctors_card()
        + sec("Your care")
        + rows((
            ("/visits", I_CAL, "My bookings", "Your appointments, past and upcoming"),
            ("/chat", I_CHAT, "Chat with your doctor", "Opens after a paid appointment"),
            ("/checks", I_SHIELD, "Doctor checks", "AI answers checked by a real doctor"),
            ("/care", I_TEAM, "Care team", "Your doctors and emergency contacts"),
        ))
        + '<p class="muted sm">In an emergency, call 112. Do not wait for an appointment.</p>'
    )
    return A.page(body, "/doctor", True)


@app.get("/health")
@A.authed
def health_hub():
    (done, nslots), vitals = A.par(med_counts, A.load_vitals)
    pct = round(done / nslots * 100) if nslots else 0
    body = (
        "<h2>My health</h2>"
        + health_score(pct, vitals, nslots)
        + sec("Every day")
        + rows((
            ("/vitals", I_PULSE, "My readings", "Blood pressure, heart rate, oxygen, weight"),
            ("/sugar", I_DROP, "Sugar", "Log your sugar from a glucose meter"),
            ("/meds", I_PILL, "My medicines", "Reminders and today's doses"),
            ("/pulse", I_SMILE, "Daily check-in", "How you feel today, in four taps"),
        ))
        + sec("Something wrong?")
        + rows((
            ("/check", I_CLIP, "Smart health check", "Answer a few questions and know what to do"),
            ("/bodymap", I_BODY, "Tap where it hurts", "Pick the place on a body picture"),
            ("/teeth", A.TOOTH, "Teeth photo check", "Photos of your teeth, checked by the AI and the dentist"),
            ("/shops", I_PIN, "Find a medicine shop", "Nearby shops that are open now"),
        ))
        + sec("My records")
        + rows((
            ("/reports", I_DOC, "My reports", "X-rays, scans and test reports"),
            ("/journey", I_FLAG, "My health plan", "A simple plan for your health goals"),
            ("/insights", I_BULB, "AI insights", "What your readings say, in simple words"),
            ("/export", I_DOWN, "Download my data", "A copy of everything you saved"),
        ))
    )
    return A.page(body, "/health", True)


# ------------------------------------------------------------------ Hindi for the lines above
# Plain English → Hindi pairs; the key is the same FNV-1a hash (UTF-16, base 36) that LG_JS uses in the browser,
# so changing an English line here and its Hindi together keeps the translation working.
def _hash(s):
    b = " ".join(s.split()).encode("utf-16-le")
    x = 2166136261
    for i in range(0, len(b), 2):
        x ^= b[i] | (b[i + 1] << 8)
        x = (x * 16777619) & 0xFFFFFFFF
    d, o = "0123456789abcdefghijklmnopqrstuvwxyz", ""
    while True:
        o, x = d[x % 36] + o, x // 36
        if not x:
            return o


HI_PAIRS = (
    ("Me", "मैं"),
    ("My health", "मेरी सेहत"),
    ("See a doctor", "डॉक्टर से मिलें"),
    ("Video call or clinic visit", "वीडियो कॉल या क्लिनिक विज़िट"),
    ("Ask a health question", "सेहत का सवाल पूछें"),
    ("The AI answers in seconds", "AI कुछ ही सेकंड में जवाब देता है"),
    ("My medicines", "मेरी दवाइयाँ"),
    ("Add your medicines", "अपनी दवाइयाँ जोड़ें"),
    ("My readings", "मेरी रीडिंग"),
    ("Add your first reading", "अपनी पहली रीडिंग जोड़ें"),
    ("Book a video call or a clinic visit, and talk to your doctor.", "वीडियो कॉल या क्लिनिक विज़िट बुक करें, और अपने डॉक्टर से बात करें।"),
    ("Your care", "आपकी देखभाल"),
    ("Your appointments, past and upcoming", "आपकी पिछली और आने वाली अपॉइंटमेंट"),
    ("Opens after a paid appointment", "भुगतान वाली अपॉइंटमेंट के बाद खुलती है"),
    ("AI answers checked by a real doctor", "असली डॉक्टर द्वारा जाँचे गए AI जवाब"),
    ("Your doctors and emergency contacts", "आपके डॉक्टर और इमरजेंसी संपर्क"),
    ("In an emergency, call 112. Do not wait for an appointment.", "इमरजेंसी में 112 पर कॉल करें। अपॉइंटमेंट का इंतज़ार न करें।"),
    ("Your readings, medicines and reports, all in one place.", "आपकी रीडिंग, दवाइयाँ और रिपोर्ट, सब एक जगह।"),
    ("Blood pressure, heart rate, oxygen, weight", "ब्लड प्रेशर, धड़कन, ऑक्सीजन, वज़न"),
    ("Log your sugar from a glucose meter", "ग्लूकोज़ मीटर से अपनी शुगर लिखें"),
    ("Reminders and today's doses", "रिमाइंडर और आज की खुराक"),
    ("How you feel today, in four taps", "आज आप कैसा महसूस कर रहे हैं, चार टैप में"),
    ("Something wrong?", "कुछ ठीक नहीं लग रहा?"),
    ("Answer a few questions and know what to do", "कुछ सवालों के जवाब दें और जानें कि क्या करना है"),
    ("Pick the place on a body picture", "शरीर की तस्वीर पर जगह चुनें"),
    ("Photos of your teeth, checked by the AI and the dentist", "आपके दाँतों की फ़ोटो, AI और दाँतों के डॉक्टर से जाँच"),
    ("Nearby shops that are open now", "पास की दुकानें जो अभी खुली हैं"),
    ("My records", "मेरे रिकॉर्ड"),
    ("X-rays, scans and test reports", "एक्स-रे, स्कैन और टेस्ट रिपोर्ट"),
    ("A simple plan for your health goals", "आपके सेहत के लक्ष्यों के लिए आसान योजना"),
    ("What your readings say, in simple words", "आपकी रीडिंग क्या कहती है, आसान शब्दों में"),
    ("A copy of everything you saved", "आपने जो कुछ सेव किया, उसकी कॉपी"),
    ("Language: English", "भाषा: English"),
    ("Language: हिन्दी", "भाषा: हिन्दी"),
    ("Tap to change to English", "English में बदलने के लिए टैप करें"),
    ("Answers to common questions", "आम सवालों के जवाब"),
    ("Tell the clinic what to fix or add", "क्लिनिक को बताएँ कि क्या ठीक करना है या क्या जोड़ना है"),
    ("How your data is kept safe", "आपका डेटा कैसे सुरक्षित रखा जाता है"),
    ("Clinic", "क्लिनिक"),
    ("Bookings, payments and video calls", "बुकिंग, भुगतान और वीडियो कॉल"),
    ("Patient chats", "मरीज़ों की चैट"),
    ("AI answers to check", "जाँचने के लिए AI जवाब"),
    ("Call recordings", "कॉल रिकॉर्डिंग"),
    ("Watch or delete recorded calls", "रिकॉर्ड की गई कॉल देखें या हटाएँ"),
    ("Child dose calculator", "बच्चों की खुराक कैलकुलेटर"),
    ("Doses by weight and age, and medicines for common illnesses", "वज़न और उम्र के हिसाब से खुराक, और आम बीमारियों की दवाइयाँ"),
    ("to confirm", "पुष्टि बाकी"),
    ("new", "नए"),
    ("waiting", "इंतज़ार में"),
    ("Past", "पिछली"),
    ("Main menu", "मुख्य मेन्यू"),
    ("Pay to confirm", "भुगतान करके पक्का करें"),
    ("Appointment with Dr. Anil Kapoor", "डॉ. अनिल कपूर से अपॉइंटमेंट"),
    ("Appointment with Dr. Siddharth Kapoor", "डॉ. सिद्धार्थ कपूर से अपॉइंटमेंट"),
    # Tidied pages (Ask AI, readings, medicines, sugar, video call), 2026-12-02
    ("More options", "और विकल्प"),
    ("When do you take it?", "आप इसे कब लेते हैं?"),
    ("Morning", "सुबह"),
    ("Afternoon", "दोपहर"),
    ("Evening", "शाम"),
    ("Night", "रात"),
    ("Other times (optional)", "दूसरे समय (वैकल्पिक)"),
    ("Add a name and pick when you take it, or type times like 08:00, 20:00.",
     "नाम लिखें और चुनें कि आप इसे कब लेते हैं, या समय ऐसे लिखें: 08:00, 20:00।"),
    ("10-minute video consultation", "10 मिनट की वीडियो सलाह"),
    ("International", "अंतरराष्ट्रीय"),
    ("The call happens inside this app, not on your phone line.", "कॉल इसी ऐप के अंदर होती है, आपकी फ़ोन लाइन पर नहीं।"),
    ("This is low.", "यह कम है।"),
    ("If you feel shaky, sweaty, confused or faint, act as Dr. Anil Kapoor has advised and call him, "
     "or call 112 if you cannot stay awake or think clearly.",
     "अगर आपको कंपकंपी, पसीना, उलझन या बेहोशी जैसा लगे, तो डॉ. अनिल कपूर की दी हुई सलाह मानें और उन्हें कॉल करें, "
     "या अगर आप जागे नहीं रह पा रहे या साफ़ सोच नहीं पा रहे, तो 112 पर कॉल करें।"),
    ("The top layer soaks up the drop. A filter layer holds back red blood cells so the liquid part with the sugar reaches "
     "the reaction chamber. There an enzyme (glucose oxidase or glucose dehydrogenase) reacts with the glucose, and a mediator "
     "such as ferricyanide passes the freed electrons on. That makes a tiny electric current, which gold or palladium tracks on "
     "the strip carry into the meter. The more glucose there is, the stronger the current. The meter turns its strength into "
     "the number on the screen, in mg/dL or mmol/L.",
     "ऊपर की परत खून की बूँद सोख लेती है। एक फ़िल्टर परत लाल रक्त कोशिकाओं को रोक लेती है, ताकि शुगर वाला तरल हिस्सा "
     "जाँच वाले खाने तक पहुँचे। वहाँ एक एंज़ाइम (ग्लूकोज़ ऑक्सीडेज़ या ग्लूकोज़ डिहाइड्रोजिनेज़) ग्लूकोज़ से प्रतिक्रिया करता है, "
     "और फ़ेरीसायनाइड जैसा एक माध्यम निकले हुए इलेक्ट्रॉन आगे भेजता है। इससे बहुत छोटा बिजली का करंट बनता है, जिसे पट्टी की "
     "सोने या पैलेडियम की लाइनें मीटर तक ले जाती हैं। जितना ज़्यादा ग्लूकोज़, उतना तेज़ करंट। मीटर इस करंट को स्क्रीन पर "
     "mg/dL या mmol/L में नंबर के रूप में दिखाता है।"),
    # Doctor profiles (/doctors), 2026-12-02
    ("Our doctors", "हमारे डॉक्टर"),
    ("Meet the doctors who look after you.", "उन डॉक्टरों से मिलिए जो आपकी देखभाल करते हैं।"),
    ("About our doctors", "हमारे डॉक्टरों के बारे में"),
    ("Meet our doctors", "हमारे डॉक्टरों से मिलिए"),
    ("All our doctors", "हमारे सभी डॉक्टर"),
    ("Qualifications", "योग्यता"),
    ("Experience", "अनुभव"),
    ("Languages", "भाषाएँ"),
    ("Medical registration", "मेडिकल रजिस्ट्रेशन"),
    ("Main areas of care", "मुख्य इलाज के क्षेत्र"),
    ("About", "परिचय"),
    ("Book", "बुक करें"),
    ("Edit profile", "प्रोफ़ाइल बदलें"),
    ("years of experience", "साल का अनुभव"),
    ("year of experience", "साल का अनुभव"),
    ("years", "साल"),
    ("year", "साल"),
    ("Doctor profiles", "डॉक्टर प्रोफ़ाइल"),
    ("Qualifications and experience that patients see", "योग्यता और अनुभव जो मरीज़ देखते हैं"),
    ("Add your qualifications and experience so patients know who they are booking.",
     "अपनी योग्यता और अनुभव जोड़ें, ताकि मरीज़ जानें कि वे किसे बुक कर रहे हैं।"),
    ("Languages spoken", "बोली जाने वाली भाषाएँ"),
    ("About you", "आपके बारे में"),
    ("Years of experience", "अनुभव के साल"),
    ("Save profile", "प्रोफ़ाइल सेव करें"),
    ("Edit Dr. Anil Kapoor's profile", "डॉ. अनिल कपूर की प्रोफ़ाइल बदलें"),
    ("Edit Dr. Siddharth Kapoor's profile", "डॉ. सिद्धार्थ कपूर की प्रोफ़ाइल बदलें"),
    ("Patients see this on the doctor's profile and when they book. Leave a box empty to hide it. Do not add phone numbers or emails.",
     "मरीज़ इसे डॉक्टर की प्रोफ़ाइल पर और बुकिंग के समय देखते हैं। जो बॉक्स खाली छोड़ेंगे, वह नहीं दिखेगा। फ़ोन नंबर या ईमेल न लिखें।"),
    ("See the profile as patients see it", "प्रोफ़ाइल वैसे देखें जैसे मरीज़ देखते हैं"),
    ("Profile saved.", "प्रोफ़ाइल सेव हो गई।"),
    ("Only the clinic's owner accounts can change doctor profiles.", "डॉक्टर प्रोफ़ाइल सिर्फ़ क्लिनिक के मालिक वाले अकाउंट बदल सकते हैं।"),
    ("Years of experience must be a number from 0 to 70.", "अनुभव के साल 0 से 70 के बीच की संख्या होनी चाहिए।"),
    ("This profile could not be saved. Sign in with an owner account and try again.",
     "यह प्रोफ़ाइल सेव नहीं हो सकी। मालिक वाले अकाउंट से साइन इन करके फिर कोशिश करें।"),
    ("more", "और"),
    # Text size (Me page)
    ("Text size", "अक्षरों का आकार"),
    ("Normal", "सामान्य"),
    ("Large", "बड़ा"),
    ("Extra large", "बहुत बड़ा"),
    # About page
    ("Who we are and what we do.", "हम कौन हैं और क्या करते हैं।"),
    ("Who we are", "हम कौन हैं"),
    ("AK Healthcare is a personal health app and online doctor booking service, operated by",
     "AK Healthcare एक निजी हेल्थ ऐप और ऑनलाइन डॉक्टर बुकिंग सेवा है, जिसका संचालन करते हैं"),
    ("Dr. Anil Kapoor sees patients in person and by video call. Dr. Siddharth Kapoor is our dentist and sees patients in person.",
     "डॉ. अनिल कपूर मरीज़ों को क्लिनिक में और वीडियो कॉल पर देखते हैं। डॉ. सिद्धार्थ कपूर हमारे दाँतों के डॉक्टर हैं और मरीज़ों को क्लिनिक में देखते हैं।"),
    ("Keep your blood pressure, sugar and other readings, get medicine reminders, store your reports, ask our AI helper general "
     "health questions, and book and pay for doctor appointments and video calls online.",
     "अपना ब्लड प्रेशर, शुगर और दूसरी रीडिंग रखें, दवा की याद पाएँ, अपनी रिपोर्ट सँभालें, हमारे AI सहायक से सेहत के आम सवाल पूछें, "
     "और डॉक्टर अपॉइंटमेंट व वीडियो कॉल ऑनलाइन बुक करें और भुगतान करें।"),
    ("What it costs", "इसकी क़ीमत"),
    ("Using the app is free. You pay only for the doctor consultations you book. See",
     "ऐप इस्तेमाल करना मुफ़्त है। आप सिर्फ़ उन्हीं डॉक्टर सलाहों का भुगतान करते हैं जो आप बुक करते हैं। देखें:"),
    ("Contact", "संपर्क"),
    ("See our", "देखें:"),
    ("page.", "पेज।"),
    # Page footer
    ("About us", "हमारे बारे में"),
    ("Contact us", "संपर्क करें"),
    ("Pricing", "फ़ीस"),
    ("Privacy policy", "गोपनीयता नीति"),
    ("Refund & cancellation", "रिफ़ंड और रद्द करना"),
    ("Shipping & delivery", "शिपिंग और डिलीवरी"),
    ("Terms & conditions", "नियम और शर्तें"),
    ("AK Healthcare is operated by", "AK Healthcare का संचालन करते हैं"),
    # no-blame protection (2026-12-02): AI agreement, note under AI answers, Terms
    ("Before you use the AI", "AI इस्तेमाल करने से पहले"),
    ("Ask AI, the health check, the teeth photo check, AI insights and health plans are run by a computer, not by your doctor. Please read and agree once.",
     "Ask AI, हेल्थ चेक, दाँतों की फ़ोटो जाँच, AI इनसाइट्स और हेल्थ प्लान कंप्यूटर चलाता है, आपके डॉक्टर नहीं। कृपया एक बार पढ़कर सहमति दें।"),
    ("The AI gives general health information. It is not a doctor's advice, a diagnosis or a prescription.",
     "AI सेहत की सामान्य जानकारी देता है। यह डॉक्टर की सलाह, बीमारी की पहचान या दवा का पर्चा नहीं है।"),
    ("I will not take, stop or change any medicine, or give any medicine to a child, because of something the AI says.",
     "AI की किसी बात की वजह से कोई दवा न लेनी है, न बंद करनी है, न बदलनी है, और किसी बच्चे को कोई दवा नहीं देनी है।"),
    ("For any medicine, I will ask my doctor. In an emergency I will call 112.",
     "किसी भी दवा के लिए अपने डॉक्टर से पूछना है। इमरजेंसी में 112 पर कॉल करना है।"),
    ("I have read this and I agree", "मैंने यह पढ़ लिया है और मैं सहमत हूँ"),
    ("Agree and continue", "सहमत हूँ, आगे बढ़ें"),
    ("Talk to a doctor instead", "इसकी जगह डॉक्टर से बात करें"),
    ("We save the date and time you agreed. You will not be asked again. Read the full",
     "आपकी सहमति की तारीख और समय सेव होता है। आपसे दोबारा नहीं पूछा जाएगा। पूरी जानकारी यहाँ पढ़ें:"),
    ("General information, not a doctor's advice. Don't take, stop or change any medicine, or give one to a child, because of it. Ask your doctor first.",
     "यह सामान्य जानकारी है, डॉक्टर की सलाह नहीं। इसकी वजह से कोई दवा न लें, न बंद करें, न बदलें, और किसी बच्चे को कोई दवा न दें। पहले अपने डॉक्टर से पूछें।"),
    ("It is not a diagnosis. In an emergency call 112.", "यह बीमारी की पहचान नहीं है। इमरजेंसी में 112 पर कॉल करें।"),
    ("Only your doctor can say which medicine is right for you.", "कौन-सी दवा लेनी है, यह सिर्फ़ आपके डॉक्टर बता सकते हैं।"),
    ("Please tick the box to agree.", "सहमति के लिए बॉक्स पर टिक करें।"),
    ("Could not save. Try again.", "सेव नहीं हो सका। फिर से कोशिश करें।"),
    ("The AI never prescribes", "AI कभी दवा नहीं लिखता"),
    ("Ask AI, the health check, the teeth photo check, AI insights and health plans are run by a computer, not by a doctor. They never tell you to take a medicine, and they are not a prescription. Do not take, stop or change any medicine, or give any medicine to a child, because of something the app shows. Only your doctor can decide that after checking you. Before you use the AI for the first time you agree to this, and we save the date and time. Medicines are prescribed only by a doctor during a consultation.",
     "Ask AI, हेल्थ चेक, दाँतों की फ़ोटो जाँच, AI इनसाइट्स और हेल्थ प्लान कंप्यूटर चलाता है, डॉक्टर नहीं। ये कभी कोई दवा लेने को नहीं कहते, और ये दवा का पर्चा नहीं हैं। ऐप में दिखी किसी बात की वजह से कोई दवा न लें, न बंद करें, न बदलें, और किसी बच्चे को कोई दवा न दें। यह सिर्फ़ आपके डॉक्टर आपको देखकर तय कर सकते हैं। पहली बार AI इस्तेमाल करने से पहले आप इस पर सहमति देते हैं, और हम उसकी तारीख और समय सेव करते हैं। दवा सिर्फ़ डॉक्टर परामर्श के दौरान लिखते हैं।"),
    ("Who runs this service", "यह सेवा कौन चलाता है"),
    (f"AK Healthcare is operated by {A.LEGAL_NAME}. To contact us, sign in and send a message from the Feedback page.",
     f"AK Healthcare का संचालन {A.LEGAL_NAME} करते हैं। हमसे संपर्क के लिए साइन इन करें और Feedback पेज से संदेश भेजें।"),
    ("Fees are shown before you pay and are listed on the Pricing page. Online payments are handled by Cashfree. Cancellations and refunds follow our Refund and Cancellation Policy. If something goes wrong with a payment, send us a message from the Feedback page with your booking number.",
     "फ़ीस भुगतान से पहले दिखाई जाती है और Pricing पेज पर लिखी है। ऑनलाइन भुगतान Cashfree से होता है। रद्द करना और रिफ़ंड हमारी रिफ़ंड और कैंसिलेशन पॉलिसी के अनुसार होते हैं। भुगतान में कोई दिक्कत हो तो अपने बुकिंग नंबर के साथ Feedback पेज से संदेश भेजें।"),
    ("Video consultations", "वीडियो परामर्श"),
    ("Video calls take place inside this app at the booked time, and every video consultation is recorded for your medical record. Only the clinic owners can watch the recording.",
     "वीडियो कॉल बुक किए गए समय पर इसी ऐप में होती है, और हर वीडियो परामर्श आपके मेडिकल रिकॉर्ड के लिए रिकॉर्ड होता है। रिकॉर्डिंग सिर्फ़ क्लिनिक के मालिक देख सकते हैं।"),
    ("AI helper", "AI हेल्पर"),
    ("Listen", "सुनें"),
)
HI = json.dumps({_hash(en): hi for en, hi in HI_PAIRS}, ensure_ascii=False, separators=(",", ":"))
