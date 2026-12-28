"""Medical papers: saved in My reports by themselves, named and dated as written on them, typed onto a pad, and their
medicines, readings and allergies put into the app, with no step for the patient (owner 2026-12-28, Hindi):
- "प्रिस्क्रिप्शन को ऑटोमेटिकली सेव भी हो जाना चाहिए उस पेशेंट के अकाउंट में, और जो प्रिस्क्रिप्शन में डेट लगी होगी वही होनी चाहिए
  ... ये प्रिस्क्रिप्शन है और ये किस बारे में है"
- "अगर सेम प्रिस्क्रिप्शंस हो तो फिर उन्हें सेव मत करना। और एक अटैचमेंट्स वाला ऑप्शन भी डाल दो आस्क एआई वाले में ... उसे
  ऑटोमेटिकली सेव कर लो"; "डेट तो टाइम नहीं, जो भी लिखा है सब देखना, अगर कुछ भी अलग हो तो सेव कर देना तुरंत"
- "पेशेंट की परमिशन मत लो। ऑटोमेटिकली वाला जो सिस्टम ... उसमें पेशेंट की परमिशन नहीं चाहिए"
- a photo of Dr. Anil Kapoor's or Dr. Siddharth Kapoor's paper prescription: "जो भी हैंड राइटिंग्स है वो डॉक्टर अनिल कपूर का जो
  प्रिस्क्रिप्शन पैड बनाया है उसमें आ जानी चाहिए लिख के"; "देखना पड़ेगा कि डॉक्टर अनिल का या सिद्धार्थ कपूर का"
- other doctors and places: "एक नया एक हेल्थ केयर का पैड बना दो और उस जिस डॉक्टर से और जिस जगह से बनाई होगी वो उस पर लिख देना
  ... ताकि पेशेंट को समझ आए वो हैंड राइटिंग"; "चाहे ... आस्क एआई ... या रिकॉर्ड्स में, तो वो सेव होनी चाहिए"

How:
- The clinic's own prescription (sent in the app): saved in My reports by the database (rx_report_sync).
- A photo or PDF added in My reports, or attached in Ask AI: read once by the AI (read()), then apply(): the report gets
  the paper's title ("Prescription: Fever and cough"), type, date, doctor and place; the reading is kept (rx_data, only
  through the secret-checked report_rx_put, so a patient can't make a pad by hand) and the page shows it typed on a
  pad: Dr. Anil Kapoor's Kapoor Clinic pad, the Kapoor Dental Clinic pad (Dr. Siddharth or Dr. Chandni Kapoor), or the
  AK Healthcare pad with the other doctor's name and place as written; the photo stays one tap away.
- The same paper is never kept twice: the same file (file_hash, checked when it is added), the clinic's prescription
  number printed on it (RX-000123), or everything written on it the same (content_key). Anything different: kept.
- Medicines from a prescription go into My medicines with reminders (not a line the AI could not read, not a course
  that has already ended, not a name already on the list); the paper's readings into My readings (dated as the paper)
  and its allergies into the patient's details (only when the paper is the account holder's own).
- Typed copies say they were typed from a photo and that the paper is the real one; they have no Rx No. or QR check.
"""
import hashlib
import json
import re
import threading
from datetime import date, datetime, timedelta

from flask import g, request

import ak_app as A
from ak_app import app, esc

WORD = {"prescription": "Prescription", "blood": "Blood test", "xray": "X-ray", "ultrasound": "Ultrasound", "ecg": "ECG",
        "lab": "Lab test", "scan": "Scan", "other": "Medical paper"}
KIND = {"prescription": ("prescription", None), "blood": ("blood", None), "xray": ("xray", None), "ultrasound": ("ultrasound", None),
        "ecg": ("ecg", None), "lab": ("other", "Lab test"), "scan": ("other", "Scan")}
SLOT_AT = (("morning", "08:00"), ("afternoon", "14:00"), ("evening", "20:00"), ("night", "22:00"))
PADS = ("anil", "sid", "ak")
# Our three doctors are never on the AK Healthcare pad (owner 2026-12-28): their papers go on their own pads, and the AK
# Healthcare pad shows only other doctors and places.
OURS_SID = re.compile(r"siddh?arth?\s*kapoor|chandni\s*kapoor|kapoor\s*dental", re.I)
OURS_ANIL = re.compile(r"anil\s*(kumar\s*)?kapoor|a\.?\s*k\.?\s*kapoor|kapoor\s*clinic", re.I)
OURS = re.compile(OURS_SID.pattern + "|" + OURS_ANIL.pattern + r"|\bsiddh?arth\b|\bchandni\b", re.I)

