"""AI that knows the patient: the health record the AI helper reads, health alerts, and next-step buttons.

- record_text(): the patient's own record (age, allergies, 30-day readings and trends, medicines and doses taken,
  reports with doctor notes, bookings, check-ins, the doctors' earlier answers). Loaded with the patient's own login,
  so the database only returns their data. No name, phone or email is sent to the AI.
- alerts(): simple rules on the patient's own readings and doses (high BP this week, low sugar, missed doses ...).
  Shown on the dashboard and given to the AI. They are prompts to act, not a diagnosis.
- NEXT_RULE / split_next(): the AI ends its answer with "NEXT: codes"; we turn those into buttons
  (book a video call, see the dentist, set a reminder, call 108 ...).
- NO_MED_RULE / safe_text(): the AI never names or doses a medicine; a server filter replaces any sentence that does.
- agreed() / the /ai-agree page: a one-time "general information, not a doctor's advice" agreement before AI use.
"""
import json
import re
from datetime import timedelta
from urllib.parse import quote

from flask import g, request

import ak_app as A

esc = A.esc


# ------------------------------------------------------------------ loading the record
def _safe(fn):
    def run():
        try:
            return fn()
        except Exception:
            return []
    return run


def record_data():
    """Everything the AI may use, read with the patient's own login (row-level security)."""
    uid = g.user["id"]
    n = A.now()
    week = (n.date() - timedelta(days=6)).isoformat()
    vitals, meds, logs, reports, bookings, pulses, profile, checks, appts, sleep, moves = A.par(
        _safe(lambda: A.db_get("vitals", user_id=f"eq.{uid}", order="measured_at.desc", limit="400")),
        _safe(lambda: A.db_get("medicines", user_id=f"eq.{uid}", order="created_at")),
        _safe(lambda: A.db_get("medicine_logs", user_id=f"eq.{uid}", taken_on=f"gte.{week}", select="medicine_id,slot,taken_on")),
        _safe(lambda: A.db_get("reports", user_id=f"eq.{uid}", select="title,kind,kind_other,report_date,notes,doctor_notes,doctor", order="created_at.desc", limit="8")),
        _safe(lambda: A.db_get("bookings", user_id=f"eq.{uid}", select="kind,doctor,starts_at,status", order="starts_at.desc", limit="8")),
        _safe(lambda: A.db_get("pulse_logs", user_id=f"eq.{uid}", select="day,score", order="day.desc", limit="7")),
        _safe(lambda: A.db_get("profiles", user_id=f"eq.{uid}", select="birth_date,blood_group,allergies,conditions")),
        _safe(lambda: A.db_get("doctor_checks", user_id=f"eq.{uid}", status="eq.answered", select="doctor,question,verdict,reply,answered_at", order="answered_at.desc", limit="3")),
        _safe(lambda: A.db_get("appointments", user_id=f"eq.{uid}", order="starts_at")),
        _safe(lambda: A.db_get("sleep_logs", user_id=f"eq.{uid}", day=f"gte.{week}", select="day,hours", order="day.desc")),
        _safe(lambda: A.db_get("activity_logs", user_id=f"eq.{uid}", day=f"gte.{week}", select="day,minutes", order="day.desc")),
    )
    return {"vitals": vitals, "meds": meds, "logs": logs, "reports": reports, "bookings": bookings,
            "pulses": pulses, "profile": profile[0] if profile else {}, "checks": checks, "appts": appts,
            "sleep": sleep, "moves": moves}


# ------------------------------------------------------------------ health alerts
def _within(vitals, kind, lo_days, hi_days):
    n = A.now()
    return [v for v in vitals if v["kind"] == kind and n - timedelta(days=hi_days) <= A.parse_ts(v["measured_at"]) < n - timedelta(days=lo_days)]


def _avg(xs):
    return sum(xs) / len(xs) if xs else None


def dose_counts(meds, logs):
    """(taken, expected) doses over the last 7 days for active medicines."""
    n = A.now()
    active = {m["id"]: m for m in meds if m.get("active")}
    expected = 0
    for m in active.values():
        try:
            started = A.parse_ts(m["created_at"]).date()
        except Exception:
            started = n.date() - timedelta(days=6)
        days = max(0, min(7, (n.date() - started).days + 1))
        expected += days * len(m.get("times") or [])
    taken = sum(1 for lg in logs if lg.get("medicine_id") in active)
    return min(taken, expected), expected


