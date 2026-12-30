"""The public front page (signed out) and the "What do you need help with?" chooser on the /doctor hub.

Design compared on 2026-12-06 with clinic templates (Curely, MediPro, VitalCare), Cleveland Clinic, MedlinePlus, Practo
and 1mg: lead with the doctors and one clear Book button, a 3-step "how it works", small section labels, plain words,
red and white. Doctor stars are the real average of patients' ratings (ak_doctors.stars_html, from the first rating;
owner 2026-12-14); no written reviews or testimonials, and nothing may be invented.
"""
from flask import request

import ak_app as A
import ak_doctors as D
import ak_home as H

def _ico(d, cls="fr-i"):
    return (f'<span class="{cls}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{d}"/></svg></span>')


FRONT_CSS = """
.fr{display:flex;flex-direction:column;gap:30px}
.fr-eye{display:inline-flex;align-items:center;gap:7px;align-self:flex-start;font-size:12px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#6E1534;background:#fff;border:1px solid #F0D9E0;border-radius:99px;padding:5px 12px}
.fr-eye::before{content:"";width:7px;height:7px;border-radius:50%;background:#8E1C42}
.fr-hero{display:flex;flex-direction:column;gap:12px;background:radial-gradient(120% 120% at 100% 0%,#F4D6E0 0,transparent 55%),linear-gradient(160deg,#fff 0%,#FBEEF2 100%);border:1px solid var(--line);border-radius:28px;padding:24px 20px;box-shadow:var(--shadow)}
.fr-hero h1{font-size:clamp(32px,9vw,50px);line-height:1.04;letter-spacing:-.03em}.fr-hero h1 em{font-style:normal;color:#8E1C42}
.fr-hero .lead{font-size:17.5px;line-height:1.5;color:#4B3A41}
.fr-cta{display:grid;grid-template-columns:1fr 1fr;gap:10px}.fr-cta .btn{min-height:54px;font-size:16.5px;border-radius:14px}
.fr-ticks{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:14px;font-weight:700;color:#6C5960}
.fr-ticks span::before{content:"✓ ";color:#8E1C42;font-weight:900}
.fr-docs{display:flex;align-items:center;gap:10px;background:#fff;border:1px solid var(--line);border-radius:16px;padding:10px 12px}
.fr-docs .stack{display:flex}.fr-docs .stack .dav{width:42px;height:42px;font-size:14px;border:3px solid #fff}.fr-docs .stack .dav+.dav{margin-left:-12px}
.fr-docs b{display:block;font-size:15px}.fr-docs small{color:var(--muted);font-size:13px}
.fr-sec{display:flex;flex-direction:column;gap:12px}.fr-sec>h2{font-size:clamp(24px,6.4vw,32px);line-height:1.15}
.fr-sec>.sub{color:var(--muted);margin-top:-6px}
.fr-doc{display:flex;flex-direction:column;gap:12px;background:#fff;border:1px solid var(--line);border-radius:22px;padding:18px;box-shadow:var(--shadow)}
.fr-doc .top{display:flex;align-items:center;gap:14px}.fr-doc .dav{width:64px;height:64px;font-size:22px}
.fr-doc .top b{font-size:19px;display:block}.fr-doc .top small{color:var(--muted);font-size:14px}
.fr-fees{display:flex;flex-direction:column;gap:6px}
.fr-fee{display:flex;justify-content:space-between;align-items:center;gap:10px;background:#FFF9F5;border:1px solid var(--line);border-radius:12px;padding:10px 12px;font-weight:700}
.fr-fee span{color:#4B3A41}.fr-fee b{color:#6E1534}
.fr-doc .row .btn{flex:1}
.fr-steps{list-style:none;margin:0;padding:0;display:grid;gap:10px;counter-reset:s}
.fr-steps li{counter-increment:s;display:flex;gap:14px;align-items:flex-start;background:#fff;border:1px solid var(--line);border-radius:18px;padding:14px}
.fr-steps li::before{content:counter(s);flex:none;width:36px;height:36px;border-radius:50%;background:linear-gradient(145deg,#A42652,#6E1534);color:#fff;font-weight:900;display:grid;place-items:center;font-size:17px}
.fr-steps b{display:block;font-size:16.5px}.fr-steps small{color:var(--muted);font-size:14px;line-height:1.4}
.fr-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.fr-t{display:flex;flex-direction:column;gap:6px;background:#fff;border:1px solid var(--line);border-radius:18px;padding:14px;min-height:128px}
.fr-t b{font-size:15.5px;line-height:1.25}.fr-t small{color:var(--muted);font-size:13.5px;line-height:1.35}
.fr-i{width:42px;height:42px;border-radius:13px;background:#FBEEF2;color:#8E1C42;display:grid;place-items:center;flex:none}.fr-i svg{width:23px;height:23px}
.fr-arts{display:grid;gap:10px}
.fr-end{background:linear-gradient(145deg,#8E1C42 0%,#6E1534 100%);color:#fff;border-radius:26px;padding:26px 20px;text-align:center;display:flex;flex-direction:column;gap:10px;align-items:center}
.fr-end h2{color:#fff}.fr-end .btn{background:#fff;color:#6E1534;box-shadow:none;min-height:52px;font-size:16.5px}.fr-end .btn.ghost{background:transparent;color:#fff;border:1px solid rgba(255,255,255,.75)}
.fr-sos{border:1.5px solid #B42318;border-radius:16px;padding:12px 16px;display:flex;justify-content:space-between;align-items:center;gap:12px;background:#fff}
@media (min-width:760px){.fr-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.fr-two{display:grid;grid-template-columns:1fr 1fr;gap:12px}.fr-steps{grid-template-columns:repeat(3,minmax(0,1fr))}.fr-steps li{flex-direction:column}.fr-cta{max-width:440px}}
"""