SYSTEM = (
    "PAPER CHECK. You look at one photo or file that a patient added to a health app. First decide whether it is a medical "
    "paper: a doctor's prescription, a lab or blood test report, an X-ray, ultrasound, scan or ECG report, a discharge "
    "summary or another paper from a doctor, clinic, hospital or lab. A photo of a body part, a rash, a medicine box or "
    "anything else is not a medical paper. Then read the WHOLE paper slowly: the printed top and bottom (names, clinic, "
    "address, registration), the handwriting, stamps and every corner. Indian prescriptions use short forms: Rx, C/o "
    "(complaints), O/E (findings), Dx, Inv (tests), Adv (advice), Review or F/U (come back), Tab, Cap, Syp, Inj, and dose "
    "patterns like 1-0-1 (morning and night), 1-1-1 (morning, afternoon and night), 0-0-1 (night), 1-0-0 (morning), OD "
    "(morning), BD (morning and night), TDS (morning, afternoon and night), HS (night), SOS (only when needed), x 5d (5 "
    "days), AC (before food), PC (after food), khane ke baad (after food), QID or 4 times a day (morning, afternoon, evening and "
    "night). For eye or ear drops, write in note which eye or ear (right eye, left eye or both eyes) and how many drops. "
    "KEEP IT SHORT: \"lines\" holds at most 25 short lines. A machine printout with charts or grids of numbers (an eye field "
    "test, a hearing test, an ECG strip, a graph) is read as its name, the patient details, the summary numbers and the "
    "printed result or conclusion (for example MD, PSD, GHT and reliability), never every number of a chart. "
    "WHOSE PAPER: pad is \"anil\" when the printed pad is Kapoor Clinic of Dr. A.K. Kapoor or Dr. Anil Kapoor (Palia Kalan); "
    "\"sid\" when it is Kapoor Dental Clinic of Dr. Siddharth Kapoor or Dr. Chandni Kapoor; else \"ak\". "
    "Return only JSON: "
    '{"medical": true or false, "kind": "prescription" or "blood" or "xray" or "ultrasound" or "ecg" or "lab" (another lab '
    'test) or "scan" (another scan) or "other", "pad": "anil" or "sid" or "ak", '
    '"date": "the date written on the paper as YYYY-MM-DD; empty if none is written", '
    '"about": "2 to 6 words: what the paper is about, like Fever and cough, Thyroid test or Chest X-ray", '
    '"doctor_name": "the doctor who wrote or signed it, as printed or written", "doctor_quals": "their degrees and '
    'registration as printed", "place": "the clinic, hospital or lab name as printed", "place_address": "its address as '
    'printed", "rx_no": "a prescription number like RX-000123 if printed, else empty", '
    '"patient": "the patient name as written", "age": "as written", "sex": "Male or Female or Other if written", '
    '"details": {"bp": "", "pulse": "", "temp": "", "spo2": "", "sugar": "", "weight": "", "allergy": ""}, '
    '"complaint": "the complaints as written", "diagnosis": "findings and diagnosis as written", '
    '"medicines": [{"name": "the medicine exactly as written with its form and strength; if part is hard to read write the '
    'part you can read and (?)", "dose": "how much each time, as written", "when": ["only from: morning, afternoon, evening, '
    'night, sos"], "days": "a number if written, else 0", "food": "after or before or empty (empty stomach) or an empty '
    'string", "note": "anything else written for it", "unclear": false}], '
    '"tests": "tests to get done, as written", "advice": "advice as written", "follow_up": "the date to come back as '
    'YYYY-MM-DD if written, else empty", '
    '"lines": [{"text": "every other line, test or result with its unit and normal range, exactly as written"}]}. '
    "Copy only what is written. Never add, guess, correct or suggest anything: no medicine, dose or advice that is not on "
    "the paper. If a word is hard to read, set unclear to true for that medicine. If it is not a medical paper, return "
    '{"medical": false}.'
)
MODELS = ("gemini-2.5-pro", "gemini-2.5-flash", "gemini-flash-latest", "gemini-2.5-flash-lite")

PAD_NOTE = ('<p class="rx-typed"><b>Typed by the app from your photo of the paper.</b> <span>The paper is the real one. '
            'If anything here is different from the paper, follow the paper and ask the doctor who wrote it.</span></p>')


# ---- small helpers ---------------------------------------------------------------------------------------------------
def file_hash(data):
    return hashlib.sha256(data).hexdigest() if data else None


def _s(v, n=200):
    return " ".join(str(v or "").split())[:n]


def _n(s):
    return re.sub(r"[^0-9a-z\u0900-\u097f/.]+", "", str(s or "").lower())


def when(s):
    """The paper's own date (YYYY-MM-DD), only a real date that is not in the future."""
    try:
        d = date.fromisoformat(str(s or "").strip()[:10])
    except ValueError:
        return None
    return d.isoformat() if date(1990, 1, 1) <= d <= A.now().date() + timedelta(days=1) else None


def rx_of(s):
    """The clinic's prescription number printed on the paper (RX-000123) → booking 123."""
    m = re.search(r"RX\s*[-–]?\s*0*([0-9]{1,9})", str(s or ""), re.I)
    return int(m.group(1)) if m else None


def key(x):
    """Everything written on the paper, as read: the date, the doctor, the complaint, diagnosis, each medicine with its
    dose, the tests, the advice and every other line. Two papers with the same key are the same paper."""
    meds = sorted(_n(f'{m.get("name")} {m.get("dose") or ""}') for m in (x.get("medicines") or []) if isinstance(m, dict) and m.get("name"))
    lines = sorted(_n(t.get("text") if isinstance(t, dict) else t) for t in (x.get("lines") or []))
    rest = [_n(x.get(k)) for k in ("complaint", "diagnosis", "tests", "advice")]
    meds, lines = [m for m in meds if m], [t for t in lines if t]
    if not (meds or lines or any(rest)):
        return None
    raw = "|".join([when(x.get("date")) or "", _n(x.get("doctor_name")), _n(x.get("place"))] + rest + meds + ["#"] + lines)
    return hashlib.sha1(raw.encode()).hexdigest()[:32]


def title(kind, about, old=""):
    about = _s(about, 100)
    if not about:
        return old or WORD.get(kind, "Medical paper")
    return f"{WORD.get(kind, 'Medical paper')}: {about}"[:120]


def label(r):
    """'Prescription: Fever and cough · 20 Dec 2026 · Dr. R. Gupta'"""
    d = r.get("report_date")
    try:
        d = date.fromisoformat(d).strftime("%-d %b %Y") if d else ""
    except ValueError:
        d = ""
    return " · ".join(x for x in (r.get("title"), d, r.get("doctor")) if x)