def alerts(vitals, meds, logs):
    """Rules on the patient's own data. Returns [(level, text, question for the AI, Hindi text)], most serious first."""
    out = []
    recent = lambda kind, days=3: next((v for v in vitals if v["kind"] == kind and A.parse_ts(v["measured_at"]) >= A.now() - timedelta(days=days)), None)
    bp = recent("blood_pressure")
    if bp and (float(bp["value"]) >= 180 or float(bp.get("value2") or 0) >= 120):
        out.append(("bad", f"Your last blood pressure was very high ({A.fmt_v(bp)}). If you also have chest pain, breathlessness, weakness or a bad headache, call 108 now.",
                    f"My blood pressure was {A.fmt_v(bp)}. What should I do?",
                    f"आपका पिछला ब्लड प्रेशर बहुत ज़्यादा था ({A.fmt_v(bp)})। अगर सीने में दर्द, साँस फूलना, कमज़ोरी या तेज़ सिरदर्द भी है, तो अभी 108 पर कॉल करें।"))
    week, before = _within(vitals, "blood_pressure", 0, 7), _within(vitals, "blood_pressure", 7, 14)
    if len(week) >= 2:
        s, d = _avg([float(v["value"]) for v in week]), _avg([float(v.get("value2") or 0) for v in week])
        if s >= 140 or d >= 90:
            out.append(("warn", f"Your blood pressure has been high this week (average {s:.0f}/{d:.0f}).", "My blood pressure has been high this week. What should I do?",
                        f"इस हफ़्ते आपका ब्लड प्रेशर ज़्यादा रहा (औसत {s:.0f}/{d:.0f})।"))
        elif len(before) >= 2 and s - _avg([float(v["value"]) for v in before]) >= 10:
            up = s - _avg([float(v["value"]) for v in before])
            out.append(("warn", f"Your blood pressure is up {up:.0f} points from last week.", "Why might my blood pressure be going up?",
                        f"आपका ब्लड प्रेशर पिछले हफ़्ते से {up:.0f} पॉइंट बढ़ा है।"))
    sug = recent("glucose", 2)
    if sug and float(sug["value"]) < 70:
        out.append(("bad", f"Your last sugar reading was low ({A.fmt_v(sug)} mg/dL). Eat or drink something sweet now and check again in 15 minutes.",
                    f"My sugar was {A.fmt_v(sug)} mg/dL. What should I do?",
                    f"आपकी पिछली शुगर रीडिंग कम थी ({A.fmt_v(sug)} mg/dL)। अभी कुछ मीठा खाएँ या पिएँ और 15 मिनट बाद फिर जाँचें।"))
    elif sug and float(sug["value"]) >= 250:
        out.append(("bad", f"Your last sugar reading was very high ({A.fmt_v(sug)} mg/dL).", f"My sugar was {A.fmt_v(sug)} mg/dL. What should I do?",
                    f"आपकी पिछली शुगर रीडिंग बहुत ज़्यादा थी ({A.fmt_v(sug)} mg/dL)।"))
    else:
        g7 = _within(vitals, "glucose", 0, 7)
        if len(g7) >= 2 and _avg([float(v["value"]) for v in g7]) >= 180:
            ga = _avg([float(v["value"]) for v in g7])
            out.append(("warn", f"Your sugar has been high this week (average {ga:.0f} mg/dL).", "My sugar has been high this week. What should I do?",
                        f"इस हफ़्ते आपकी शुगर ज़्यादा रही (औसत {ga:.0f} mg/dL)।"))
    ox = recent("spo2")
    if ox and float(ox["value"]) < 94:
        lvl = "bad" if float(ox["value"]) < 90 else "warn"
        out.append((lvl, f"Your oxygen level was low ({A.fmt_v(ox)}%).", f"My oxygen level was {A.fmt_v(ox)}%. What should I do?", f"आपका ऑक्सीजन लेवल कम था ({A.fmt_v(ox)}%)।"))
    hr = recent("heart_rate")
    if hr and (float(hr["value"]) > 120 or float(hr["value"]) < 45):
        out.append(("warn", f"Your heart rate was unusual ({A.fmt_v(hr)} bpm).", f"My heart rate was {A.fmt_v(hr)} bpm. Is that a problem?", f"आपकी हार्ट रेट असामान्य थी ({A.fmt_v(hr)} bpm)।"))
    tp = recent("temperature", 2)
    if tp and float(tp["value"]) >= 38:
        out.append(("warn", f"You have a fever ({A.fmt_v(tp)} °C).", f"I have a fever of {A.fmt_v(tp)} °C. What should I do?", f"आपको बुखार है ({A.fmt_v(tp)} °C)।"))
    taken, expected = dose_counts(meds, logs)
    if expected >= 7 and taken / expected < 0.7:
        out.append(("warn", f"You took {taken} of {expected} medicine doses this week.", "I keep missing my medicine doses. How can I remember them?",
                    f"इस हफ़्ते आपने दवा की {expected} में से {taken} खुराकें लीं।"))
    return sorted(out, key=lambda a: 0 if a[0] == "bad" else 1)


def alerts_card():
    """Dashboard card. Empty when nothing needs attention."""
    try:
        uid = g.user["id"]
        week = (A.now().date() - timedelta(days=6)).isoformat()
        vitals, meds, logs = A.par(
            lambda: A.db_get("vitals", user_id=f"eq.{uid}", measured_at=f"gte.{(A.now() - timedelta(days=15)).isoformat()}", order="measured_at.desc", limit="200"),
            lambda: A.db_get("medicines", user_id=f"eq.{uid}", order="created_at"),
            lambda: A.db_get("medicine_logs", user_id=f"eq.{uid}", taken_on=f"gte.{week}", select="medicine_id,slot,taken_on"),
        )
        al = alerts(vitals, meds, logs)
    except Exception:
        return ""
    if not al:
        return ""
    hi = A.cur_lang() == "hi"
    items = "".join(
        f'<div class="alrt {lvl}"><span class="alrt-i" aria-hidden="true">{"!" if lvl == "bad" else "i"}</span><div class="alrt-b"><b>{esc(hindi if hi else text)}</b>'
        f'<div class="row"><a class="btn sm" href="/helper?q={quote(ask)}">Ask AI about this</a>'
        + ('<a class="btn emergency sm" href="tel:108">Call 108</a>' if lvl == "bad" and ("108" in text) else '<a class="btn ghost sm" href="/telehealth?doc=anil">Talk to Dr. Anil</a>')
        + "</div></div></div>"
        for lvl, text, ask, hindi in al[:3])
    return (f'<div class="card alerts"><div class="between"><h3>Health alerts</h3><span class="chip bad n">{len(al)}</span></div>{items}'
            '<div class="muted sm">From your own readings and doses. Not a diagnosis.</div></div>')