def _doc_card(key):
    name, role, _, _ = D.DOCS[key]
    facts = D.facts_line(key)
    fees = "".join(f'<div class="fr-fee"><span>{lab}</span><b>{A.rupees(fee)}</b></div>' for lab, fee, _h in D.book_opts(key))
    return (f'<div class="fr-doc"><div class="top">{D.avatar(key)}<div><b>{name}</b><small><span>{role}</span>'
            + (f" · {facts}" if facts else "") + "</small>" + D.stars_html(key) + "</div></div>"
            f'<div class="fr-fees">{fees}</div>'
            f'<div class="row"><a class="btn" href="/login?mode=up">Book</a><a class="btn ghost" href="/doctors/{key}">See profile</a></div></div>')


def _latest_articles():
    try:
        import ak_plus
        return ak_plus.art_get(status="eq.published", order="published_at.desc", limit="3",
                               select="id,title,summary,topic,doctor,status,published_at,updated_at")
    except Exception:
        return []


# What the app does, grouped like the app itself (owner 2026-12-08: "at the home page add what features our app has, how
# our app works, what our app does"). Every line is a real feature; nothing is promised that the app does not do.
FEATURES = (
    (H.I_VIDEO, "See a doctor", "Your own clinic doctors, by video or in person.", (
        "Video call from home, inside the app",
        "Book a visit at the clinic",
        "Your prescription and the doctor's notes in the app",
        "Chat with your doctor for 7 days after the visit, by text or voice",
        "Reminders before every appointment",
        "Steps for care at home after a treatment",
    ), ("/aftercare", "See the after-care steps")),
    (H.I_PILL, "Medicines", "The right dose at the right time.", (
        "A reminder at every dose time, even when the app is closed",
        "Mark a dose taken right from the reminder",
        "See how many doses are left before they run out",
        "A family member can be told if a dose is missed",
        "A check for medicines that may not go well together",
    ), None),
    (H.I_PULSE, "Track your health", "Simple charts that show how you are doing.", (
        "Blood pressure, sugar, oxygen, pulse, temperature and weight",
        "Sugar diary with your estimated HbA1c",
        "Water, food, sleep and walking",
        "Periods, a mood and stress check, and calm breathing",
        "A clear alert when a reading needs attention",
    ), None),
    (H.I_DOC, "Your health records", "Everything in one safe place.", (
        "Test reports, shared with your doctor only if you want",
        "A printable report for your doctor",
        "Emergency card with blood group, allergies and medicines",
        "Vaccines, insurance papers and your ABHA number",
        "Add family members and book visits for them",
        "Download all your data at any time",
    ), None),
    (H.I_HELP, "Ask AI", "Health questions answered in simple words.", (
        "Answers in Hindi, English or your own language, any time",
        "A real doctor can check any AI answer, free",
        "Smart health check and tap where it hurts",
        "Teeth photo check, sent to the dentist if you want",
        "The AI never tells you to take or stop a medicine: only your doctor decides",
    ), None),
    (H.I_GLOBE, "Patients outside India", "From Nepal, the Gulf, Europe, America or anywhere.", (
        "International video call with Dr. Anil Kapoor or Dr. Siddharth Kapoor",
        "Every booking time also shown on your own clock",
        "Your country's emergency number",
        "Ask the AI in your own language",
        "Medicine reminders on your own clock",
    ), ("/abroad", "Read more for patients abroad")),
    (H.I_SHIELD, "Safe and simple", "Made to be easy for everyone in the family.", (
        "Your records are private. Doctors see your reports only if you share them",
        "No ads and no tracking",
        "Hindi and English, and bigger text if you want",
        "Install it on your phone like any other app",
        "Works on phones, tablets and computers",
    ), ("/install", "How to install the app")),
)


