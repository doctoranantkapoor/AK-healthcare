"""Explain every line of a patient's own report or prescription (owner 2026-12-27: "मान लो कोई रिपोर्ट भेजे पढ़ने के लिए,
तो उस रिपोर्ट में जो लिखा है मेडिसिन्स, बाकी चीज़ें सब बतानी है। मेडिसिन्स कहाँ मिलेंगी, कैसे मिलेंगी, उसमें क्या लिखा है, उसके लिए
क्या करना होगा, सब बताओ। पर जो भी बताओ उससे डॉक्टर के काम पे कोई असर ना पड़े।").

- /reports/<id>/read: a report the patient added (photo or PDF). /notes/<booking>/read: a prescription from the clinic.
- The AI reads the paper and returns JSON: what the paper is, each medicine AS WRITTEN (name, how the paper says to take
  it, what kind of medicine it is), every other line with its meaning, short forms (OD, BD, SOS ...) and questions for
  the doctor. For the clinic's own prescription the medicine names and doses come from the prescription itself, never
  from the AI.
- The doctor's work is never touched (no-blame rule): the AI may only describe what is written. The server filter
  (ak_ai.safe_text with the paper's own medicine names) still replaces any sentence that brings in another medicine or
  tells the patient to stop, skip or change one. A fixed card (not AI) says where to get the medicines: any licensed
  medical store with the prescription, the same name and strength, check the expiry, keep the bill, Medicine shops.
- Nothing is stored. AI agreement first (ak_ai.agreed), AI_NOTE under the answer.
"""
import base64
import re

from flask import g, has_request_context, request

import ak_ai
import ak_app as A
from ak_app import app, esc

SYSTEM = (
    "REPORT READER. You explain a patient's own medical paper (a doctor's prescription, a lab report, a scan report or "
    "another paper) to that patient, line by line, in very simple words that a person with little schooling understands. "
    "Read everything written on it. Return only JSON with these keys: "
    '{"kind": "prescription" or "lab" or "scan" or "other", '
    '"summary": "2 or 3 short sentences: what this paper is, which doctor or lab wrote it and the date, if shown", '
    '"medicines": [{"name": "the medicine exactly as written, with its strength", "how": "how the paper says to take it, in '
    'plain words: how much, when in the day, before or after food, for how many days; empty if not written", "what": "one '
    'sentence: what kind of medicine this is and what such medicines are usually for, in plain words", "unclear": false}], '
    '"lines": [{"text": "every other line, value or instruction as written: tests, results with units and the normal range, '
    'advice, follow-up date, notes", "meaning": "what it means in simple words; for a result, say whether it is inside the '
    'normal range printed on the paper"}], '
    '"words": [{"word": "a short form or medical word on the paper, like OD, BD, TDS, HS, SOS, AC, PC, Tab, Cap, Syp, Hb", '
    '"meaning": "what it means"}], '
    '"ask": ["up to 3 short questions the patient could ask their doctor about this paper"]}. '
    "Rules: explain only what is written on the paper. List only medicines written on the paper and never add one. Never "
    "say whether a medicine is right or wrong for the patient or why the doctor chose it for them. Never suggest stopping, "
    "skipping, changing, adding, a different dose, a different brand, a home remedy or any other medicine or supplement. "
    "If a name, word or dose is hard to read, set unclear to true and do not guess. Do not diagnose. If a result looks "
    "dangerous, say in its meaning to show it to the doctor today. "
)
# The general rule still holds; only reading the doctor's own paper aloud is allowed here.
EXCEPTION = (
    " EXCEPTION FOR THIS TASK ONLY: the paper is the patient's own doctor's prescription or report. Naming the medicines "
    "written on it and saying how the paper says to take them is reading the doctor's words, not advice, so it is allowed. "
    "Everything else in the medicine safety rule still applies."
)