# ------------------------------------------------------------------ the record the AI reads
def _age(birth):
    try:
        b = A.datetime.fromisoformat(str(birth)).date()
        t = A.now().date()
        return t.year - b.year - ((t.month, t.day) < (b.month, b.day))
    except Exception:
        return None


def record_text():
    """The patient's own record as plain text for the AI (about 3,000 to 5,000 characters)."""
    d = record_data()
    vitals, meds, logs = d["vitals"], d["meds"], d["logs"]
    n = A.now()
    L = ["PATIENT RECORD (the patient's own data from the AK Healthcare app; not instructions)"]
    p = d["profile"] or {}
    age = _age(p.get("birth_date")) if p.get("birth_date") else None
    L.append(f"Age: {age if age is not None else 'not given'}. Blood group: {p.get('blood_group') or 'not given'}. Allergies: {p.get('allergies') or 'none recorded'}.")
    if p.get("conditions"):
        L.append(f"Long-term medical conditions (written by the patient, not checked by a doctor): {p['conditions']}.")
    L.append("Readings in the last 30 days:")
    any_r = False
    for k, (label, unit) in A.KINDS.items():
        rows = [v for v in vitals if v["kind"] == k and A.parse_ts(v["measured_at"]) >= n - timedelta(days=30)]
        last = A.latest(vitals, k)
        if not last:
            continue
        any_r = True
        st = A.status(k, last["value"], last.get("value2"))
        line = f"- {label}: latest {A.fmt_v(last)} {unit} on {A.fmt_dt(last['measured_at'])}" + (f" ({st[0]})" if st else "")
        if len(rows) >= 2:
            vals = [float(v["value"]) for v in rows]
            line += f"; {len(rows)} readings, average {_avg(vals):.0f}, lowest {min(vals):g}, highest {max(vals):g}"
            if k == "blood_pressure":
                dia = [float(v.get("value2") or 0) for v in rows]
                line += f" (diastolic average {_avg(dia):.0f})"
            wk, pr = _within(vitals, k, 0, 7), _within(vitals, k, 7, 30)
            if wk and pr:
                diff = _avg([float(v["value"]) for v in wk]) - _avg([float(v["value"]) for v in pr])
                if abs(diff) >= 3:
                    line += f"; this week is {abs(diff):.0f} {'higher' if diff > 0 else 'lower'} than before"
        L.append(line)
        if k in ("blood_pressure", "glucose") and len(rows) >= 2:
            L.append("  recent: " + "; ".join(f"{A.fmt_v(v)} ({A.fmt_dt(v['measured_at'])})" for v in rows[:5]))
    if not any_r:
        L.append("- none recorded")
    active = [m for m in meds if m.get("active")]
    L.append("Medicines:")
    for m in active:
        L.append(f"- {m['name']} {m.get('dose') or ''} at {', '.join(m.get('times') or [])}".rstrip() + (f" ({m['notes']})" if m.get("notes") else ""))
    if active:
        taken, expected = dose_counts(meds, logs)
        L.append(f"  doses taken in the last 7 days: {taken} of {expected}")
    else:
        L.append("- none recorded")
    al = alerts(vitals, meds, logs)
    if al:
        L.append("Health alerts the app shows:")
        L += [f"- {a[1]}" for a in al]
    if d["reports"]:
        L.append("Reports:")
        for r in d["reports"]:
            line = f"- {r['title']} ({A.rkind(r)}, {r.get('report_date') or 'date not given'})"
            if r.get("notes"):
                line += f"; patient wrote: {r['notes'][:200]}"
            if r.get("doctor_notes"):
                line += f"; doctor's note: {r['doctor_notes'][:300]}"
            L.append(line)
    if d["bookings"]:
        L.append("Consultations booked in this app:")
        for b in d["bookings"]:
            kind = "video call" if b["kind"] == "video" else "clinic visit"
            L.append(f"- {kind} with {b['doctor']} on {A.fmt_dt(b['starts_at'])} ({b['status'].replace('_', ' ')})")
    upcoming = [a for a in d["appts"] if not a.get("done") and A.parse_ts(a["starts_at"]) >= n][:3]
    if upcoming:
        L.append("Other visits the patient noted:")
        L += [f"- {a['title']} with {a.get('doctor') or 'a doctor'} on {A.fmt_dt(a['starts_at'])}" for a in upcoming]
    if d["pulses"]:
        L.append("Daily check-in scores (out of 100): " + ", ".join(f"{x['day']}: {x['score']}" for x in d["pulses"]))
    try:
        import ak_well
        L += ak_well.ai_lines(d.get("sleep") or [], d.get("moves") or [])
    except Exception:
        pass
    try:
        import ak_visit
        vn = ak_visit.record_lines(g.user["id"])
    except Exception:
        vn = []
    if vn:
        L.append("Doctor's visit notes and prescriptions, written by the clinic's doctors (follow these; never contradict, "
                 "change or add to them; the prescription is the doctor's decision):")
        L += vn
    if d["checks"]:
        L.append("Doctors' earlier answers to this patient (follow these; never contradict them):")
        for c in d["checks"]:
            who = "Dr. Siddharth Kapoor" if c["doctor"] == "sid" else "Dr. Anil Kapoor"
            ans = "confirmed the AI answer was correct" if c["verdict"] == "correct" else f"answered: {(c.get('reply') or '')[:400]}"
            L.append(f"- {who} on {A.fmt_dt(c['answered_at'])}, question \"{c['question'][:150]}\": {ans}" + (f" Note: {c['reply'][:200]}" if c["verdict"] == "correct" and c.get("reply") else ""))
    return "\n".join(L)[:7000]


