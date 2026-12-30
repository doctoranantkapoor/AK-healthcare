"""Front page and public pages (improvement run 2026-12-31 2:43 AM, detail audit 19).

Clinic websites that patients trust answer "where, when and can I trust you" on the first page (the NHS website's GP
surgery pages, Google's guide for medical listings, the 2026 pediatric homepage audit). Our front page showed the clinic's
four services and a map button, but not the address, the days or the clinic's registration. So:

- find_card(): "How to get there" on the front page's "At Kapoor Clinic" section: the clinic's address, the booking times
  with "Closed on Sunday" (the same line as /clinic and the doctor pages) and "Registered clinic RMEE2108430".
- The footer (every page) links "Our doctors" and "Our clinic".
- Small out-of-date lines: the front page said the international video call was only with Dr. Anil Kapoor (both doctors
  since 13 Dec); /about said patients "book and pay ... online" (clinic visits are paid in cash since 15 Dec).
- Hindi (fixed where those lines live, ak_front.FRONT_HI and ak_paylater): "What is AK Healthcare?" used the English
  brand; the Terms line about payments had English page names.

No database change. Test: tests/test_public.py.
"""
import json

import ak_app as A
import ak_home as H


def find_card():
    return ('<div class="card fr-find" id="findus"><h3>How to get there</h3>'
            f'<p class="cl-addr"><b>{A.CLINIC_NAME}</b><br><span>{A.CLINIC_ADDR}</span></p>'
            f'<p class="muted sm">{A.ak_slots.TIMES_LINE}</p>'
            f'<p class="muted sm"><span>Registered clinic</span> <span class="mono">{A.CLINIC_REG}</span></p></div>')


A.CSS_PARTS.append(".fr-find p{margin:6px 0}.fr-find h3{margin-bottom:4px}")

# New lines (added only where the app has no Hindi yet).
HI_PAIRS = (
    ("Registered clinic", "रजिस्टर्ड क्लिनिक"),
    ("International video call with Dr. Anil Kapoor or Dr. Siddharth Kapoor",
     "डॉ. अनिल कपूर या डॉ. सिद्धार्थ कपूर के साथ अंतरराष्ट्रीय वीडियो कॉल"),
    ("Keep your blood pressure, sugar and other readings, get medicine reminders, store your reports, ask our AI helper "
     "general health questions, and book clinic visits and video calls with our doctors.",
     "अपना बीपी, शुगर और दूसरी रीडिंग रखें, दवा की याद पाएँ, अपनी रिपोर्ट सँभालें, हमारे एआई से सेहत के आम सवाल पूछें, "
     "और हमारे डॉक्टरों के साथ क्लिनिक विज़िट और वीडियो कॉल बुक करें।"),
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