def same(uid, fh=None, ck=None, rx=None, skip=None):
    """A report of this patient that is the same paper, or None."""
    if not (fh or ck or rx):
        return None
    rows = A.db_get("reports", user_id=f"eq.{uid}", select="id,title,kind,kind_other,report_date,doctor,file_hash,content_key,rx_booking",
                    order="created_at.desc", limit="300")
    for r in rows:
        if skip and r["id"] == skip:
            continue
        if (fh and r.get("file_hash") == fh) or (ck and r.get("content_key") == ck) or (rx and r.get("rx_booking") == rx):
            return r
    return None


def first(name):
    return (_n((str(name or "").split() or [""])[0]))[:20]


# ---- reading -----------------------------------------------------------------------------------------------------------
def read(data, mime):
    """(the paper as JSON, error). One AI call; nothing is stored here."""
    import base64  # noqa: PLC0415
    import ak_ai  # noqa: PLC0415
    x, err = ak_ai.gemini_parts(SYSTEM, [{"text": "Read this paper."},
                                         {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}],
                                json_mode=True, max_tokens=16000, models=MODELS, think=2048, wait=100, each=95, log="paper")
    if err or not isinstance(x, dict):
        return None, err or "The paper could not be read."
    return clean(x), None


def clean(x):
    """Only the fields we use, cut to size; the medicines' times only from the four slots and "sos"."""
    out = {"medical": bool(x.get("medical"))}
    if not out["medical"]:
        return out
    out["kind"] = x.get("kind") if x.get("kind") in WORD else "other"
    out["pad"] = x.get("pad") if x.get("pad") in PADS else "ak"
    for k, n in (("date", 10), ("about", 100), ("doctor_name", 80), ("doctor_quals", 160), ("place", 120), ("place_address", 200),
                 ("rx_no", 20), ("patient", 80), ("age", 20), ("sex", 10), ("complaint", 500), ("diagnosis", 1000),
                 ("tests", 600), ("advice", 1500), ("follow_up", 10)):
        out[k] = _s(x.get(k), n)
    out["sex"] = out["sex"] if out["sex"] in ("Male", "Female", "Other") else ""
    d = x.get("details") if isinstance(x.get("details"), dict) else {}
    out["details"] = {k: _s(d.get(k), 160 if k == "allergy" else 30) for k in ("bp", "pulse", "temp", "spo2", "sugar", "weight", "allergy") if _s(d.get(k))}
    meds = []
    for m in (x.get("medicines") or [])[:12]:
        if not isinstance(m, dict) or not _s(m.get("name")):
            continue
        try:
            days = max(0, min(365, int(str(m.get("days") or 0).split()[0])))
        except (TypeError, ValueError, IndexError):
            days = 0
        meds.append({"name": _s(m["name"], 80), "dose": _s(m.get("dose"), 60), "days": days or "",
                     "when": [t for t in ("morning", "afternoon", "evening", "night", "sos") if t in (m.get("when") or [])],
                     "food": m.get("food") if m.get("food") in ("after", "before", "empty") else "", "note": _s(m.get("note"), 120),
                     "unclear": bool(m.get("unclear")) or "(?)" in str(m.get("name"))})
    out["medicines"] = meds
    out["lines"] = [{"text": _s(t.get("text") if isinstance(t, dict) else t, 300)} for t in (x.get("lines") or [])[:40]
                    if _s(t.get("text") if isinstance(t, dict) else t)]
    who = " ".join((out["doctor_name"], out["place"], out["doctor_quals"]))
    if OURS_SID.search(who):  # Dr. Siddharth or Dr. Chandni Kapoor: the Kapoor Dental Clinic pad
        out["pad"] = "sid"
    elif OURS_ANIL.search(who) and out["pad"] != "sid":  # Dr. Anil (A.K.) Kapoor: the Kapoor Clinic pad
        out["pad"] = "anil"
    return out


# ---- after reading: name, date, typed pad, and the medicines, readings and allergy --------------------------------------
def apply(rep, x):
    """rep = the patient's own report (with id). Returns {"dup": other report} when the same paper was already there (this
    copy is then deleted), else {"report": rep, "meds": [...], "reads": [...], "allergy": "..."}."""
    uid = g.user["id"]
    if not x.get("medical"):
        A.db_update("reports", rep["id"], {"read_at": A.now().isoformat()})
        return {"report": rep, "meds": [], "reads": [], "allergy": ""}
    ck, rx = key(x), rx_of(x.get("rx_no"))
    dup = same(uid, ck=ck, rx=rx, skip=rep["id"])
    if dup:  # the same paper was already in My reports: no second copy
        A.db_delete("reports", rep["id"])
        A.drop_file(rep.get("file_path"))
        return {"dup": dup}
    k = x["kind"]
    p = {"title": title(k, x.get("about"), rep.get("title")), "read_at": A.now().isoformat()}
    if k in KIND:
        p["kind"], p["kind_other"] = KIND[k]
    if when(x.get("date")):
        p["report_date"] = when(x["date"])
    doc = x.get("doctor_name") or x.get("place")
    if doc:
        p["doctor"] = doc[:80]
    if ck:
        p["content_key"] = ck
    A.db_update("reports", rep["id"], p)
    rep = dict(rep, **p)
    pad = {"anil": "anil", "sid": "sid"}.get(x.get("pad"), "ak")
    mine = not x.get("patient") or first(x["patient"]) == first(g.user.get("name"))
    out = {"report": rep, "meds": [], "reads": [], "allergy": ""}
    if k == "prescription":
        out["meds"] = add_meds(rep, x, None if mine else x.get("patient"))
    if mine:
        out["reads"] = add_readings(rep, x)
        out["allergy"] = add_allergy(x)
    x = dict(x, _added={"meds": out["meds"], "reads": out["reads"], "allergy": out["allergy"]})  # shown on the report page
    put_rx(rep["id"], x, pad)
    rep["rx_data"], rep["pad"] = x, pad
    return out


