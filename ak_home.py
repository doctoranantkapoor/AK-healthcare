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
I_GLASS = "M5 3h14l-2 18H7zM6 9h12"
I_CYCLE = "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4M12 13.5c.8-1 2.5-.6 2.5.8 0 1.3-2.5 2.7-2.5 2.7s-2.5-1.4-2.5-2.7c0-1.4 1.7-1.8 2.5-.8z"
I_SYRINGE = "M18 2l4 4M17 7l3-3M19 9l-8.7 8.7a2 2 0 0 1-2.8 0l-1.2-1.2a2 2 0 0 1 0-2.8L15 5M9 11l4 4M5 19l-3 3M14 4l6 6"
I_RISK = "M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11zM9.5 14l2 2 3.5-3.5"
I_ID = "M3 5h18v14H3zM7 9h4M7 13h6M15 9.5a1.5 1.5 0 1 0 3 0 1.5 1.5 0 1 0-3 0M14 15c.5-1.3 1.5-2 2.5-2s2 .7 2.5 2"
I_UMBRELLA = "M12 3a9 9 0 0 1 9 9H3a9 9 0 0 1 9-9zM12 12v7a2 2 0 0 1-4 0"
I_BOOK = "M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 19V5M8 7h7M8 11h7"
I_MIND = "M9 3a4 4 0 0 0-4 4 4 4 0 0 0-1 7 4 4 0 0 0 5 5V3zM15 3a4 4 0 0 1 4 4 4 4 0 0 1 1 7 4 4 0 0 1-5 5V3z"
I_FOOD = "M4 11h16a8 8 0 0 1-16 0zM8 7c0-2 2-2 2-4M12 7c0-2 2-2 2-4M16 7c0-2 2-2 2-4"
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
                  ("/dose", I_PILL, "Child dose calculator", "Doses by weight and age, and medicines for common illnesses"),
                  ("/articles", I_BOOK, "Health articles", "Write and publish articles for your patients"),
                  ("/rx-pairs", I_PILL, "Medicine pairs the app checks", "The interaction alerts patients and doctors see")]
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
        + __import__("ak_front").problem_card()
        + A.doctors_card()
        + sec("Your care")
        + rows((
            ("/visits", I_CAL, "My bookings", "Your appointments, past and upcoming"),
            ("/notes", I_DOC, "Doctor's notes", "Notes and prescriptions from your consultations"),
            ("/report", I_CLIP, "Report for my doctor", "Your readings and medicines on one page"),
            ("/chat", I_CHAT, "Chat with your doctor", "Opens after a paid appointment"),
            ("/articles", I_BOOK, "Health articles", "Written by our doctors, in simple words"),
            ("/checks", I_SHIELD, "Doctor checks", "AI answers checked by a real doctor"),
            ("/call-test", I_VIDEO, "Test camera and microphone", "Check before your video call"),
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
            ("/water", I_GLASS, "Water", "Count your glasses of water today"),
            ("/pulse", I_SMILE, "Daily check-in", "How you feel today, in four taps"),
            ("/cycle", I_CYCLE, "Periods", "Track your periods and see the next one"),
            ("/food", I_FOOD, "Food log", "Write what you eat each day"),
        ))
        + sec("Something wrong?")
        + rows((
            ("/check", I_CLIP, "Smart health check", "Answer a few questions and know what to do"),
            ("/bodymap", I_BODY, "Tap where it hurts", "Pick the place on a body picture"),
            ("/teeth", A.TOOTH, "Teeth photo check", "Photos of your teeth, checked by the AI and the dentist"),
            ("/shops", I_PIN, "Find a medicine shop", "Nearby shops that are open now"),
        ))
        + sec("Check yourself")
        + rows((
            ("/bmi", I_HEART, "BMI and healthy weight", "Is your weight healthy for your height?"),
            ("/risk", I_RISK, "Diabetes risk check", "Four questions, one minute"),
            ("/mind", I_MIND, "Mood and stress check", "Private questions doctors use, 2 minutes"),
        ))
        + sec("My records")
        + rows((
            ("/report", I_CLIP, "Report for my doctor", "Your readings and medicines on one page"),
            ("/reports", I_DOC, "My reports", "X-rays, scans and test reports"),
            ("/vaccines", I_SYRINGE, "Vaccines", "Vaccines you and your family have had"),
            ("/abha", I_ID, "ABHA health ID", "Your national health ID, kept ready"),
            ("/insurance", I_UMBRELLA, "My insurance", "Policy details and claim papers"),
            ("/emergency-card", I_SHIELD, "Emergency card", "Blood group, allergies and who to call"),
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
    # visit notes, receipts, family, emergency card, BMI, call test, reminders (2026-12-02)
    ('Medicine reminders', 'दवा के रिमाइंडर'),
    ('Turn on reminders on this phone', 'इस फ़ोन पर रिमाइंडर चालू करें'),
    ('Send me a test notification', 'मुझे एक टेस्ट सूचना भेजें'),
    ('Your phone gets a reminder at each dose time, even when the app is closed. If you have not ticked the dose, it reminds you again 30 minutes later.', 'हर खुराक के समय आपके फ़ोन पर रिमाइंडर आएगा, ऐप बंद हो तब भी। अगर आपने खुराक पर टिक नहीं किया, तो 30 मिनट बाद फिर याद दिलाएगा।'),
    ('Turn this on for every phone you use. On iPhone, first add this app to your Home Screen (Share, then Add to Home Screen) and open it from there.', 'जिस भी फ़ोन पर ऐप चलाते हैं, हर एक पर इसे चालू करें। iPhone पर पहले इस ऐप को होम स्क्रीन पर जोड़ें (Share, फिर Add to Home Screen) और वहीं से खोलें।'),
    ('This browser cannot show alerts. On iPhone, first add this app to your Home Screen (Share → Add to Home Screen) and open it from there.', 'यह ब्राउज़र सूचनाएँ नहीं दिखा सकता। iPhone पर पहले इस ऐप को होम स्क्रीन पर जोड़ें (Share → Add to Home Screen) और वहीं से खोलें।'),
    ('Medicine reminders, appointment reminders and messages from your doctor arrive on this phone, even when the app is closed.', 'दवा के रिमाइंडर, अपॉइंटमेंट के रिमाइंडर और डॉक्टर के संदेश इस फ़ोन पर आएँगे, ऐप बंद हो तब भी।'),
    ('Reminders and alerts', 'रिमाइंडर और सूचनाएँ'),
    ('Another time? Pick the hour, minutes and AM or PM', 'कोई और समय? घंटा, मिनट और AM या PM चुनें'),
    ('Add another time', 'एक और समय जोड़ें'),
    ('Change name, dose or times', 'नाम, खुराक या समय बदलें'),
    ('Hour', 'घंटा'),
    ('Only when needed', 'सिर्फ़ ज़रूरत पड़ने पर'),
    ('Choose AM or PM for each time.', 'हर समय के लिए AM या PM चुनें।'),
    ('You picked:', 'आपने चुना:'),
    ('Show password', 'पासवर्ड दिखाएँ'),
    ('Added to My medicines', 'मेरी दवाओं में जोड़ दी गईं'),
    ('These medicines are already in My medicines.', 'ये दवाएँ पहले से मेरी दवाओं में हैं।'),
    ('Before your visit', 'विज़िट से पहले'),
    ('Tell the doctor why you are coming. It takes a minute and saves time in your consultation.', 'डॉक्टर को बताएँ कि आप क्यों आ रहे हैं। इसमें एक मिनट लगता है और परामर्श में समय बचता है।'),
    ('Why are you seeing the doctor?', 'आप डॉक्टर को क्यों दिखा रहे हैं?'),
    ('Since when?', 'कब से?'),
    ('Anything else the doctor should know', 'डॉक्टर को और कुछ बताना हो तो'),
    ('Medicines you take now', 'अभी जो दवाएँ ले रहे हैं'),
    ('Send to the doctor', 'डॉक्टर को भेजें'),
    ("Only the clinic's doctors see this. Check the allergies and medicines before you send.", 'इसे सिर्फ़ क्लिनिक के डॉक्टर देखते हैं। भेजने से पहले एलर्जी और दवाएँ जाँच लें।'),
    ('About a month', 'लगभग एक महीना'),
    ('2 to 3 days', '2 से 3 दिन'),
    ('Longer', 'इससे ज़्यादा'),
    ('Not sure', 'पक्का नहीं पता'),
    ('None recorded', 'कुछ दर्ज नहीं'),
    ('None.', 'कोई नहीं।'),
    ('Add to calendar', 'कैलेंडर में जोड़ें'),
    ('Google Calendar', 'Google कैलेंडर'),
    ('iPhone, Outlook or other (.ics)', 'iPhone, Outlook या अन्य (.ics)'),
    ('Receipt', 'रसीद'),
    ('Book again', 'फिर से बुक करें'),
    ('Back to booking', 'बुकिंग पर वापस'),
    ('Test camera and microphone', 'कैमरा और माइक्रोफ़ोन जाँचें'),
    ("If the doctor writes notes or a prescription for this consultation, they appear here and on the Doctor's notes page.", 'अगर डॉक्टर इस परामर्श के नोट्स या पर्चा लिखते हैं, तो वे यहाँ और डॉक्टर के नोट्स पेज पर दिखेंगे।'),
    ('How was your consultation?', 'आपका परामर्श कैसा रहा?'),
    ('Only the clinic sees your rating. It helps the doctors improve.', 'आपकी रेटिंग सिर्फ़ क्लिनिक देखता है। इससे डॉक्टरों को बेहतर होने में मदद मिलती है।'),
    ('Send rating', 'रेटिंग भेजें'),
    ('Thank you for your rating', 'रेटिंग के लिए धन्यवाद'),
    ('You have already rated this consultation.', 'आप इस परामर्श को पहले ही रेटिंग दे चुके हैं।'),
    ('Your appointment is confirmed', 'आपका अपॉइंटमेंट पक्का है'),
    ('The button turns on at', 'बटन चालू होगा'),
    ('on the day, 10 minutes before your time. We will also remind you.', 'उस दिन, आपके समय से 10 मिनट पहले। हम आपको याद भी दिलाएँगे।'),
    ('Payment receipt', 'भुगतान की रसीद'),
    ('PAID', 'भुगतान हो गया'),
    ('Receipt number', 'रसीद नंबर'),
    ('Date paid', 'भुगतान की तारीख'),
    ('Received from', 'किससे मिला'),
    ('Received by', 'किसने प्राप्त किया'),
    ('(operator of AK Healthcare).', '(AK Healthcare के संचालक)।'),
    ('Paid by', 'भुगतान का तरीका'),
    ('Paid in total', 'कुल भुगतान'),
    ('Amount', 'राशि'),
    ('For', 'किसके लिए'),
    ('Online payment', 'ऑनलाइन भुगतान'),
    ('Confirmed by the clinic', 'क्लिनिक ने पक्का किया'),
    ('This receipt is made by the computer and needs no signature.', 'यह रसीद कंप्यूटर से बनी है, इस पर हस्ताक्षर की ज़रूरत नहीं।'),
    ('Refund and cancellation policy', 'रिफ़ंड और कैंसिलेशन पॉलिसी'),
    ('Print or save as PDF', 'प्रिंट करें या PDF में सेव करें'),
    ('Payments and receipts', 'भुगतान और रसीदें'),
    ('Every payment, with a receipt to download', 'हर भुगतान, डाउनलोड करने लायक रसीद के साथ'),
    ('Every payment, with a receipt to download.', 'हर भुगतान, डाउनलोड करने लायक रसीद के साथ।'),
    ('No payments yet. When you pay for a booking, its receipt appears here.', 'अभी कोई भुगतान नहीं। बुकिंग का भुगतान करने पर उसकी रसीद यहाँ दिखेगी।'),
    ('Questions about a payment?', 'भुगतान के बारे में कोई सवाल?'),
    ('Send the clinic a message with the receipt number', 'रसीद नंबर के साथ क्लिनिक को संदेश भेजें'),
    ("Doctor's notes", 'डॉक्टर के नोट्स'),
    ('Visit notes', 'विज़िट नोट्स'),
    ('Notes and prescriptions from your consultations', 'आपके परामर्शों के नोट्स और पर्चे'),
    ('Notes and prescriptions from your consultations.', 'आपके परामर्शों के नोट्स और पर्चे।'),
    ("No notes yet. After a consultation, your doctor's notes and prescription appear here.", 'अभी कोई नोट्स नहीं। परामर्श के बाद डॉक्टर के नोट्स और पर्चा यहाँ दिखेगा।'),
    ('Written by your doctor after your consultation.', 'परामर्श के बाद आपके डॉक्टर ने लिखा।'),
    ('Open notes and prescription', 'नोट्स और पर्चा खोलें'),
    ('Add these medicines to my reminders', 'ये दवाएँ मेरे रिमाइंडर में जोड़ें'),
    ('Book the follow-up', 'फ़ॉलो-अप बुक करें'),
    ('Follow-up due', 'फ़ॉलो-अप का समय'),
    ('Ask the doctor', 'डॉक्टर से पूछें'),
    ('Change notes', 'नोट्स बदलें'),
    ('Those notes were not found.', 'वे नोट्स नहीं मिले।'),
    ('Complaint', 'तकलीफ़'),
    ('Findings and diagnosis', 'जाँच और निदान'),
    ('Tests to do', 'करवाने वाले टेस्ट'),
    ('Advice', 'सलाह'),
    ('Follow-up date', 'फ़ॉलो-अप की तारीख'),
    ('Medicine', 'दवा'),
    ('Days', 'दिन'),
    ('Food', 'खाना'),
    ('Note', 'नोट'),
    ('Before food', 'खाने से पहले'),
    ('After food', 'खाने के बाद'),
    ('Empty stomach', 'खाली पेट'),
    ('Any time', 'किसी भी समय'),
    ('day', 'दिन'),
    ('days', 'दिन'),
    ('Add another medicine', 'एक और दवा जोड़ें'),
    ('Write visit notes', 'विज़िट नोट्स लिखें'),
    ('Write your notes', 'अपने नोट्स लिखें'),
    ('Visit notes you wrote', 'आपके लिखे विज़िट नोट्स'),
    ('Save and send to the patient', 'सेव करें और मरीज़ को भेजें'),
    ('The patient gets a notification and sees this at once. On the follow-up date they get a reminder to book.', 'मरीज़ को सूचना जाती है और वे इसे तुरंत देखते हैं। फ़ॉलो-अप की तारीख पर उन्हें बुक करने का रिमाइंडर मिलता है।'),
    ('to send the patient your notes and prescription.', 'दबाएँ और मरीज़ को अपने नोट्स और पर्चा भेजें।'),
    ('My family', 'मेरा परिवार'),
    ('Book for your children, parents or partner', 'अपने बच्चों, माता-पिता या जीवनसाथी के लिए बुक करें'),
    ('Book appointments and video calls for your children, parents or partner from your own account.', 'अपने ही अकाउंट से अपने बच्चों, माता-पिता या जीवनसाथी के लिए अपॉइंटमेंट और वीडियो कॉल बुक करें।'),
    ('Only you can see this list. When you book for someone, the doctor sees their name and age.', 'यह सूची सिर्फ़ आप देख सकते हैं। किसी के लिए बुक करने पर डॉक्टर उनका नाम और उम्र देखते हैं।'),
    ('Add a family member', 'परिवार का सदस्य जोड़ें'),
    ('Relation', 'रिश्ता'),
    ('Child', 'बच्चा'),
    ('Husband or wife', 'पति या पत्नी'),
    ('Parent', 'माता या पिता'),
    ('Brother or sister', 'भाई या बहन'),
    ('Grandparent', 'दादा-दादी या नाना-नानी'),
    ('Who is this for?', 'यह किसके लिए है?'),
    ('Booking for your child or parent?', 'अपने बच्चे या माता-पिता के लिए बुक कर रहे हैं?'),
    ('Add them to My family first', 'पहले उन्हें मेरे परिवार में जोड़ें'),
    ('months', 'महीने'),
    ('month', 'महीना'),
    ('Choose', 'चुनें'),
    ('Add', 'जोड़ें'),
    ('Emergency card', 'इमरजेंसी कार्ड'),
    ('Emergency health card', 'इमरजेंसी हेल्थ कार्ड'),
    ('Blood group, allergies and who to call', 'ब्लड ग्रुप, एलर्जी और किसे कॉल करें'),
    ('Show this to a doctor or helper in an emergency.', 'इमरजेंसी में इसे डॉक्टर या मदद करने वाले को दिखाएँ।'),
    ('Keep it with you', 'इसे अपने पास रखें'),
    ("Take a screenshot and keep it as your phone's lock-screen photo.", 'इसका स्क्रीनशॉट लें और फ़ोन की लॉक-स्क्रीन फ़ोटो बना लें।'),
    ('Or print it and keep it in your wallet.', 'या इसे प्रिंट करके अपने बटुए में रखें।'),
    ('Fill in your card', 'अपना कार्ड भरें'),
    ('Some details are missing. Add your blood group, allergies and emergency contact on the Me page so helpers know what to do.', 'कुछ जानकारी नहीं भरी है। Me पेज पर अपना ब्लड ग्रुप, एलर्जी और इमरजेंसी संपर्क जोड़ें ताकि मदद करने वाले जानें कि क्या करना है।'),
    ('Add my details', 'मेरी जानकारी जोड़ें'),
    ('Print', 'प्रिंट करें'),
    ('BMI and healthy weight', 'BMI और सही वज़न'),
    ('Is your weight healthy for your height?', 'क्या आपका वज़न आपकी लंबाई के हिसाब से सही है?'),
    ('Height in cm', 'लंबाई (सेमी)'),
    ('I know my height in feet and inches', 'मुझे अपनी लंबाई फ़ुट और इंच में पता है'),
    ('Feet', 'फ़ुट'),
    ('Inches', 'इंच'),
    ('Weight in kg', 'वज़न (किलो)'),
    ('Also check my waist (optional)', 'मेरी कमर भी जाँचें (वैकल्पिक)'),
    ('Waist in cm', 'कमर (सेमी)'),
    ('Check your BMI', 'अपना BMI जाँचें'),
    ('Your BMI', 'आपका BMI'),
    ('A healthy weight for your height:', 'आपकी लंबाई के लिए सही वज़न:'),
    ('Save my weight as a reading', 'मेरा वज़न रीडिंग के रूप में सेव करें'),
    ('Underweight', 'कम वज़न'),
    ('Healthy', 'सही'),
    ('Overweight', 'ज़्यादा वज़न'),
    ('Obese', 'मोटापा'),
    ('Waist', 'कमर'),
    ('The healthy limit is', 'सही सीमा है'),
    ('Fat around the belly raises the risk of diabetes and heart disease. Ask your doctor at your next visit.', 'पेट के आसपास की चर्बी से डायबिटीज़ और दिल की बीमारी का खतरा बढ़ता है। अगली विज़िट में अपने डॉक्टर से पूछें।'),
    ('Within the healthy limit. Good.', 'सही सीमा के अंदर। अच्छा है।'),
    ('A little above the healthy range for Indian adults. More walking and fewer sweets and fried foods help.', 'भारतीय वयस्कों की सही सीमा से थोड़ा ज़्यादा। ज़्यादा चलना और मिठाई व तली चीज़ें कम खाना मदद करता है।'),
    ('Uses the Indian cut-offs for adults: healthy is 18.5 to 22.9, overweight 23 to 24.9, obese 25 or more.', 'वयस्कों के लिए भारतीय सीमाएँ: सही 18.5 से 22.9, ज़्यादा वज़न 23 से 24.9, मोटापा 25 या उससे ज़्यादा।'),
    ('BMI does not apply to children, pregnant women or very muscular people. It is a guide, not a diagnosis.', 'BMI बच्चों, गर्भवती महिलाओं या बहुत मांसपेशियों वाले लोगों पर लागू नहीं होता। यह एक अनुमान है, बीमारी की पहचान नहीं।'),
    ('Check before your video call', 'वीडियो कॉल से पहले जाँचें'),
    ('Check everything works before your video call. Nothing is recorded or sent.', 'वीडियो कॉल से पहले देख लें कि सब ठीक चल रहा है। कुछ भी रिकॉर्ड या भेजा नहीं जाता।'),
    ('Start the test', 'टेस्ट शुरू करें'),
    ('Stop', 'रोकें'),
    ('Camera', 'कैमरा'),
    ('Microphone', 'माइक्रोफ़ोन'),
    ('For a good call', 'अच्छी कॉल के लिए'),
    ('Sit facing a window or a light, not with the light behind you.', 'खिड़की या रोशनी की तरफ़ मुँह करके बैठें, रोशनी पीछे न हो।'),
    ('Earphones help the doctor hear you clearly.', 'ईयरफ़ोन से डॉक्टर आपको साफ़ सुन पाते हैं।'),
    ('Use Wi-Fi or a strong mobile signal. Close other apps.', 'Wi-Fi या अच्छा मोबाइल सिग्नल इस्तेमाल करें। बाकी ऐप बंद कर दें।'),
    ('Keep your reports and medicine strips near you.', 'अपनी रिपोर्ट और दवा की पत्तियाँ पास रखें।'),
    ('Keep the app open at your booked time. The doctor answers inside the app.', 'बुक किए गए समय पर ऐप खुला रखें। डॉक्टर ऐप के अंदर ही जवाब देते हैं।'),
    ('The browser did not allow the camera or microphone. Tap the lock or camera sign next to the web address, choose Allow, and try again. On iPhone use Safari.', 'ब्राउज़र ने कैमरा या माइक्रोफ़ोन की अनुमति नहीं दी। वेब पते के पास ताले या कैमरे के निशान पर टैप करें, Allow चुनें और फिर कोशिश करें। iPhone पर Safari इस्तेमाल करें।'),
    ('Share AK Healthcare', 'AK Healthcare शेयर करें'),
    ('Send the app to family and friends', 'ऐप परिवार और दोस्तों को भेजें'),
    ('Send the app to family and friends.', 'ऐप परिवार और दोस्तों को भेजें।'),
    ('More ways to share', 'शेयर करने के और तरीके'),
    ('Copy the link', 'लिंक कॉपी करें'),
    ('Check each payment in GPay, then confirm. For a confirmed video call, the patient calls you inside the app at the booked time. After a consultation, tap', 'हर भुगतान GPay में जाँचें, फिर पक्का करें। पक्की वीडियो कॉल के लिए मरीज़ बुक किए गए समय पर ऐप के अंदर आपको कॉल करते हैं। परामर्श के बाद'),
    ('Appointment', 'अपॉइंटमेंट'),
    ('2 days', '2 दिन'),
    ('Anything to tell the clinic? (optional)', 'क्लिनिक को कुछ बताना है? (वैकल्पिक)'),
    ('Past and cancelled', 'पुरानी और रद्द'),
    ('Status', 'स्थिति'),
    ('Video calls', 'वीडियो कॉल'),
    ('Mobile', 'मोबाइल'),
    ('Video call alerts', 'वीडियो कॉल की सूचनाएँ'),
    ('Calls and recordings', 'कॉल और रिकॉर्डिंग'),
    ('Bookings', 'बुकिंग'),
    ('Patient reports', 'मरीज़ों की रिपोर्ट'),
    # doses left, family alerts, report for my doctor, HbA1c, I've arrived, diabetes risk, water, periods, vaccines (2026-12-03)
    ("Doses left", "बची हुई खुराकें"),
    ("(optional)", "(चाहें तो)"),
    ("How many doses you have now. Ticking a dose counts one down, and you get a reminder when about 3 days are left.",
     "अभी आपके पास कितनी खुराकें हैं। खुराक पर टिक करने से एक कम हो जाती है, और लगभग 3 दिन की बचने पर आपको रिमाइंडर आता है।"),
    ("left", "बचीं"),
    ("about", "लगभग"),
    ("Save changes", "बदलाव सहेजें"),
    ("Raised", "बढ़ा हुआ"),
    ("Family alerts", "परिवार को सूचना"),
    ("A family member is told if you miss a dose", "खुराक छूटे तो परिवार के किसी सदस्य को बताया जाता है"),
    ("A family member is told if you miss a dose.", "खुराक छूटे तो परिवार के किसी सदस्य को बताया जाता है।"),
    ("If you miss a medicine dose, a family member gets an alert on their phone.",
     "अगर आपकी दवा की खुराक छूट जाए, तो परिवार के किसी सदस्य के फ़ोन पर सूचना जाती है।"),
    ("Who gets my alerts", "मेरी सूचनाएँ किसे मिलती हैं"),
    ("They see you as", "वे आपको इस नाम से देखते हैं"),
    ("Their email", "उनका ईमेल"),
    ("Your name, as they know you", "आपका नाम, जैसे वे आपको जानते हैं"),
    ("They need AK Healthcare on their phone, signed in with this email, with reminders turned on.",
     "उनके फ़ोन पर AK Healthcare होना चाहिए, इसी ईमेल से साइन इन, और रिमाइंडर चालू।"),
    ("How it works", "यह कैसे काम करता है"),
    ("If a dose is still not ticked an hour after its time, they get an alert with the medicine's name and time.",
     "अगर समय के एक घंटे बाद भी खुराक पर टिक नहीं हुआ, तो उन्हें दवा के नाम और समय के साथ सूचना जाती है।"),
    ("Nothing else is shared: not your readings, reports or other details.", "और कुछ साझा नहीं होता: न आपकी रीडिंग, न रिपोर्ट, न कोई और जानकारी।"),
    ("You can remove them, and they can stop the alerts, at any time.", "आप उन्हें कभी भी हटा सकते हैं, और वे कभी भी सूचनाएँ बंद कर सकते हैं।"),
    ("Up to 3 people.", "ज़्यादा से ज़्यादा 3 लोग।"),
    ("You get alerts for", "आपको इनकी सूचनाएँ मिलती हैं"),
    ("You get an alert if they miss a dose.", "उनकी खुराक छूटे तो आपको सूचना मिलती है।"),
    ("Stop", "बंद करें"),
    ("Added. They will get an alert if you miss a dose.", "जोड़ दिया। आपकी खुराक छूटे तो उन्हें सूचना मिलेगी।"),
    ("Add a family member's email, not your own.", "अपना नहीं, परिवार के सदस्य का ईमेल डालें।"),
    ("That email does not look right.", "यह ईमेल सही नहीं लग रहा।"),
    ("Write your name as they know you.", "अपना नाम लिखें, जैसे वे आपको जानते हैं।"),
    ("This person is already added.", "यह व्यक्ति पहले से जुड़ा है।"),
    ("You can add up to 3 people.", "आप ज़्यादा से ज़्यादा 3 लोग जोड़ सकते हैं।"),
    ("Could not add. Please try again.", "जोड़ नहीं सके। फिर कोशिश करें।"),
    ("Removed", "हटा दिया"),
    ("You will not get these alerts any more", "अब आपको ये सूचनाएँ नहीं मिलेंगी"),
    ("Not found.", "नहीं मिला।"),
    ("Water", "पानी"),
    ("How much water you drink each day.", "आप हर दिन कितना पानी पीते हैं।"),
    ("Count your glasses of water today", "आज के पानी के गिलास गिनें"),
    ("glass", "गिलास"),
    ("goal", "लक्ष्य"),
    ("glasses", "गिलास"),
    ("Start with a glass of water now.", "अभी एक गिलास पानी से शुरू करें।"),
    ("more glasses to reach your goal", "गिलास और, लक्ष्य पूरा करने के लिए"),
    ("more glass to reach your goal", "गिलास और, लक्ष्य पूरा करने के लिए"),
    ("Goal reached. Well done!", "लक्ष्य पूरा हुआ। बहुत बढ़िया!"),
    ("One glass", "एक गिलास"),
    ("Last 7 days", "पिछले 7 दिन"),
    ("Yesterday", "कल"),
    ("A glass is about 250 mL. 8 glasses (2 litres) a day suits most adults; you need more in hot weather or when you sweat a lot. If a doctor has told you to drink less, for example for kidney or heart problems, follow your doctor.",
     "एक गिलास लगभग 250 mL होता है। ज़्यादातर वयस्कों के लिए दिन में 8 गिलास (2 लीटर) ठीक है; गर्मी में या ज़्यादा पसीना आने पर ज़्यादा चाहिए। अगर डॉक्टर ने कम पानी पीने को कहा है, जैसे किडनी या दिल की बीमारी में, तो डॉक्टर की बात मानें।"),
    ("Periods", "पीरियड"),
    ("Track your periods and see when the next one may come. Only you can see this.",
     "अपने पीरियड दर्ज करें और देखें कि अगला कब आ सकता है। इसे सिर्फ़ आप देख सकती हैं।"),
    ("Track your periods and see when the next one may come.", "अपने पीरियड दर्ज करें और देखें कि अगला कब आ सकता है।"),
    ("Track your periods and see the next one", "अपने पीरियड दर्ज करें और अगला देखें"),
    ("Start here", "यहाँ से शुरू करें"),
    ("Save the first day of your last period. After two periods the app learns your own cycle.",
     "अपने पिछले पीरियड का पहला दिन सहेजें। दो पीरियड के बाद ऐप आपका अपना चक्र समझ लेता है।"),
    ("My period started", "मेरा पीरियड शुरू हुआ"),
    ("First day", "पहला दिन"),
    ("It has already ended", "यह ख़त्म हो चुका है"),
    ("Last day", "आख़िरी दिन"),
    ("The dates are a guide from your own history. This is not a method of birth control. See a doctor if your periods are very heavy or painful, or come less than 21 or more than 35 days apart.",
     "ये तारीख़ें आपके अपने रिकॉर्ड से एक अंदाज़ा हैं। यह गर्भनिरोध का तरीका नहीं है। अगर पीरियड बहुत ज़्यादा या दर्द भरे हों, या 21 दिन से कम या 35 दिन से ज़्यादा के अंतर पर आएँ, तो डॉक्टर को दिखाएँ।"),
    ("Period day", "पीरियड का दिन"),
    ("Cycle day", "चक्र का दिन"),
    ("Your period is on.", "आपका पीरियड चल रहा है।"),
    ("Your average cycle:", "आपका औसत चक्र:"),
    ("period", "पीरियड"),
    ("cycle", "चक्र"),
    ("days", "दिन"),
    ("day", "दिन"),
    ("days to go", "दिन बाकी"),
    ("My period ended today", "मेरा पीरियड आज ख़त्म हुआ"),
    ("Past periods", "पिछले पीरियड"),
    ("Next period expected around", "अगला पीरियड लगभग इस दिन"),
    ("Using 28 days until you save two periods.", "दो पीरियड सहेजने तक 28 दिन मानकर चल रहे हैं।"),
    ("day later than expected", "दिन अनुमान से देर"),
    ("days later than expected", "दिन अनुमान से देर"),
    ("Periods often vary by a few days. If it is more than a week late, or you might be pregnant, talk to a doctor.",
     "पीरियड अक्सर कुछ दिन आगे-पीछे होते हैं। अगर एक हफ़्ते से ज़्यादा देर हो, या गर्भ की संभावना हो, तो डॉक्टर से बात करें।"),
    ("That date is already saved.", "यह तारीख़ पहले से सहेजी है।"),
    ("That date is not valid.", "यह तारीख़ सही नहीं है।"),
    ("The last day must be after the first day, and not in the future.", "आख़िरी दिन पहले दिन के बाद का होना चाहिए, और भविष्य का नहीं।"),
    ("Saved", "सहेज लिया"),
    ("Save", "सहेजें"),
    ("Deleted", "हटा दिया"),
    ("Save the last day with the date box instead.", "आख़िरी दिन तारीख़ वाले बॉक्स से सहेजें।"),
    ("Could not save. Please try again.", "सहेज नहीं सके। फिर कोशिश करें।"),
    ("Vaccines", "टीके"),
    ("Vaccines you and your family have had.", "आपके और आपके परिवार के लगे टीके।"),
    ("Vaccines you and your family have had", "आपके और आपके परिवार के लगे टीके"),
    ("A record of vaccines you and your family have had, ready to show a doctor or school.",
     "आपके और आपके परिवार के लगे टीकों का रिकॉर्ड, डॉक्टर या स्कूल को दिखाने के लिए तैयार।"),
    ("Add a vaccine", "टीका जोड़ें"),
    ("Who got it?", "किसे लगा?"),
    ("Vaccine", "टीका"),
    ("Date given", "लगने की तारीख़"),
    ("Note", "नोट"),
    ("Keeping records for your children or parents?", "बच्चों या माता-पिता का रिकॉर्ड रखना है?"),
    ("This is a record of vaccines already given. To know which vaccines are due, ask your doctor.",
     "यह पहले से लगे टीकों का रिकॉर्ड है। कौन से टीके लगने बाकी हैं, यह अपने डॉक्टर से पूछें।"),
    ("Write the vaccine's name.", "टीके का नाम लिखें।"),
    ("You can keep up to 300 records.", "आप ज़्यादा से ज़्यादा 300 रिकॉर्ड रख सकते हैं।"),
    ("Diabetes risk check", "डायबिटीज़ जोखिम जाँच"),
    ("Four questions. Know your risk of type 2 diabetes in a minute.", "चार सवाल। एक मिनट में जानें कि आपको टाइप 2 डायबिटीज़ का कितना जोखिम है।"),
    ("Know your risk of type 2 diabetes in a minute.", "एक मिनट में जानें कि आपको टाइप 2 डायबिटीज़ का कितना जोखिम है।"),
    ("Four questions, one minute", "चार सवाल, एक मिनट"),
    ("Check yourself", "ख़ुद जाँचें"),
    ("Your age", "आपकी उम्र"),
    ("You are", "आप हैं"),
    ("A woman", "महिला"),
    ("A man", "पुरुष"),
    ("Waist in cm", "कमर (सेमी में)"),
    ("(around the belly, at the navel)", "(पेट के चारों ओर, नाभि पर)"),
    ("I know it in inches", "मुझे इंच में पता है"),
    ("Waist in inches", "कमर (इंच में)"),
    ("How active are you?", "आप कितने सक्रिय हैं?"),
    ("Hard exercise most days, or heavy physical work", "ज़्यादातर दिन कड़ी कसरत, या भारी शारीरिक काम"),
    ("Some exercise, or active work such as brisk walking or housework", "थोड़ी कसरत, या तेज़ चलना या घर का काम जैसा सक्रिय काम"),
    ("Light activity only, such as slow walks", "सिर्फ़ हल्की गतिविधि, जैसे धीरे टहलना"),
    ("No exercise, and I sit most of the day", "कोई कसरत नहीं, और दिन का ज़्यादातर समय बैठे रहते हैं"),
    ("Do your parents have diabetes?", "क्या आपके माता-पिता को डायबिटीज़ है?"),
    ("Neither parent has diabetes", "माता-पिता में किसी को नहीं"),
    ("One parent has diabetes", "माता या पिता में से एक को"),
    ("Both parents have diabetes", "दोनों को"),
    ("See my risk", "मेरा जोखिम देखें"),
    ("For adults who do not already have diabetes. Based on the Indian Diabetes Risk Score (Madras Diabetes Research Foundation). Nothing you enter here is saved.",
     "उन वयस्कों के लिए जिन्हें पहले से डायबिटीज़ नहीं है। इंडियन डायबिटीज़ रिस्क स्कोर (मद्रास डायबिटीज़ रिसर्च फ़ाउंडेशन) पर आधारित। यहाँ भरी कोई जानकारी सहेजी नहीं जाती।"),
    ("Your score", "आपका स्कोर"),
    ("High risk", "ज़्यादा जोखिम"),
    ("Moderate risk", "मध्यम जोखिम"),
    ("Low risk", "कम जोखिम"),
    ("Your risk of diabetes is high. Get a sugar test (fasting sugar or HbA1c) soon and see Dr. Anil Kapoor.",
     "आपको डायबिटीज़ का जोखिम ज़्यादा है। जल्द शुगर की जाँच (खाली पेट शुगर या HbA1c) कराएँ और डॉ. अनिल कपूर को दिखाएँ।"),
    ("Your risk is moderate. Walk briskly for 30 minutes most days, keep your waist in check, and get a sugar test once a year.",
     "आपका जोखिम मध्यम है। ज़्यादातर दिन 30 मिनट तेज़ चलें, कमर पर ध्यान रखें, और साल में एक बार शुगर की जाँच कराएँ।"),
    ("Your risk is low. Stay active and check again every year.", "आपका जोखिम कम है। सक्रिय रहें और हर साल फिर जाँचें।"),
    ("Book Dr. Anil Kapoor", "डॉ. अनिल कपूर से अपॉइंटमेंट लें"),
    ("Log a sugar reading", "शुगर की रीडिंग दर्ज करें"),
    ("Under 30 is low, 30 to 50 moderate, 60 or more high. A guide, not a diagnosis.",
     "30 से कम पर जोखिम कम, 30 से 50 पर मध्यम, 60 या ज़्यादा पर ज़्यादा। यह एक अंदाज़ा है, निदान नहीं।"),
    ("Answer every question to see your result.", "नतीजा देखने के लिए हर सवाल का जवाब दें।"),
    ("This check is for adults aged 20 and over.", "यह जाँच 20 साल और उससे ज़्यादा उम्र के वयस्कों के लिए है।"),
    ("Report for my doctor", "मेरे डॉक्टर के लिए रिपोर्ट"),
    ("Your readings and medicines on one page, for any doctor.", "आपकी रीडिंग और दवाएँ एक पेज पर, किसी भी डॉक्टर के लिए।"),
    ("Your readings and medicines on one page", "आपकी रीडिंग और दवाएँ एक पेज पर"),
    ("Your readings and medicines on one page. Print it, or save it as a PDF, and show it to any doctor.",
     "आपकी रीडिंग और दवाएँ एक पेज पर। इसे प्रिंट करें या PDF में सहेजें, और किसी भी डॉक्टर को दिखाएँ।"),
    ("Print or save as PDF", "प्रिंट करें या PDF में सहेजें"),
    ("Health summary", "सेहत का सार"),
    ("Made on", "बनाया गया"),
    ("Readings", "रीडिंग"),
    ("Average", "औसत"),
    ("Lowest – highest", "सबसे कम – सबसे ज़्यादा"),
    ("Latest", "नवीनतम"),
    ("Times", "समय"),
    ("Weight change:", "वज़न में बदलाव:"),
    ("Estimated HbA1c (last 3 months):", "अनुमानित HbA1c (पिछले 3 महीने):"),
    ("readings", "रीडिंग"),
    ("Doses ticked, last 14 days", "टिक की गई खुराकें, पिछले 14 दिन"),
    ("Ticked in the app by the patient. A dose not ticked may still have been taken.",
     "मरीज़ ने ऐप में टिक किया। जिस खुराक पर टिक नहीं है, हो सकता है वह भी ली गई हो।"),
    ("When needed", "ज़रूरत पड़ने पर"),
    ("No medicines on the list.", "सूची में कोई दवा नहीं।"),
    ("No readings saved in this time.", "इस समय में कोई रीडिंग नहीं सहेजी गई।"),
    ("How the patient felt", "मरीज़ कैसा महसूस कर रहे थे"),
    ("Daily check-ins:", "रोज़ की जाँच:"),
    ("average score", "औसत स्कोर"),
    ("Water:", "पानी:"),
    ("glasses a day on average", "गिलास रोज़ औसतन"),
    ("days logged", "दिन दर्ज"),
    ("day logged", "दिन दर्ज"),
    ("reading", "रीडिंग"),
    ("30 days", "30 दिन"),
    ("90 days", "90 दिन"),
    ("Notes from AK Healthcare doctors", "AK Healthcare के डॉक्टरों के नोट्स"),
    ("Consultation", "परामर्श"),
    ("Made by AK Healthcare from readings and ticks the patient entered or a device sent. It is not a diagnosis.",
     "AK Healthcare ने मरीज़ की दर्ज की गई या डिवाइस से आई रीडिंग और टिक से बनाया। यह निदान नहीं है।"),
    ("Estimated HbA1c", "अनुमानित HbA1c"),
    ("HbA1c shows your average sugar over about 3 months. Log at least 14 readings over a week or more, and the app estimates it for you.",
     "HbA1c लगभग 3 महीने की औसत शुगर बताता है। एक हफ़्ते या ज़्यादा में कम से कम 14 रीडिंग दर्ज करें, और ऐप इसका अनुमान लगा देगा।"),
    ("of 14 readings", "/ 14 रीडिंग"),
    ("Average of your last 3 months:", "पिछले 3 महीनों का औसत:"),
    ("Only an estimate from your meter readings. The lab HbA1c test is the real number. Ask Dr. Anil Kapoor what your target is.",
     "यह सिर्फ़ आपके मीटर की रीडिंग से अनुमान है। असली संख्या लैब की HbA1c जाँच से मिलती है। अपना लक्ष्य डॉ. अनिल कपूर से पूछें।"),
    ("Normal range", "सामान्य दायरा"),
    ("Above normal", "सामान्य से ज़्यादा"),
    ("At the clinic?", "क्लिनिक पहुँच गए?"),
    ("Tap when you reach the clinic, so the doctor knows you are here.", "क्लिनिक पहुँचकर दबाएँ, ताकि डॉक्टर को पता चले कि आप आ गए हैं।"),
    ("I have arrived", "मैं पहुँच गया/गई"),
    ("At the clinic ✓", "क्लिनिक पर ✓"),
    ("You told the clinic you arrived at", "आपने क्लिनिक को बताया कि आप इस समय पहुँचे:"),
    ("Please wait to be called.", "कृपया बुलाए जाने तक इंतज़ार करें।"),
    ("At the clinic", "क्लिनिक पर"),
    ("Arrived", "पहुँचे"),
    ("The clinic knows you are here", "क्लिनिक को पता है कि आप आ गए हैं"),
    ("The clinic already knows you are here.", "क्लिनिक को पहले से पता है कि आप आ गए हैं।"),
    ("You can tell the clinic you have arrived on the day of a confirmed clinic visit.",
     "पक्की क्लिनिक विज़िट के दिन ही आप क्लिनिक को बता सकते हैं कि आप पहुँच गए हैं।"),
    ("Booking not found.", "बुकिंग नहीं मिली।"),
    # ---- password checklist and sign-in messages
    ("Your password needs:", "आपके पासवर्ड में ये होना चाहिए:"),
    ("At least 6 characters", "कम से कम 6 अक्षर"),
    ("A number (like 1, 2, 3)", "एक अंक (जैसे 1, 2, 3)"),
    ("A symbol (like @ # $ !)", "एक चिह्न (जैसे @ # $ !)"),
    ("Not an easy or leaked password", "आसान या लीक हुआ पासवर्ड नहीं"),
    ("Please choose a password that meets every line in the list under the password box.",
     "ऐसा पासवर्ड चुनें जो पासवर्ड बॉक्स के नीचे दी गई सूची की हर लाइन पूरी करे।"),
    ("The email or password is not right. Please try again, or tap Forgot password.",
     "ईमेल या पासवर्ड सही नहीं है। फिर कोशिश करें, या 'पासवर्ड भूल गए' पर टैप करें।"),
    ("Please confirm your email first: open the link we sent you (look in spam too), then sign in.",
     "पहले अपना ईमेल पक्का करें: हमारा भेजा लिंक खोलें (स्पैम में भी देखें), फिर साइन इन करें।"),
    ("An account with this email already exists. Please sign in, or tap Forgot password.",
     "इस ईमेल से पहले से अकाउंट बना है। साइन इन करें, या 'पासवर्ड भूल गए' पर टैप करें।"),
    ("Too many tries. Please wait a few minutes and try again.", "बहुत बार कोशिश हुई। कुछ मिनट रुककर फिर कोशिश करें।"),
    ("Please choose a stronger password: see the list under the password box.", "ज़्यादा मज़बूत पासवर्ड चुनें: पासवर्ड बॉक्स के नीचे की सूची देखें।"),
    ("Please check your email address.", "कृपया अपना ईमेल पता जाँचें।"),
    ("This password has appeared in a data leak on another website, so it is not safe. Please choose a different password.",
     "यह पासवर्ड किसी दूसरी वेबसाइट के डेटा लीक में आ चुका है, इसलिए सुरक्षित नहीं है। कृपया कोई दूसरा पासवर्ड चुनें।"),
    ("New password", "नया पासवर्ड"),
    ("Hackers try leaked passwords first. Please choose a different one.", "हैकर पहले लीक हुए पासवर्ड ही आज़माते हैं। कृपया कोई दूसरा चुनें।"),
    # ---- medicine interaction alerts (ak_rx)
    ("Medicines that can affect each other", "दवाएँ जो एक-दूसरे पर असर डाल सकती हैं"),
    ("Keep taking every medicine as your doctor prescribed. Do not stop or change any of them yourself.",
     "हर दवा वैसे ही लेते रहें जैसे डॉक्टर ने लिखी है। कोई भी दवा खुद से बंद न करें, न बदलें।"),
    ("Show this to your doctor or pharmacist. Doctors sometimes give these together on purpose and check you with tests.",
     "यह अपने डॉक्टर या केमिस्ट को दिखाएँ। कभी-कभी डॉक्टर ये दवाएँ सोच-समझकर साथ देते हैं और जाँच से आपको देखते रहते हैं।"),
    ("Serious", "गंभीर"),
    ("Ask about it", "इसके बारे में पूछें"),
    ("Ask your doctor", "अपने डॉक्टर से पूछें"),
    ("This checks common serious pairs only. It does not know every medicine.",
     "यह सिर्फ़ आम गंभीर जोड़ियाँ जाँचता है। यह हर दवा को नहीं जानता।"),
    ("Higher risk of bleeding.", "खून बहने का खतरा बढ़ जाता है।"),
    ("Paracetamol twice: too much paracetamol can harm the liver.", "पैरासिटामोल दो बार: ज़्यादा पैरासिटामोल लिवर को नुकसान पहुँचा सकती है।"),
    ("The same medicine twice: too much of it can harm you.", "एक ही दवा दो बार: ज़्यादा मात्रा नुकसान कर सकती है।"),
    ("Can make blood pressure drop too low.", "ब्लड प्रेशर बहुत कम हो सकता है।"),
    ("Can raise potassium in the blood too much.", "खून में पोटैशियम बहुत बढ़ सकता है।"),
    ("Can harm the kidneys and make the blood pressure medicine work less well.",
     "किडनी को नुकसान हो सकता है और ब्लड प्रेशर की दवा कम असर कर सकती है।"),
    ("Can raise lithium to a harmful level.", "लिथियम नुकसानदेह स्तर तक बढ़ सकता है।"),
    ("Can make methotrexate harmful to the blood.", "मेथोट्रेक्सेट खून के लिए नुकसानदेह हो सकती है।"),
    ("Can cause serious muscle damage.", "मांसपेशियों को गंभीर नुकसान हो सकता है।"),
    ("Can cause serotonin syndrome: shaking, fever, fast heartbeat, confusion.",
     "सेरोटोनिन सिंड्रोम हो सकता है: काँपना, बुखार, तेज़ धड़कन, उलझन।"),
    ("Can make clopidogrel work less well.", "क्लोपिडोग्रेल कम असर कर सकती है।"),
    ("Can raise digoxin to a harmful level.", "डिगॉक्सिन नुकसानदेह स्तर तक बढ़ सकती है।"),
    ("Can raise theophylline to a harmful level.", "थियोफ़िलीन नुकसानदेह स्तर तक बढ़ सकती है।"),
    ("Can cause deep sleepiness and slow breathing.", "बहुत ज़्यादा नींद और धीमी साँस हो सकती है।"),
    ("Can make blood sugar fall too low.", "ब्लड शुगर बहुत कम हो सकती है।"),
    ("Can make azathioprine harmful to the blood.", "एज़ाथायोप्रिन खून के लिए नुकसानदेह हो सकती है।"),
    ("Can raise colchicine to a harmful level.", "कोल्चिसिन नुकसानदेह स्तर तक बढ़ सकती है।"),
    ("Can make blood pressure and heart rate drop a lot.", "ब्लड प्रेशर और धड़कन बहुत कम हो सकती है।"),
    ("Taken at the same time, one can stop the other from working well.",
     "एक ही समय पर लेने से एक दवा दूसरी का असर कम कर सकती है।"),
    ("Can upset the heart's rhythm.", "दिल की धड़कन की लय बिगड़ सकती है।"),
    ("Can make birth control pills fail.", "गर्भनिरोधक गोलियाँ बेअसर हो सकती हैं।"),
    ("Can make the blood thinner work less well.", "खून पतला करने की दवा कम असर कर सकती है।"),
    ("Two painkillers of the same kind: higher risk of stomach bleeding and kidney harm.",
     "एक ही तरह की दो दर्द की दवाएँ: पेट से खून बहने और किडनी को नुकसान का खतरा बढ़ता है।"),
    ("Two medicines for mood or nerves of the same kind: can cause serotonin syndrome.",
     "मूड या नसों की एक ही तरह की दो दवाएँ: सेरोटोनिन सिंड्रोम हो सकता है।"),
    ("Two sleeping or calming medicines: more sleepiness and slow breathing.",
     "नींद या शांत करने की दो दवाएँ: ज़्यादा नींद और धीमी साँस।"),
    ("Two blood thinners: higher risk of bleeding.", "खून पतला करने की दो दवाएँ: खून बहने का खतरा बढ़ता है।"),
    ("Medicine pairs the app checks", "ऐप जिन दवा-जोड़ियों को जाँचता है"),
    ("The interaction alerts patients and doctors see", "दवा-मेल की चेतावनियाँ जो मरीज़ और डॉक्टर देखते हैं"),
    ("This is general health information, not advice for you personally. Do not start, stop or change a medicine because of an article. For your own health, book a consultation. In an emergency, call 112.",
     "यह सेहत की आम जानकारी है, आपके लिए निजी सलाह नहीं। किसी लेख की वजह से कोई दवा शुरू, बंद या बदलें नहीं। अपनी सेहत के लिए कंसल्टेशन बुक करें। इमरजेंसी में 112 पर कॉल करें।"),
    # ---- ABHA
    ("Add my ABHA", "मेरा ABHA जोड़ें"),
    ("ABHA health ID", "ABHA हेल्थ ID"),
    ("Your free national health ID from the Government of India.", "भारत सरकार की आपकी मुफ़्त राष्ट्रीय हेल्थ ID।"),
    ("ABHA · Ayushman Bharat Health Account", "ABHA · आयुष्मान भारत हेल्थ अकाउंट"),
    ("Change my ABHA", "मेरा ABHA बदलें"),
    ("ABHA number (14 digits)", "ABHA नंबर (14 अंक)"),
    ("ABHA address (optional)", "ABHA एड्रेस (ज़रूरी नहीं)"),
    ("Remove my ABHA from the app", "मेरा ABHA ऐप से हटाएँ"),
    ("What is ABHA?", "ABHA क्या है?"),
    ("means Ayushman Bharat Health Account. It is a free 14-digit health ID from the National Health Authority (NHA).",
     "का मतलब है आयुष्मान भारत हेल्थ अकाउंट। यह नेशनल हेल्थ अथॉरिटी (NHA) की मुफ़्त 14 अंकों की हेल्थ ID है।"),
    ("With it, your records from hospitals, labs and clinics can be linked to one ID and shared with a doctor only when you agree.",
     "इससे अस्पताल, लैब और क्लिनिक के आपके रिकॉर्ड एक ID से जुड़ सकते हैं, और डॉक्टर को तभी दिखते हैं जब आप मंज़ूरी दें।"),
    ("It is not insurance and it does not cost anything.", "यह बीमा नहीं है और इसका कोई पैसा नहीं लगता।"),
    ("You can make one with your Aadhaar or driving licence on the official ABHA website or the ABHA app.",
     "आप इसे आधार या ड्राइविंग लाइसेंस से सरकारी ABHA वेबसाइट या ABHA ऐप पर बना सकते हैं।"),
    ("Make my ABHA on the official website", "सरकारी वेबसाइट पर मेरा ABHA बनाएँ"),
    ("AK Healthcare is not yet connected to the national ABDM network, so records are not shared automatically. Show your ABHA number at hospitals and labs, and keep it here with your other details.",
     "AK Healthcare अभी राष्ट्रीय ABDM नेटवर्क से नहीं जुड़ा है, इसलिए रिकॉर्ड अपने-आप शेयर नहीं होते। अस्पताल और लैब में अपना ABHA नंबर दिखाएँ, और इसे यहाँ अपनी बाकी जानकारी के साथ रखें।"),
    ("Your national health ID, kept ready", "आपकी राष्ट्रीय हेल्थ ID, हमेशा तैयार"),
    # ---- insurance
    ("My insurance", "मेरा बीमा"),
    ("Keep your policy details ready for the hospital. AK Healthcare does not sell insurance.",
     "अस्पताल के लिए अपनी पॉलिसी की जानकारी तैयार रखें। AK Healthcare बीमा नहीं बेचता।"),
    ("Health insurance", "स्वास्थ्य बीमा"),
    ("Active", "चालू"),
    ("Ended", "खत्म"),
    ("Policy number", "पॉलिसी नंबर"),
    ("Member ID", "मेंबर ID"),
    ("TPA (claims helper)", "TPA (क्लेम में मदद करने वाले)"),
    ("Helpline", "हेल्पलाइन"),
    ("Covers", "किसे कवर करती है"),
    ("Sum insured", "बीमा राशि"),
    ("Valid until", "कब तक मान्य"),
    ("Add a policy", "पॉलिसी जोड़ें"),
    ("Private policy", "निजी पॉलिसी"),
    ("From my employer", "मेरी कंपनी से"),
    ("Government scheme (Ayushman Bharat PM-JAY, CGHS, ESIC, state)", "सरकारी योजना (आयुष्मान भारत PM-JAY, CGHS, ESIC, राज्य)"),
    ("Insurance company or scheme", "बीमा कंपनी या योजना"),
    ("Member ID (optional)", "मेंबर ID (ज़रूरी नहीं)"),
    ("TPA (optional)", "TPA (ज़रूरी नहीं)"),
    ("Helpline (optional)", "हेल्पलाइन (ज़रूरी नहीं)"),
    ("Who it covers (optional)", "किसे कवर करती है (ज़रूरी नहीं)"),
    ("Sum insured in ₹ (optional)", "बीमा राशि ₹ में (ज़रूरी नहीं)"),
    ("Valid until (optional)", "कब तक मान्य (ज़रूरी नहीं)"),
    ("Save policy", "पॉलिसी सेव करें"),
    ("Claim papers", "क्लेम के कागज़"),
    ("Many policies pay back doctor fees (OPD cover). Make one page with your paid consultations, receipt numbers and the doctor's notes, ready to print or attach.",
     "कई पॉलिसी डॉक्टर की फ़ीस वापस देती हैं (OPD कवर)। अपनी भुगतान की गई कंसल्टेशन, रसीद नंबर और डॉक्टर के नोट्स का एक पेज बनाएँ, प्रिंट करने या लगाने के लिए तैयार।"),
    ("Make claim papers", "क्लेम के कागज़ बनाएँ"),
    ("Type the insurance company and the policy number.", "बीमा कंपनी और पॉलिसी नंबर लिखें।"),
    ("Policy details and claim papers", "पॉलिसी की जानकारी और क्लेम के कागज़"),
    ("From", "से"),
    ("To", "तक"),
    ("Show", "दिखाएँ"),
    ("Insurance", "बीमा"),
    ("Period", "अवधि"),
    ("Total paid", "कुल भुगतान"),
    ("Fees received by", "फ़ीस पाने वाले"),
    ("What insurers usually ask for", "बीमा कंपनियाँ आम तौर पर क्या माँगती हैं"),
    ("Their own claim form (on the insurer's website or app).", "उनका अपना क्लेम फ़ॉर्म (बीमा कंपनी की वेबसाइट या ऐप पर)।"),
    ("The receipt for each consultation.", "हर कंसल्टेशन की रसीद।"),
    ("The doctor's prescription.", "डॉक्टर का पर्चा।"),
    ("Test reports, if you had tests.", "जाँच की रिपोर्ट, अगर जाँच हुई हो।"),
    ("Open each receipt and prescription above to print it too. Check your policy for what it covers.",
     "ऊपर हर रसीद और पर्चा खोलकर उसे भी प्रिंट करें। आपकी पॉलिसी क्या कवर करती है, यह पॉलिसी में देखें।"),
    # ---- articles
    ("Health articles", "हेल्थ लेख"),
    ("Written by our doctors, in simple words.", "हमारे डॉक्टरों के लिखे हुए, आसान शब्दों में।"),
    ("Written by our doctors, in simple words", "हमारे डॉक्टरों के लिखे हुए, आसान शब्दों में"),
    ("Write and publish articles for your patients", "अपने मरीज़ों के लिए लेख लिखें और प्रकाशित करें"),
    ("Our doctors have not published any articles yet. Please check again soon.", "हमारे डॉक्टरों ने अभी कोई लेख प्रकाशित नहीं किया है। जल्द फिर देखें।"),
    ("Write for your patients", "अपने मरीज़ों के लिए लिखें"),
    ("Short, clear articles help patients between visits. Start from a blank page or an AI first draft that you check and edit.",
     "छोटे, साफ़ लेख विज़िट के बीच मरीज़ों की मदद करते हैं। खाली पेज से शुरू करें या AI के पहले ड्राफ़्ट से, जिसे आप जाँचकर बदलें।"),
    ("Write an article", "लेख लिखें"),
    ("Your drafts", "आपके ड्राफ़्ट"),
    ("Draft", "ड्राफ़्ट"),
    ("Published", "प्रकाशित"),
    ("Edit", "बदलें"),
    ("Draft: only the clinic's doctors can see it", "ड्राफ़्ट: सिर्फ़ क्लिनिक के डॉक्टर इसे देख सकते हैं"),
    ("Share on WhatsApp", "WhatsApp पर शेयर करें"),
    ("Have a question about your own health?", "अपनी सेहत के बारे में कोई सवाल है?"),
    ("More articles", "और लेख"),
    ("Edit article", "लेख बदलें"),
    ("Delete this article", "यह लेख हटाएँ"),
    ("Write for your patients. You publish it under your name.", "अपने मरीज़ों के लिए लिखें। यह आपके नाम से प्रकाशित होगा।"),
    ("Start from an AI first draft", "AI के पहले ड्राफ़्ट से शुरू करें"),
    ("Type a topic. The AI writes a simple first draft without medicine names or doses. You must read it, correct it and add your own advice before you publish it under your name.",
     "विषय लिखें। AI दवाओं के नाम या खुराक के बिना एक आसान पहला ड्राफ़्ट लिखेगा। अपने नाम से प्रकाशित करने से पहले आपको इसे पढ़ना, सुधारना और अपनी सलाह जोड़नी होगी।"),
    ("Topic", "विषय"),
    ("Area", "क्षेत्र"),
    ("Heart and blood pressure", "दिल और ब्लड प्रेशर"),
    ("Diabetes", "डायबिटीज़"),
    ("Teeth and mouth", "दाँत और मुँह"),
    ("Children", "बच्चे"),
    ("Women's health", "महिलाओं की सेहत"),
    ("Mind and sleep", "मन और नींद"),
    ("Food and exercise", "खाना और व्यायाम"),
    ("Seasonal illness", "मौसमी बीमारी"),
    ("Older people", "बुज़ुर्ग"),
    ("General health", "सामान्य सेहत"),
    ("Write a first draft", "पहला ड्राफ़्ट लिखें"),
    ("Your article", "आपका लेख"),
    ("One-line summary", "एक लाइन का सार"),
    ("Article", "लेख"),
    ("Tips: leave an empty line between paragraphs. Start a line with ## for a heading and with - for a list.",
     "सुझाव: पैराग्राफ़ के बीच एक खाली लाइन छोड़ें। हेडिंग के लिए लाइन ## से और सूची के लिए - से शुरू करें।"),
    ("Publish", "प्रकाशित करें"),
    ("Save as draft", "ड्राफ़्ट के रूप में सेव करें"),
    ("AI first draft.", "AI का पहला ड्राफ़्ट।"),
    ("Read every line and change anything that is not right before you publish.", "प्रकाशित करने से पहले हर लाइन पढ़ें और जो ठीक न हो उसे बदलें।"),
    # ---- mood and stress check
    ("Mood and stress check", "मूड और तनाव जाँच"),
    ("Private questions doctors use, 2 minutes", "डॉक्टरों के निजी सवाल, 2 मिनट"),
    ("A few questions doctors use. Private, and takes 2 minutes.", "डॉक्टरों के इस्तेमाल किए कुछ सवाल। निजी, और 2 मिनट लगते हैं।"),
    ("Low mood check", "उदासी की जाँच"),
    ("Worry and stress check", "चिंता और तनाव की जाँच"),
    ("Low mood check · PHQ-9", "उदासी की जाँच · PHQ-9"),
    ("Worry and stress check · GAD-7", "चिंता और तनाव की जाँच · GAD-7"),
    ("Over the last 2 weeks, how often have you been bothered by these?", "पिछले 2 हफ़्तों में, इनसे आपको कितनी बार परेशानी हुई?"),
    ("Not at all", "बिल्कुल नहीं"),
    ("Several days", "कई दिन"),
    ("More than half the days", "आधे से ज़्यादा दिन"),
    ("Nearly every day", "लगभग हर दिन"),
    ("Little interest or pleasure in doing things", "कामों में कम रुचि या मज़ा न आना"),
    ("Feeling down, depressed or hopeless", "उदास, मायूस या नाउम्मीद महसूस करना"),
    ("Trouble falling or staying asleep, or sleeping too much", "नींद आने या टिकने में परेशानी, या बहुत ज़्यादा सोना"),
    ("Feeling tired or having little energy", "थकान या कम ताकत महसूस करना"),
    ("Poor appetite or overeating", "भूख कम लगना या ज़रूरत से ज़्यादा खाना"),
    ("Feeling bad about yourself, or that you are a failure or have let yourself or your family down",
     "खुद के बारे में बुरा लगना, या लगना कि आप नाकाम हैं या आपने खुद को या परिवार को निराश किया है"),
    ("Trouble concentrating on things, such as reading the newspaper or watching television",
     "किसी चीज़ पर ध्यान लगाने में परेशानी, जैसे अख़बार पढ़ना या टीवी देखना"),
    ("Moving or speaking so slowly that other people could have noticed, or being so fidgety or restless that you have been moving around a lot more than usual",
     "इतना धीरे चलना या बोलना कि दूसरों ने ध्यान दिया हो, या इतनी बेचैनी कि आप आम से बहुत ज़्यादा इधर-उधर घूमते रहे हों"),
    ("Thoughts that you would be better off dead, or of hurting yourself in some way",
     "ऐसे विचार कि मर जाना बेहतर होगा, या किसी तरह खुद को चोट पहुँचाने के विचार"),
    ("Feeling nervous, anxious or on edge", "घबराहट, चिंता या बेचैनी महसूस करना"),
    ("Not being able to stop or control worrying", "चिंता को रोक या काबू न कर पाना"),
    ("Worrying too much about different things", "अलग-अलग बातों की बहुत ज़्यादा चिंता करना"),
    ("Trouble relaxing", "आराम न कर पाना"),
    ("Being so restless that it is hard to sit still", "इतनी बेचैनी कि शांत बैठना मुश्किल हो"),
    ("Becoming easily annoyed or irritable", "जल्दी नाराज़ या चिढ़चिढ़ा हो जाना"),
    ("Feeling afraid, as if something awful might happen", "डर लगना, जैसे कुछ बहुत बुरा होने वाला हो"),
    ("Save my result in my history (only I can see it)", "मेरा नतीजा मेरे इतिहास में सेव करें (सिर्फ़ मैं देख सकता/सकती हूँ)"),
    ("See my result", "मेरा नतीजा देखें"),
    ("My earlier results", "मेरे पिछले नतीजे"),
    ("Need to talk to someone now?", "अभी किसी से बात करनी है?"),
    ("Tele-MANAS is free, open 24 hours, in your language:", "Tele-MANAS मुफ़्त है, 24 घंटे खुला है, आपकी भाषा में:"),
    ("In an emergency, call", "इमरजेंसी में कॉल करें"),
    ("Your result", "आपका नतीजा"),
    ("Very few signs", "बहुत कम लक्षण"),
    ("Mild", "हल्का"),
    ("Moderate", "मध्यम"),
    ("Moderately severe", "काफ़ी गंभीर"),
    ("Severe", "गंभीर"),
    ("Your answers do not show many signs right now. Keep doing what helps you: sleep, movement, time with people you like.",
     "आपके जवाबों में अभी ज़्यादा लक्षण नहीं दिखते। जो आपकी मदद करता है वह करते रहें: नींद, चलना-फिरना, पसंद के लोगों के साथ समय।"),
    ("Some signs. Talk to someone you trust, keep a regular routine, and do this check again in two weeks. If it does not get better, or it gets in the way of your day, see your doctor.",
     "कुछ लक्षण हैं। किसी भरोसेमंद व्यक्ति से बात करें, रोज़ का एक नियम रखें, और दो हफ़्ते बाद यह जाँच फिर करें। अगर ठीक न हो, या रोज़ के कामों में रुकावट बने, तो डॉक्टर को दिखाएँ।"),
    ("These feelings are common and they can be treated. Please talk to your doctor soon. A doctor can talk it through with you and decide what help is right for you.",
     "ऐसी भावनाएँ आम हैं और इनका इलाज हो सकता है। कृपया जल्द अपने डॉक्टर से बात करें। डॉक्टर आपसे बात करके तय कर सकते हैं कि आपके लिए कौन-सी मदद सही है।"),
    ("Please see a doctor soon, within a few days. These feelings can be treated and you do not have to manage them alone.",
     "कृपया कुछ ही दिनों में डॉक्टर को दिखाएँ। इन भावनाओं का इलाज हो सकता है और आपको इन्हें अकेले नहीं सँभालना है।"),
    ("Do the worry and stress check", "चिंता और तनाव की जाँच करें"),
    ("Do the low mood check", "उदासी की जाँच करें"),
    ("Feeling very low? Tele-MANAS is free and open 24 hours:", "बहुत उदास महसूस कर रहे हैं? Tele-MANAS मुफ़्त है और 24 घंटे खुला है:"),
    ("This is a screening check, not a diagnosis. Only a doctor can diagnose depression or anxiety.",
     "यह सिर्फ़ शुरुआती जाँच है, निदान नहीं। डिप्रेशन या एंग्ज़ायटी का निदान सिर्फ़ डॉक्टर कर सकते हैं।"),
    ("Please talk to someone today", "कृपया आज ही किसी से बात करें"),
    ("You said you have had thoughts of being better off dead or of hurting yourself. You are not alone, and help works.",
     "आपने बताया कि आपको मर जाने या खुद को चोट पहुँचाने के विचार आए हैं। आप अकेले नहीं हैं, और मदद से फ़र्क पड़ता है।"),
    ("is free, open 24 hours, and you can talk in your own language.", "मुफ़्त है, 24 घंटे खुला है, और आप अपनी भाषा में बात कर सकते हैं।"),
    ("Call Tele-MANAS 14416", "Tele-MANAS 14416 पर कॉल करें"),
    ("Or call", "या कॉल करें"),
    ("If you might act on these thoughts now, call", "अगर आपको लगता है कि आप अभी इन विचारों पर कुछ कर बैठेंगे, तो कॉल करें"),
    ("or go to the nearest hospital. Tell someone you trust.", "या सबसे पास के अस्पताल जाएँ। किसी भरोसेमंद व्यक्ति को बताएँ।"),
    # ---- food log
    ("Food log", "खाने की डायरी"),
    ("Write what you eat each day", "रोज़ क्या खाया, लिखें"),
    ("Write what you eat. It helps you and your doctor see your habits.", "आप क्या खाते हैं, लिखें। इससे आप और आपके डॉक्टर आपकी आदतें देख पाते हैं।"),
    ("Add what you ate", "आपने क्या खाया, जोड़ें"),
    ("Meal", "भोजन"),
    ("Breakfast", "नाश्ता"),
    ("Lunch", "दोपहर का खाना"),
    ("Dinner", "रात का खाना"),
    ("Snack", "हल्का-फुल्का"),
    ("Day", "दिन"),
    ("What you ate", "आपने क्या खाया"),
    ("Not written yet:", "अभी नहीं लिखा:"),
    ("Nothing written yet today.", "आज अभी कुछ नहीं लिखा।"),
    ("Earlier days", "पिछले दिन"),
    ("A simple healthy plate", "एक आसान सेहतमंद थाली"),
    ("Half the plate: vegetables and some fruit.", "आधी थाली: सब्ज़ियाँ और थोड़े फल।"),
    ("A quarter: dal, beans, eggs, fish, chicken or paneer.", "एक चौथाई: दाल, राजमा-चना, अंडे, मछली, चिकन या पनीर।"),
    ("A quarter: roti, rice or millets, better if whole grain.", "एक चौथाई: रोटी, चावल या मोटा अनाज, साबुत अनाज हो तो बेहतर।"),
    ("Less sugar, salt, fried food and sweet drinks.", "कम चीनी, नमक, तला खाना और मीठे पेय।"),
    ("If you have diabetes, kidney or heart disease, or are pregnant, ask your doctor what is right for you.",
     "अगर आपको डायबिटीज़, किडनी या दिल की बीमारी है, या आप गर्भवती हैं, तो डॉक्टर से पूछें कि आपके लिए क्या सही है।"),
    # ---- front page (ak_front.landing3)
    ("Your clinic, online", "आपका क्लिनिक, ऑनलाइन"),
    ("Your doctor and dentist,", "आपके डॉक्टर और दाँतों के डॉक्टर,"),
    ("in your phone", "आपके फ़ोन में"),
    ("See Dr. Anil Kapoor or Dr. Siddharth Kapoor by video call or at the clinic. Keep your medicines, readings and reports safe in one place.",
     "डॉ. अनिल कपूर या डॉ. सिद्धार्थ कपूर से वीडियो कॉल पर या क्लिनिक में मिलें। अपनी दवाइयाँ, रीडिंग और रिपोर्ट एक ही जगह सुरक्षित रखें।"),
    ("Create free account", "मुफ़्त अकाउंट बनाएँ"),
    ("Dr. Anil Kapoor · Dr. Siddharth Kapoor", "डॉ. अनिल कपूर · डॉ. सिद्धार्थ कपूर"),
    ("Video calls and clinic visits", "वीडियो कॉल और क्लिनिक विज़िट"),
    ("Hindi and English", "हिंदी और अंग्रेज़ी"),
    ("Meet your doctors", "अपने डॉक्टरों से मिलें"),
    ("See profile", "प्रोफ़ाइल देखें"),
    ("See a doctor in 3 steps", "3 आसान कदमों में डॉक्टर से मिलें"),
    ("Choose a doctor and a time", "डॉक्टर और समय चुनें"),
    ("A video call from home, or a visit to the clinic.", "घर से वीडियो कॉल, या क्लिनिक जाकर।"),
    ("Pay", "भुगतान करें"),
    ("Pay online", "ऑनलाइन भुगतान करें"),
    ("UPI, card or net banking. Your booking is confirmed at once.", "UPI, कार्ड या नेट बैंकिंग से। आपकी बुकिंग तुरंत पक्की हो जाती है।"),
    ("Pay by UPI. The clinic confirms your booking.", "UPI से भुगतान करें। क्लिनिक आपकी बुकिंग पक्की करता है।"),
    ("Meet your doctor", "अपने डॉक्टर से मिलें"),
    ("Then read your prescription in the app and chat with your doctor for 7 days.",
     "फिर ऐप में अपना पर्चा पढ़ें और 7 दिन तक अपने डॉक्टर से चैट करें।"),
    ("One app for your health", "आपकी सेहत के लिए एक ऐप"),
    ("Everything in one place", "सब कुछ एक ही जगह"),
    ("On your phone at each dose time, even when the app is closed.", "हर खुराक के समय आपके फ़ोन पर, ऐप बंद होने पर भी।"),
    ("Blood pressure, sugar, weight and more, with simple charts.", "बीपी, शुगर, वज़न और भी बहुत कुछ, आसान चार्ट के साथ।"),
    ("Message your doctor after your visit, by text or voice.", "विज़िट के बाद अपने डॉक्टर को लिखकर या बोलकर संदेश भेजें।"),
    ("Prescriptions and reports", "पर्चे और रिपोर्ट"),
    ("Your doctor's notes and your test reports in one place.", "डॉक्टर के नोट्स और आपकी जाँच रिपोर्ट एक ही जगह।"),
    ("AI answers in simple words, and a doctor can check them.", "AI आसान शब्दों में जवाब देता है, और डॉक्टर उसे जाँच सकते हैं।"),
    ("Blood group, allergies and medicines, ready for a hospital.", "ब्लड ग्रुप, एलर्जी और दवाइयाँ, अस्पताल के लिए तैयार।"),
    ("Start in one minute", "एक मिनट में शुरू करें"),
    ("Free to join. You pay only when you book a doctor.", "जुड़ना मुफ़्त है। पैसे तभी लगते हैं जब आप डॉक्टर बुक करते हैं।"),
    ("AI answers can be wrong and are not a diagnosis. Only your doctor decides your medicines.",
     "AI के जवाब गलत हो सकते हैं और ये जाँच (डायग्नोसिस) नहीं हैं। आपकी दवाइयाँ सिर्फ़ आपके डॉक्टर तय करते हैं।"),
    ("Health articles", "सेहत के लेख"),
    ("From our doctors", "हमारे डॉक्टरों की ओर से"),
    ("All articles →", "सभी लेख →"),
    # ---- "What do you need help with?" on /doctor (ak_front.problem_card)
    ("What do you need help with?", "आपको किस चीज़ में मदद चाहिए?"),
    ("Tap one and we show you the right doctor.", "एक चुनें, हम आपको सही डॉक्टर दिखाएँगे।"),
    ("Fever, cough or cold", "बुखार, खाँसी या ज़ुकाम"),
    ("BP, sugar or thyroid", "बीपी, शुगर या थायरॉइड"),
    ("My child is unwell", "मेरा बच्चा बीमार है"),
    ("Stomach, skin or pain", "पेट, त्वचा या दर्द"),
    ("Stress, sleep or mood", "तनाव, नींद या मन"),
    ("Tooth pain or teeth", "दाँत दर्द या दाँत"),
    ("Chest pain, breathing trouble or fainting: call 112", "सीने में दर्द, साँस में तकलीफ़ या बेहोशी: 112 पर कॉल करें"),
    ("this doctor can help you.", "ये डॉक्टर आपकी मदद कर सकते हैं।"),
    ("If it is very bad or sudden, call 112.", "अगर बहुत ज़्यादा या अचानक हो, तो 112 पर कॉल करें।"),
    ("Or first do the private mood and stress check", "या पहले मन और तनाव की निजी जाँच करें"),
)
HI = json.dumps({_hash(en): hi for en, hi in HI_PAIRS}, ensure_ascii=False, separators=(",", ":"))
