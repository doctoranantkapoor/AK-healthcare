"""After-care sheets: simple steps for home after a treatment (added 2026-12-08, idea from Clove Dental's pre- and
post-treatment instructions and the "after visit summary" care pages in MyChart and One Medical).

- The doctor ticks up to 4 sheets in the visit-notes writer (/notes/<booking>/write). They are saved as keys in
  visit_notes.care (migration 20261208060000_visit_notes_care: only these keys, at most 4) and shown under the notes
  and prescription, in print too.
- Everyone can read them at /aftercare and /aftercare/<key> (no sign-in), like the doctors' articles.
- No-blame rule: a sheet never names, doses or changes a medicine. It only says "take only the medicines your doctor
  prescribed, exactly as written". Danger signs send people to the clinic or to 112.
- Every sentence has its Hindi here (HI_SHEETS); they are merged into ak_home.HI at import.
A doctor should read these once (they are general steps; the doctor's own advice always comes first).
"""
import json

from flask import abort, g

import ak_app as A
import ak_home
from ak_app import app
from ak_plus import maybe_user

I_TOOTH = ("M7 3C4.5 3 3 5 3 7.5c0 3 1.5 4.5 2 7.5.4 2.6 1 6 2.5 6s1.8-4 2.5-6c.3-.8.7-1 2-1s1.7.2 2 1c.7 2 1 6 2.5 6s2.1-3.4"
           " 2.5-6c.5-3 2-4.5 2-7.5C21 5 19.5 3 17 3c-2 0-3 1-5 1S9 3 7 3z")
I_BAND = "M4.5 14.5l10-10a3.5 3.5 0 0 1 5 5l-10 10a3.5 3.5 0 0 1-5-5zM9 9l6 6M11 12h.01M13 10h.01M12 14h.01M14 12h.01"

MEDS_DOC = ("Take only the medicines your doctor prescribed, exactly as written.",
            "सिर्फ़ वही दवाएँ लें जो आपके डॉक्टर ने लिखी हैं, ठीक वैसे ही जैसे लिखा है।")
URGENT_GEN = ("Trouble breathing, very heavy bleeding or fainting: call 112 now.",
              "साँस लेने में दिक्कत, बहुत ज़्यादा खून बहना या बेहोशी: अभी 112 पर कॉल करें।")
URGENT_MOUTH = ("Trouble breathing or swallowing, or swelling that spreads to the eye or neck: call 112 now.",
                "साँस लेने या निगलने में दिक्कत हो, या सूजन आँख या गले तक फैले: अभी 112 पर कॉल करें।")