def features_html():
    cards = ""
    for icon, title, sub, items, link in FEATURES:
        lis = "".join(f"<li>{t}</li>" for t in items)
        more = f'<a class="link" href="{link[0]}"><span>{link[1]}</span> →</a>' if link else ""
        cards += (f'<div class="fr-g"><div class="fr-gh">{_ico(icon)}<div><h3>{title}</h3><small>{sub}</small></div></div>'
                  f'<ul class="fr-ok">{lis}</ul>{more}</div>')
    return f'<div class="fr-feat">{cards}</div>'


def landing3():
    trust = "<small>Video calls and clinic visits</small>"
    arts = _latest_articles()
    art_html = ""
    if arts:
        import ak_plus
        art_html = ('<section class="fr-sec"><span class="fr-eye">From our doctors</span><h2>Health articles</h2>'
                    f'<div class="fr-arts">{"".join(ak_plus.art_card(a) for a in arts)}</div>'
                    '<a class="link" href="/articles">All articles →</a></section>')
    pay = ("<li><div><b>Pay online</b><small>UPI, card or net banking. Your booking is confirmed at once.</small></div></li>" if A.CF_ON
           else "<li><div><b>Pay</b><small>Pay by UPI. The clinic confirms your booking.</small></div></li>")
    if __import__("ak_paylater").VIDEO_BY_PHONE:  # owner 2026-12-15: cash at the clinic; video calls confirmed on the phone
        pay = ("<li><div><b>Confirm</b><small>Clinic visit: confirmed at once, pay in cash at the clinic when you come. Video call: after booking, call the clinic to confirm it, then pay online.</small></div></li>")
    body = (
        '<div class="fr">'
        '<section class="fr-hero"><span class="fr-eye">Your clinic, online</span>'
        "<h1>Your doctor and dentist, <em>in your phone</em></h1>"
        '<p class="lead">See Dr. Anil Kapoor or Dr. Siddharth Kapoor by video call or at the clinic. '
        "Keep your medicines, readings and reports safe in one place.</p>"
        '<div class="fr-cta"><a class="btn" href="/login?mode=up">Create free account</a><a class="btn ghost" href="/login">Sign in</a></div>'
        f'<div class="fr-docs"><span class="stack">{D.avatar("anil")}{D.avatar("sid")}</span><div><b>Dr. Anil Kapoor · Dr. Siddharth Kapoor</b>{trust}</div></div>'
        '<div class="fr-ticks"><span>Free to join</span><span>Private to you</span><span>No ads</span><span>Hindi and English</span></div></section>'
        '<section class="fr-sec fr-what"><span class="fr-eye">What is AK Healthcare?</span><h2>One app for your health</h2>'
        f'<p><span>AK Healthcare is the app of</span> <b>{A.CLINIC_NAME}</b>, <span>Palia Kalan</span>. '
        "<span>It brings your doctor, your medicines and your health records together, so you always know what to do next.</span></p>"
        '<div class="fr-4">'
        f'<div>{_ico(H.I_VIDEO)}<b>See your doctor</b><small>By video from home or at the clinic</small></div>'
        f'<div>{_ico(H.I_PILL)}<b>Never miss a medicine</b><small>A reminder at every dose</small></div>'
        f'<div>{_ico(H.I_DOC)}<b>Keep your records</b><small>Reports, prescriptions and readings</small></div>'
        f'<div>{_ico(H.I_HELP)}<b>Understand your health</b><small>Simple answers, checked by doctors</small></div>'
        "</div></section>"
        '<section class="fr-sec"><span class="fr-eye">Our doctors</span><h2>Meet your doctors</h2>'
        f'<div class="fr-two">{_doc_card("anil")}{_doc_card("sid")}</div></section>'
        + __import__("ak_clinic").front_section() +
        '<section class="fr-sec"><span class="fr-eye">How it works</span><h2>See a doctor in 4 steps</h2><ol class="fr-steps fr-steps4">'
        "<li><div><b>Create your free account</b><small>It takes one minute, with your email.</small></div></li>"
        "<li><div><b>Choose a doctor and a time</b><small>A video call from home, or a visit to the clinic.</small></div></li>"
        + pay +
        "<li><div><b>Meet your doctor</b><small>Then read your prescription in the app, get medicine reminders and chat with your doctor for 7 days.</small></div></li>"
        "</ol></section>"
        '<section class="fr-sec"><span class="fr-eye">Features</span><h2>Everything the app does</h2>'
        '<p class="sub">All of this is free. You pay only when you book a doctor.</p>'
        + features_html() + "</section>"
        + art_html +
        '<section class="fr-end"><h2>Start in one minute</h2><div>Free to join. You pay only when you book a doctor.</div>'
        '<div class="row" style="justify-content:center"><a class="btn" href="/login?mode=up">Create free account</a><a class="btn ghost" href="/login">Sign in</a></div></section>'
        '<div class="fr-sos"><div><b>Emergency?</b><div class="muted sm">Call 108 for an ambulance.</div></div><a class="btn emergency" href="tel:108">Call 108</a></div>'
        '<p class="muted sm" style="text-align:center">AI answers can be wrong and are not a diagnosis. Only your doctor decides your medicines. '
        '<a class="link" href="/privacy">How we protect your privacy</a></p>'
        "</div>"
    )
    return A.page(body)


