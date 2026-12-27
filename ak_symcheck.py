"""Smart health check and 'Tap where it hurts' (detail audit 10, improvement run 2026-12-28).

Ideas from Ada (assessments for family members), Symptomate (a separate interview for parents and carers) and
NHS 111 online ("call 999 now" comes first for a life-threatening result):

- The body map in Hindi: every part of the body, every feeling and every line (it was all English for Hindi users,
  and the "Back" picture was called "वापस", the word for going back). In Hindi the feeling sent to the health check
  is Hindi too ("दर्द (दायाँ घुटना)").
- Health check: "Who is this for?" (me, a family member from My family, someone else) fills in the age and sex;
  the person's name is never sent to the AI, only "their child" and the age (months for a baby).
- A result the AI marks "Emergency now" always starts with the Call 108 card, even when the typed words did not
  sound urgent.
- Teeth, gum and jaw problems point to the dentist Dr. Siddharth Kapoor and the teeth photo check.
Nothing is stored: no database change.
"""
import json

from flask import g

import ak_app as A
import ak_checks
from ak_app import esc

# ------------------------------------------------------------------ the body map in Hindi
_SIDE = {"m": ("दायाँ", "बायाँ"), "f": ("दाईं", "बाईं"), "o": ("दाएँ", "बाएँ")}
# English template (with {S}/{s} for the side) -> (form of the side word, Hindi with {X} for it)
_SIDED = {
    "{S} shoulder": ("m", "{X} कंधा"),
    "{S} side of the chest": ("", "सीने की {X} ओर"),
    "{S} upper arm": ("f", "{X} बाँह (कोहनी से ऊपर)"),
    "{S} upper arm (back)": ("f", "{X} बाँह का पिछला हिस्सा (कोहनी से ऊपर)"),
    "{S} forearm": ("f", "{X} बाँह (कोहनी से नीचे)"),
    "{S} hand and fingers": ("m", "{X} हाथ और उँगलियाँ"),
    "{S} elbow": ("f", "{X} कोहनी"),
    "{S} wrist": ("f", "{X} कलाई"),
    "Upper {s} side of the stomach": ("m", "पेट का ऊपरी {X} हिस्सा"),
    "Lower {s} side of the stomach": ("m", "पेट का निचला {X} हिस्सा"),
    "{S} hip": ("m", "{X} कूल्हा"),
    "{S} thigh": ("f", "{X} जाँघ"),
    "{S} shin and calf": ("m", "{X} पैर (घुटने से नीचे)"),
    "{S} foot and toes": ("m", "{X} पंजा और उँगलियाँ"),
    "{S} knee": ("m", "{X} घुटना"),
    "{S} ankle": ("m", "{X} टखना"),
    "{S} shoulder blade": ("m", "{X} कंधा (पीठ की तरफ़)"),
    "Back of the {s} hand": ("o", "{X} हाथ का पिछला हिस्सा"),
    "{S} side of the back (kidney area)": ("", "पीठ की {X} ओर (गुर्दे की जगह)"),
    "{S} buttock": ("m", "{X} नितंब"),
    "Back of the {s} thigh": ("f", "{X} जाँघ का पिछला हिस्सा"),
    "{S} calf": ("f", "{X} पिंडली"),
    "{S} heel": ("f", "{X} एड़ी"),
    "Back of the {s} knee": ("o", "{X} घुटने का पिछला हिस्सा"),
    "{S} ankle and heel cord": ("m", "{X} टखना और एड़ी की नस"),
    "{S} temple": ("f", "{X} कनपटी"),
    "{S} cheek": ("m", "{X} गाल"),
    "{S} side of the jaw": ("", "जबड़े की {X} ओर"),
    "{S} eye": ("f", "{X} आँख"),
}
_PLAIN = {
    "Head and face": "सिर और चेहरा", "Neck and throat": "गर्दन और गला", "Upper middle of the stomach": "पेट का ऊपरी बीच का हिस्सा",
    "Lower middle of the stomach (below the navel)": "पेट का निचला बीच का हिस्सा (नाभि के नीचे)", "Groin": "जाँघ और पेट का जोड़",
    "Back of the head": "सिर का पिछला हिस्सा", "Back of the neck": "गर्दन का पिछला हिस्सा",
    "Middle of the back (spine)": "पीठ का बीच (रीढ़ की हड्डी)", "Lower back": "कमर (पीठ का निचला हिस्सा)",
    "Forehead": "माथा", "Lips and mouth": "होंठ और मुँह", "Chin": "ठोड़ी", "Throat": "गला", "Nose": "नाक",
    "Top of the head": "सिर का ऊपरी हिस्सा", "Right ear": "दायाँ कान", "Left ear": "बायाँ कान",
    "Teeth and gums": "दाँत और मसूड़े", "Hair and scalp": "बाल और सिर की त्वचा",
}
SYMPTOMS_HI = {
    "Pain": "दर्द", "Swelling": "सूजन", "Injury": "चोट", "Itching or rash": "खुजली या दाने", "Numbness or tingling": "सुन्नपन या झनझनाहट",
    "Stiffness": "अकड़न", "Cannot move it well": "ठीक से हिला नहीं पाते", "Headache": "सिर दर्द", "Dizziness": "चक्कर",
    "Hair fall": "बाल झड़ना", "Itchy scalp or dandruff": "सिर में खुजली या रूसी", "Scalp pain": "सिर की त्वचा में दर्द",
    "Rash on the scalp": "सिर की त्वचा पर दाने", "Bald patch": "गंजेपन का धब्बा", "Redness": "लाली",
    "Itching or watering": "खुजली या पानी आना", "Blurred vision": "धुंधला दिखना", "Earache": "कान दर्द",
    "Ringing in the ear": "कान में सीटी जैसी आवाज़", "Hearing loss": "कम सुनाई देना", "Discharge": "पानी या मवाद निकलना",
    "Itching": "खुजली", "Blocked nose": "बंद नाक", "Runny nose": "नाक बहना", "Nosebleed": "नाक से खून", "Loss of smell": "गंध न आना",
    "Mouth ulcer or sore": "मुँह में छाला", "Bleeding": "खून आना", "Dry or cracked lips": "सूखे या फटे होंठ", "Toothache": "दाँत दर्द",
    "Bleeding gums": "मसूड़ों से खून", "Sensitive to hot or cold": "ठंडा-गरम लगना", "Swollen gums": "मसूड़ों में सूजन",
    "Broken or loose tooth": "टूटा या हिलता दाँत", "Clicking or locking": "चट-चट आवाज़ या अटकना", "Pain when chewing": "चबाने पर दर्द",
    "Sore throat": "गले में खराश", "Pain when swallowing": "निगलने में दर्द", "Swelling or lump": "सूजन या गाँठ",
    "Hoarse voice": "आवाज़ बैठना", "Cough": "खाँसी", "Tightness or pressure": "जकड़न या दबाव", "Breathlessness": "साँस फूलना",
    "Palpitations": "दिल की धड़कन तेज़ लगना", "Cramps": "ऐंठन", "Bloating": "पेट फूलना", "Burning": "जलन",
    "Muscle spasm": "मांसपेशी में खिंचाव", "Pain spreading down the leg": "दर्द जो पैर तक जाए", "Something else": "कुछ और",
}