WHERE = (
    '<div class="card"><h3>🏪 Where to get these medicines</h3><ul class="rr-list">'
    "<li>At any licensed medical store (chemist). Show them this prescription.</li>"
    "<li>Ask for the same name and strength as written.</li>"
    "<li>If the shop gives another brand, ask the pharmacist to check that it is the same medicine and strength, or ask your doctor.</li>"
    "<li>Check the expiry date and keep the bill.</li>"
    "<li>Some medicines, like antibiotics, are sold only with a doctor's prescription.</li></ul>"
    '<a class="btn ghost" href="/shops">📍 Find a medicine shop near me</a></div>'
)
SAFE_CARD = (
    '<div class="card rr-safe"><h3>Your doctor decides your medicines</h3>'
    "<p>This page only explains what is written. Do not stop, change or add any medicine because of this page.</p>"
    "<p>If the paper and this page are different, follow the paper and ask the clinic.</p>"
    "<p>If you feel worse after a medicine, or get a rash, a swollen face or trouble breathing, call the clinic now. "
    "In an emergency call 108.</p></div>"
)
PHOTO_NOTE = '<p class="muted sm">The AI reads your photo and can misread handwriting. Check every name and dose with the paper and with the chemist.</p>'
NO_FILE = "This report has no photo or file, so there is nothing to read. Add a photo of the paper on the Reports page, then tap Explain every line."
UNCLEAR = "Hard to read. Ask the clinic or the chemist."
AS_WRITTEN = "Take it exactly as written on the paper."
CSS = """
.rr-med{border-top:1px solid var(--line);padding:10px 0}.rr-med:first-of-type{border-top:0}.rr-med b{font-size:16.5px}
.rr-med p{margin:3px 0 0}.rr-med .lbl2{color:var(--muted);font-size:12.5px;font-weight:700;margin-right:4px}
.rr-list{margin:4px 0 10px;padding-left:20px;display:flex;flex-direction:column;gap:6px}
.rr-line{border-top:1px solid var(--line);padding:8px 0}.rr-line:first-of-type{border-top:0}.rr-line p{margin:2px 0 0}
.rr-safe{border-color:#E8C77A;background:#FFFBF0}.rr-safe p{margin:4px 0}
"""
A.CSS_PARTS.append(CSS)


# what kind of medicine the paper's own medicine is ("an antibiotic") is a group word, not another medicine
GROUP = re.compile(r"(?i)\b(?:antibiotics?|pain ?killers?|antacids?|antihistamines?|steroids?)\b|एंटीबायोटिक|दर्द ?निवारक")


def _s(v, n=400):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def clean(data, known=None):
    """Tidy and filter the AI's JSON. known = the clinic prescription's own medicines (name, how), used instead of the AI's."""
    data = data if isinstance(data, dict) else {}
    meds = []
    for m in (data.get("medicines") or [])[:15]:
        if isinstance(m, dict) and _s(m.get("name"), 120):
            meds.append({"name": _s(m["name"], 120), "how": _s(m.get("how"), 300), "what": _s(m.get("what"), 300), "unclear": bool(m.get("unclear"))})
    if known is not None:  # the clinic's prescription: names and doses as the doctor wrote them; the AI only says what each is
        by = {re.split(r"[\s\d(]", m["name"].lower(), maxsplit=1)[0]: m for m in meds}
        meds = [{"name": n, "how": how, "what": (by.get(re.split(r"[\s\d(]", n.lower(), maxsplit=1)[0]) or {}).get("what", ""), "unclear": False}
                for n, how in known]
    own = [m["name"].lower() for m in meds] + (ak_ai.own_med_names() if has_request_context() else [])
    f = lambda t: ak_ai.safe_text(t, own, rx=True) if t else ""
    for m in meds:  # each sentence is about this medicine: read with its name, so its group word ("an antibiotic") is fine,
        # while "stop it", another medicine or a dose not on the paper is still replaced
        kept = []
        for x in ak_ai._SPLIT.split(m["what"]):
            y = (ak_ai.SAFE_HI if re.search(r"[ऀ-ॿ]", x) else ak_ai.SAFE_EN) if ak_ai.unsafe(m["name"] + ": " + GROUP.sub("medicine", x), own, rx=True) else x
            if y not in kept:
                kept.append(y)
        m["what"] = " ".join(kept).strip()
        if m["how"] and known is None and (ak_ai._CHANGE.search(m["how"]) and not ak_ai._WARN.search(m["how"])
                                           or any(not ak_ai._own_in(x.group(0), own) for x in ak_ai._NAMES.finditer(m["how"]))):
            m["how"] = AS_WRITTEN
    lines = [{"text": _s(x.get("text"), 300), "meaning": f(_s(x.get("meaning"), 400))} for x in (data.get("lines") or [])[:40]
             if isinstance(x, dict) and _s(x.get("text"))]
    words = [{"word": _s(x.get("word"), 40), "meaning": f(_s(x.get("meaning"), 200))} for x in (data.get("words") or [])[:20]
             if isinstance(x, dict) and _s(x.get("word"))]
    # questions for the doctor: kept unless they bring in a medicine that is not on the paper, or a dose
    ask = [_s(x, 200) for x in (data.get("ask") or [])[:3] if _s(x)]
    ask = [q for q in ask if not any(not ak_ai._own_in(x.group(0), own) for x in ak_ai._NAMES.finditer(q)) and not ak_ai._DOSE.search(q)]
    kind = data.get("kind") if data.get("kind") in ("prescription", "lab", "scan", "other") else "other"
    return {"kind": kind, "summary": f(_s(data.get("summary"), 600)), "medicines": meds, "lines": lines, "words": words, "ask": ask}