def put_rx(rid, x, pad):
    """The typed reading is stored only through report_rx_put (checks the server secret and that the report is the
    signed-in patient's own), so nobody can put a made-up prescription on a clinic pad by hand."""
    import ak_calls  # noqa: PLC0415
    try:
        A.http("POST", "/rest/v1/rpc/report_rx_put", g.user["token"],
               data=json.dumps({"p_secret": ak_calls.server_secret(), "p_report": int(rid), "p_data": x, "p_pad": pad}, ensure_ascii=False))
    except Exception:  # noqa: BLE001
        pass


def add_meds(rep, x, for_whom=None):
    """The prescription's medicines into My medicines with reminders (owner: no step for the patient)."""
    uid = g.user["id"]
    start = date.fromisoformat(when(x.get("date")) or A.my_now().date().isoformat())
    today = A.my_now().date()
    have = {_s(m.get("name")).lower() for m in A.db_get("medicines", user_id=f"eq.{uid}", active="is.true", select="name")}
    doc = x.get("doctor_name") or x.get("place") or "your doctor"
    rows = []
    for m in x.get("medicines") or []:
        if m.get("unclear") or m["name"].lower() in have:
            continue  # a line the AI could not read is never made into a reminder
        days = m.get("days") or 0
        ends = start + timedelta(days=days - 1) if days else None
        if ends and ends < today:
            continue  # this course has already ended
        if not days and when(x.get("date")) and start < today - timedelta(days=60):
            continue  # an old paper with no number of days: not made into a reminder
        bits = ([f"For {for_whom}"] if for_whom else []) + [f"From the paper prescription of {start.strftime('%-d %b %Y')} ({doc})",
                "typed by the app from the photo: check it with the paper"]
        bits += [{"after": "after food", "before": "before food", "empty": "empty stomach"}[m["food"]]] if m.get("food") else []
        bits += [f"for {days} days"] if days else []
        bits += ["only when needed"] if "sos" in m["when"] else []
        bits += [m["note"]] if m.get("note") else []
        rows.append({"name": m["name"], "dose": m.get("dose") or None, "times": [t for s, t in SLOT_AT if s in m["when"]],
                     "notes": ", ".join(bits)[:300], "active": True, "until": ends.isoformat() if ends else None, "from_report": rep["id"]})
        have.add(m["name"].lower())
    if rows:
        A.db("POST", "medicines", body=rows, prefer="return=minimal")
    return [r["name"] for r in rows]


def add_readings(rep, x):
    import ak_rxfmt as F  # noqa: PLC0415
    d = x.get("details") or {}
    src = f'Paper · {(x.get("doctor_name") or x.get("place") or "doctor")[:40]}'[:60]
    at = (datetime.fromisoformat(when(x["date"]) + "T10:00:00").replace(tzinfo=A.TZ) if when(x.get("date")) else A.now()).isoformat()
    saved = {r.get("kind") for r in A.db_get("vitals", user_id=f"eq.{g.user['id']}", source=f"eq.{src}", measured_at=f"eq.{at}", select="kind,source,measured_at")
             if r.get("source") == src and r.get("measured_at", "")[:10] == at[:10]}
    out = []
    for kind, v1, v2, unit in F.readings_of(d):
        if kind in saved:
            continue
        A.db_insert("vitals", {"kind": kind, "value": v1, "value2": v2, "unit": unit, "source": src, "measured_at": at})
        out.append(kind)
    return out


def add_allergy(x):
    import ak_rxfmt as F  # noqa: PLC0415
    alg = _s((x.get("details") or {}).get("allergy"), 160)
    if not alg or F._NONE.match(alg):
        return ""
    prof = (A.db_get("profiles", user_id=f"eq.{g.user['id']}", select="allergies", limit="1") or [None])[0]
    had = ((prof or {}).get("allergies") or "").strip()
    if alg.lower() in had.lower():
        return ""
    new = (((had + "; ") if had else "") + alg)[:500]
    A.db("POST", "profiles", params={"on_conflict": "user_id"}, body={"user_id": g.user["id"], "allergies": new},
         prefer="resolution=merge-duplicates,return=minimal")  # the same upsert as the My details form
    return alg


# ---- the typed pad -----------------------------------------------------------------------------------------------------
def pad_html(rep):
    """The paper typed onto its doctor's pad: Kapoor Clinic (Dr. Anil), Kapoor Dental Clinic (Dr. Siddharth or Dr. Chandni),
    or the AK Healthcare pad with the other doctor's name and place."""
    import ak_visit as V  # noqa: PLC0415
    x = rep.get("rx_data") or {}
    if not x:
        return ""
    pad = rep.get("pad") if rep.get("pad") in PADS else "ak"
    d = dict(x.get("details") or {})
    if x.get("age"):
        d["age"] = x["age"]
    if x.get("sex"):
        d["sex"] = x["sex"]
    pd = when(x.get("date"))
    n = {"doctor": pad if pad in ("anil", "sid") else "ak", "details": d, "complaint": x.get("complaint"), "diagnosis": x.get("diagnosis"),
         "medicines": [dict(m, gen="") for m in x.get("medicines") or []], "tests": x.get("tests"), "advice": x.get("advice"),
         "follow_up": when(x.get("follow_up")), "paper_date": pd, "created_at": (pd or A.now().date().isoformat()) + "T09:00:00+05:30"}
    b = {"id": 0, "patient_name": x.get("patient") or rep.get("patient_name") or "", "kind": "", "patient_place": ""}
    if pad in ("anil", "sid"):
        return V.rx_html(n, b, photo=True)
    return ak_sheet(n, b, x)


