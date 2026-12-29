"""Me: change my password, and a fuller Help page (improvement run 2026-12-29 6:43 PM, detail audit 15; ideas from the
NHS App (Profile > Login and security: change your password, with your old password), MyChart (Account Settings >
change password; help questions in groups) and GOV.UK's confirmation-page pattern).

What was missing (walked in the fake backend as tok-p1: Me, Language, Text size, Install, Help, Feedback, Privacy,
Terms, Share, Delete my account):
- A signed-in patient could not change their password. The only way was to sign out and use "Forgot password".
- Help had 6 questions; nothing about reminders that don't arrive, bigger text, language, booking for a child,
  changing a booking, getting ready for a video call, the doctor chat, where prescriptions are, password, data.
- "Is my health data private?" said reports are seen only by the patient; reports can be shared with the clinic's
  doctors (the tick on each report), so the answer now says so.

Now:
- /account/password "Change my password" (Me > Settings): current password + new password (6 characters, Show
  passwords). The current password is checked by signing in once in the background (that extra sign-in is ended at
  once), then the password is changed with the patient's own session, so they stay signed in. A page that stays says
  it worked. Wrong current password, too short, or the same password: a plain message in the page. "Forgot your
  current password?" sends the usual reset link to the account's email (the Check your email page of ak_signin).
- Help: 17 questions in 5 labelled groups, each with a button to the place in the app it talks about.
No database change.
"""
import json

import requests
from flask import g, request

import ak_app as A
import ak_home as H
from ak_app import app, authed, esc

TITLE = "Change my password"
A.PAGE_ICONS["/account/password"] = "M7 11V8a5 5 0 0 1 10 0v3M5 11h14v10H5zM12 15v2"  # a lock in the page header
WRONG = "That is not your current password. Please try again."
SAME = "That is already your password. Please choose a different new password."
OOPS = "Something went wrong. Please try again."

A.CSS_PARTS.append("""
.cpw .form-err{margin:2px 0 4px}
.cpw-done{display:flex;gap:12px;align-items:flex-start}
.cpw-done .ok{flex:none;width:40px;height:40px;border-radius:999px;background:#E7F6EC;color:#176B3A;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:800}
.hfaq .hsec{margin-top:18px}
.hfaq details.card p{margin-bottom:8px}
""")

SHOW_JS = """<script>(function(){var c=document.getElementById('pwshow2');if(!c)return;c.onchange=function(){
['pwc','pw'].forEach(function(i){var p=document.getElementById(i);if(p)p.type=c.checked?'text':'password';});};})();</script>"""


def form_page(err=""):
    bad = f'<div class="form-err" role="alert">{esc(err)}</div>' if err else ""
    email = esc(g.user.get("email") or "")
    body = (f'<h2>{TITLE}</h2><p class="muted">Type your current password, then a new one.</p>'
            '<div class="card form cpw"><form method="post" class="form" autocomplete="on">'
            f'<input type="email" name="username" value="{email}" autocomplete="username" hidden>'
            '<label>Current password<input name="current" id="pwc" type="password" autocomplete="current-password" required></label>'
            f'<label>New password<input name="password" id="pw" type="password" autocomplete="new-password" required minlength={A.PW_MIN}'
            ' aria-describedby="pwhint"></label>'
            f'<small class="pwhint" id="pwhint">At least {A.PW_MIN} characters</small>'
            '<label class="tick-row" style="flex-direction:row;align-items:center;gap:8px"><input type="checkbox" id="pwshow2" style="width:auto">'
            '<span>Show passwords</span></label>'
            + bad + '<button class="btn">Save new password</button></form></div>'
            '<div class="card"><h3>Forgot your current password?</h3>'
            '<p class="muted sm">We can email you a link to choose a new one.</p>'
            f'<form method="post" action="/forgot"><input type="hidden" name="email" value="{email}">'
            '<button class="btn ghost">Email me a link</button></form></div>')
    return A.page(body, "account", True, script=SHOW_JS)


def done_page():
    body = (f'<h2>{TITLE}</h2>'
            '<div class="card cpw-done" id="pw-done" role="status"><span class="ok" aria-hidden="true">✓</span><div>'
            '<h3>Your password is changed.</h3>'
            '<p class="muted">Use the new password the next time you sign in, on every phone and computer.</p>'
            '<a class="btn" href="/account">Back to Me</a></div></div>')
    return A.page(body, "account", True)


def check_current(email, current):
    """True / False: is this the account's password? Signs in once in the background and ends that sign-in at once."""
    r = A.http("POST", "/auth/v1/token", params={"grant_type": "password"},
               data=json.dumps({"email": email, "password": current}))
    if not r.ok:
        if r.status_code in (400, 401, 422):
            return False
        raise requests.RequestException(f"sign-in check {r.status_code}")
    try:
        tok = r.json().get("access_token")
        if tok:
            A.http("POST", "/auth/v1/logout", tok, params={"scope": "local"})  # only this background check's sign-in
    except Exception:
        pass
    return True