# key: (title, short line, icon, dental?, what to do, come back if, urgent line). Each text is (English, Hindi).
SHEETS = {
    "extraction": (
        ("After a tooth is taken out", "दाँत निकलवाने के बाद"),
        ("Bleeding, swelling, food and cleaning", "खून, सूजन, खाना और सफ़ाई"), I_TOOTH, True,
        (("Bite firmly on the cotton pad for 30 to 45 minutes.", "रुई के पैड को 30 से 45 मिनट तक कसकर दबाकर रखें।"),
         ("For the first 24 hours, do not spit, rinse or drink through a straw.", "पहले 24 घंटे थूकें नहीं, कुल्ला न करें और स्ट्रॉ से न पिएँ।"),
         ("Do not smoke, chew tobacco or gutkha, or drink alcohol for at least 2 days.",
          "कम से कम 2 दिन धूम्रपान न करें, तंबाकू या गुटखा न खाएँ और शराब न पिएँ।"),
         ("On the first day, hold a cold pack on the cheek for 10 minutes at a time.", "पहले दिन गाल पर ठंडी सिकाई 10-10 मिनट करें।"),
         ("Eat soft, cool food and chew on the other side. Avoid hot drinks today.",
          "नरम और ठंडा खाना खाएँ और दूसरी तरफ़ से चबाएँ। आज गरम पेय न लें।"),
         ("From the next day, rinse gently with warm salt water after meals.",
          "अगले दिन से खाने के बाद गुनगुने नमक के पानी से धीरे से कुल्ला करें।"),
         ("Do not touch the gap with your tongue or fingers.", "खाली जगह को जीभ या उंगली से न छुएँ।"),
         MEDS_DOC),
        (("Bleeding does not stop after 1 hour of biting on a clean pad.", "साफ़ पैड पर 1 घंटा दबाने के बाद भी खून बंद न हो।"),
         ("Pain or swelling gets worse after the third day.", "तीसरे दिन के बाद दर्द या सूजन बढ़ जाए।"),
         ("You have fever, pus, or a bad taste or smell.", "बुखार हो, मवाद आए, या मुँह में बुरा स्वाद या बदबू हो।")),
        URGENT_MOUTH),
    "rct": (
        ("After root canal treatment", "रूट कैनाल इलाज के बाद"),
        ("Eating, soreness and the next visit", "खाना, हल्का दर्द और अगली विज़िट"), I_TOOTH, True,
        (("Do not eat until the numbness has gone, so you do not bite your cheek or tongue.",
          "सुन्नपन जाने तक कुछ न खाएँ, ताकि गाल या जीभ न कटे।"),
         ("Do not chew hard food on this tooth until it has its final filling or cap.",
          "जब तक इस दाँत पर पक्की फिलिंग या कैप न लग जाए, इससे सख़्त चीज़ न चबाएँ।"),
         ("Some soreness for a few days is normal.", "कुछ दिन हल्का दर्द होना सामान्य है।"),
         ("Keep brushing and cleaning this tooth gently.", "इस दाँत को भी धीरे-धीरे ब्रश करते और साफ़ रखते रहें।"),
         ("Come to every appointment. A tooth without its cap can break.", "हर अपॉइंटमेंट पर आएँ। बिना कैप वाला दाँत टूट सकता है।"),
         MEDS_DOC),
        (("Swelling in the gum or face.", "मसूड़े या चेहरे पर सूजन आए।"),
         ("Pain gets worse instead of better.", "दर्द कम होने के बजाय बढ़ता जाए।"),
         ("The temporary filling falls out.", "कच्ची (अस्थायी) फिलिंग निकल जाए।"),
         ("Your bite feels high or uneven.", "दाँत बंद करने पर दाँत ऊँचा या असमान लगे।")),
        URGENT_MOUTH),
    "filling": (
        ("After a filling", "फिलिंग के बाद"),
        ("Numbness, chewing and sensitivity", "सुन्नपन, चबाना और ठंडा-गरम लगना"), I_TOOTH, True,
        (("Do not eat until the numbness has gone.", "सुन्नपन जाने तक कुछ न खाएँ।"),
         ("If you had a silver filling, chew on the other side for 24 hours.", "अगर चाँदी वाली फिलिंग हुई है, तो 24 घंटे दूसरी तरफ़ से चबाएँ।"),
         ("Some sensitivity to cold or sweet for a few days is normal.", "कुछ दिन ठंडा या मीठा लगना सामान्य है।"),
         ("Brush twice a day and clean between your teeth.", "दिन में दो बार ब्रश करें और दाँतों के बीच साफ़ करें।")),
        (("Pain on biting that does not go away.", "चबाने पर दर्द हो जो न जाए।"),
         ("The filling feels high, rough or sharp.", "फिलिंग ऊँची, खुरदरी या नुकीली लगे।"),
         ("A piece breaks or falls out.", "फिलिंग का टुकड़ा टूटे या निकल जाए।"),
         ("Pain that keeps you awake at night.", "दर्द की वजह से रात में नींद न आए।")),
        URGENT_MOUTH),
    "scaling": (
        ("After teeth cleaning", "दाँतों की सफ़ाई के बाद"),
        ("Sore gums, sensitivity and daily care", "मसूड़ों में दर्द, ठंडा लगना और रोज़ की देखभाल"), I_TOOTH, True,
        (("Gums may bleed a little and feel sore for 1 to 2 days.", "1 से 2 दिन मसूड़ों से थोड़ा खून आ सकता है और दर्द रह सकता है।"),
         ("Teeth may feel sensitive to cold for a few days.", "कुछ दिन दाँतों में ठंडा लग सकता है।"),
         ("Brush gently twice a day with a soft brush.", "दिन में दो बार मुलायम ब्रश से धीरे-धीरे ब्रश करें।"),
         ("Clean between your teeth every day.", "रोज़ दाँतों के बीच साफ़ करें।"),
         ("Rinse with warm salt water if the gums are sore.", "मसूड़ों में दर्द हो तो गुनगुने नमक के पानी से कुल्ला करें।"),
         ("Stay away from tobacco and gutkha: they harm the gums.", "तंबाकू और गुटखे से दूर रहें: इनसे मसूड़े ख़राब होते हैं।")),
        (("Bleeding does not stop.", "खून बंद न हो।"),
         ("Swelling or pain gets worse.", "सूजन या दर्द बढ़ जाए।")),
        URGENT_MOUTH),
    "denture": (
        ("With new dentures", "नए नकली दाँत (डेंचर) के साथ"),
        ("Sore spots, eating, cleaning and night", "दर्द वाली जगह, खाना, सफ़ाई और रात"), I_TOOTH, True,
        (("Sore spots in the first days are normal. Do not try to fix the denture yourself.",
          "शुरू के दिनों में कुछ जगह दर्द होना सामान्य है। डेंचर को ख़ुद ठीक करने की कोशिश न करें।"),
         ("Start with soft food cut into small pieces, and chew on both sides.", "छोटे टुकड़ों में कटा नरम खाना खाएँ और दोनों तरफ़ से चबाएँ।"),
         ("Take the denture out at night, unless your dentist told you otherwise.", "रात में डेंचर निकाल दें, जब तक डेंटिस्ट ने कुछ और न कहा हो।"),
         ("Clean it every day with a soft brush and water, and keep it in clean water.",
          "रोज़ मुलायम ब्रश और पानी से साफ़ करें और साफ़ पानी में रखें।"),
         ("Never use hot water: it can bend the denture.", "कभी गरम पानी न लगाएँ: इससे डेंचर टेढ़ा हो सकता है।"),
         ("Brush your gums and tongue too.", "मसूड़ों और जीभ को भी ब्रश करें।")),
        (("A sore spot does not heal in a week.", "कोई छाला या घाव एक हफ़्ते में ठीक न हो।"),
         ("The denture is loose, cracked or broken.", "डेंचर ढीला हो, उसमें दरार आए या टूट जाए।")),
        URGENT_GEN),
    "wound": (
        ("Care of a wound with stitches", "टाँकों वाले घाव की देखभाल"),
        ("Dressing, washing and when the stitches come out", "पट्टी, धोना और टाँके कब कटेंगे"), I_BAND, False,
        (("Keep the dressing clean and dry for 2 days.", "2 दिन तक पट्टी साफ़ और सूखी रखें।"),
         ("After that, wash gently with clean water and pat dry.", "उसके बाद साफ़ पानी से धीरे से धोएँ और थपथपाकर सुखाएँ।"),
         ("Do not pull or scratch the stitches.", "टाँकों को न खींचें और न खुजाएँ।"),
         ("Come back on the day the doctor gave you to remove the stitches.", "टाँके कटवाने के लिए डॉक्टर के बताए दिन पर आएँ।"),
         MEDS_DOC),
        (("More redness, heat, swelling or pain.", "लाली, गर्माहट, सूजन या दर्द बढ़ जाए।"),
         ("Pus or a bad smell.", "मवाद आए या बदबू आए।"),
         ("Fever.", "बुखार आए।"),
         ("The wound opens, or red lines spread from it.", "घाव खुल जाए, या उससे लाल लकीरें फैलें।")),
        URGENT_GEN),
}
MAX = 4
KEYS = tuple(SHEETS)

