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

Link previews (improvement run 2026-12-31 10:43 AM, detail audit 20): "Share this doctor" and "Share the clinic" send a
link, but every page had the same one-line description and no picture, so WhatsApp showed a bare "AK Healthcare" box.
Zocdoc, Practo and the NHS pages give each doctor's page its own preview. head_meta() (hooked as A.HEAD_META) adds a
description, the Open Graph title/description/picture and the page address: the doctor's photo and real qualifications
(from doctor_profiles, never made up) on /doctors/<key>, the app icon elsewhere. WhatsApp makes the preview on the
sender's phone. Every other page keeps only the description; nothing private is ever put in a preview.

No database change. Test: tests/test_public.py.
"""
import json

from flask import g, request

import ak_app as A
import ak_home as H


def find_card():
    return ('<div class="card fr-find" id="findus"><h3>How to get there</h3>'
            f'<p class="cl-addr"><b>{A.CLINIC_NAME}</b><br><span>{A.CLINIC_ADDR}</span></p>'
            f'<p class="muted sm">{A.ak_slots.TIMES_LINE}</p>'
            f'<p class="muted sm"><span>Registered clinic</span> <span class="mono">{A.CLINIC_REG}</span></p></div>')


A.CSS_PARTS.append(".fr-find p{margin:6px 0}.fr-find h3{margin-bottom:4px}")

SITE = "https://akhealthcare.site"
DESC = "AK Healthcare: your private health companion."
WHERE = "Kapoor Clinic, Palia Kalan"
# Public pages that get a link preview: path -> (title, description). Doctor pages are made in _doctor().
PREVIEWS = {
    "/": ("AK Healthcare · Kapoor Clinic",
          "Your doctor and dentist, in your phone. See Dr. Anil Kapoor or Dr. Siddharth Kapoor by video call or at "
          f"{WHERE}. Medicine reminders and your health records in one free app."),
    "/doctors": ("Our doctors · AK Healthcare",
                 f"Dr. Anil Kapoor and Dr. Siddharth Kapoor at {WHERE}. See free times and book a video call or a clinic visit."),
    "/clinic": ("Kapoor Clinic · AK Healthcare",
                "Kapoor Clinic, opposite Kamal Cinema, Palia Kalan, Kheri: check-ups, teeth, X-ray and ultrasound. "
                "Closed on Sunday. Book in the AK Healthcare app."),
}


def _attr(v):
    return A.esc(" ".join(str(v).split()))


def _doctor(key):
    D = __import__("ak_doctors")
    if key not in D.DOCS:
        return None
    name, role = D.DOCS[key][0], D.DOCS[key][1]
    quals = (D.prof(key).get("qualifications") or "").strip()
    who = f"{name}, {quals}" if quals else f"{name}, {role.lower()}"
    pic = D.photo(key)
    return (f"{name} · AK Healthcare",
            f"{who}. Video call or clinic visit at {WHERE}. See free times and book in the AK Healthcare app.",
            (SITE + pic, 480, 480) if pic else None)


def head_meta():
    """The page's description plus a link preview for the public pages people share."""
    try:
        path = request.path.rstrip("/") or "/"
    except RuntimeError:
        return f'<meta name="description" content="{DESC}">'
    got = None
    if path.startswith("/doctors/") and path.count("/") == 2:
        got = _doctor(path.split("/")[2])
    elif path in PREVIEWS:
        got = PREVIEWS[path] + (None,)
    if not got:
        return f'<meta name="description" content="{DESC}">'
    title, desc, pic = got
    pic = pic or (SITE + "/icon-512.png", 512, 512)
    url = SITE + ("" if path == "/" else path)
    return (f'<meta name="description" content="{_attr(desc)}">'
            '<meta property="og:type" content="website"><meta property="og:site_name" content="AK Healthcare">'
            f'<meta property="og:title" content="{_attr(title)}"><meta property="og:description" content="{_attr(desc)}">'
            f'<meta property="og:url" content="{url}"><meta property="og:image" content="{pic[0]}">'
            f'<meta property="og:image:width" content="{pic[1]}"><meta property="og:image:height" content="{pic[2]}">'
            '<meta name="twitter:card" content="summary">'
            f'<link rel="canonical" href="{url}">')


A.HEAD_META = head_meta

# New lines (added only where the app has no Hindi yet).
HI_PAIRS = (
    ("Registered clinic", "रजिस्टर्ड क्लिनिक"),
    ("Your prescription in the app", "आपका पर्चा ऐप में"),
    ("Its medicines go into My medicines by themselves, with a reminder for each dose.",
     "उसकी दवाएँ अपने-आप ‘मेरी दवाएँ’ में जुड़ जाती हैं, हर खुराक की याद के साथ।"),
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
