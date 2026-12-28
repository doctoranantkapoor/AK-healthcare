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
  tells the patient to stop, skip or change one.
- Owner 2026-12-28 ("AI प्रिस्क्रिप्शन सही से रीड नहीं कर रहा ... कहाँ जाना है ... अगर वो एक ही हेल्थ केयर की है तभी ... किसी
  और कंपनी या जगह का नहीं बताना ... ये मेडिसिन आप ये शॉप से ले सकते हो, एक बार कॉल करके कंफर्म कर लेना"): the strongest
  Gemini model reads first (more room to think and to answer, so the JSON is not cut off), with Indian dose patterns
  (1-0-1, BD, SOS ...) in the prompt; "What to do" steps from the paper; only places PRINTED OR WRITTEN ON THE PAPER are
  shown (map only when the address is written, call only when the number is written; never another shop, lab or
  company, so no "Find a medicine shop near me" here); a medical store named on the paper gets "You can get these
  medicines there. Call them once to check"; without one: "Ask the clinic or the doctor who wrote it". The doctors'
  personal numbers printed on the clinic's pad are hidden (PRIVATE_PHONES). The clinic's own prescription: Kapoor
  Clinic with its map, from the app, never from the AI.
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
    "HOW TO READ: look at the whole paper first: the printed top and bottom (the clinic, hospital, lab or medical store name, "
    "address and phone), the handwriting, stamps and every corner. Read handwriting slowly and use the rest of the line to "
    "read a word: the form (Tab, Cap, Syp, Inj, Drops, Oint, Gel), the strength (mg, ml, %) and the dose pattern. Indian "
    "prescriptions often use: Rx (the medicines start here), C/o (complaints), O/E (what the doctor found), Dx (diagnosis), "
    "Inv or Adv inv (tests to get done), Adv (advice), Review or F/U (come back), and dose patterns like 1-0-1 (one in the "
    "morning and one at night), 1-1-1 (morning, afternoon and night), 0-0-1 (only at night), 1-0-0 (only in the morning), "
    "1/2 (half a tablet), x 5d (for 5 days), OD (once a day), BD (2 times a day), TDS (3 times a day), QID (4 times a day), "
    "HS (at bedtime), SOS (only when needed), stat (at once), AC (before food), PC (after food); lines can also be in Hindi, "
    "like khane ke baad. Turn every dose pattern into plain words. "
    "Return only JSON with these keys: "
    '{"kind": "prescription" or "lab" or "scan" or "other", '
    '"summary": "2 or 3 short sentences: what this paper is, which doctor, clinic or lab wrote it and the date, if shown", '
    '"steps": ["what the paper asks the patient to do, in order, in plain words, using only what is written: which medicines to '
    'take and how (say the medicine name in that sentence), which test or scan to get done and where if the paper says where, '
    'what to eat or avoid, when to come back. Up to 8 short sentences."], '
    '"medicines": [{"name": "the medicine exactly as written, with its form and strength; if a part is hard to read, write the '
    'part you can read and add (?)", "how": "how the paper says to take it, in plain words: how much, when in the day, before or '
    'after food, for how many days; empty if not written", "what": "one sentence: what kind of medicine this is and what such '
    'medicines are usually for, in plain words", "unclear": false}], '
    '"lines": [{"text": "every other line, value or instruction as written: complaints, findings, diagnosis, tests, results '
    'with units and the normal range, advice, follow-up date, notes", "meaning": "what it means in simple words; for a result, '
    'say whether it is inside the normal range printed on the paper"}], '
    '"places": [{"name": "a clinic, hospital, lab, scan centre or medical store that is printed or written on this paper", '
    '"address": "its address exactly as written, empty if none", "phone": "its phone number exactly as written, empty if none", '
    '"kind": "medical store" or "lab" or "scan" or "clinic" or "hospital" or "other", "why": "what the paper says to do '
    'there in plain words, like buy the medicines, get the blood test done or come back on 5 January; empty if not said"}], '
    '"words": [{"word": "a short form or medical word on the paper, like OD, BD, TDS, HS, SOS, AC, PC, Tab, Cap, Syp, Hb", '
    '"meaning": "what it means"}], '
    '"ask": ["up to 3 short questions the patient could ask their doctor about this paper"]}. '
    "Rules: explain only what is written on the paper. List only medicines written on the paper and never add one. Never "
    "say whether a medicine is right or wrong for the patient or why the doctor chose it for them. Never suggest stopping, "
    "skipping, changing, adding, a different dose, a different brand, a home remedy or any other medicine or supplement. "
    "PLACES: list only places printed or written on this paper. Never name, suggest or invent any other shop, chemist, lab, "
    "hospital, company, app or website, and never tell the patient to go anywhere that is not on the paper. "
    "If a name, word or dose is hard to read, set unclear to true and do not guess. Do not diagnose. If a result looks "
    "dangerous, say in its meaning to show it to the doctor today. "
)
# The general rule still holds; only reading the doctor's own paper aloud is allowed here.
EXCEPTION = (
    " EXCEPTION FOR THIS TASK ONLY: the paper is the patient's own doctor's prescription or report. Naming the medicines "
    "written on it and saying how the paper says to take them is reading the doctor's words, not advice, so it is allowed. "
    "Everything else in the medicine safety rule still applies."
)