def scrub(t):
    """Our three doctors' names never appear on the AK Healthcare pad (owner 2026-12-28)."""
    return re.sub(r"\s{2,}", " ", OURS.sub("", t or "")).strip(" ,;:-") if t else t


AK_ML = '<p class="rx-ml">This typed copy is not valid for medico-legal purposes.</p>'  # a lab report is not a prescription


def ak_sheet(n, b, x):
    """The AK Healthcare pad for a paper from another doctor or place (never Kapoor Clinic's address on it)."""
    import ak_rxfmt as F  # noqa: PLC0415
    import ak_visit as V  # noqa: PLC0415
    d = n["details"]
    for k in ("complaint", "diagnosis", "tests", "advice"):  # never our doctors' names on this pad
        n[k] = scrub(n.get(k))
    x = dict(x, lines=[t for t in x.get("lines") or [] if not OURS.search(t.get("text") or "")])
    sec = lambda lab, val: f'<div class="rx-sec"><small>{lab}</small><p>{esc(val)}</p></div>' if val else ""
    lines = "".join(f"<li>{esc(t['text'])}</li>" for t in x.get("lines") or [])
    inner = (F.vitals_html(d) + F.allergy_html(d.get("allergy"))
             + sec("Complaint", n.get("complaint")) + sec("Findings and diagnosis", n.get("diagnosis"))
             + (F.med_table(n["medicines"], F.start_day(n), V.SLOTS, V.FOOD) if n["medicines"] else "")
             + sec("Tests to do", n.get("tests")) + sec("Advice", n.get("advice"))
             + (f'<div class="rx-sec"><small>Follow-up</small><p><b>{V.date_word(n["follow_up"])}</b></p></div>' if n.get("follow_up") else "")
             + (f'<div class="rx-sec"><small>Written on the paper</small><ul class="rx-lines">{lines}</ul></div>' if lines else "")
             + PAD_NOTE + AK_ML)
    who = "" if OURS.search(x.get("doctor_name") or "") else (x.get("doctor_name") or "")  # never one of our doctors here
    place = "" if OURS.search(x.get("place") or "") else (x.get("place") or "")

    pt = ([f'<div><small>Patient</small><b>{esc(b.get("patient_name") or "")}</b></div>']
          + ([f'<div><small>Age / Sex</small><b>{F.age_sex(d)}</b></div>'] if F.age_sex(d) else [])
          + ([f'<div><small>Weight</small><b>{F.val("weight", d["weight"])}</b></div>'] if d.get("weight") else [])
          + ([f'<div><small>Date</small><b>{V.date_word(n["paper_date"])}</b></div>'] if n.get("paper_date") else []))
    mp = (f'<a class="noprint sm" href="https://www.google.com/maps/search/?api=1&query={esc(__import__("urllib.parse").parse.quote(place + ", " + x["place_address"]))}" '
          'target="_blank" rel="noopener">Open in Google Maps</a>') if place and x.get("place_address") else ""
    foot = (f'<div class="rx-foot"><span class="rx-pin" aria-hidden="true">📍</span><div><b>{esc(place)}</b>'
            + (f'<small>{esc(x["place_address"])}</small>' if x.get("place_address") else "") + mp + "</div></div>") if place else ""
    return (f'<div class="rx akpad" id="rxsheet">{V.RX_WM}<div class="rx-head"><div class="rx-brand">{V.RX_LOGO}<div><b>AK Healthcare</b>'
            '<small>Typed copy of your paper</small></div></div>'
            f'<div class="rx-doc"><b>{esc(who or place or "Doctor")}</b>'
            + (f'<small>{esc(x["doctor_quals"])}</small>' if x.get("doctor_quals") else "")
            + (f'<small>{esc(place)}</small>' if place and who else "") + '</div></div>'
            f'<div class="rx-pt">{"".join(pt)}</div>' + inner + foot + "</div>")


def added_line(res):
    """What the app put into the app from this paper (shown once, after reading)."""
    bits = []
    if res.get("meds"):
        bits.append(f'💊 <span>Added to My medicines, with reminders:</span> <b>{esc(", ".join(res["meds"]))}</b>')
    if res.get("reads"):
        bits.append('📈 <span>The paper\'s readings were saved in My readings.</span>')
    if res.get("allergy"):
        bits.append(f'⚠️ <span>Added to my allergies:</span> <b>{esc(res["allergy"])}</b>')
    if not bits:
        return ""
    return ('<div class="card rr-saved"><h3>✓ Added to your app</h3>' + "".join(f"<p>{b}</p>" for b in bits)
            + '<p class="muted sm">The app typed these from your photo. Check them with the paper. You can change or delete them in My medicines.</p></div>')


def saved_line(res):
    """The line under the Ask AI answer: saved in My reports, or already there."""
    if not res:
        return ""
    if res.get("dup"):
        r = res["dup"]
        return (f'<p class="rr-saved muted sm">📁 <span>This paper is already in My reports:</span> '
                f'<a class="link" href="/reports/{r["id"]}">{esc(label(r))}</a></p>')
    r = res["report"]
    return (f'<p class="rr-saved sm">📁 <span>Saved in My reports:</span> <a class="link" href="/reports/{r["id"]}">{esc(label(r))}</a></p>'
            + added_line(res))


# ---- Ask AI -----------------------------------------------------------------------------------------------------------
ASK_NOTE = ("The patient attached a photo or PDF to this question (below). If it is a medical paper, read all of it and answer "
            "about what is written on it. If it names a medical store, clinic, hospital or lab, you may say that; never name "
            "any other shop, company or place.\n\n")


