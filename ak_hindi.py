"""Hindi on every screen (improvement run 2026-12-30, detail audit 17).

A scan opened all 606 screens in Hindi as a visitor, two patients, a doctor, reception and an owner, and listed text that
was still English. These are the patient-facing lines it found (whole pages: Refunds, Delivery; the report page; typing
hints; screen-reader labels; the pages that send a patient away from a clinic-only tool). Names, emails, places, units,
brand names and language names stay as written. State names stay English on purpose: their <option> has no value, so a
Hindi word would change what the form sends (ak_place checks the English name).

Not here: booking pages (/telehealth, /scans, /booking, /visits, /manage: owner's rule, ask first) and the clinic's own
tools (journey 18). The Delivery page's "Your booking is confirmed as soon as your online payment goes through" is out of
date (clinic visits are cash, video calls are confirmed by the reception), so it waits for the owner instead of getting Hindi.
"""
import json

import ak_app as A
import ak_home as H

HI_PAIRS = (
    # /refunds
    ("When and how you get your money back.", "पैसे कब और कैसे वापस मिलते हैं।"),
    ("Change your time for free", "समय बदलने के कोई पैसे नहीं लगते"),
    ("You can move a paid appointment or video call to another date and time in the app, at no cost, any time before it starts.",
     "जिस अपॉइंटमेंट या वीडियो कॉल के पैसे दे दिए हैं, उसे आप शुरू होने से पहले कभी भी ऐप में दूसरी तारीख और समय पर ले जा सकते हैं। इसके कोई पैसे नहीं लगते।"),
    ("Cancel and get a full refund", "रद्द करें और पूरे पैसे वापस पाएँ"),
    ("If you cancel at least 24 hours before your booked time, you get a full refund of the fee.",
     "अगर आप बुक किए समय से कम से कम 24 घंटे पहले रद्द करते हैं, तो आपको पूरी फ़ीस वापस मिलती है।"),
    ("Late cancellations and missed visits", "देर से रद्द करना और न आना"),
    ("If you cancel less than 24 hours before your booked time, or do not attend, the fee is not refunded. You can still move the booking to another time before it starts.",
     "अगर आप बुक किए समय से 24 घंटे से कम पहले रद्द करते हैं, या नहीं आते, तो फ़ीस वापस नहीं मिलती। फिर भी, शुरू होने से पहले आप बुकिंग को दूसरे समय पर ले जा सकते हैं।"),
    ("If we cancel", "अगर हम रद्द करें"),
    ("If the doctor or clinic has to cancel, or cannot hold your consultation, you get a full refund, or a new time if you prefer.",
     "अगर डॉक्टर या क्लिनिक को रद्द करना पड़े, या आपको दिखाया न जा सके, तो आपको पूरे पैसे वापस मिलते हैं। आप चाहें तो नया समय ले सकते हैं।"),
    ("Payment problems", "पैसे देने में दिक्कत"),
    ("If money left your account but your booking was not confirmed, or you were charged twice, the extra amount is refunded in full.",
     "अगर आपके बैंक से पैसे कट गए पर बुकिंग पक्की नहीं हुई, या पैसे दो बार कटे, तो ज़्यादा कटे पूरे पैसे वापस मिलते हैं।"),
    ("How to ask for a refund", "पैसे वापस कैसे माँगें"),
    ("Cancel the booking in the app, then sign in and send us a message from the",
     "ऐप में बुकिंग रद्द करें। फिर साइन इन करके, अपने बुकिंग नंबर के साथ, हमें यहाँ संदेश भेजें:"),
    ("with your booking number.", "।"),
    ("When you get the money", "पैसे कब मिलते हैं"),
    ("Approved refunds are sent back to the same UPI, card or bank account you paid with, within 5 to 7 working days. Payments are processed by Cashfree.",
     "मंज़ूर हुए पैसे 5 से 7 कामकाजी दिनों में उसी UPI, कार्ड या बैंक में वापस भेजे जाते हैं जिससे आपने पैसे दिए थे। पेमेंट Cashfree के ज़रिए होते हैं।"),
    # /delivery
    ("Shipping and Delivery Policy", "शिपिंग और डिलीवरी नीति"),
    ("How your consultation is delivered.", "डॉक्टर को कैसे दिखाते हैं।"),
    ("No physical shipping", "कोई सामान नहीं भेजा जाता"),
    ("AK Healthcare offers doctor consultations only. We do not sell or ship any physical products or medicines, so there is no shipping and no shipping charge.",
     "एके हेल्थकेयर में सिर्फ़ डॉक्टर को दिखाया जाता है। हम कोई सामान या दवा न बेचते हैं, न भेजते हैं। इसलिए कोई शिपिंग नहीं और कोई शिपिंग चार्ज नहीं।"),
    ("Changes and delays", "बदलाव और देरी"),
    ("If the doctor needs to change your time, we contact you on the phone number or email you gave us. If no new time suits you, you get a full refund under our",
     "अगर डॉक्टर को आपका समय बदलना पड़े, तो हम आपके दिए फ़ोन नंबर या ईमेल पर आपसे बात करते हैं। अगर कोई नया समय ठीक न लगे, तो आपको पूरे पैसे वापस मिलते हैं। देखें:"),
    # /privacy (the line before the Feedback page link)
    (f"This service is operated by {A.LEGAL_NAME}. For any privacy question or to delete your account, sign in and send us a message from the",
     f"यह सेवा {A.LEGAL_NAME} चलाते हैं। प्राइवेसी के किसी भी सवाल के लिए, या अपना अकाउंट हटाने के लिए, साइन इन करके हमें संदेश भेजें:"),
    # a report's own page (/reports/<id>)
    ("Doctor:", "डॉक्टर:"),
    ("No file added yet.", "अभी कोई फ़ाइल नहीं जोड़ी गई।"),
    ("No note from a doctor yet.", "अभी डॉक्टर का कोई नोट नहीं।"),
    ("Change this report", "यह रिपोर्ट बदलें"),
    ("Date of the report", "रिपोर्ट की तारीख"),
    ("My notes", "मेरे नोट"),
    ("Replace the file (optional)", "फ़ाइल बदलें (ज़रूरी नहीं)"),
    ("Ask AI a question about it", "इसके बारे में AI से सवाल पूछें"),
    ("Delete report", "रिपोर्ट मिटाएँ"),
    # doctor chat
    ("Choose a chat to open it.", "खोलने के लिए कोई चैट चुनें।"),
    ("Chat with your doctor opens after your appointment or video call, once it is paid. You can then chat only with the doctor you saw.",
     "डॉक्टर से चैट आपकी अपॉइंटमेंट या वीडियो कॉल के बाद खुलती है, जब उसके पैसे दे दिए गए हों। तब आप सिर्फ़ उन्हीं डॉक्टर से चैट कर सकते हैं जिन्हें आपने दिखाया था।"),
    # the medicine alarm screen
    ("Open my medicines", "मेरी दवाएँ खोलें"),
    # clinic-only pages opened by a patient
    ("Only the clinic's doctors can open this page.", "यह पेज सिर्फ़ क्लिनिक के डॉक्टर खोल सकते हैं।"),
    ("That page is only for the clinic's doctors.", "वह पेज सिर्फ़ क्लिनिक के डॉक्टरों के लिए है।"),
    ("That page is for the clinic owners only.", "वह पेज सिर्फ़ क्लिनिक के मालिकों के लिए है।"),
    ("Only the clinic's owner accounts can change the clinic settings.", "क्लिनिक की सेटिंग सिर्फ़ क्लिनिक के मालिकों के अकाउंट बदल सकते हैं।"),
    ("That page is for clinic staff only.", "वह पेज सिर्फ़ क्लिनिक स्टाफ़ के लिए है।"),
    ("That page is for doctors only.", "वह पेज सिर्फ़ डॉक्टरों के लिए है।"),
    # typing hints (placeholders)
    ("Start typing, or write any name", "लिखना शुरू करें, या कोई भी नाम लिखें"),
    ("1st dose", "पहली खुराक"),
    ("Hospital, batch number or anything else", "अस्पताल, बैच नंबर या कुछ और"),
    ("The email they sign in with", "वह ईमेल जिससे वे साइन इन करते हैं"),
    ("For example Papa or Mum", "जैसे पापा या मम्मी"),
    ("For example 2 roti, dal, sabzi, curd", "जैसे 2 रोटी, दाल, सब्ज़ी, दही"),
    ("For example Star Health, Ayushman Bharat", "जैसे स्टार हेल्थ, आयुष्मान भारत"),
    ("For example Medi Assist", "जैसे Medi Assist"),
    ("For example me, my wife and two children", "जैसे मैं, मेरी पत्नी और दो बच्चे"),
    # labels that screen readers read out (aria-label)
    ("Found in the app", "ऐप में मिला"),
    ("Remove the file", "फ़ाइल हटाएँ"),
    ("Glasses today", "आज के गिलास"),
    ("One glass less", "एक गिलास कम"),
    ("Active minutes in the last 7 days", "पिछले 7 दिनों में चलने के मिनट"),
)


_D = {}


def tr(text):
    """The app's own Hindi for one English line, as the page would show it (or the line itself)."""
    if not _D:
        _D.update(json.loads(A.hi_json()))
    return _D.get(H._hash(text or ""), text)


FIX = (("Share AK Healthcare", "एके हेल्थकेयर शेयर करें"),)  # the brand is "एके हेल्थकेयर" in Hindi (tab name of /share)


def _merge():
    simple = json.loads(__import__("ak_hisimple").HI)
    d0 = json.loads(H.HI)
    for en, hi in FIX:
        (simple if H._hash(en) in simple else d0)[H._hash(en)] = hi
    H.HI = json.dumps(d0, ensure_ascii=False, separators=(",", ":"))
    __import__("ak_hisimple").HI = json.dumps(simple, ensure_ascii=False, separators=(",", ":"))
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