def parts_hi():
    """Every part name the body map shows (both sides) -> Hindi."""
    out = dict(_PLAIN)
    for en, (form, hi) in _SIDED.items():
        for side, i in (("Right", 0), ("Left", 1)):
            word = _SIDE[form][i] if form else ("दाईं", "बाईं")[i]
            out[en.replace("{S}", side).replace("{s}", side.lower())] = hi.replace("{X}", word)
    return out


BODYMAP_UI = (
    ("Touch the exact part that bothers you. It lights up, then tell us what you feel there.",
     "जहाँ तकलीफ़ है, ठीक उसी जगह को छुएँ। वह जगह चमकेगी, फिर बताएँ कि वहाँ क्या महसूस होता है।"),
    ("Front view", "आगे से"), ("Back view", "पीछे से"), ("Face", "चेहरा"), ("Right", "दायाँ"), ("Left", "बायाँ"),
    ("Tap the head to choose a smaller part, like an eye, ear or teeth.", "आँख, कान या दाँत जैसा छोटा हिस्सा चुनने के लिए सिर को छुएँ।"),
    ("Tap a small part, like an eye, ear, the teeth or the hair.", "छोटा हिस्सा छुएँ, जैसे आँख, कान, दाँत या बाल।"),
    ("Where does it bother you?", "तकलीफ़ कहाँ है?"), ("Tap a part of the body", "शरीर का कोई हिस्सा छुएँ"),
    ("Tap a part of the head", "सिर का कोई हिस्सा छुएँ"), ("What do you feel there?", "वहाँ क्या महसूस होता है?"),
    ("← Back to the whole body", "← पूरे शरीर पर वापस जाएँ"), ("Chest pain can be serious.", "सीने का दर्द गंभीर हो सकता है।"),
    ("If it is severe, spreading to the arm or jaw, or you are short of breath or sweating, call 108 now.",
     "अगर दर्द तेज़ है, बाँह या जबड़े तक जा रहा है, साँस फूल रही है या पसीना आ रहा है, तो अभी 108 पर कॉल करें।"),
    ("Or choose one", "या एक चुनें"),
)


def bodymap_hi():
    """What the body map's script needs in Hindi: part names and feelings (for the words sent to the health check)."""
    return {"p": parts_hi(), "s": SYMPTOMS_HI}


# ------------------------------------------------------------------ the health check
SEX_OF = {"female": "Female", "male": "Male", "other": "Other"}


def _members():
    try:
        import ak_tools  # noqa: PLC0415
        return ak_tools.members()
    except Exception:
        return []


def _my_age():
    try:
        rows = A.db_get("profiles", user_id=f"eq.{g.user['id']}", select="birth_date")
        import ak_tools  # noqa: PLC0415
        return ak_tools.age_of(rows[0].get("birth_date")) if rows else None
    except Exception:
        return None