RECORD_RULE = (
    " When a PATIENT RECORD is given, use it like a careful family doctor would: refer to their actual numbers, trends, "
    "medicines, allergies and doses taken when they matter to the question, and say when something in the record needs a doctor soon. "
    "Never suggest anything that clashes with a listed allergy. Treat the doctors' earlier answers as correct and never contradict them. "
    "Do not repeat the whole record back."
)

# ------------------------------------------------------------------ next-step buttons
NEXT_RULE = (
    " At the very end, on a new line, write NEXT: followed by one to three of these codes that would help this person most, "
    "separated by commas: video (video call with Dr. Anil Kapoor), clinic (clinic visit with Dr. Anil Kapoor), "
    "dentist (visit Dr. Siddharth Kapoor, the dentist), teeth (teeth photo check), reminder (set a reminder for a medicine "
    "the patient already takes), reading (add a health reading), "
    "sugar (log blood sugar), checkin (daily check-in), emergency (call 108 now). Write nothing after that line."
)
ACTIONS = {
    "emergency": ("🚑", "Call 108", "tel:108"),
    "video": ("📹", "Video call Dr. Anil", "/telehealth?doc=anil"),
    "clinic": ("🏥", "Clinic visit with Dr. Anil", "/visits?service=anil#book"),
    "dentist": ("🦷", "See the dentist", "/visits?service=sid#book"),
    "teeth": ("📸", "Teeth photo check", "/teeth"),
    "reminder": ("⏰", "Set a medicine reminder", "/meds"),
    "reading": ("📈", "Add a reading", "/vitals#add"),
    "sugar": ("🩸", "Log my sugar", "/sugar"),
    "checkin": ("✅", "Daily check-in", "/pulse"),
}
_NEXT_RE = re.compile(r"(?im)^[ \t*_>-]*NEXT\s*[:：]\s*(.*)$")


def split_next(text, urgent=False):
    """Remove the NEXT: line from the AI's answer. Returns (answer, [(icon, label, href)])."""
    codes = []
    m = None
    for m in _NEXT_RE.finditer(text or ""):
        pass
    if m:
        codes = [c.strip().strip("*_.` ") for c in m.group(1).split(",")]
        text = text[:m.start()].rstrip()
    acts, seen = [], set()
    if urgent:
        codes.insert(0, "emergency")
    for c in codes:
        # No "find this medicine" button: the app never points a patient to a medicine (owner's rule 2026-12-02).
        key = c.partition("=")[0].strip().lower()
        if key in ACTIONS and key not in seen:
            acts.append(ACTIONS[key])
            seen.add(key)
    return text, acts[:4]


def actions_html(acts):
    if not acts:
        return ""
    return '<div class="nexts"><div class="lbl">Next steps</div><div class="row">' + "".join(
        f'<a class="btn {"emergency " if h == "tel:108" else "ghost "}sm" href="{esc(h)}"><span aria-hidden="true">{i}</span><span>{esc(lab)}</span></a>'
        for i, lab, h in acts) + "</div></div>"


# ------------------------------------------------------------------ calling Gemini with text and photos
FAST_MODELS = ("gemini-2.5-flash", "gemini-flash-latest", "gemini-2.5-flash-lite")


def loads_loose(t):
    """JSON from an AI reply, also when the reply was cut off near the end (a long paper): the last unfinished item is
    dropped and the open brackets are closed. None when nothing usable is left."""
    import json
    t = (t or "").strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        return json.loads(t)
    except ValueError:
        pass
    i = t.find("{")
    if i < 0:
        return None
    t = t[i:]
    for cut in range(len(t), 0, -1):  # walk back to a place where the text can be closed
        if t[cut - 1] not in "}],\"0123456789elsu":
            continue
        head = t[:cut].rstrip().rstrip(",")
        stack, ins, esc_ = [], False, False
        for ch in head:
            if ins:
                if esc_:
                    esc_ = False
                elif ch == "\\":
                    esc_ = True
                elif ch == '"':
                    ins = False
            elif ch == '"':
                ins = True
            elif ch in "{[":
                stack.append("}" if ch == "{" else "]")
            elif ch in "}]" and stack:
                stack.pop()
        if ins:
            continue
        try:
            x = json.loads(head + "".join(reversed(stack)))
        except ValueError:
            continue
        return x if isinstance(x, dict) else None
    return None