PAPER_RULE = (
    " PAPER RULE (the one exception to the medicine safety rule, only for the patient's own paper attached or chosen with "
    "this question): when the paper is a prescription or another paper from a doctor, read out EVERY medicine written on "
    "it, one line each, exactly as written: the name with its form and strength, how much, how often, for how many days, "
    "before or after food, and for drops which eye or ear. Start each of these lines with \"Written on the paper:\" (in "
    "Hindi: \"पर्चे पर लिखा है:\") and, in the same sentence after a dash, say in a few plain words what that kind of medicine "
    "is usually for (for example: drops that lower the pressure in the eye). Then read out the tests, the results with "
    "their normal ranges, the advice and the follow-up date written on it. Copy only what is written: never add a "
    "medicine, never change or suggest a dose, never say whether to keep taking, stop or change any of them; if a word is "
    "hard to read, say so. End by saying to follow the paper and to ask the doctor who wrote it about any doubt.")


def is_rx(res):
    r = (res or {}).get("report") or (res or {}).get("dup") or {}
    return r.get("kind") == "prescription"


def clinic_rx_text(bid):
    """The clinic's prescription as text, for Ask AI (the same words as its Share text)."""
    import ak_visit as V  # noqa: PLC0415
    n = (A.db_get("visit_notes", booking_id=f"eq.{int(bid)}", limit="1") or [None])[0]
    b = (A.db_get("bookings", id=f"eq.{int(bid)}", limit="1") or [None])[0]
    if not n or not b:
        return ""
    try:
        return "The clinic's prescription:\n" + V.share_text(n, b)
    except Exception:  # noqa: BLE001
        return ""


# ---- the two ways in ------------------------------------------------------------------------------------------------------
def from_upload(data, mime):
    """A file the patient is adding (My reports or Ask AI): the same file already there → that report, else None."""
    return same(g.user["id"], fh=file_hash(data))


def save_attached(data, mime, x):
    """Ask AI: a medical paper not yet in My reports is saved there, typed and put into the app."""
    if not x or not x.get("medical"):
        return None
    dup = same(g.user["id"], fh=file_hash(data), ck=key(x), rx=rx_of(x.get("rx_no")))
    if dup:
        return {"dup": dup}
    k = x.get("kind") or "other"
    kind, other = KIND.get(k, ("other", None))
    path = A.store_file(data, mime)
    row = {"patient_name": g.user.get("name") or None, "kind": kind, "kind_other": other, "title": title(k, x.get("about"), "Medical paper"),
           "notes": "Saved from Ask AI.", "shared": True,  # like My reports: the clinic can see it (owner 2026-12-28)
           "file_path": path, "file_type": mime, "file_hash": file_hash(data)}
    try:
        rows = A.db("POST", "reports", body=row, prefer="return=representation")
    except A.Fail:
        A.drop_file(path)
        return None
    rep = rows[0] if rows else None
    return apply(rep, x) if rep else None


def start(data, mime):
    """Ask AI: read the attached file while the answer is written; join() gives the JSON or None."""
    box = {}

    def run():
        try:
            box["x"] = read(data, mime)[0]
        except Exception:  # noqa: BLE001
            box["x"] = None

    t = threading.Thread(target=run, daemon=True)
    t.start()

    def join():
        t.join(100)
        return box.get("x")
    return join


READING = {}  # report id -> when its reading started on this server
GATE = threading.BoundedSemaphore(2)  # at most two papers read at once here: the AI refuses bursts (seen 28 Dec 2026)


@app.post("/api/reports/<int:rid>/read")
@A.authed
def api_read(rid):
    """The report page reads a newly added paper by itself (owner: automatic, no button)."""
    import time  # noqa: PLC0415

    import ak_ai  # noqa: PLC0415
    rows = A.db_get("reports", id=f"eq.{rid}", user_id=f"eq.{g.user['id']}", limit="1")
    if not rows or not rows[0].get("file_path"):
        return {"ok": False}
    if rows[0].get("read_at"):  # already read (maybe by another open page): show it
        return {"ok": True, "go": f"/reports/{rid}"}
    if not ak_ai.agreed():
        return {"ok": False, "agree": True}
    if time.time() - READING.get(rid, 0) < 200:  # the same paper is being read right now (two pages open)
        return {"ok": False, "busy": True}
    rep = rows[0]
    fr = A.http("GET", f"/storage/v1/object/authenticated/reports/{rep['file_path']}", g.user["token"])
    if not fr.ok:
        print(f"[paper] report {rid}: the file could not be opened ({fr.status_code})", flush=True)
        return {"ok": False}
    READING[rid] = time.time()
    try:
        if not GATE.acquire(timeout=60):
            return {"ok": False, "busy": True}
        try:
            x, err = read(fr.content, rep.get("file_type") or "image/jpeg")
        finally:
            GATE.release()
    finally:
        READING.pop(rid, None)
    if err:
        print(f"[paper] report {rid}: not read ({err})", flush=True)
        return {"ok": False, "error": err}
    res = apply(rep, x)
    if res.get("dup"):
        return {"ok": True, "go": f'/reports/{res["dup"]["id"]}?same=1'}
    return {"ok": True, "go": f"/reports/{rid}"}


def report_view(r):
    """The top of a report page: the typed pad (the photo folded under it), or "Reading your paper…" while it is read."""
    out = ""
    if request.args.get("same"):
        out += '<p class="chip warn">This paper is already in My reports.</p>'
    if r.get("rx_data") and (r["rx_data"] or {}).get("medical", True):
        import ak_rxfmt  # noqa: PLC0415
        import ak_visit as V  # noqa: PLC0415
        fname = re.sub(r"[^A-Za-z0-9]+", "-", r.get("title") or "Paper").strip("-")[:60] + ".pdf"
        out += (V.VCSS + "<style>@media print{main>:not(#rxsheet){display:none!important}}</style>" + added_line((r["rx_data"] or {}).get("_added") or {}) + pad_html(r)
                + '<div class="rx-btns noprint"><button type="button" class="btn" onclick="print()">🖨️ Print</button>'
                f'<button type="button" class="btn ghost" id="rxpdf" data-file="{esc(fname)}">📤 Share PDF</button></div>'
                '<p class="muted sm noprint rx-pdfnote" id="rxpdfmsg" role="status" hidden></p>' + ak_rxfmt.RXPDF_JS)
    elif r.get("file_path") and not r.get("read_at") and not r.get("rx_booking"):
        out += (f'<div class="card rr-reading" id="rdwait" data-rid="{r["id"]}"><p>⏳ <span>Reading your paper…</span></p>'
                '<p class="muted sm">The app types it out, names it and dates it as written, and adds its medicines to your reminders. '
                'This can take up to two minutes.</p></div>' + READ_JS)
    return out