def render(r, photo):
    meds = "".join(
        f'<div class="rr-med"><b>{esc(m["name"])}</b>'
        + (f'<p><span class="lbl2">As written:</span> {esc(m["how"])}</p>' if m["how"] else "")
        + (f'<p><span class="lbl2">What it is:</span> {esc(m["what"])}</p>' if m["what"] else "")
        + (f'<p class="chip warn">⚠️ {UNCLEAR}</p>' if m["unclear"] else "") + "</div>" for m in r["medicines"])
    out = (f'<div class="card"><h3>What this paper is</h3><p>{esc(r["summary"])}</p>{PHOTO_NOTE if photo else ""}</div>' if r["summary"] else "")
    if meds:
        out += f'<div class="card"><h3>💊 Medicines on it</h3>{meds}</div>'
    if r["lines"]:
        out += ('<div class="card"><h3>📝 Everything else on it</h3>'
                + "".join(f'<div class="rr-line"><b>{esc(x["text"])}</b>' + (f'<p>{esc(x["meaning"])}</p>' if x["meaning"] else "") + "</div>" for x in r["lines"])
                + "</div>")
    if r["words"]:
        out += ('<div class="card"><h3>📖 Short forms and words</h3><ul class="rr-list">'
                + "".join(f'<li><b>{esc(x["word"])}</b>: {esc(x["meaning"])}</li>' for x in r["words"]) + "</ul></div>")
    if r["medicines"]:
        out += WHERE
    if r["ask"]:
        out += '<div class="card"><h3>❓ You can ask your doctor</h3><ul class="rr-list">' + "".join(f"<li>{esc(x)}</li>" for x in r["ask"]) + "</ul></div>"
    return out + SAFE_CARD + ak_ai.AI_NOTE


def _page(title, back, back_label, inner, start=None, name=""):
    btn = (f'<form method="post" class="card"><p>The AI reads every line of this paper and explains it in simple words: each '
           f'medicine as written, the tests, the advice and the short forms. It does not change anything your doctor wrote.</p>'
           f'<button class="btn">🔎 Explain every line</button></form>') if start else ""
    body = (f'<div class="row noprint"><a class="btn ghost sm" href="{back}">← {back_label}</a></div>'
            f"<h2>{title}</h2><p class=\"muted\">In simple words, line by line.</p>"
            + (f'<div class="card"><b>{name}</b></div>' if name else "") + btn + inner)
    return A.page(body, "/health", True)


def _ai(parts):
    data, err = ak_ai.gemini_parts(SYSTEM + ak_ai.NO_MED_RULE + EXCEPTION, parts, json_mode=True, max_tokens=4000)
    return data, err