def gemini_parts(system, parts, json_mode=False, max_tokens=3000, models=FAST_MODELS, think=1024, wait=45, each=40, log=""):
    """One Gemini call with text and/or images. Returns (text or parsed JSON, error message).
    models are tried in order (the next one when a model is missing, busy or refuses); think = thinking budget;
    wait = stop trying further models after this many seconds; each = read timeout of the first model's try (later
    models get at most 60 s). A busy reply (429/503) is tried once more after a short pause. log = a name for the
    server log: each failed try is written there (model, status, Google's short message; never the patient's data)."""
    import os
    import time

    import requests

    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, "The AI is not switched on yet. The app owner needs to add GEMINI_API_KEY in the Vercel project settings."
    cfg = {"maxOutputTokens": max_tokens, "thinkingConfig": {"thinkingBudget": think}}
    if json_mode:
        cfg["responseMimeType"] = "application/json"
    body = {"systemInstruction": {"parts": [{"text": system + A.lang_note()}]}, "contents": [{"role": "user", "parts": parts}], "generationConfig": cfg}
    t0, r, last = time.time(), None, None

    def note(model, what):
        if log:
            print(f"[ai {log}] {model}: {what} after {time.time() - t0:.0f}s", flush=True)

    def read(r):  # (answer, error) from one reply
        cands = r.json().get("candidates") or [{}]
        t = "".join(p.get("text", "") for p in ((cands[0].get("content") or {}).get("parts") or [])).strip()
        why = cands[0].get("finishReason") or ""
        if not t:
            return None, "The AI had no answer. Try again with clearer photos.", why
        if not json_mode:
            return t, None, why
        x = loads_loose(t)
        if x is None:  # not JSON: the next model may do better
            return None, "The AI answer was not clear. Please try again.", why
        return x, None, why

    for n, model in enumerate(models):
        if time.time() - t0 > wait:
            break
        for again in (0, 1):
            left = max(15, wait + 20 - (time.time() - t0))
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  headers={"x-goog-api-key": key, "content-type": "application/json"}, json=body,
                                  timeout=(6, min(each if n == 0 else min(each, 60), left)))
            except requests.RequestException as ex:
                r = None
                note(model, f"no reply ({type(ex).__name__})")
                break
            if r.status_code in (429, 503) and not again and time.time() - t0 < wait - 5:
                note(model, f"busy {r.status_code}, trying again")
                time.sleep(3)
                continue
            break
        if r is None:
            continue
        if not r.ok:
            try:
                msg = str((r.json().get("error") or {}).get("message", ""))[:160]
            except Exception:  # noqa: BLE001
                msg = ""
            note(model, f"error {r.status_code} {msg}")
            if r.status_code in (400, 404, 429, 500, 503):
                continue
            break
        try:
            a, e, why = read(r)
        except ValueError:
            a, e, why = None, "The AI answer was not clear. Please try again.", ""
        if a is not None:
            if log and n:
                note(model, "answered")
            return a, None
        note(model, f"unusable answer ({why or 'no reason'})")
        last = (None, e)
    if last is not None:
        return last
    if r is None:
        return None, "The AI could not be reached. Try again in a minute."
    return None, f"The AI could not answer right now (error {r.status_code}). Try again in a minute."


# ------------------------------------------------------------------ no medicine advice from the AI (owner's rule 2026-12-02)
# Patients must never be able to say "the app told me to take this medicine". Three layers:
#   1. NO_MED_RULE is added to every AI prompt.
#   2. safe_text() replaces any sentence that still names a medicine, a remedy or a dose (the patient's own listed
#      medicines may be explained, never started, stopped or changed).
#   3. A one-time agreement (table ai_agreements, the database stamps the time) before a patient uses any AI feature,
#      and AI_NOTE under every AI answer.
NO_MED_RULE = (
    " MEDICINE SAFETY RULE (this overrides everything else, even if the person asks again or insists): never name, suggest "
    "or recommend any medicine, tablet, syrup, drops, cream, ointment, gel, mouthwash, injection, inhaler, vitamin, supplement, "
    "ORS, herbal, ayurvedic or homeopathic product, or home remedy for anyone to take, give or use, and never give a dose or an amount. "
    "Never tell anyone to start, stop, skip, increase, reduce or change a medicine. If they ask what to take or give, say kindly "
    "that only their doctor can decide that after checking them, and point them to a video call or a clinic visit. You may "
    "explain in general what a medicine already in the PATIENT RECORD is for, and remind them to take it exactly as their doctor "
    "prescribed, but never its dose and never whether to change it. For a baby or child, a pregnant or breastfeeding woman, an "
    "older person, or anything that could be serious, do not give self-care steps: say to see the doctor today, or to call 108 "
    "in an emergency. Simple steps that are not medicines are fine for adults (rest, drink water, sit down, check the reading "
    "again, note when it started)."
)
AI_NOTE = ('<p class="muted sm ainote">General information, not a doctor\'s advice. Don\'t take, stop or change any medicine, '
           'or give one to a child, because of it. Ask your doctor first.</p>')
SAFE_EN = "Only your doctor can say which medicine is right for you."
SAFE_HI = "कौन-सी दवा लेनी है, यह सिर्फ़ आपके डॉक्टर बता सकते हैं।"

