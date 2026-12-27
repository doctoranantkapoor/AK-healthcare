"""Six video-call booking fixes (owner 2026-12-21: "Make all six video call booking fixes"; detail audit 3, ASK a–f,
compared with NHS Near Me, Zocdoc, Doxy.me, Oladoc, Marham and Teladoc).

(a) My video calls on /telehealth name the doctor of each call (both doctors do video calls).
(b) /telehealth's header names the doctor once one is chosen (`?doc=anil|sid`), and says "Video call with a doctor"
    before; the chosen doctor is kept when the patient adds a family member or their place and comes back.
(c) On the call day "📹 Start video call" sits at the top of the booking page, under "Starts in …" (`top_start`), and
    Home shows the upcoming card above Health alerts (`home_first`). The lower "confirmed" card then has no second button.
(d) A phone-confirmed video call keeps the same 5 steps after the reception confirms it: Booked, Called, Paid,
    Confirmed, Video call (`ak_paylater.steps`).
(e) "Add to calendar" shows on a video call only once it is confirmed (`ak_visit.booking_extras`).
(f) The call screen shows the patient's own camera before "Call Dr. …" (like NHS Near Me's waiting area): CALL_JS
    `preview()`. The picture is never sent anywhere before the patient taps the green button. No sound is played back.
No database change."""
import json

import ak_app as A
import ak_home as H
import ak_calls as K

esc = A.esc


def call_day(b):
    """A confirmed video call on today's India date whose call time has not passed yet."""
    if b.get("kind") != "video" or b.get("status") != "confirmed":
        return False
    opens, closes = K.call_window(b)
    n = A.now()
    return opens.date() == n.date() and n <= closes


def top_start(b, finished):
    """(c) The Start button right under "Starts in …" on the call day ('' on other days and for other bookings)."""
    if finished or not call_day(b):
        return ""
    opens, _ = K.call_window(b)
    if A.now() < opens:
        return ('<div class="callnow" id="callnow"><button class="btn" type="button" disabled>📹 Start video call</button>'
                f'<p class="muted sm"><span>The button turns on at</span> {K.hhmm(opens)}<span>, 10 minutes before your time.</span></p></div>')
    return (f'<div class="callnow" id="callnow"><a class="btn" href="/call/{b["id"]}">📹 Start video call</a>'
            f'<p class="muted sm">{esc(b["doctor"])} will be called inside this app.</p></div>')


def home_first(mine):
    """(c) Home: the upcoming card goes above Health alerts on the day of a video call that can still happen."""
    return bool(mine) and call_day(mine[0]) and not K.booking_done(mine[0]["id"])


def tele_back(dk, chosen):
    """(b) Where "Add them to My family first" and the place question send the patient back to."""
    return f"/telehealth?doc={dk}" if chosen else "/telehealth"


BACKS = ("/visits", "/telehealth", "/telehealth?doc=anil", "/telehealth?doc=sid", "/check")  # /check: the health check (ak_symcheck)

A.CSS_PARTS.append(
    ".bk .callnow{margin-top:12px;display:flex;flex-direction:column;gap:6px}"
    ".bk .callnow .btn{width:100%;min-height:52px;font-size:17px;justify-content:center}"
    ".bk .callnow p{margin:0}"
)

HI_PAIRS = [
    (", 10 minutes before your time.", ", आपके समय से 10 मिनट पहले।"),
    # (f) the call screen: the patient's own picture before calling, and the call screen's plain words
    ("This is you. The doctor will see you like this.", "यह आप हैं। डॉक्टर आपको ऐसे देखेंगे।"),
    ("Sit in good light and keep your face in the picture.", "रोशनी में बैठें और अपना चेहरा कैमरे के सामने रखें।"),
    ("Starting your camera…", "आपका कैमरा चालू हो रहा है…"),
    ("Please allow the camera and microphone, then try again.", "कैमरा और माइक की इजाज़त दें, फिर दोबारा कोशिश करें।"),
    ("Connecting…", "जुड़ रहा है…"),
    ("Reconnecting…", "फिर से जुड़ रहा है…"),
    ("Connected", "जुड़ गया"),
    ("Mute", "आवाज़ बंद"),
    ("Unmute", "आवाज़ चालू"),
    ("Camera off", "कैमरा बंद"),
    ("Share screen", "स्क्रीन दिखाएँ"),
    ("Stop sharing", "स्क्रीन दिखाना बंद करें"),
    ("Recording", "रिकॉर्डिंग"),
    ("Video consultation · 10 minutes · This consultation is recorded for your medical record.",
     "वीडियो कॉल · 10 मिनट · यह कॉल आपके मेडिकल रिकॉर्ड के लिए रिकॉर्ड होती है।"),
    ("The call was cancelled.", "कॉल रद्द हो गई।"),
    ("The consultation has ended. Thank you.", "डॉक्टर से बात पूरी हुई। धन्यवाद।"),
    ("The call was disconnected. You can call again within your 10 minutes.",
     "कॉल कट गई। आप अपने 10 मिनट के अंदर फिर से कॉल कर सकते हैं।"),
    ("📞 Call again", "📞 फिर से कॉल करें"),
    # "Who is this for?" on the booking forms once family members are added (had no Hindi)
    ("Add someone else", "किसी और को जोड़ें"),
    ("my account", "मेरा अकाउंट"),
]
H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))