def who_field(f):
    """'Who is this for?' on the health check. Each choice carries the age and sex the page fills in."""
    import ak_tools  # noqa: PLC0415
    cur = f.get("who", "me")
    me_age = _my_age()
    opts = [f'<option value="me"{" selected" if cur == "me" else ""}' + (f' data-age="{me_age}"' if me_age is not None else "")
            + f'>Me ({esc(g.user.get("name") or "my account")})</option>']
    for m in _members():
        a = ak_tools.age_of(m.get("birth_date"))
        opts.append(f'<option value="{m["id"]}"{" selected" if cur == str(m["id"]) else ""}'
                    + (f' data-age="{a}"' if a is not None else ' data-age=""')
                    + (f' data-sex="{SEX_OF[m["sex"]]}"' if m.get("sex") in SEX_OF else "")
                    + f'>{esc(m["name"])} ({esc(ak_tools.rel_word(m))})</option>')
    opts.append(f'<option value="else" data-age=""{" selected" if cur == "else" else ""}>Someone else</option>')
    return ('<label>Who is this for?<select name="who" id="ckwho">' + "".join(opts) + "</select></label>"
            '<div class="muted sm"><span>Checking for your child or parent?</span> '
            '<a class="link" href="/family?next=/check">Add them to My family</a></div>')


WHO_JS = """<script>(function(){var s=document.getElementById('ckwho');if(!s)return;var f=s.form,a=f.querySelector('[name=age]'),x=f.querySelector('[name=sex]');
s.addEventListener('change',function(){var o=s.options[s.selectedIndex];a.value=o.getAttribute('data-age')||'';var v=o.getAttribute('data-sex');if(v&&x){x.value=v;x.dispatchEvent(new Event('change'));}});})();</script>"""


def my_age_default(f):
    """The age box starts with the account holder's age when the profile has a date of birth."""
    if f.get("age"):
        return f.get("age")
    if f.get("who", "me") != "me":
        return ""
    a = _my_age()
    return "" if a is None else str(a)


def who_lines(f):
    """Lines for the AI: who the check is for (never a name) and, for a baby, the age in months."""
    import ak_tools  # noqa: PLC0415
    w = f.get("who", "me")
    if w == "else":
        return ["Who this is for: someone else, not the person using the app"], None
    if w.isdigit():
        m = next((x for x in _members() if str(x["id"]) == w), None)
        if m:
            rel = (ak_tools.rel_word(m) or "family member").lower()
            age = ak_tools.age_txt(m.get("birth_date")) if m.get("birth_date") else None
            return [f"Who this is for: the person's {rel}"], (age if age and "month" in age else None)
    return ["Who this is for: the person using the app"], None


EMERGENCY = ('<div class="card" id="ck108" style="border-color:var(--bad)"><b>This may be an emergency.</b>'
             '<p class="muted sm">Call 108 now. Do not wait for an appointment or a reply in the app.</p>'
             '<div class="row"><a class="btn emergency" href="tel:108">Call 108</a></div></div>')


def is_emergency(chip):
    return 'class="chip bad"' in (chip or "")


def next_buttons(text):
    """Who to see after the result: the dentist for teeth, gums and jaw, else Dr. Anil Kapoor."""
    if ak_checks.DENTAL.search(text or ""):
        return ('<div class="row"><a class="btn" href="/telehealth?doc=sid">Video call Dr. Siddharth Kapoor</a>'
                '<a class="btn ghost" href="/visits?service=sid#book">Clinic visit with Dr. Siddharth Kapoor</a>'
                '<a class="btn ghost" href="/teeth">Teeth photo check</a></div>')
    return ('<div class="row"><a class="btn" href="/telehealth?doc=anil">Video call Dr. Anil Kapoor</a>'
            '<a class="btn ghost" href="/visits">Book a visit</a></div>')


HI_PAIRS = BODYMAP_UI + tuple(SYMPTOMS_HI.items()) + tuple(parts_hi().items()) + (
    ("Emergency now", "अभी इमरजेंसी"), ("See a doctor today", "आज ही डॉक्टर को दिखाएँ"),
    ("See a doctor this week", "इस हफ़्ते डॉक्टर को दिखाएँ"), ("Not urgent", "जल्दी नहीं"),
    ("This may be an emergency.", "यह इमरजेंसी हो सकती है।"),
    ("Call 108 now. Do not wait for an appointment or a reply in the app.", "अभी 108 पर कॉल करें। अपॉइंटमेंट या ऐप में जवाब का इंतज़ार न करें।"),
    ("Video call Dr. Siddharth Kapoor", "डॉ. सिद्धार्थ कपूर को वीडियो कॉल करें"),
    ("Checking for your child or parent?", "बच्चे या माता-पिता के लिए जाँच कर रहे हैं?"),
    ("Add them to My family", "उन्हें मेरा परिवार में जोड़ें"),
)


def _merge():
    import ak_home as H  # noqa: PLC0415
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