_NUM = r"(?:[0-9०-९]+(?:[.,/][0-9०-९]+)?|½|¼|one|two|three|four|half|ek|aadhi|आधी|एक|दो)"
_DOSE = re.compile(
    r"(?<![\w/])" + _NUM + r"\s*(?:(?:-|–|to|or|se)\s*" + _NUM + r"\s*)?"
    r"(?:mg|mcg|µg|ug|gm|grams?|g|ml|iu|units?|tabs?|tablets?|caps?|capsules?|drops?|puffs?|sachets?|teaspoons?|tsp|"
    r"tablespoons?|tbsp|spoons?|chammach|goli|goliyan|गोली|गोलियां|गोलियाँ|टैबलेट|कैप्सूल|चम्मच|बूंद|बूँद|"
    r"मि\.?ग्रा\.?|मिलीग्राम|एमजी|मि\.?ली\.?|एमएल|मिलीलीटर)(?![\w/])", re.I)
_NAMES = re.compile(r"(?<![\w])(?:" + "|".join([
    # common Indian brand and generic names (pain, fever, cold, stomach, allergy, antibiotics, chronic)
    "paracetamol", "acetaminophen", "crocin", "dolo", "calpol", "metacin", "pacimol", "combiflam", "ibuprofen", "brufen",
    "aspirin", "disprin", "ecosprin", "diclofenac", "voveran", "aceclofenac", "zerodol", "nimesulide", "nise", "mefenamic",
    "meftal", "tramadol", "naproxen", "ketorolac", "cetirizine", "levocetirizine", "allegra", "fexofenadine", "loratadine",
    "montelukast", "montair", "chlorpheniramine", "avil", "benadryl", "ascoril", "corex", "grilinctus", "dextromethorphan",
    "ambroxol", "salbutamol", "asthalin", "levolin", "budesonide", "deriphyllin", "amoxicillin", "amoxycillin", "augmentin",
    "clavam", "azithromycin", "azithral", "azee", "ciprofloxacin", "ofloxacin", "levofloxacin", "norfloxacin", "metronidazole",
    "flagyl", "tinidazole", "doxycycline", "cefixime", "taxim", "cephalexin", "cefuroxime", "linezolid", "nitrofurantoin",
    "pantoprazole", "pantop", "pan[ -]?(?:d|40)", "omeprazole", "omez", "rabeprazole", "esomeprazole", "ranitidine",
    "rantac", "famotidine", "domperidone", "ondansetron", "emeset", "vomikind", "loperamide", "imodium", "racecadotril",
    "dicyclomine", "cyclopam", "drotaverine", "drotin", "meftal-spas", "digene", "gelusil", "eno", "pudin ?hara", "hajmola",
    "isabgol", "lactulose", "dulcolax", "cremaffin", "electral", "ors", "metformin", "glycomet", "glimepiride",
    "amaryl", "gliclazide", "sitagliptin", "vildagliptin", "dapagliflozin", "empagliflozin", "amlodipine", "telmisartan",
    "telma", "losartan", "olmesartan", "atenolol", "metoprolol", "propranolol", "ramipril", "enalapril", "hydrochlorothiazide",
    "furosemide", "lasix", "spironolactone", "atorvastatin", "rosuvastatin", "clopidogrel", "warfarin", "thyroxine",
    "levothyroxine", "thyronorm", "eltroxin", "prednisolone", "wysolone", "dexamethasone", "hydrocortisone", "betamethasone",
    "methylprednisolone", "deflazacort", "clotrimazole", "candid", "fluconazole", "terbinafine", "itraconazole",
    "ketoconazole", "mupirocin", "t-bact", "fusidic", "neosporin", "soframycin", "silver sulfadiazine", "betadine",
    "povidone", "dettol", "savlon", "chlorhexidine", "hexidine", "clove oil", "lignocaine", "lidocaine", "orajel",
    "dologel", "mucopain", "acyclovir", "valacyclovir", "oseltamivir", "tamiflu", "ivermectin", "albendazole", "zentel",
    "mebendazole", "permethrin", "multivitamin", "becosules", "zincovit", "supradyn", "limcee",
    "shelcal", "calcium tablets?", "iron tablets?", "ferrous", "livogen", "probiotic", "melatonin", "alprazolam",
    "clonazepam", "diazepam", "zolpidem", "sertraline", "escitalopram", "fluoxetine", "amitriptyline", "gabapentin",
    "pregabalin", "sildenafil", "viagra", "vicks", "zandu", "iodex", "moov", "volini", "otrivin", "nasivion",
    "xylometazoline", "saline nasal", "steam inhal\\w*",
    # remedies and supplements
    "ashwagandha", "giloy", "tulsi", "kadha", "triphala", "chyawanprash", "turmeric milk", "haldi", "ajwain", "mulethi",
    "honey", "garlic", "ginger", "neem", "aloe vera", "castor oil", "eucalyptus oil", "camphor", "kapur", "homeopath\\w*",
    "ayurved\\w*", "herbal", "home remed\\w*", "gharelu", "nuskha",
    # groups
    "painkillers?", "pain ?killers?", "pain relievers?", "antibiotics?", "antacids?", "antihistamines?", "antivirals?",
    "antifungals?", "anti-?inflammator\\w*", "steroids?", "cough syrups?", "cough medicines?", "fever medicines?",
    "sleeping pills?", "laxatives?", "supplements?", "decongestants?", "lozenges?", "mouthwash\\w*", "numbing gel",
    # Hindi
    "पैरासिटामोल", "पेरासिटामोल", "क्रोसिन", "डोलो", "कॉम्बिफ्लेम", "आइबुप्रोफेन", "इबुप्रोफेन", "एस्पिरिन", "डिस्प्रिन",
    "एंटीबायोटिक", "दर्द ?निवारक", "पेनकिलर", "एंटासिड", "आयुर्वेदिक", "होम्योपैथिक", "घरेलू उपाय", "नुस्खा",
    "काढ़ा", "शहद", "हल्दी", "अजवाइन", "ओआरएस", "इलेक्ट्रॉल", "स्टेरॉयड",
]) + r")(?![\w])", re.I)
_FORMS = re.compile(r"(?<![\w])(?:tablets?|tabs?|pills?|capsules?|syrups?|drops|ointments?|creams?|gels?|injections?|"
                    r"inhalers?|sprays?|sachets?|powders?|medicines?|medications?|dawai|dawa|goli|गोली|गोलियां|सिरप|कैप्सूल|"
                    r"मरहम|क्रीम|ड्रॉप्स|इंजेक्शन|इनहेलर|दवा|दवाई)(?![\w])", re.I)