@app.route("/account/password", methods=["GET", "POST"])
@authed
def change_password():
    if request.method == "GET":
        return done_page() if request.args.get("done") == "1" else form_page()
    f = request.form
    current, new = f.get("current", ""), f.get("password", "")
    email = g.user.get("email") or ""
    if not current:
        return form_page(WRONG)
    bad = A.pw_error(new)
    if bad:
        return form_page(bad)
    if new == current:
        return form_page(SAME)
    try:
        if not check_current(email, current):
            return form_page(WRONG)
        r = A.http("PUT", "/auth/v1/user", g.user["token"], data=json.dumps({"password": new}))
    except requests.RequestException:
        return form_page(OOPS)
    if not r.ok:
        return form_page(SAME if "different" in A.err_msg(r).lower() else OOPS)
    return A.go("/account/password?done=1")


# ---- Help: more questions, in groups, each with a button to the place it talks about ----
PRIVATE_Q = "Is my health data private?"
PRIVATE_A = ("Yes. Only you can see your readings and medicines. The clinic's doctors see a report only when the box on "
             "that report that lets them see it is ticked. You can untick it. There are no ads and no tracking.")

NEW_FAQ = [
    ("I did not get the email to confirm my account.", "Look in your spam or junk folder, and check that the email address was typed right. You can ask for the link again."),
    ("How do I make the words bigger?", "Open Me. Under Text size, tap Large or Extra large. Every page gets bigger."),
    ("How do I read the app in Hindi or another language?", "Open Me and tap Language. Hindi is checked by our team. Other languages are translated by AI, so a few words may sound unusual."),
    ("How do I book for my child or parent?", "Add them once in My family. Then pick their name under Who is this for? when you book."),
    ("How do I change or cancel a booking?", "Open My bookings and tap the booking. Tap Change date or time to pick a new time, or Cancel booking. A booking can't be changed after its time has passed."),
    ("How do I get ready for a video call?", "Test your camera, microphone, sound and internet a day before. On the day, open your booking 10 minutes early and tap Start video call."),
    ("How do I talk to my doctor after the visit?", "After your visit is paid and its time has passed, you can send your doctor messages for 7 days in Chat with your doctor. You can type or record your voice. It is not for emergencies: call 108."),
    ("Medicine reminders do not come. What do I do?", "Tap Turn on reminders on this phone, then Send me a test notification, and tap Allow when the phone asks. On iPhone, first add the app to your Home Screen and open it from there. You can also put your medicine times in your phone's own calendar."),
    ("Where are my prescriptions and lab reports?", "In My reports. Prescriptions and lab reports from the clinic appear there by themselves when the doctor sends them."),
    ("How do I change my password?", "Open Me and tap Change my password. Type your current password and a new one."),
    ("How do I download my data or delete my account?", "Open Me. Download my data gives you a copy of everything you saved. Delete my account is at the very bottom, under Sign out. The clinic keeps receipts and consultation records, as the law asks."),
]

# question -> (group, link, link words); the order of GROUPS is the order on the page
GROUPS = ("Getting started", "Doctors and bookings", "Medicines and reminders", "Your records, account and privacy", "Emergency")
PLACE = {
    "How do I put this app on my phone?": ("Getting started", "/install", "Install the app"),
    "I did not get the email to confirm my account.": ("Getting started", "/signup/resend", "Send the confirmation link again"),
    "How do I make the words bigger?": ("Getting started", "/account#textsize", "Text size"),
    "How do I read the app in Hindi or another language?": ("Getting started", "/language?next=/help", "Choose a language"),
    "How do I book a doctor?": ("Doctors and bookings", "/doctor", "Book a doctor"),
    "How do I book for my child or parent?": ("Doctors and bookings", "/family", "My family"),
    "How do I change or cancel a booking?": ("Doctors and bookings", "/visits", "My bookings"),
    "How do I get ready for a video call?": ("Doctors and bookings", "/call-test", "Test camera and microphone"),
    "How do I talk to my doctor after the visit?": ("Doctors and bookings", "/chat", "Chat with your doctor"),
    "Medicine reminders do not come. What do I do?": ("Medicines and reminders", "/account#rem-card", "Reminders and alerts"),
    "Where are my prescriptions and lab reports?": ("Your records, account and privacy", "/reports", "My reports"),
    PRIVATE_Q: ("Your records, account and privacy", "/privacy", "Privacy"),
    "Can the AI replace a doctor?": ("Your records, account and privacy", "", ""),
    "How do I change my password?": ("Your records, account and privacy", "/account/password", TITLE),
    "I forgot my password.": ("Your records, account and privacy", "/forgot", "Get a new link"),
    "How do I download my data or delete my account?": ("Your records, account and privacy", "/export", "Download my data"),
    "What if it is an emergency?": ("Emergency", "", ""),
}

