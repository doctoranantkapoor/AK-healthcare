"""How to get ready for an X-ray or ultrasound at Kapoor Clinic (owner 2026-12-29: "Yes" to the improvement run's
question; I-MED, RadNet and Radiology Ltd show the preparation for each test).

* /scans: the "Before you come" card gets a "How to get ready" part (X-ray, then each kind of ultrasound), with a
  link to it under the booking form.
* Each of the patient's own upcoming times shows only the steps for that test, picked from the body part they typed
  (or "This is a pregnancy ultrasound"). Unknown part: a link to the card.
* The clinic's "confirmed" notification says "See how to get ready in the app."
Plain steps only. No medicine is ever named (no-blame rule): "Have diabetes? Ask your doctor before you stay without
food." The doctors should read the steps once; the clinic may tell a patient something different. No database change.
"""
import json
import re

import ak_home as H

X1 = "Most X-rays need nothing special."
X2 = "Wear clothes without metal near the part: no zips, hooks or metal buttons. The clinic may give you a gown."
X3 = "Take off jewellery, a watch and hair clips before the X-ray."
FAST = "Do not eat anything for 6 hours before your time. You may drink plain water."
FULL = ("Come with a full bladder: drink 4 to 5 glasses of water (about 1 litre) 1 hour before your time. "
        "Do not pass urine until the scan is over.")
SUGAR = "Have diabetes? Ask your doctor before you stay without food."
PREG = "In the first 3 months of pregnancy, come with a full bladder. Later, nothing special is needed."
NONE = "Nothing special is needed for this ultrasound."
CLINIC_SAYS = "The clinic may tell you something different for your test. Then do what the clinic says."
UNSURE = "Not sure what to do for your test?"
SEE = "See How to get ready"

# the card's ultrasound rows: (who it is for, what to do)
ROWS = (
    ("Whole tummy (abdomen)", "Do not eat for 6 hours before. Come with a full bladder."),
    ("Liver or gall bladder", "Do not eat for 6 hours before. You may drink plain water."),
    ("Lower tummy, bladder, kidneys, womb or prostate", "Come with a full bladder."),
    ("Pregnancy, first 3 months", "Come with a full bladder. Later in pregnancy, nothing special is needed."),
    ("Neck, thyroid, breast, muscles or a lump", "Nothing special is needed."),
)
BLADDER = "Full bladder:"
BLADDER_HOW = ("Drink 4 to 5 glasses of water (about 1 litre) 1 hour before your time. "
               "Do not pass urine until the scan is over.")

# words patients type in "Which part of the body?" (English, Hinglish, Hindi)
_UPPER = re.compile(r"upper\s+(abdomen|tummy|belly|stomach)|liver|\bgall|pancrea|spleen|jigar|लीवर|लिवर|जिगर|पित्त|तिल्ली")
_PELVIS = re.compile(r"pelvi|lower\s+(abdomen|tummy|belly|stomach)|bladder|urin|uter|womb|ovar|prostat|kidney|renal|\bkub\b"
                     r"|पेशाब|मूत्र|बच्चेदानी|गर्भाशय|अंडाशय|प्रोस्टेट|किडनी|गुर्द|पेडू|निचला पेट")
_WHOLE = re.compile(r"whole|abdom|tummy|belly|stomach|\bpet\b|पेट|उदर")
_PREG = re.compile(r"pregnan|\bbaby\b|foetus|fetus|गर्भ|प्रेग|बच्चे की")
_NONE = re.compile(r"\b(neck|thyroid|breast|muscle|lump|swelling|knee|shoulder|joint|arm|leg|hand|foot|feet|scrot|testi|eye|skin)"
                   r"|गला|गर्दन|थायराइड|स्तन|गांठ|गाँठ|सूजन|घुटन|कंधा|जोड़")


def group(kind, part="", pregnancy=False):
    """Which preparation a booked test needs: xray, whole, upper, pelvis, preg, none, or None (we can't tell)."""
    if kind == "xray":
        return "xray"
    s = re.sub(r"gall[\s-]*bladder", " gall ", (part or "").lower())
    if pregnancy or _PREG.search(s):
        return "preg"
    up, pv = bool(_UPPER.search(s)), bool(_PELVIS.search(s))
    rest = re.sub(r"(upper|lower)\s+(abdomen|tummy|belly|stomach)|निचला पेट", " ", s)
    if (up and pv) or _WHOLE.search(rest):
        return "whole"
    if up:
        return "upper"
    if pv:
        return "pelvis"
    if _NONE.search(s):
        return "none"
    return None


STEPS = {"xray": (X2, X3), "whole": (FAST, FULL, SUGAR), "upper": (FAST, SUGAR), "pelvis": (FULL,),
         "preg": (PREG,), "none": (NONE,)}


def booking_html(r):
    """Under one of the patient's own upcoming X-ray or ultrasound times."""
    g = group(r.get("kind"), r.get("part") or "", bool(r.get("pregnancy")))
    if g is None:
        return (f'<div class="sp-mine"><span>{UNSURE}</span> <a href="#prep">{SEE}</a></div>')
    lis = "".join(f"<li><span>{s}</span></li>" for s in STEPS[g])
    return f'<div class="sp-mine"><b>How to get ready</b><ul>{lis}</ul></div>'


def form_link():
    return f'<p class="muted sm" style="margin:-4px 0 2px"><a href="#prep">How to get ready for your test</a></p>'