WORDS = (
    ("Care at home", "घर पर देखभाल"),
    ("After-care at home", "घर पर इलाज के बाद की देखभाल"),
    ("Simple steps from our doctors for the days after a treatment.", "इलाज के बाद के दिनों के लिए हमारे डॉक्टरों के आसान निर्देश।"),
    ("Your doctor can also add these steps to your visit notes.", "आपके डॉक्टर ये निर्देश आपके विज़िट नोट्स में भी जोड़ सकते हैं।"),
    ("Teeth", "दाँत"), ("Wounds", "घाव"),
    ("What to do", "क्या करें"),
    ("Call the clinic or come back if", "क्लिनिक को बताएँ या वापस आएँ अगर"),
    ("These are general steps. If your doctor told you something different, follow your doctor.",
     "ये आम निर्देश हैं। अगर आपके डॉक्टर ने कुछ अलग बताया है, तो डॉक्टर की बात मानें।"),
    ("For you to read at home after your treatment.", "इलाज के बाद घर पर पढ़ने के लिए।"),
    ("All after-care sheets", "बाद की देखभाल के सभी पन्ने"),
    ("Book a visit", "विज़िट बुक करें"),
    ("Print", "प्रिंट करें"),
    ("Care at home from your doctor", "आपके डॉक्टर की ओर से घर पर देखभाल"),
    ("After-care steps for the patient", "मरीज़ के लिए बाद की देखभाल के निर्देश"),
    ("(optional, up to 4)", "(ज़रूरी नहीं, 4 तक)"),
    ("See", "देखें"),
    ("They appear under the prescription, in English or Hindi, and print with it.",
     "ये पर्चे के नीचे अंग्रेज़ी या हिंदी में दिखते हैं और उसके साथ प्रिंट होते हैं।"),
    ("after-care sheet", "देखभाल का पन्ना"), ("after-care sheets", "देखभाल के पन्ने"),
    ("Care at home after treatment", "इलाज के बाद घर पर देखभाल"),
    ("Steps after a tooth is out, a filling, stitches and more", "दाँत निकलने, फिलिंग, टाँकों और बाकी के बाद के निर्देश"),
)