def title_html(t):
    """A paper's title with its kind word in its own <span>, so Hindi users read "पर्चा: Fever and cough"."""
    t = str(t or "")
    for w in sorted(set(WORD.values()), key=len, reverse=True):
        if t.startswith(w + ": "):
            return f"<span>{A.esc(w)}</span>: {A.esc(t[len(w) + 2:])}"
    return A.esc(t)


def old_papers(rows):
    """Papers saved before 28 Dec 2026 are typed onto the new pads by themselves when the patient opens My reports
    (owner 2026-12-28: "जितने भी पुराने प्रिस्क्रिप्शंस ... सबको नए तरीके में चेंज कर दो"). One at a time, up to 10 a visit."""
    import ak_ai  # noqa: PLC0415
    todo = [r["id"] for r in rows if r.get("file_path") and not r.get("read_at") and not r.get("rx_booking")][:10]
    if not todo or not ak_ai.agreed():
        return ""
    return (f'<div class="rr-reading" id="oldpp" data-ids="{",".join(str(i) for i in todo)}"><p>⏳ <span>Typing your saved papers onto the new pad…</span> '
            f'<b id="oldn">0</b> / <b id="oldtot">{len(todo)}</b></p></div>'
            """<script>(function(){var w=document.getElementById('oldpp');if(!w)return;var now=Date.now(),ls=window.localStorage,
ids=w.dataset.ids.split(',').filter(function(i){try{return now-(+ls.getItem('akold2-'+i)||0)>864e5;}catch(e){return true;}}),k=0,any=false;
/* a paper the AI could not read now is tried again only the next day, not on every visit */
if(!ids.length){w.hidden=true;return;}var tot=document.getElementById('oldtot');if(tot)tot.textContent=ids.length;
function next(){if(k>=ids.length){if(any)location.reload();else w.hidden=true;return;}
try{ls.setItem('akold2-'+ids[k],String(now));}catch(e){}
fetch('/api/reports/'+ids[k]+'/read',{method:'POST',credentials:'same-origin'}).then(function(r){return r.json();}).then(function(j){if(j&&j.ok)any=true;})
.catch(function(){}).then(function(){k++;var n=document.getElementById('oldn');if(n)n.textContent=k;next();});}
next();})();</script>""")


READ_JS = """<script>(function(){var w=document.getElementById('rdwait');if(!w)return;var tries=0;
function T(s){return window.AKT?AKT(s):s;}
function fail(){w.innerHTML='<p class="muted sm">'+T('The paper could not be read right now. The app tries again the next time you open this page.')+'</p>'
+'<button type="button" class="btn ghost sm" id="rdagain">'+T('Try again now')+'</button>';
document.getElementById('rdagain').onclick=function(){location.reload();};}
function go(){tries++;fetch('/api/reports/'+w.dataset.rid+'/read',{method:'POST',credentials:'same-origin'}).then(function(r){return r.json()}).then(function(j){
if(j.go){location.href=j.go;return;}if(j.agree){location.href='/ai-agree?next='+encodeURIComponent(location.pathname);return;}
if(j.busy&&tries<12){setTimeout(go,15000);return;}  /* the same paper is being read on another open page: wait for it */
fail();}).catch(function(){if(tries<2)setTimeout(go,5000);else fail();});}
go();})();</script>"""

ATTACH = ('<div class="attach"><label class="btn ghost sm" for="afile">📎 <span>Attach a photo or PDF</span></label>'
          '<input id="afile" name="file" type="file" accept="image/*,application/pdf" data-shrink hidden>'
          '<span class="muted sm" id="aname"></span>'
          '<button type="button" class="btn ghost sm" id="aclear" hidden aria-label="Remove the file">✕</button></div>'
          '<div class="muted sm">A report or prescription you attach is read with your question and saved in My reports with '
          'the date and name written on it. Your doctors at AK Healthcare can see it too; to keep it only for yourself, untick '
          'that on the report. The same paper is not saved twice.</div>')
ATTACH_JS = """<script>(function(){var i=document.getElementById('afile'),n=document.getElementById('aname'),c=document.getElementById('aclear');
if(!i)return;function show(){var f=i.files&&i.files[0];n.textContent=f?('📎 '+f.name):'';c.hidden=!f;}
i.addEventListener('change',function(){setTimeout(show,60);});c.onclick=function(){i.value='';show();};
var q=document.getElementById('q');if(q){q.form.addEventListener('submit',function(){if(i.files&&i.files[0]&&!q.value.trim())q.value='Please explain this paper in simple words.';},true);
i.addEventListener('change',function(){q.required=!(i.files&&i.files[0]);});}
})();</script>"""

A.CSS_PARTS.append(
    ".attach{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.rr-saved{margin:8px 0 0}.card.rr-saved{border-left:4px solid #1E7A3C}"
    ".rx-typed{background:#FFF7E6;border:1px solid #F2D49B;border-radius:10px;padding:8px 10px;font-size:13px;margin:10px 0}"
    ".rx-lines{margin:4px 0 0;padding-left:18px}.rx-lines li{margin:2px 0}"
    "@media print{.rx-typed{background:#fff}}"
    "@media(max-width:520px){.akpad .rx-doc{text-align:left;flex-basis:100%}}")