FEAT_CSS = """
.fr-what p{margin:0;font-size:16.5px;line-height:1.55;color:#4B3A41}
.fr-4{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.fr-4>div{display:flex;flex-direction:column;gap:6px;background:#fff;border:1px solid var(--line);border-radius:18px;padding:14px}
.fr-4 b{font-size:15.5px;line-height:1.25}.fr-4 small{color:var(--muted);font-size:13.5px;line-height:1.35}
.fr-feat{display:grid;gap:12px}
.fr-g{display:flex;flex-direction:column;gap:10px;background:#fff;border:1px solid var(--line);border-radius:22px;padding:16px;box-shadow:var(--shadow)}
.fr-gh{display:flex;gap:12px;align-items:center}.fr-gh h3{margin:0;font-size:18px}.fr-gh small{color:var(--muted);font-size:13.5px;line-height:1.35}
.fr-ok{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px}
.fr-ok li{position:relative;padding-left:26px;line-height:1.4;font-size:15px;color:#3A2A30}
.fr-ok li::before{content:"✓";position:absolute;left:0;top:0;width:19px;height:19px;border-radius:50%;background:#FBEEF2;color:#8E1C42;font-weight:900;font-size:12px;display:grid;place-items:center}
@media (min-width:760px){.fr-g:last-child:nth-child(odd){grid-column:1/-1}.fr-4{grid-template-columns:repeat(4,minmax(0,1fr))}.fr-feat{grid-template-columns:repeat(2,minmax(0,1fr))}.fr-steps.fr-steps4{grid-template-columns:repeat(4,minmax(0,1fr))}}
"""
A.CSS_PARTS.append(FEAT_CSS)