STORE_LINE = "Your paper names this medical store. You can get these medicines there. Call them once to check that they have them."
NO_STORE = "Your paper does not name a medical store. Ask the clinic or the doctor who wrote it where to get these medicines."
ONLY_PAPER = "Only places written on your paper are shown here."
WHERE_TIPS = (
    "<li>Ask for the same name and strength as written.</li>"
    "<li>If the shop gives another brand, ask the pharmacist to check that it is the same medicine and strength, or ask your doctor.</li>"
    "<li>Check the expiry date and keep the bill.</li>"
)
WAIT = "Reading your paper carefully. This can take up to a minute. Please keep this page open."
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
.rr-place .row{margin-top:8px;gap:8px;flex-wrap:wrap}
"""
A.CSS_PARTS.append(CSS)


# what kind of medicine the paper's own medicine is ("an antibiotic") is a group word, not another medicine
GROUP = re.compile(r"(?i)\b(?:antibiotics?|pain ?killers?|antacids?|antihistamines?|steroids?)\b|एंटीबायोटिक|दर्द ?निवारक")


def _s(v, n=400):
    return hide_private(re.sub(r"\s+", " ", str(v or "")).strip()[:n])


_NUM = re.compile(r"\+?\d[\d\s\-]{8,16}\d")


def _digits(x):
    return re.sub(r"\D", "", x or "")


def hide_private(t):
    """The doctors' personal numbers are printed on the clinic's paper pad: never shown in the app (PRIVATE_PHONES)."""
    return _NUM.sub(lambda m: "" if _digits(m.group(0))[-10:] in A.PRIVATE_PHONES else m.group(0), t) if t else t


KINDS = ("medical store", "lab", "scan", "clinic", "hospital", "other")
CLINIC_PLACE = {"name": A.CLINIC_NAME, "address": A.CLINIC_ADDR, "phone": "", "kind": "clinic", "why": "", "map": None}


def clinic_steps(n, known):
    """What to do, straight from the clinic's prescription (the doctor's own words, never the AI's)."""
    import ak_visit  # noqa: PLC0415
    hi = A.cur_lang() == "hi"
    out = [f"{name}: {how}." if how else f"{name}." for name, how in known]
    if n.get("tests"):
        out.append(("जाँच करानी है" if hi else "Tests to do") + f": {_s(n['tests'], 250)}.")
    if n.get("advice"):
        out.append(("सलाह" if hi else "Advice") + f": {_s(n['advice'], 250)}.")
    if n.get("follow_up"):
        d = ak_visit.date_word(n["follow_up"])
        out.append(f"फ़ॉलो-अप के लिए {d} को कपूर क्लिनिक आएँ।" if hi else f"Come back to {A.CLINIC_NAME} for the follow-up on {d}.")
    return [x.replace("..", ".") for x in out][:12]


def clinic_place(n, map_url):
    """The clinic's own prescription: the place is Kapoor Clinic, from the app, never from the AI."""
    import ak_visit  # noqa: PLC0415
    d = ak_visit.date_word(n["follow_up"]) if n.get("follow_up") else ""
    why = (f"फ़ॉलो-अप के लिए {d} को आएँ।" if A.cur_lang() == "hi" else f"Come back for the follow-up on {d}.") if d else ""
    return dict(CLINIC_PLACE, why=why, map=map_url)


def _map(p):
    """A map only for a place whose address is written on the paper (a name alone could be any shop anywhere)."""
    if p.get("map") is not None:
        return p["map"]
    if not p["address"]:
        return ""
    from urllib.parse import quote  # noqa: PLC0415
    return "https://www.google.com/maps/search/?api=1&query=" + quote(p["name"] + ", " + p["address"])