HI_PAIRS = (
    ("34 years", "34 साल"),
    ("Leave it empty: the app names it from the paper", "खाली छोड़ दें: ऐप पर्चे से नाम रख देगा"),
    ("Typing your saved papers onto the new pad…", "आपके सेव किए पर्चे नए पैड पर टाइप हो रहे हैं…"),
    ("This typed copy is not valid for medico-legal purposes.", "यह टाइप की हुई कॉपी मेडिको-लीगल (कानूनी) काम के लिए मान्य नहीं है।"),
    ("Typed by the app from your photo of the paper.", "ऐप ने आपके पर्चे की फ़ोटो से यह टाइप किया है।"),
    ("The paper is the real one. If anything here is different from the paper, follow the paper and ask the doctor who wrote it.",
     "असली पर्चा कागज़ वाला ही है। अगर यहाँ कुछ भी कागज़ से अलग है, तो कागज़ वाली बात मानें और लिखने वाले डॉक्टर से पूछें।"),
    ("Typed copy of your paper", "आपके पर्चे की टाइप की हुई कॉपी"), ("Written on the paper", "पर्चे पर लिखा है"),
    ("Added to My medicines, with reminders:", "मेरी दवाइयों में जोड़ा, याद दिलाने के साथ:"),
    ("The paper's readings were saved in My readings.", "पर्चे की जाँच मेरी रीडिंग में सेव कर दी गई।"),
    ("Added to my allergies:", "मेरी एलर्जी में जोड़ा:"), ("✓ Added to your app", "✓ आपके ऐप में जोड़ा गया"),
    ("The app typed these from your photo. Check them with the paper. You can change or delete them in My medicines.",
     "ऐप ने ये आपकी फ़ोटो से टाइप किए हैं। इन्हें पर्चे से मिला लें। आप इन्हें मेरी दवाइयाँ में बदल या मिटा सकते हैं।"),
    ("This paper is already in My reports:", "यह पर्चा पहले से मेरी रिपोर्ट में है:"),
    ("This paper is already in My reports.", "यह पर्चा पहले से मेरी रिपोर्ट में है।"),
    ("Saved in My reports:", "मेरी रिपोर्ट में सेव किया:"),
    ("Reading your paper…", "आपका पर्चा पढ़ा जा रहा है…"),
    ("The app types it out, names it and dates it as written, and adds its medicines to your reminders. This can take up to two minutes.",
     "ऐप इसे टाइप करता है, उस पर लिखा नाम और तारीख लगाता है, और इसकी दवाइयाँ आपके रिमाइंडर में जोड़ता है। इसमें दो मिनट तक लग सकते हैं।"),
    ("The paper could not be read right now. The app tries again the next time you open this page.",
     "अभी पर्चा पढ़ा नहीं जा सका। अगली बार यह पेज खोलने पर ऐप फिर से कोशिश करेगा।"),
    ("Attach a photo or PDF", "फ़ोटो या PDF लगाएँ"), ("Try again now", "अभी फिर से कोशिश करें"),
    ("A report or prescription you attach is read with your question and saved in My reports with the date and name written on it. Your doctors at AK Healthcare can see it too; to keep it only for yourself, untick that on the report. The same paper is not saved twice.",
     "आप जो रिपोर्ट या पर्चा लगाते हैं, वह आपके सवाल के साथ पढ़ा जाता है और उस पर लिखी तारीख और नाम के साथ मेरी रिपोर्ट में सेव हो जाता है। एके हेल्थकेयर के आपके डॉक्टर भी इसे देख सकते हैं; इसे सिर्फ़ अपने लिए रखना हो तो रिपोर्ट पर वह टिक हटा दें। एक ही पर्चा दो बार सेव नहीं होता।"),
    ("Your privacy stays with you", "आपकी प्राइवेसी आपके पास रहेगी"),
    ("Your privacy stays with you. Your records are yours: no ads, nothing sold, and no other patient can see them. This is what happens to your information, in plain words.",
     "आपकी प्राइवेसी आपके पास रहेगी। आपके रिकॉर्ड आपके हैं: कोई विज्ञापन नहीं, कुछ बेचा नहीं जाता, और कोई दूसरा मरीज़ इन्हें नहीं देख सकता। आपकी जानकारी के साथ क्या होता है, आसान शब्दों में:"),
    ("See the photo of the paper", "पर्चे की फ़ोटो देखें"), ("From the clinic", "क्लिनिक से"),
    ("Lab test", "लैब जाँच"), ("Scan", "स्कैन"), ("Medical paper", "डॉक्टर का कागज़"), ("Saved from Ask AI.", "Ask AI से सेव किया।"),
    ("Prescriptions, X-rays, scans and test reports", "पर्चे, एक्स-रे, स्कैन और टेस्ट रिपोर्ट"),
    ("Title (optional)", "नाम (चाहें तो)"),
    ("The app reads your paper, names it and dates it as written on it, and adds the medicines of a prescription to your reminders. The same paper is not saved twice.",
     "ऐप आपका पर्चा पढ़ता है, उस पर लिखे नाम और तारीख से उसे सेव करता है, और पर्चे की दवाइयाँ आपके रिमाइंडर में जोड़ देता है। एक ही पर्चा दो बार सेव नहीं होता।"),
    ("Saved in My reports.", "मेरी रिपोर्ट में सेव हो गया।"),
    ("Follow-up due", "फ़ॉलो-अप की तारीख"),
    ("This paper is already in My reports:", "यह पर्चा पहले से मेरी रिपोर्ट में है:"),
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