A.HELP_FAQ[:] = [(q, PRIVATE_A if q == PRIVATE_Q else a) for q, a in A.HELP_FAQ]
A.HELP_FAQ.extend(qa for qa in NEW_FAQ if qa[0] not in dict(A.HELP_FAQ))


def help_items():
    """The Help page's questions in their groups (used by ak_app.help_page)."""
    faq = dict(A.HELP_FAQ)
    out = ""
    for grp in GROUPS:
        qs = [q for q, _ in A.HELP_FAQ if PLACE.get(q, (GROUPS[0],))[0] == grp]
        if not qs:
            continue
        out += f'<div class="hsec">{esc(grp)}</div>'
        for q in qs:
            _, href, words = PLACE.get(q, ("", "", ""))
            btn = f'<a class="btn ghost sm" href="{esc(href)}">{esc(words)}</a>' if href else ""
            out += f'<details class="card"><summary><h3>{esc(q)}</h3></summary><p class="muted">{esc(faq[q])}</p>{btn}</details>'
    return f'<div class="hfaq">{out}</div>'


A.HELP_ITEMS = help_items

HI_PAIRS = (
    (TITLE, "मेरा पासवर्ड बदलें"),
    ("Your current password, then a new one", "अभी का पासवर्ड, फिर नया पासवर्ड"),
    ("Type your current password, then a new one.", "अपना अभी का पासवर्ड लिखें, फिर नया पासवर्ड।"),
    ("Current password", "अभी का पासवर्ड"),
    ("New password", "नया पासवर्ड"),
    ("Show passwords", "पासवर्ड दिखाएँ"),
    ("Save new password", "नया पासवर्ड सेव करें"),
    ("Forgot your current password?", "अभी का पासवर्ड भूल गए?"),
    ("We can email you a link to choose a new one.", "हम आपको ईमेल पर लिंक भेज सकते हैं, जिससे आप नया पासवर्ड चुन सकें।"),
    ("Email me a link", "मुझे ईमेल पर लिंक भेजें"),
    ("Your password is changed.", "आपका पासवर्ड बदल गया।"),
    ("Use the new password the next time you sign in, on every phone and computer.", "अगली बार हर फ़ोन और कंप्यूटर पर नए पासवर्ड से साइन इन करें।"),
    ("Back to Me", "वापस 'मैं' पर"),
    (WRONG, "यह आपका अभी का पासवर्ड नहीं है। फिर से कोशिश करें।"),
    (SAME, "यही आपका पासवर्ड है। कोई दूसरा नया पासवर्ड चुनें।"),
    (OOPS, "कुछ गड़बड़ हो गई। फिर से कोशिश करें।"),
    # Help
    (PRIVATE_A, "हाँ। आपकी रीडिंग और दवाएँ सिर्फ़ आप देख सकते हैं। क्लिनिक के डॉक्टर कोई रिपोर्ट तभी देखते हैं जब उस रिपोर्ट पर उन्हें दिखाने वाला निशान लगा हो। आप वह निशान हटा सकते हैं। कोई विज्ञापन नहीं, कोई ट्रैकिंग नहीं।"),
    ("Getting started", "शुरुआत"),
    ("Doctors and bookings", "डॉक्टर और बुकिंग"),
    ("Medicines and reminders", "दवा और रिमाइंडर"),
    ("Your records, account and privacy", "आपके रिकॉर्ड, अकाउंट और प्राइवेसी"),
    ("I did not get the email to confirm my account.", "अकाउंट पक्का करने वाला ईमेल नहीं आया।"),
    ("Look in your spam or junk folder, and check that the email address was typed right. You can ask for the link again.",
     "अपना स्पैम या जंक फ़ोल्डर देखें, और जाँच लें कि ईमेल पता सही लिखा था। आप लिंक फिर से मँगा सकते हैं।"),
    ("How do I make the words bigger?", "अक्षर बड़े कैसे करूँ?"),
    ("Open Me. Under Text size, tap Large or Extra large. Every page gets bigger.",
     "'मैं' खोलें। 'अक्षरों का आकार' में 'बड़ा' या 'बहुत बड़ा' दबाएँ। हर पेज बड़ा हो जाएगा।"),
    ("How do I read the app in Hindi or another language?", "ऐप हिंदी या किसी और भाषा में कैसे पढ़ूँ?"),
    ("Open Me and tap Language. Hindi is checked by our team. Other languages are translated by AI, so a few words may sound unusual.",
     "'मैं' खोलें और भाषा दबाएँ। हिंदी हमारी टीम ने जाँची है। बाकी भाषाओं का अनुवाद एआई करता है, इसलिए कुछ शब्द अजीब लग सकते हैं।"),
    ("Choose a language", "भाषा चुनें"),
    ("How do I book for my child or parent?", "बच्चे या माता-पिता के लिए बुकिंग कैसे करूँ?"),
    ("Add them once in My family. Then pick their name under Who is this for? when you book.",
     "उन्हें एक बार मेरा परिवार में जोड़ें। फिर बुकिंग करते समय 'यह किसके लिए है?' में उनका नाम चुनें।"),
    ("How do I change or cancel a booking?", "बुकिंग का समय कैसे बदलूँ या कैंसल कैसे करूँ?"),
    ("Open My bookings and tap the booking. Tap Change date or time to pick a new time, or Cancel booking. A booking can't be changed after its time has passed.",
     "मेरी बुकिंग खोलें और बुकिंग दबाएँ। नया समय चुनने के लिए 'दिन या समय बदलें' दबाएँ, या 'बुकिंग कैंसल करें'। समय निकल जाने के बाद बुकिंग बदली नहीं जा सकती।"),
    ("How do I get ready for a video call?", "वीडियो कॉल की तैयारी कैसे करूँ?"),
    ("Test your camera, microphone, sound and internet a day before. On the day, open your booking 10 minutes early and tap Start video call.",
     "एक दिन पहले अपना कैमरा, माइक, आवाज़ और इंटरनेट जाँच लें। उस दिन अपनी बुकिंग 10 मिनट पहले खोलें और 'वीडियो कॉल शुरू करें' दबाएँ।"),
    ("How do I talk to my doctor after the visit?", "दिखाने के बाद डॉक्टर से बात कैसे करूँ?"),
    ("After your visit is paid and its time has passed, you can send your doctor messages for 7 days in Chat with your doctor. You can type or record your voice. It is not for emergencies: call 108.",
     "पैसे दे दिए हों और दिखाने का समय निकल गया हो, तो 'अपने डॉक्टर से चैट करें' में 7 दिन तक डॉक्टर को मैसेज भेज सकते हैं। लिखकर या बोलकर भेजें। यह इमरजेंसी के लिए नहीं है: 108 पर कॉल करें।"),
    ("Medicine reminders do not come. What do I do?", "दवा के रिमाइंडर नहीं आते। क्या करूँ?"),
    ("Tap Turn on reminders on this phone, then Send me a test notification, and tap Allow when the phone asks. On iPhone, first add the app to your Home Screen and open it from there. You can also put your medicine times in your phone's own calendar.",
     "'इस फ़ोन पर रिमाइंडर चालू करें' दबाएँ, फिर 'एक टेस्ट मैसेज भेजें', और फ़ोन पूछे तो अनुमति दें। आईफ़ोन पर पहले ऐप को होम स्क्रीन पर जोड़ें और वहीं से खोलें। आप दवा का समय अपने फ़ोन के कैलेंडर में भी डाल सकते हैं।"),
    ("Where are my prescriptions and lab reports?", "मेरे पर्चे और लैब रिपोर्ट कहाँ हैं?"),
    ("In My reports. Prescriptions and lab reports from the clinic appear there by themselves when the doctor sends them.",
     "मेरी रिपोर्टें में। डॉक्टर जब भेजते हैं, तो क्लिनिक के पर्चे और लैब रिपोर्ट वहाँ अपने आप आ जाते हैं।"),
    ("How do I change my password?", "पासवर्ड कैसे बदलूँ?"),
    ("Open Me and tap Change my password. Type your current password and a new one.",
     "'मैं' खोलें और 'मेरा पासवर्ड बदलें' दबाएँ। अपना अभी का पासवर्ड और नया पासवर्ड लिखें।"),
    ("How do I download my data or delete my account?", "अपना डेटा डाउनलोड कैसे करूँ, या अकाउंट कैसे मिटाऊँ?"),
    ("Open Me. Download my data gives you a copy of everything you saved. Delete my account is at the very bottom, under Sign out. The clinic keeps receipts and consultation records, as the law asks.",
     "'मैं' खोलें। 'मेरा डेटा डाउनलोड करें' से आपकी सेव की हुई हर चीज़ की कॉपी मिलती है। 'मेरा अकाउंट हटाएँ' सबसे नीचे, साइन आउट के नीचे है। कानून के हिसाब से क्लिनिक रसीदें और दिखाने के रिकॉर्ड रखता है।"),
    ("Book a doctor", "डॉक्टर बुक करें"),
)


def _merge():
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