@app.route("/reports/<int:rid>/read", methods=["GET", "POST"])
@A.authed
def read_report(rid):
    rows = A.db_get("reports", id=f"eq.{rid}", user_id=f"eq.{g.user['id']}", limit="1")
    if not rows:
        return A.go("/reports", "That report was not found.", True)
    rep = rows[0]
    if not ak_ai.agreed():
        return ak_ai.agree_first()
    back, label = f"/reports/{rid}", "Back to the report"
    title = esc(rep.get("title") or "Report")
    if not rep.get("file_path"):  # nothing to read: the AI must never guess what a paper says
        return _page("Explain this report", back, label, f'<div class="card"><p>{NO_FILE}</p>'
                     '<a class="btn" href="/reports">Add a photo of the paper</a></div>', name=title)
    if request.method == "GET":
        return _page("Explain this report", back, label, "", start=True, name=title)
    info = f"Paper type chosen by the patient: {A.rkind(rep)}. Title: {rep.get('title')}. Date: {rep.get('report_date') or 'not given'}."
    if rep.get("notes"):
        info += f" The patient wrote: {rep['notes']}"
    parts = [{"text": info + "\n\nPlease explain everything written on this paper."}]
    fr = A.http("GET", f"/storage/v1/object/authenticated/reports/{rep['file_path']}", g.user["token"])
    if not fr.ok or len(fr.content) > A.MAX_UPLOAD:
        return A.go(back, "That report file could not be opened. Try again.", True)
    parts.append({"inline_data": {"mime_type": rep.get("file_type") or "image/jpeg", "data": base64.b64encode(fr.content).decode()}})
    data, err = _ai(parts)
    if err:
        return _page("Explain this report", back, label, f'<div class="card"><p>{esc(err)}</p></div>', start=True, name=title)
    return _page("Explain this report", back, label, render(clean(data), photo=True), name=title)


@app.route("/notes/<int:bid>/read", methods=["GET", "POST"])
@A.authed
def read_notes(bid):
    import ak_visit  # noqa: PLC0415
    n, b = A.par(lambda: ak_visit.one("visit_notes", booking_id=f"eq.{bid}"), lambda: ak_visit.one("bookings", id=f"eq.{bid}"))
    if not n or not b or b["user_id"] != g.user["id"]:
        return A.go("/notes", "That prescription was not found.", True)
    if not ak_ai.agreed():
        return ak_ai.agree_first()
    back, label = f"/notes/{bid}", "Back to the prescription"
    if request.method == "GET":
        return _page("What my prescription means", back, label, "", start=True)
    meds = n.get("medicines") or []
    known = [(m["name"], " · ".join(x for x in (m.get("dose"), ak_visit.when_line(m), m.get("note")) if x)) for m in meds if m.get("name")]
    data, err = _ai([{"text": "This is the patient's prescription from their doctor, as text:\n\n" + ak_visit.share_text(n, b)
                      + "\n\nPlease explain everything written on it."}])
    if err:
        return _page("What my prescription means", back, label, f'<div class="card"><p>{esc(err)}</p></div>', start=True)
    return _page("What my prescription means", back, label, render(clean(data, known), photo=False))


