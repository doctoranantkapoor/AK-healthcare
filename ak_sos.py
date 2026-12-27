"""Emergency number 108 (owner 2026-12-22: "Change emergency 112 to 108", then "Yes" to making it live).

Every "Call 112" in the app now says 108, India's ambulance number, so lines that said "ambulance or police" now say
"ambulance". Patients outside India still get their own country's number (ak_world.SOS), or 112 where the list has
none (ak_world.here_sos); someone in India on a foreign VPN keeps 108 (the phone's clock decides).

The Hindi lines below are the app's existing Hindi for each changed English line, with the new number, because the
Hindi dictionary is keyed by the English text and a changed English line would otherwise show in English.
"""
import json
import ak_app as A
import ak_home as H

NUM = "108"

HI_PAIRS = (
    ("AK Healthcare keeps your own records and does not diagnose. If you feel very unwell, call a doctor or 108.",
     "AK Healthcare आपके अपने रिकॉर्ड रखता है और बीमारी की पहचान नहीं करता। अगर आप बहुत बीमार महसूस करें, तो डॉक्टर को बुलाएँ या 108 पर कॉल करें।"),
    ("Call 108",
     "108 पर कॉल करें"),
    ("Call 108 right away. Do not wait for the app.",
     "तुरंत 108 पर कॉल करें। ऐप का इंतज़ार न करें।"),
    ("Chest pain, breathing trouble or fainting: call 108",
     "सीने में दर्द, साँस फूलना या बेहोशी: 108 पर कॉल करें"),
    ("Do not wait for a booking. Call 108 now.",
     "बुकिंग का इंतज़ार न करें। अभी 108 पर कॉल करें।"),
    ("Emergency · 108",
     "इमरजेंसी · 108"),
    ("For any medicine, I will ask my doctor. In an emergency I will call 108.",
     "किसी भी दवा के लिए अपने डॉक्टर से पूछना है। इमरजेंसी में 108 पर कॉल करना है।"),
    ("General information only. It is not a diagnosis. In an emergency call 108.",
     "यह सिर्फ़ आम जानकारी है, डॉक्टर की जाँच नहीं। इमरजेंसी में 108 पर कॉल करें।"),
    ("If it is very bad or sudden, call 108.",
     "अगर बहुत ज़्यादा या अचानक हो, तो 108 पर कॉल करें।"),
    ("If you feel shaky, sweaty, confused or faint, act as Dr. Anil Kapoor has advised and call him, or call 108 if you cannot stay awake or think clearly.",
     "अगर आपको कंपकंपी, पसीना, उलझन या बेहोशी जैसा लगे, तो डॉ. अनिल कपूर की दी हुई सलाह मानें और उन्हें कॉल करें, या अगर आप जागे नहीं रह पा रहे या साफ़ सोच नहीं पा रहे, तो 108 पर कॉल करें।"),
    ("If you have a heart or lung problem, are pregnant, or are just starting after a long break, ask your doctor what is safe. Stop and call 108 if you get chest pain, feel faint or are very short of breath.",
     "अगर आपको दिल या फेफड़ों की समस्या है, आप गर्भवती हैं, या लंबे समय बाद शुरू कर रहे हैं, तो अपने डॉक्टर से पूछें कि क्या सुरक्षित है। सीने में दर्द, बेहोशी जैसा लगे या साँस बहुत फूले, तो रुकें और 108 पर कॉल करें।"),
    ("In an emergency, call 108. Do not wait for an appointment.",
     "इमरजेंसी में 108 पर कॉल करें। बुकिंग का इंतज़ार न करें।"),
    ("It is not a diagnosis. In an emergency call 108.",
     "यह बीमारी की पहचान नहीं है। इमरजेंसी में 108 पर कॉल करें।"),
    ("Tell us if something went wrong, or what would make AK Healthcare better. Please do not write medical emergencies here. For those call 108.",
     "बताइए कुछ गड़बड़ हुई, या AK Healthcare को और बेहतर कैसे बनाया जाए। कृपया यहाँ मेडिकल इमरजेंसी न लिखें। उसके लिए 108 पर कॉल करें।"),
    ("The app and its AI give general information only. They do not diagnose any illness. Always talk to a doctor about your health. In an emergency call 108.",
     "ऐप और उसका एआई सिर्फ़ सामान्य जानकारी देते हैं। वे किसी बीमारी की पहचान नहीं करते। अपनी सेहत के बारे में हमेशा डॉक्टर से बात करें। आपातकाल में 108 पर कॉल करें।"),
    ("The doctor will read your question and the AI answer. You will get a notification when they reply. In an emergency call 108, do not wait.",
     "डॉक्टर आपका सवाल और AI का जवाब पढ़ेंगे। जवाब आने पर आपको नोटिफ़िकेशन मिलेगा। आपात स्थिति में 108 पर कॉल करें, इंतज़ार न करें।"),
    ("This is general health information, not advice for you personally. Do not start, stop or change a medicine because of an article. For your own health, book a consultation. In an emergency, call 108.",
     "यह सेहत की आम जानकारी है, आपके लिए निजी सलाह नहीं। किसी लेख की वजह से कोई दवा शुरू, बंद या बदलें नहीं। अपनी सेहत के लिए कंसल्टेशन बुक करें। इमरजेंसी में 108 पर कॉल करें।"),
    ("This is not a diagnosis. For bad pain, a swollen face or bleeding that does not stop, see a dentist today or call 108.",
     "यह निदान नहीं है। तेज़ दर्द, चेहरे पर सूजन या न रुकने वाले खून में आज ही दंत चिकित्सक से मिलें या 108 पर कॉल करें।"),
    ("Trouble breathing or swallowing, or swelling that spreads to the eye or neck: call 108 now.",
     "साँस लेने या निगलने में दिक्कत हो, या सूजन आँख या गले तक फैले: अभी 108 पर कॉल करें।"),
    ("Trouble breathing, very heavy bleeding or fainting: call 108 now.",
     "साँस लेने में दिक्कत, बहुत ज़्यादा खून बहना या बेहोशी: अभी 108 पर कॉल करें।"),
    ("Written by your doctor after your consultation. Take medicines only as written here. If you feel worse, contact the clinic, and in an emergency call 108.",
     "डॉक्टर ने आपको देखने के बाद यह लिखा है। दवा सिर्फ़ वैसे ही लें जैसे यहाँ लिखी है। तबीयत बिगड़े तो क्लिनिक से बात करें, और इमरजेंसी में 108 पर कॉल करें।"),
    ("You can have up to 3 questions waiting at a time. In an emergency call 108, do not wait for a reply.",
     "एक समय में आपके 3 सवाल इंतज़ार में रह सकते हैं। आपात स्थिति में 108 पर कॉल करें, जवाब का इंतज़ार न करें।"),
    ("You can move or cancel a booking from My video calls. In an emergency, call 108. Do not wait for a video call.",
     "आप मेरे वीडियो कॉल से बुकिंग बदल या रद्द कर सकते हैं। आपात स्थिति में 108 पर कॉल करें। वीडियो कॉल का इंतज़ार न करें।"),
    ("Call 108 for an ambulance.",
     "एम्बुलेंस के लिए 108 पर कॉल करें।"),
    ("Ambulance",
     "एम्बुलेंस"),
    ("Do not wait for a reply. For an ambulance, call",
     "जवाब का इंतज़ार न करें। एम्बुलेंस के लिए तुरंत"),
    ("right away.",
     "पर कॉल करें।"),
    ("If this is happening now, call 108 first.",
     "अगर यह अभी हो रहा है, तो पहले 108 पर कॉल करें।"),
)


def _merge():
    """Add our Hindi only where the app has none yet (existing wording wins)."""
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