def _tel(phone):
    d = _digits(phone)
    if not 8 <= len(d) <= 13 or d[-10:] in A.PRIVATE_PHONES:
        return ""
    return ("+" if phone.strip().startswith("+") else "") + d


def places_of(data):
    out = []
    for x in (data.get("places") or [])[:6]:
        if not isinstance(x, dict) or not _s(x.get("name"), 120):
            continue
        ph = _s(x.get("phone"), 40)
        p = {"name": _s(x["name"], 120), "address": _s(x.get("address"), 300), "phone": ph if _tel(ph) else "",
             "kind": x.get("kind") if x.get("kind") in KINDS else "other", "why": _s(x.get("why"), 300), "map": None}
        if p["name"].lower() not in [q["name"].lower() for q in out]:
            out.append(p)
    return out


def clean(data, known=None, places=None, steps=None):
    """Tidy and filter the AI's JSON. known = the clinic prescription's own medicines (name, how), used instead of the AI's;
    places and steps = the clinic prescription's own place (Kapoor Clinic) and what to do, used instead of the AI's."""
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
    # what to do, in order: kept unless a step brings in a medicine or supplement that is not on the paper, or says to
    # stop, skip or change one (the doses in a step are the paper's own)
    def step_ok(x):
        if any(not ak_ai._own_in(m.group(0), own) for m in ak_ai._NAMES.finditer(x)):
            return False
        if ak_ai._CHANGE.search(x) and not ak_ai._WARN.search(x):
            return False
        return not (ak_ai._SUPP.search(x) and not ak_ai._own_in(x, own))
    steps = steps if steps is not None else [x for x in (_s(y, 300) for y in (data.get("steps") or [])[:8]) if x and step_ok(x)]
    pl = places if places is not None else places_of(data)
    for p in pl:
        p["why"] = f(p["why"]) if p["why"] else ""
    kind = data.get("kind") if data.get("kind") in ("prescription", "lab", "scan", "other") else "other"
    return {"kind": kind, "summary": f(_s(data.get("summary"), 600)), "steps": steps, "medicines": meds, "lines": lines,
            "words": words, "ask": ask, "places": pl}


def _place(p, store=False):
    tel, mp = _tel(p["phone"]), _map(p)
    btns = ((f'<a class="btn sm" href="tel:{tel}">📞 <span>Call</span> {esc(p["phone"])}</a>' if tel else "")
            + (f'<a class="btn ghost sm" href="{esc(mp)}" target="_blank" rel="noopener">📍 <span>Map</span></a>' if mp else ""))
    return (f'<div class="rr-line rr-place"><b>{esc(p["name"])}</b>'
            + (f'<p>{esc(p["address"])}</p>' if p["address"] else "")
            + (f'<p>{STORE_LINE}</p>' if store else (f'<p><span class="lbl2">Why:</span> {esc(p["why"])}</p>' if p["why"] else ""))
            + (f'<div class="row">{btns}</div>' if btns else "") + "</div>")


def render(r, photo):
    meds = "".join(
        f'<div class="rr-med"><b>{esc(m["name"])}</b>'
        + (f'<p><span class="lbl2">As written:</span> {esc(m["how"])}</p>' if m["how"] else "")
        + (f'<p><span class="lbl2">What it is:</span> {esc(m["what"])}</p>' if m["what"] else "")
        + (f'<p class="chip warn">⚠️ {UNCLEAR}</p>' if m["unclear"] else "") + "</div>" for m in r["medicines"])
    places = r.get("places") or []
    stores = [p for p in places if p["kind"] == "medical store"] if r["medicines"] else []
    others = [p for p in places if p not in stores]
    out = (f'<div class="card"><h3>What this paper is</h3><p>{esc(r["summary"])}</p>{PHOTO_NOTE if photo else ""}</div>' if r["summary"] else "")
    if r.get("steps"):
        out += ('<div class="card"><h3>✅ What to do</h3><ol class="rr-list">'
                + "".join(f"<li>{esc(x)}</li>" for x in r["steps"]) + "</ol></div>")
    if meds:
        out += f'<div class="card"><h3>💊 Medicines on it</h3>{meds}</div>'
    if r["medicines"]:
        out += ('<div class="card"><h3>🏪 Where to get these medicines</h3>'
                + ("".join(_place(p, store=True) for p in stores) if stores else f"<p>{NO_STORE}</p>")
                + f'<ul class="rr-list">{WHERE_TIPS}</ul></div>')
    if others:
        out += ('<div class="card"><h3>📍 Places written on your paper</h3>' + "".join(_place(p) for p in others)
                + f'<p class="muted sm">{ONLY_PAPER}</p></div>')
    if r["lines"]:
        out += ('<div class="card"><h3>📝 Everything else on it</h3>'
                + "".join(f'<div class="rr-line"><b>{esc(x["text"])}</b>' + (f'<p>{esc(x["meaning"])}</p>' if x["meaning"] else "") + "</div>" for x in r["lines"])
                + "</div>")
    if r["words"]:
        out += ('<div class="card"><h3>📖 Short forms and words</h3><ul class="rr-list">'
                + "".join(f'<li><b>{esc(x["word"])}</b>: {esc(x["meaning"])}</li>' for x in r["words"]) + "</ul></div>")
    if r["ask"]:
        out += '<div class="card"><h3>❓ You can ask your doctor</h3><ul class="rr-list">' + "".join(f"<li>{esc(x)}</li>" for x in r["ask"]) + "</ul></div>"
    return out + SAFE_CARD + ak_ai.AI_NOTE


