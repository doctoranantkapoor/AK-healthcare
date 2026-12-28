"""My medicines, the Today card (improvement run 2026-12-22; ideas from Apple Health Medications, Medisafe and MyTherapy).

- "1 of 3 doses taken today" with a bar at the top of the Today card, and "✓ All of today's doses are ticked." when done.
- A ticked dose shows "✓ Taken · 8:05 AM" (medicine_logs.taken_at, on the patient's own clock).
- A dose whose time has passed today and is not ticked shows an amber "Not ticked yet" (never "missed": it is still the
  patient's own list, and they can tick it late).
- Medicines taken only when needed (no fixed time, like an inhaler) can now be added by hand with one tick box. The
  doctor's prescription could already add them ("Only when needed"), so every page already handles a medicine with no
  times: no reminders, no dose rows, listed under All medicines as "only when needed".

Nothing new is stored: no database change.
"""
import json

import ak_app as A
import ak_home as H

PRN = "Only when needed (no fixed time)"
NEED_TIME = "Pick a time, or tick Only when needed."
ALL_DONE = "✓ All of today's doses are ticked."


def _when(lg):
    """'8:05 AM' when this dose was ticked, on the patient's own clock ('' if unknown)."""
    try:
        d = A.parse_ts(lg["taken_at"]).astimezone(A.my_tz())
    except Exception:
        return ""
    return A.t12(d.strftime("%H:%M"))


def _added_today(m):
    """'18:44' when the medicine was added today on the patient's clock (e.g. by a prescription that came this evening), else ''."""
    try:
        c = A.parse_ts(m["created_at"]).astimezone(A.my_tz())
    except Exception:  # noqa: BLE001
        return ""
    return c.strftime("%H:%M") if c.date() == A.my_now().date() else ""


def card(meds, logs):
    """The inside of the Today card on /meds: progress, then one row per dose (tick, time, name, dose, state)."""
    slots = sorted(((m, t) for m in meds if m["active"] for t in m["times"]), key=lambda s: s[1])
    if not slots:
        return ('<p class="muted">Add a medicine below and its doses appear here each day.</p>'
                '<a class="btn sm" href="#addmed">+ <span>Add a medicine</span></a>')  # Medisafe-style empty state
    hm = A.my_now().strftime("%H:%M")
    rows, done = "", 0
    for m, t in slots:
        lg = next((l for l in logs if l["medicine_id"] == m["id"] and l["slot"] == t), None)
        on = lg is not None
        done += on
        if on:
            w = _when(lg)
            state = f'<div class="mst ok">✓ <span>Taken</span>{" · <span>" + w + "</span>" if w else ""}</div>'
        elif t <= hm and not (_added_today(m) and t < _added_today(m)):  # not for a time before the medicine was added today
            state = '<div class="mst"><span class="chip warn">Not ticked yet</span></div>'
        else:
            state = ""
        rows += (
            f'<div class="dose"><form class="inline" method="post" action="/meds/dose"><input type="hidden" name="id" value="{m["id"]}">'
            f'<input type="hidden" name="slot" value="{t}">'
            f'<button class="tick{" on" if on else ""}" aria-label="{"Mark not taken" if on else "Mark taken"}: {A.esc(m["name"])} {A.t12(t)}">{"✓" if on else ""}</button></form>'
            f'<span class="time">{A.t12(t)}</span><div style="min-width:0"><b>{A.esc(m["name"])}</b>'
            f'<div class="muted sm">{A.esc(m["dose"] or "")}</div>{state}</div></div>'
        )
    n = len(slots)
    pct = round(100 * done / n)
    top = (f'<div class="medprog"><div><b>{done} of {n} doses taken today</b></div>'
           f'<div class="medbar" role="progressbar" aria-valuemin="0" aria-valuemax="{n}" aria-valuenow="{done}"><i style="width:{pct}%"></i></div>'
           + (f'<p class="mdone">{ALL_DONE}</p>' if done == n else "") + '</div>')
    return top + rows


def prn_box(m=None):
    """The tick box in the medicine form: a medicine with no fixed time."""
    on = bool(m) and not (m.get("times") or [])
    return (f'<label class="prn"><input type="checkbox" name="prn" value="1" style="width:auto"{" checked" if on else ""}> '
            f'<span>{PRN}</span></label>'
            '<div class="muted sm">For a medicine you take only sometimes, like an inhaler. It has no reminders; it is on '
            'your list for your doctor and the medicine checks.</div>')


A.CSS_PARTS.append(
    ".medprog{margin:0 0 10px}.medbar{height:8px;border-radius:99px;background:#F1E4E7;overflow:hidden;margin-top:6px}"
    ".medbar i{display:block;height:100%;background:#1E7A46;border-radius:99px}"
    ".mdone{color:#1E6B3E;font-weight:700;margin:6px 0 0}.mst{margin-top:3px;font-size:.88rem}.mst.ok{color:#1E6B3E;font-weight:600}"
    ".prn{display:flex!important;gap:8px;align-items:center;font-weight:600;margin-top:4px}")

HI_PAIRS = (
    ("Taken", "ले ली"),
    ("Not ticked yet", "अभी टिक नहीं किया"),
    (ALL_DONE, "✓ आज की सारी दवा पर टिक लग गया।"),
    (PRN, "सिर्फ़ ज़रूरत पड़ने पर (कोई तय समय नहीं)"),
    (NEED_TIME, "समय चुनें, या ‘सिर्फ़ ज़रूरत पड़ने पर’ पर टिक करें।"),
    ("For a medicine you take only sometimes, like an inhaler. It has no reminders; it is on your list for your doctor "
     "and the medicine checks.",
     "ऐसी दवा के लिए जो आप कभी-कभी लेते हैं, जैसे इनहेलर। इसका रिमाइंडर नहीं आता; यह आपकी दवा की लिस्ट में रहती है, "
     "डॉक्टर के लिए और दवा की जाँच के लिए।"),
    ("only when needed", "सिर्फ़ ज़रूरत पड़ने पर"),
)


def _merge():
    """Add our Hindi only where the app has none yet (existing wording wins)."""
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