def _pairs():
    for t, line, _i, _d, do, back, urgent in SHEETS.values():
        yield t
        yield line
        yield from do
        yield from back
        yield urgent
    yield from WORDS


HI_SHEETS = tuple(dict.fromkeys(_pairs()))
ak_home.HI = json.dumps({**json.loads(ak_home.HI), **{ak_home._hash(en): hi for en, hi in HI_SHEETS}},
                        ensure_ascii=False, separators=(",", ":"))

A.CSS_PARTS.append("""
.acs{display:flex;flex-direction:column;gap:12px}
.acs-card h3{display:flex;gap:10px;align-items:center;margin:0 0 4px}
.acs-card h3 .mi{flex:none}
.acs-card h4{margin:12px 0 4px;font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.acs-card ul{margin:0;padding-left:20px;display:flex;flex-direction:column;gap:6px}
.acs-card ul.bad li::marker{color:var(--brand)}
.acs-112{margin:12px 0 0;padding:10px 12px;border-radius:12px;background:#FBEEF2;color:#5C1029;font-weight:700}
.acpick{border:1px solid var(--line);border-radius:14px;padding:12px;display:flex;flex-direction:column;gap:8px;margin:0}
.acpick legend{font-weight:700;padding:0 4px}
.acpick label.acopt{flex-direction:row;align-items:center;gap:8px;font-weight:600}
.acpick label.acopt a{margin-left:auto}
@media print{body:has(.acs-page) header.bar,body:has(.acs-page) nav.tabs,body:has(.acs-page) .foot,body:has(.acs-page) .noprint{display:none!important}
.acs-card{break-inside:avoid;box-shadow:none}}
""")
A.PAGE_ICONS.setdefault("/aftercare", I_BAND)
A.PAGE_ICONS.setdefault("/aftercare/", I_BAND)
A.PAGE_SUBS.setdefault("/aftercare", "Simple steps from our doctors for the days after a treatment.")
A.PAGE_SUBS.setdefault("/aftercare/", "For you to read at home after your treatment.")


def clean(keys):
    """Valid sheet keys in the order given, no repeats, at most MAX."""
    return [k for k in dict.fromkeys(keys or []) if k in SHEETS][:MAX]


def title(key):
    return SHEETS[key][0][0]


def ico(d):
    return ('<span class="mi"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"'
            f' stroke-linejoin="round" aria-hidden="true"><path d="{d}"/></svg></span>')


def sheet_card(key, h="h3"):
    t, _line, icon, _d, do, back, urgent = SHEETS[key]
    return (f'<div class="card acs-card"><{h}>{ico(icon)}<span>{t[0]}</span></{h}>'
            '<h4>What to do</h4><ul>' + "".join(f"<li>{en}</li>" for en, _ in do) + "</ul>"
            '<h4>Call the clinic or come back if</h4><ul class="bad">' + "".join(f"<li>{en}</li>" for en, _ in back) + "</ul>"
            f'<p class="acs-112">{urgent[0]}</p></div>')