def _page(title, back, back_label, inner, start=None, name=""):
    btn = (f'<form method="post" class="card" onsubmit="var b=this.querySelector(\'[data-go]\');b.disabled=true;'
           f'document.getElementById(\'rrwait\').hidden=false"><p>The AI reads every line of this paper and explains it in simple words: each '
           f'medicine as written, the tests, the advice and the short forms. It does not change anything your doctor wrote.</p>'
           f'<button class="btn" data-go>🔎 Explain every line</button><p class="muted sm" id="rrwait" hidden>{WAIT}</p></form>') if start else ""
    body = (f'<div class="row noprint"><a class="btn ghost sm" href="{back}">← {back_label}</a></div>'
            f"<h2>{title}</h2><p class=\"muted\">In simple words, line by line.</p>"
            + (f'<div class="card"><b>{name}</b></div>' if name else "") + btn + inner)
    return A.page(body, "/health", True)


# Reading handwriting needs the strongest model and room to think; the answer (with Hindi) needs room too, or the JSON is
# cut off. A missing or busy model falls back to the next one. Vercel lets a request run for 300 seconds.
READ_MODELS = ("gemini-pro-latest", "gemini-2.5-pro", "gemini-2.5-flash", "gemini-flash-latest")


def _ai(parts):
    return ak_ai.gemini_parts(SYSTEM + ak_ai.NO_MED_RULE + EXCEPTION, parts, json_mode=True, max_tokens=16000,
                              models=READ_MODELS, think=4096, wait=70, each=60)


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
    import ak_clinic as C  # noqa: PLC0415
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
    return _page("What my prescription means", back, label, render(clean(data, known, [clinic_place(n, C.MAP_URL)], clinic_steps(n, known)), photo=False))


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
    ("✅ What to do", "✅ क्या करना है"),
    ("📍 Places written on your paper", "📍 आपके पर्चे पर लिखी जगहें"),
    ("Why:", "किसलिए:"),
    ("Call", "कॉल करें"),
    ("Map", "नक्शा"),
    (STORE_LINE, "आपके पर्चे पर इस दवा की दुकान का नाम लिखा है। ये दवाएँ आपको यहाँ मिल सकती हैं। एक बार फ़ोन करके पक्का कर लें कि दवाएँ उनके पास हैं।"),
    (NO_STORE, "आपके पर्चे पर किसी दवा की दुकान का नाम नहीं लिखा है। जिस क्लिनिक या डॉक्टर ने पर्चा लिखा है, उनसे पूछें कि ये दवाएँ कहाँ मिलेंगी।"),
    (ONLY_PAPER, "यहाँ सिर्फ़ वही जगहें दिखाई गई हैं जो आपके पर्चे पर लिखी हैं।"),
    (WAIT, "आपका पर्चा ध्यान से पढ़ा जा रहा है। इसमें एक मिनट तक लग सकता है। यह पेज खुला रखें।"),
    ("Ask for the same name and strength as written.", "वही नाम और वही ताकत (mg) माँगें, जो लिखी है।"),
    ("If the shop gives another brand, ask the pharmacist to check that it is the same medicine and strength, or ask your doctor.",
     "अगर दुकान दूसरी कंपनी की दवा दे, तो फ़ार्मासिस्ट से पक्का करवाएँ कि दवा और ताकत वही है, या अपने डॉक्टर से पूछें।"),
    ("Check the expiry date and keep the bill.", "एक्सपायरी की तारीख देखें और बिल रखें।"),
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
