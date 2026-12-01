"""AI that knows the patient: the health record the AI helper reads, health alerts, and next-step buttons.

- record_text(): the patient's own record (age, allergies, 30-day readings and trends, medicines and doses taken,
  reports with doctor notes, bookings, check-ins, the doctors' earlier answers). Loaded with the patient's own login,
  so the database only returns their data. No name, phone or email is sent to the AI.
- alerts(): simple rules on the patient's own readings and doses (high BP this week, low sugar, missed doses ...).
  Shown on the dashboard and given to the AI. They are prompts to act, not a diagnosis.
- NEXT_RULE / split_next(): the AI ends its answer with "NEXT: codes"; we turn those into buttons
  (book a video call, see the dentist, find a medicine, set a reminder, call 112 ...).
"""
import re
from datetime import timedelta
from urllib.parse import quote

from flask import g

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
    vitals, meds, logs, reports, bookings, pulses, profile, checks, appts = A.par(
        _safe(lambda: A.db_get("vitals", user_id=f"eq.{uid}", order="measured_at.desc", limit="400")),
        _safe(lambda: A.db_get("medicines", user_id=f"eq.{uid}", order="created_at")),
        _safe(lambda: A.db_get("medicine_logs", user_id=f"eq.{uid}", taken_on=f"gte.{week}", select="medicine_id,slot,taken_on")),
        _safe(lambda: A.db_get("reports", user_id=f"eq.{uid}", select="title,kind,report_date,notes,doctor_notes,doctor", order="created_at.desc", limit="8")),
        _safe(lambda: A.db_get("bookings", user_id=f"eq.{uid}", select="kind,doctor,starts_at,status", order="starts_at.desc", limit="8")),
        _safe(lambda: A.db_get("pulse_logs", user_id=f"eq.{uid}", select="day,score", order="day.desc", limit="7")),
        _safe(lambda: A.db_get("profiles", user_id=f"eq.{uid}", select="birth_date,blood_group,allergies")),
        _safe(lambda: A.db_get("doctor_checks", user_id=f"eq.{uid}", status="eq.answered", select="doctor,question,verdict,reply,answered_at", order="answered_at.desc", limit="3")),
        _safe(lambda: A.db_get("appointments", user_id=f"eq.{uid}", order="starts_at")),
    )
    return {"vitals": vitals, "meds": meds, "logs": logs, "reports": reports, "bookings": bookings,
            "pulses": pulses, "profile": profile[0] if profile else {}, "checks": checks, "appts": appts}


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
        out.append(("bad", f"Your last blood pressure was very high ({A.fmt_v(bp)}). If you also have chest pain, breathlessness, weakness or a bad headache, call 112 now.",
                    f"My blood pressure was {A.fmt_v(bp)}. What should I do?",
                    f"आपका पिछला ब्लड प्रेशर बहुत ज़्यादा था ({A.fmt_v(bp)})। अगर सीने में दर्द, साँस फूलना, कमज़ोरी या तेज़ सिरदर्द भी है, तो अभी 112 पर कॉल करें।"))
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
        + ('<a class="btn emergency sm" href="tel:112">Call 112</a>' if lvl == "bad" and ("112" in text) else '<a class="btn ghost sm" href="/telehealth">Talk to Dr. Anil</a>')
        + "</div></div></div>"
        for lvl, text, ask, hindi in al[:3])
    return (f'<div class="card alerts"><div class="between"><h3>Health alerts</h3><span class="chip bad">{len(al)}</span></div>{items}'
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
            line = f"- {r['title']} ({A.RKINDS.get(r['kind'], 'Report')}, {r.get('report_date') or 'date not given'})"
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
    "dentist (visit Dr. Siddharth Kapoor, the dentist), teeth (teeth photo check), reminder (set a medicine reminder), "
    "shop=<medicine name> (find a nearby shop for a medicine the person already takes or was prescribed), reading (add a health reading), "
    "sugar (log blood sugar), checkin (daily check-in), emergency (call 112 now). Write nothing after that line."
)
ACTIONS = {
    "emergency": ("🚑", "Call 112", "tel:112"),
    "video": ("📹", "Video call Dr. Anil", "/telehealth"),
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
        key, _, arg = c.partition("=")
        key = key.strip().lower()
        if key == "shop" and arg.strip():
            med = re.sub(r"[^\w .+-]", "", arg.strip())[:60]
            if med and "shop" not in seen:
                acts.append(("💊", f"पास में {med} ढूँढें" if A.cur_lang() == "hi" else f"Find {med} nearby", f"/shops?med={quote(med)}"))
                seen.add("shop")
        elif key in ACTIONS and key not in seen:
            acts.append(ACTIONS[key])
            seen.add(key)
    return text, acts[:4]


def actions_html(acts):
    if not acts:
        return ""
    return '<div class="nexts"><div class="lbl">Next steps</div><div class="row">' + "".join(
        f'<a class="btn {"emergency " if h == "tel:112" else "ghost "}sm" href="{esc(h)}"><span aria-hidden="true">{i}</span><span>{esc(lab)}</span></a>'
        for i, lab, h in acts) + "</div></div>"


# ------------------------------------------------------------------ calling Gemini with text and photos
def gemini_parts(system, parts, json_mode=False, max_tokens=3000):
    """One Gemini call with text and/or images. Returns (text or parsed JSON, error message)."""
    import json
    import os
    import time

    import requests

    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, "The AI is not switched on yet. The app owner needs to add GEMINI_API_KEY in the Vercel project settings."
    cfg = {"maxOutputTokens": max_tokens, "thinkingConfig": {"thinkingBudget": 1024}}
    if json_mode:
        cfg["responseMimeType"] = "application/json"
    body = {"systemInstruction": {"parts": [{"text": system + A.lang_note()}]}, "contents": [{"role": "user", "parts": parts}], "generationConfig": cfg}
    t0, r = time.time(), None
    for model in ("gemini-2.5-flash", "gemini-flash-latest", "gemini-2.5-flash-lite"):
        if time.time() - t0 > 45:
            break
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key, "content-type": "application/json"}, json=body, timeout=(6, 40))
        except requests.RequestException:
            r = None
            continue
        if r.status_code not in (400, 404, 429, 500, 503):
            break
    if r is None:
        return None, "The AI could not be reached. Try again in a minute."
    if not r.ok:
        return None, f"The AI could not answer right now (error {r.status_code}). Try again in a minute."
    cands = r.json().get("candidates") or [{}]
    t = "".join(p.get("text", "") for p in ((cands[0].get("content") or {}).get("parts") or [])).strip()
    if not t:
        return None, "The AI had no answer. Try again with clearer photos."
    if not json_mode:
        return t, None
    if t.startswith("```"):
        t = t.split("\n", 1)[-1].rsplit("```", 1)[0]
    try:
        return json.loads(t), None
    except ValueError:
        return None, "The AI answer was not clear. Please try again."