def section():
    """Inside the "Before you come" card on /scans (one card, not a second one)."""
    rows = "".join(f'<div class="sp-r"><b>{a}</b><span>{b}</span></div>' for a, b in ROWS)
    return (
        '<div id="prep" class="sp-sec"><h3>How to get ready</h3>'
        '<div class="sp-k">X-ray</div>'
        f'<ul class="mperks"><li><span>{X1}</span></li><li><span>{X2}</span></li><li><span>{X3}</span></li></ul>'
        f'<div class="sp-k">Ultrasound</div><div class="sp-rows">{rows}</div>'
        f'<div class="sp-box"><b>{BLADDER}</b> <span>{BLADDER_HOW}</span></div>'
        f'<p class="muted sm" style="margin-top:10px"><span>{SUGAR}</span> <span>{CLINIC_SAYS}</span></p></div>'
    )


CONFIRM_LINE = " See how to get ready in the app."

CSS = """
.sp-sec{margin-top:14px;padding-top:12px;border-top:1px solid var(--line);scroll-margin-top:80px}
.sp-k{font-weight:800;font-size:15px;margin:12px 0 4px;color:#5C1029}
.sp-rows{display:flex;flex-direction:column;gap:8px}
.sp-r{display:flex;flex-direction:column;gap:2px;border:1px solid var(--line);border-radius:12px;padding:9px 12px;background:#fff}
.sp-r b{font-size:14.5px}.sp-r span{font-size:14px;color:var(--muted)}
.sp-box{margin-top:10px;background:#FFF8F4;border:1.5px solid #E9A21E;border-radius:12px;padding:9px 12px;font-size:14px}
.sp-mine{margin-top:8px;background:#FFF8F4;border:1px solid #F0D9E0;border-radius:12px;padding:8px 11px;font-size:14px}
.sp-mine ul{margin:4px 0 0;padding-left:18px}.sp-mine li{margin:2px 0}
"""

HI_PAIRS = (
    ("How to get ready", "कैसे तैयारी करें"),
    ("How to get ready for your test", "अपनी जाँच की तैयारी कैसे करें"),
    (X1, "ज़्यादातर एक्स-रे के लिए कोई खास तैयारी नहीं चाहिए।"),
    (X2, "जिस हिस्से का एक्स-रे है, वहाँ धातु वाले कपड़े न पहनें: ज़िप, हुक या धातु के बटन नहीं। क्लिनिक आपको गाउन दे सकता है।"),
    (X3, "एक्स-रे से पहले गहने, घड़ी और बालों की क्लिप उतार दें।"),
    (FAST, "अपने समय से 6 घंटे पहले से कुछ न खाएँ। सादा पानी पी सकते हैं।"),
    (FULL, "पेशाब रोककर आएँ: अपने समय से 1 घंटा पहले 4 से 5 गिलास पानी (लगभग 1 लीटर) पिएँ। जाँच पूरी होने तक पेशाब न करें।"),
    (SUGAR, "शुगर है? भूखे रहने से पहले अपने डॉक्टर से पूछ लें।"),
    (PREG, "प्रेग्नेंसी के पहले 3 महीनों में पेशाब रोककर आएँ। बाद में कोई खास तैयारी नहीं चाहिए।"),
    (NONE, "इस अल्ट्रासाउंड के लिए कोई खास तैयारी नहीं चाहिए।"),
    (CLINIC_SAYS, "आपकी जाँच के लिए क्लिनिक कुछ और बता सकता है। तब वही करें जो क्लिनिक कहे।"),
    (UNSURE, "पता नहीं आपकी जाँच के लिए क्या करना है?"),
    (SEE, "देखें: कैसे तैयारी करें"),
    ("Whole tummy (abdomen)", "पूरा पेट"),
    ("Do not eat for 6 hours before. Come with a full bladder.", "6 घंटे पहले से कुछ न खाएँ। पेशाब रोककर आएँ।"),
    ("Liver or gall bladder", "लीवर या पित्त की थैली"),
    ("Do not eat for 6 hours before. You may drink plain water.", "6 घंटे पहले से कुछ न खाएँ। सादा पानी पी सकते हैं।"),
    ("Lower tummy, bladder, kidneys, womb or prostate", "निचला पेट, पेशाब की थैली, किडनी, बच्चेदानी या प्रोस्टेट"),
    ("Come with a full bladder.", "पेशाब रोककर आएँ।"),
    ("Pregnancy, first 3 months", "प्रेग्नेंसी, पहले 3 महीने"),
    ("Come with a full bladder. Later in pregnancy, nothing special is needed.",
     "पेशाब रोककर आएँ। प्रेग्नेंसी के बाद के महीनों में कोई खास तैयारी नहीं चाहिए।"),
    ("Neck, thyroid, breast, muscles or a lump", "गला, थायराइड, स्तन, मांसपेशियाँ या कोई गांठ"),
    ("Nothing special is needed.", "कोई खास तैयारी नहीं चाहिए।"),
    (BLADDER, "पेशाब रोककर आने का मतलब:"),
    (BLADDER_HOW, "अपने समय से 1 घंटा पहले 4 से 5 गिलास पानी (लगभग 1 लीटर) पिएँ। जाँच पूरी होने तक पेशाब न करें।"),
)


def _merge_hi():
    H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))


_merge_hi()