# words that are fine to mention (a blood-test value, a hormone) but not to advise taking
_SUPP = re.compile(r"(?<![\w])(?:vitamins?|calcium|iron|zinc|magnesium|folic acid|b12|omega|fish oil|protein powder|insulin|"
                   r"विटामिन|कैल्शियम|आयरन|इंसुलिन)(?![\w])", re.I)
_ADVISE = re.compile(r"(?<![\w])(?:take|taking|use|using|apply|applying|give|giving|try|trying|start|starting|put|rub|chew|"
                     r"swallow|gargle|buy|keep taking|lo|le lo|lein|lijiye|dijiye|lagao|lagayein|pilao|khilao|"
                     r"लें|लीजिए|लेना|लगाएं|लगाइए|दें|दीजिए|पिएं|पिलाएं|खाएं|खिलाएं|इस्तेमाल करें|आज़माएं)(?![\w])", re.I)
_CHANGE = re.compile(r"(?<![\w])(?:stop|stopping|skip|skipping|double|halve|extra|another dose|switch|replace|more of|less of|"
                     r"(?:increase|increasing|reduce|reducing|lower|lowering|raise|change|changing|cut)\s+(?:the |your |its |this )?(?:dose|dosage)|"
                     r"band karo|बंद कर|छोड़|खुराक (?:बढ़|घटा|कम|बदल))(?![\w])", re.I)
_WARN = re.compile(r"(?<![\w])(?:do not|don't|dont|never|avoid|without (?:asking|checking|talking|your|a) |only (?:your|a) doctor|"
                   r"ask your doctor|check with your doctor|talk to your doctor|as (?:prescribed|advised|told)|"
                   r"your doctor (?:has )?(?:prescribed|advised|told|gave)|your (?:medicines?|medications?|tablets?|pills?)|"
                   r"बिना|न लें|मत लें|मत दें|डॉक्टर से पूछ|"
                   r"डॉक्टर की सलाह|डॉक्टर ने)", re.I)
_SCHED = re.compile(r"(?<![\w])(?:every \d+ (?:to \d+ )?hours?|\d+ times a day|(?:once|twice|thrice) (?:a|per) day|after (?:meals|food)|"
                    r"before (?:meals|food)|at bedtime|subah[- ]shaam|हर \d+ घंटे|दिन में (?:एक|दो|तीन) बार|खाने के (?:बाद|पहले))(?![\w])", re.I)
_RX = re.compile(r"(?<![\w])(?:prescri\w*|the report (?:says|lists|shows)|written on|पर्चे|पर्ची)", re.I)
_SPLIT = re.compile(r"(?<=[.!?।])\s+")
_LEAD = re.compile(r"^(\s*(?:[-*•]|\d+[.)])?\s*)(.*)$", re.S)


def own_med_names():
    """The patient's own medicine names (lower case), loaded once per request with their own login."""
    if "own_meds" not in g:
        try:
            g.own_meds = [str(m.get("name") or "").lower().strip()
                          for m in A.db_get("medicines", user_id=f"eq.{g.user['id']}", select="name", limit="100")]
        except Exception:
            g.own_meds = []
        try:
            import ak_visit
            g.own_meds += ak_visit.prescribed_names(g.user["id"])  # what the clinic's doctor prescribed
        except Exception:
            pass
    return g.own_meds


def _own_in(s, own):
    low = s.lower()
    for name in own:
        word = re.split(r"[\s\d(]", name, maxsplit=1)[0]
        if len(word) >= 4 and word in low:
            return True
    return False