def sheets_html(keys):
    """Under the visit notes (and on their printout): the sheets the doctor picked."""
    keys = clean(keys)
    if not keys:
        return ""
    return ('<div class="acs acs-page" style="margin-top:14px"><h3>Care at home from your doctor</h3>'
            + "".join(sheet_card(k) for k in keys)
            + '<p class="muted sm">These are general steps. If your doctor told you something different, follow your doctor.</p></div>')


def writer_field(selected, doc):
    """Tick boxes in the visit-notes writer. Dr. Siddharth sees the dental sheets first, Dr. Anil the wound sheet."""
    sel = set(clean(selected))
    order = sorted(KEYS, key=lambda k: (SHEETS[k][3] != (doc == "sid"), KEYS.index(k)))
    opts = "".join(f'<label class="acopt"><input type="checkbox" name="care" value="{k}"{" checked" if k in sel else ""}>'
                   f'<span>{title(k)}</span><a class="link sm" href="/aftercare/{k}" target="_blank" rel="noopener">See</a></label>'
                   for k in order)
    return ('<fieldset class="acpick"><legend><span>After-care steps for the patient</span> <span class="muted sm">(optional, up to 4)</span></legend>'
            + opts + '<div class="muted sm">They appear under the prescription, in English or Hindi, and print with it.</div></fieldset>')


WRITER_JS = """<script>(function(){var b=[].slice.call(document.querySelectorAll('input[name=care]'));if(!b.length)return;
function f(){var n=b.filter(function(x){return x.checked}).length;b.forEach(function(x){x.disabled=!x.checked&&n>=""" + str(MAX) + """});}
b.forEach(function(x){x.addEventListener('change',f)});f();})();</script>"""


def card_line(keys):
    n = len(clean(keys))
    return f'{n} <span>{"after-care sheet" if n == 1 else "after-care sheets"}</span>' if n else ""


def ai_line(keys):
    keys = clean(keys)
    return ("after-care sheets given: " + ", ".join(title(k) for k in keys)) if keys else ""


@app.get("/aftercare")
@maybe_user
def aftercare_list():
    signed = bool(g.user)
    dent = [k for k in KEYS if SHEETS[k][3]]
    other = [k for k in KEYS if not SHEETS[k][3]]
    row = lambda k: (f"/aftercare/{k}", SHEETS[k][2], title(k), SHEETS[k][1][0])
    body = ("<h2>After-care at home</h2>"
            '<p class="muted">Simple steps from our doctors for the days after a treatment.</p>'
            + ak_home.sec("Teeth") + ak_home.rows([row(k) for k in dent])
            + ak_home.sec("Wounds") + ak_home.rows([row(k) for k in other])
            + '<p class="muted sm">Your doctor can also add these steps to your visit notes.</p>'
            '<p class="muted sm">These are general steps. If your doctor told you something different, follow your doctor.</p>')
    return A.page(body, "/doctor", signed)


@app.get("/aftercare/<key>")
@maybe_user
def aftercare_sheet(key):
    if key not in SHEETS:
        abort(404)
    signed = bool(g.user)
    t = SHEETS[key]
    book = "/visits?service=sid#book" if t[3] else "/visits?service=anil#book"
    body = ('<div class="row noprint"><a class="btn ghost sm" href="/aftercare">All after-care sheets</a></div>'
            f"<h2>{t[0][0]}</h2>"
            '<p class="muted">For you to read at home after your treatment.</p>'
            '<div class="acs acs-page">' + sheet_card(key, "h3").replace(f"<span>{t[0][0]}</span>", "<span>Care at home</span>", 1)
            + '<p class="muted sm">These are general steps. If your doctor told you something different, follow your doctor.</p></div>'
            '<div class="row noprint" style="margin-top:12px"><button class="btn ghost sm" onclick="print()">Print</button>'
            f'<a class="btn sm" href="{book}">Book a visit</a></div>')
    return A.page(body, "/doctor", signed)