FRONT_HI = (
    ("Free to join", "जुड़ना मुफ़्त"),
    ("Private to you", "सिर्फ़ आपके लिए, निजी"),
    ("No ads", "कोई विज्ञापन नहीं"),
    ("What is AK Healthcare?", "एके हेल्थकेयर क्या है?"),
    ("One app for your health", "आपकी सेहत के लिए एक ऐप"),
    ("AK Healthcare is the app of", "AK Healthcare इसका ऐप है:"),
    ("Palia Kalan", "पलिया कलाँ"),
    ("It brings your doctor, your medicines and your health records together, so you always know what to do next.",
     "यह आपके डॉक्टर, आपकी दवाओं और आपके सेहत के रिकॉर्ड को एक जगह लाता है, ताकि आपको हमेशा पता रहे कि आगे क्या करना है।"),
    ("See your doctor", "अपने डॉक्टर से मिलें"),
    ("By video from home or at the clinic", "घर से वीडियो पर या क्लिनिक में"),
    ("Never miss a medicine", "कोई दवा न छूटे"),
    ("A reminder at every dose", "हर खुराक पर रिमाइंडर"),
    ("Keep your records", "अपने रिकॉर्ड संभालें"),
    ("Reports, prescriptions and readings", "रिपोर्ट, पर्चे और रीडिंग"),
    ("Understand your health", "अपनी सेहत समझें"),
    ("Simple answers, checked by doctors", "आसान जवाब, डॉक्टरों की जाँच के साथ"),
    ("See a doctor in 4 steps", "4 कदम में डॉक्टर से मिलें"),
    ("Create your free account", "अपना मुफ़्त अकाउंट बनाएँ"),
    ("It takes one minute, with your email.", "अपने ईमेल से, बस एक मिनट लगता है।"),
    ("Then read your prescription in the app, get medicine reminders and chat with your doctor for 7 days.",
     "फिर ऐप में अपना पर्चा पढ़ें, दवा के रिमाइंडर पाएँ और 7 दिन तक अपने डॉक्टर से चैट करें।"),
    ("Features", "सुविधाएँ"),
    ("Everything the app does", "ऐप क्या-क्या करता है"),
    ("All of this is free. You pay only when you book a doctor.", "यह सब मुफ़्त है। पैसे सिर्फ़ डॉक्टर बुक करने पर लगते हैं।"),
    ("Your own clinic doctors, by video or in person.", "आपके अपने क्लिनिक के डॉक्टर, वीडियो पर या आमने-सामने।"),
    ("Video call from home, inside the app", "घर से वीडियो कॉल, ऐप के अंदर ही"),
    ("Book a visit at the clinic", "क्लिनिक में विज़िट बुक करें"),
    ("Your prescription and the doctor's notes in the app", "आपका पर्चा और डॉक्टर के नोट्स ऐप में"),
    ("Chat with your doctor for 7 days after the visit, by text or voice", "विज़िट के बाद 7 दिन तक डॉक्टर से चैट, लिखकर या बोलकर"),
    ("Reminders before every appointment", "हर अपॉइंटमेंट से पहले रिमाइंडर"),
    ("Steps for care at home after a treatment", "इलाज के बाद घर पर देखभाल के कदम"),
    ("See the after-care steps", "इलाज के बाद की देखभाल देखें"),
    ("Medicines", "दवाएँ"),
    ("The right dose at the right time.", "सही खुराक, सही समय पर।"),
    ("A reminder at every dose time, even when the app is closed", "हर खुराक के समय रिमाइंडर, ऐप बंद होने पर भी"),
    ("Mark a dose taken right from the reminder", "रिमाइंडर पर ही 'ले ली' दबाएँ"),
    ("See how many doses are left before they run out", "दवा ख़त्म होने से पहले देखें कि कितनी खुराक बची हैं"),
    ("A family member can be told if a dose is missed", "खुराक छूटने पर परिवार के किसी सदस्य को बताया जा सकता है"),
    ("A check for medicines that may not go well together", "उन दवाओं की जाँच जो साथ में ठीक न हों"),
    ("Track your health", "अपनी सेहत पर नज़र रखें"),
    ("Simple charts that show how you are doing.", "आसान चार्ट जो दिखाते हैं कि आप कैसे हैं।"),
    ("Blood pressure, sugar, oxygen, pulse, temperature and weight", "ब्लड प्रेशर, शुगर, ऑक्सीजन, नब्ज़, बुखार और वज़न"),
    ("Sugar diary with your estimated HbA1c", "शुगर डायरी, अनुमानित HbA1c के साथ"),
    ("Water, food, sleep and walking", "पानी, खाना, नींद और चलना"),
    ("Periods, a mood and stress check, and calm breathing", "पीरियड्स, मूड और तनाव की जाँच, और शांत साँस"),
    ("A clear alert when a reading needs attention", "जब किसी रीडिंग पर ध्यान देना हो, तो साफ़ अलर्ट"),
    ("Your health records", "आपके सेहत के रिकॉर्ड"),
    ("Everything in one safe place.", "सब कुछ एक सुरक्षित जगह पर।"),
    ("Test reports, shared with your doctor only if you want", "जाँच रिपोर्ट, डॉक्टर के साथ सिर्फ़ तब शेयर जब आप चाहें"),
    ("A printable report for your doctor", "आपके डॉक्टर के लिए प्रिंट होने वाली रिपोर्ट"),
    ("Emergency card with blood group, allergies and medicines", "ब्लड ग्रुप, एलर्जी और दवाओं वाला इमरजेंसी कार्ड"),
    ("Vaccines, insurance papers and your ABHA number", "टीके, बीमा के कागज़ और आपका ABHA नंबर"),
    ("Add family members and book visits for them", "परिवार के सदस्य जोड़ें और उनके लिए विज़िट बुक करें"),
    ("Download all your data at any time", "अपना पूरा डेटा कभी भी डाउनलोड करें"),
    ("Health questions answered in simple words.", "सेहत के सवालों के जवाब आसान शब्दों में।"),
    ("Answers in Hindi, English or your own language, any time", "हिंदी या अंग्रेज़ी में जवाब, कभी भी"),
    ("A real doctor can check any AI answer, free", "कोई भी AI जवाब असली डॉक्टर से मुफ़्त जाँच करवाएँ"),
    ("Smart health check and tap where it hurts", "स्मार्ट हेल्थ चेक और जहाँ दर्द हो वहाँ छुएँ"),
    ("Teeth photo check, sent to the dentist if you want", "दाँतों की फ़ोटो जाँच, आप चाहें तो डेंटिस्ट को भेजें"),
    ("The AI never tells you to take or stop a medicine: only your doctor decides",
     "AI कभी कोई दवा लेने या बंद करने को नहीं कहता: यह सिर्फ़ आपके डॉक्टर तय करते हैं"),
    ("From Nepal, the Gulf, Europe, America or anywhere.", "नेपाल, खाड़ी देशों, यूरोप, अमेरिका या कहीं से भी।"),
    ("International video call with Dr. Anil Kapoor", "डॉ. अनिल कपूर के साथ अंतरराष्ट्रीय वीडियो कॉल"),
    ("Every booking time also shown on your own clock", "बुकिंग का हर समय आपकी अपनी घड़ी पर भी दिखता है"),
    ("Your country's emergency number", "आपके देश का इमरजेंसी नंबर"),
    ("Ask the AI in your own language", "अपनी भाषा में AI से पूछें"),
    ("Medicine reminders on your own clock", "आपकी अपनी घड़ी पर दवा के रिमाइंडर"),
    ("Read more for patients abroad", "विदेश के मरीज़ों के लिए और पढ़ें"),
    ("Safe and simple", "सुरक्षित और आसान"),
    ("Made to be easy for everyone in the family.", "परिवार में सबके लिए आसान बनाया गया।"),
    ("Your records are private. Doctors see your reports only if you share them",
     "आपके रिकॉर्ड निजी हैं। डॉक्टर आपकी रिपोर्ट तभी देखते हैं जब आप शेयर करें"),
    ("No ads and no tracking", "कोई विज्ञापन नहीं, कोई ट्रैकिंग नहीं"),
    ("Hindi and English, and bigger text if you want", "हिंदी और अंग्रेज़ी, और चाहें तो बड़े अक्षर"),
    ("Install it on your phone like any other app", "इसे फ़ोन पर किसी भी ऐप की तरह इंस्टॉल करें"),
    ("Works on phones, tablets and computers", "फ़ोन, टैबलेट और कंप्यूटर पर चलता है"),
    ("How to install the app", "ऐप कैसे इंस्टॉल करें"),
)