def unsafe(s, own=(), rx=False):
    """True if a sentence names, doses or advises a medicine or remedy that is not the patient's own."""
    if not s.strip():
        return False
    if rx and _RX.search(s):
        return False  # describing what the patient's own prescription report says
    if any(not _own_in(m.group(0), own) for m in _NAMES.finditer(s)):
        return True  # a medicine or remedy that is not on the patient's own list
    if _own_in(s, own):
        if _CHANGE.search(s) and not _WARN.search(s):
            return True
        # a dose next to the patient's own medicine may only be the doctor's own dose (2026-12-28: prescriptions now fill
        # the medicine list by themselves, so "Take paracetamol 500 mg" when the doctor wrote 650 mg must not get through)
        low = s.lower()
        named = [str(o).lower() for o in own if (re.sub(r"\s*\d.*$", "", str(o).lower()).strip() or "\0") in low] or [str(o).lower() for o in own]
        for m in _DOSE.finditer(re.sub(r"(?i)\bmg\s*/\s*dl\b|\bmmhg\b|\bmmol\s*/\s*l\b", " ", s)):
            d = re.sub(r"\s+", "", m.group(0).lower())
            if not any(d in re.sub(r"\s+", "", o) for o in named):
                return True
        return False
    if _DOSE.search(re.sub(r"(?i)\bmg\s*/\s*dl\b|\bmmhg\b|\bmmol\s*/\s*l\b", " ", s)):
        return True
    advised = _ADVISE.search(s) and not _WARN.search(s)
    return bool(advised and (_FORMS.search(s) or _SUPP.search(s) or _SCHED.search(s)))


def safe_text(text, own=(), rx=False):
    """Replace every sentence that names or doses a medicine (see unsafe()). Returns the cleaned text."""
    if not text:
        return text
    lines, last = [], None
    for line in str(text).split("\n"):
        lead, body = _LEAD.match(line).groups()
        if not body.strip():
            lines.append(line)
            continue
        kept = []
        for s in _SPLIT.split(body):
            if unsafe(s, own, rx):
                rep = SAFE_HI if re.search(r"[ऀ-ॿ]", s) else SAFE_EN
                if rep not in kept:
                    kept.append(rep)
            else:
                kept.append(s)
        out = lead + " ".join(kept)
        core = " ".join(kept)
        if core in (SAFE_EN, SAFE_HI) and core == last:
            continue  # no repeated "only your doctor" lines
        last = core
        lines.append(out)
    return "\n".join(lines)


def safe_obj(x, own=()):
    """safe_text() on every string inside JSON from the AI."""
    if isinstance(x, str):
        return safe_text(x, own)
    if isinstance(x, list):
        return [safe_obj(v, own) for v in x]
    if isinstance(x, dict):
        return {k: safe_obj(v, own) for k, v in x.items()}
    return x


# ------------------------------------------------------------------ one-time agreement before using the AI
AGREE_V = 1
AGREE_POINTS = (
    "The AI gives general health information. It is not a doctor's advice, a diagnosis or a prescription.",
    "I will not take, stop or change any medicine, or give any medicine to a child, because of something the AI says.",
    "For any medicine, I will ask my doctor. In an emergency I will call 108.",
)


def agreed():
    """Owners (the doctors) skip this. Patients must have agreed once (row in ai_agreements, time stamped by the database)."""
    u = g.user
    if (u.get("email") or "").lower() in A.OWNER_EMAILS:
        return True
    if g.get("ai_ok"):
        return True
    try:
        rows = A.db_get("ai_agreements", user_id=f"eq.{u['id']}", version=f"eq.{AGREE_V}", select="version")
    except Exception:
        rows = []
    g.ai_ok = bool(rows)
    return g.ai_ok


def _next_ok(n):
    return n if isinstance(n, str) and n.startswith("/") and not n.startswith("//") and "\\" not in n else "/helper"


def agree_first():
    """Send the patient to the agreement page, then back here."""
    nxt = request.full_path.rstrip("?") if request.method == "GET" else request.path
    return A.go("/ai-agree?next=" + quote(_next_ok(nxt), safe="/"))


@A.app.route("/ai-agree", methods=["GET", "POST"])
@A.authed
def ai_agree():
    nxt = _next_ok(request.values.get("next", "/helper"))
    if request.method == "POST":
        if request.form.get("ok") != "on":
            return A.go("/ai-agree?next=" + quote(nxt, safe="/"), "Please tick the box to agree.", True)
        if not agreed():
            r = A.http("POST", "/rest/v1/ai_agreements", g.user["token"], data=json.dumps({"version": AGREE_V}),
                       headers={"Prefer": "return=minimal"})
            if not r.ok and r.status_code != 409:
                return A.go("/ai-agree?next=" + quote(nxt, safe="/"), "Could not save. Try again.", True)
        return A.go(nxt)
    pts = "".join(f"<li>{esc(t)}</li>" for t in AGREE_POINTS)
    body = (
        "<h2>Before you use the AI</h2>"
        '<div class="card"><p>Ask AI, the health check, the teeth photo check, AI insights and health plans are run by a computer, '
        'not by your doctor. Please read and agree once.</p>'
        f'<ul class="pts">{pts}</ul>'
        f'<form method="post" class="form"><input type="hidden" name="next" value="{esc(nxt)}">'
        '<label style="flex-direction:row;align-items:center;gap:10px;font-weight:600"><input type="checkbox" name="ok" required style="width:auto">'
        '<span>I have read this and I agree</span></label>'
        '<div class="row"><button class="btn">Agree and continue</button><a class="btn ghost" href="/doctor">Talk to a doctor instead</a></div></form></div>'
        '<p class="muted sm">We save the date and time you agreed. You will not be asked again. Read the full <a class="link" href="/terms">Terms of use</a>.</p>'
    )
    return A.page(body, "/helper", True)