HI_PAIRS = (
    ("What this paper is", "यह कागज़ क्या है"),
    ("💊 Medicines on it", "💊 इसमें लिखी दवाएँ"),
    ("📝 Everything else on it", "📝 इसमें लिखी बाकी बातें"),
    ("📖 Short forms and words", "📖 छोटे शब्द और उनके मतलब"),
    ("❓ You can ask your doctor", "❓ आप डॉक्टर से पूछ सकते हैं"),
    ("As written:", "जैसा लिखा है:"),
    ("What it is:", "यह क्या है:"),
    ("⚠️ " + UNCLEAR, "⚠️ ठीक से पढ़ा नहीं जा रहा। क्लिनिक या दवा की दुकान से पूछें।"),
    ("🏪 Where to get these medicines", "🏪 ये दवाएँ कहाँ मिलेंगी"),
    ("At any licensed medical store (chemist). Show them this prescription.", "किसी भी लाइसेंस वाली दवा की दुकान (केमिस्ट) पर। उन्हें यह पर्चा दिखाएँ।"),
    ("Ask for the same name and strength as written.", "वही नाम और वही ताकत (mg) माँगें, जो लिखी है।"),
    ("If the shop gives another brand, ask the pharmacist to check that it is the same medicine and strength, or ask your doctor.",
     "अगर दुकान दूसरी कंपनी की दवा दे, तो फ़ार्मासिस्ट से पक्का करवाएँ कि दवा और ताकत वही है, या अपने डॉक्टर से पूछें।"),
    ("Check the expiry date and keep the bill.", "एक्सपायरी की तारीख देखें और बिल रखें।"),
    ("Some medicines, like antibiotics, are sold only with a doctor's prescription.", "कुछ दवाएँ, जैसे एंटीबायोटिक, सिर्फ़ डॉक्टर के पर्चे पर ही मिलती हैं।"),
    ("📍 Find a medicine shop near me", "📍 पास की दवा की दुकान ढूँढें"),
    ("Your doctor decides your medicines", "आपकी दवाएँ आपके डॉक्टर तय करते हैं"),
    ("This page only explains what is written. Do not stop, change or add any medicine because of this page.",
     "यह पेज सिर्फ़ लिखी हुई बातें समझाता है। इस पेज की वजह से कोई दवा बंद न करें, न बदलें, न नई लें।"),
    ("If the paper and this page are different, follow the paper and ask the clinic.", "अगर कागज़ और इस पेज में फ़र्क हो, तो कागज़ के हिसाब से चलें और क्लिनिक से पूछें।"),
    ("If you feel worse after a medicine, or get a rash, a swollen face or trouble breathing, call the clinic now. In an emergency call 108.",
     "अगर दवा के बाद तबीयत बिगड़े, या दाने, चेहरे पर सूजन या साँस लेने में तकलीफ़ हो, तो अभी क्लिनिक को फ़ोन करें। इमरजेंसी में 108 पर कॉल करें।"),
    ("The AI reads your photo and can misread handwriting. Check every name and dose with the paper and with the chemist.",
     "AI आपकी फ़ोटो पढ़ता है और हाथ की लिखावट गलत पढ़ सकता है। हर नाम और खुराक कागज़ से और केमिस्ट से मिला लें।"),
    ("The AI reads every line of this paper and explains it in simple words: each medicine as written, the tests, the advice and the short forms. It does not change anything your doctor wrote.",
     "AI इस कागज़ की हर लाइन पढ़कर आसान शब्दों में समझाता है: हर दवा जैसी लिखी है, टेस्ट, सलाह और छोटे शब्द। यह आपके डॉक्टर की लिखी किसी बात को नहीं बदलता।"),
    ("🔎 Explain every line", "🔎 हर लाइन समझाएँ"),
    ("In simple words, line by line.", "आसान शब्दों में, एक-एक लाइन।"),
    ("What my prescription means", "मेरे पर्चे का मतलब"),
    ("← Back to the prescription", "← पर्चे पर वापस"),
    ("← Back to the report", "← रिपोर्ट पर वापस"),
    ("🔎 What does my prescription mean?", "🔎 मेरे पर्चे का मतलब क्या है?"),
    ("Ask AI a question about it", "इसके बारे में AI से सवाल पूछें"),
    ("Explain this report", "यह रिपोर्ट समझाएँ"),
    (NO_FILE, "इस रिपोर्ट की कोई फ़ोटो या फ़ाइल नहीं है, इसलिए पढ़ने को कुछ नहीं है। रिपोर्ट वाले पेज पर कागज़ की फ़ोटो जोड़ें, फिर \"हर लाइन समझाएँ\" दबाएँ।"),
    ("Add a photo of the paper", "कागज़ की फ़ोटो जोड़ें"),
    ("That report file could not be opened. Try again.", "रिपोर्ट की फ़ाइल नहीं खुली। फिर से कोशिश करें।"),
)


def _merge():
    import json  # noqa: PLC0415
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