def _merge_hi():
    import json
    H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in FRONT_HI}}, ensure_ascii=False, separators=(",", ":"))


_merge_hi()


# ------------------------------------------------------------------ "What do you need help with?" on the /doctor hub
PROBLEMS = (
    ("fever", "Fever, cough or cold", "anil"),
    ("bp", "BP, sugar or thyroid", "anil"),
    ("child", "My child is unwell", "anil"),
    ("stomach", "Stomach, skin or pain", "anil"),
    ("mind", "Stress, sleep or mood", "anil"),
    ("teeth", "Tooth pain or teeth", "sid"),
)
HELP_CSS = """
.need .chips{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.need .chips a{display:flex;align-items:center;justify-content:center;text-align:center;line-height:1.25;min-height:52px;padding:8px 10px;border-radius:14px;border:1.5px solid var(--line);background:#fff;color:var(--ink);font-weight:700;font-size:15px;text-decoration:none}
.need .chips a[aria-current]{border-color:#8E1C42;background:#FBEEF2;color:#6E1534}
.need .chips a.sos{grid-column:1/-1;border-color:#B42318;color:#B42318}
.need .pick{display:flex;flex-direction:column;gap:10px;background:#FFF9F5;border:1px solid #F0D9E0;border-radius:16px;padding:12px 14px}
.need .pick .who{display:flex;align-items:center;gap:12px}
"""
A.CSS_PARTS.append(FRONT_CSS + HELP_CSS)  # ships in the one cached style sheet (/app.css)


def problem_card():
    pick = request.args.get("for", "")
    chips = "".join(f'<a href="/doctor?for={k}#need"{" aria-current=true" if k == pick else ""}>{lab}</a>' for k, lab, _d in PROBLEMS)
    chips += '<a class="sos" href="tel:108">Chest pain, breathing trouble or fainting: call 108</a>'
    found = next((p for p in PROBLEMS if p[0] == pick), None)
    res = ""
    if found:
        k, lab, doc = found
        name, role, _, _ = D.DOCS[doc]
        extra = ('<a class="link" href="/mind">Or first do the private mood and stress check</a>' if k == "mind" else "")
        res = (f'<div class="pick"><div class="who">{D.avatar(doc)}<div><b>{name}</b><div class="muted sm"><span>{role}</span></div></div></div>'
               f'<div><span>{lab}</span>: <span>this doctor can help you.</span></div>'
               f'<div class="row">{D.book_btns(doc)}</div>{extra}'
               '<div class="muted sm">If it is very bad or sudden, call 108.</div></div>')
    return ('<div class="card need" id="need"><h3>What do you need help with?</h3>'
            '<p class="muted sm">Tap one and we show you the right doctor.</p>'
            f'<div class="chips">{chips}</div>{res}</div>')
