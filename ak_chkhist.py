"""My health checks: saved Smart health check results (owner said yes 2026-12-28; idea from Ada's assessment history).

After a health check on /check the result is saved when "Save this check" is ticked (on by default). The patient
can open it again at /check/history, print it, share it with a doctor or family, or delete it. Only the patient
sees these rows (table `health_checks`, migration 20261228090000_health_check_history: own rows, no update, at most
300). The saved text is the result the patient saw, after `ak_ai.safe_text` (the no-blame filter), so nothing new is
said. Checks for "Me" are also listed on the Report for my doctor. Who the check was for is stored as the patient
typed it in My family (the AI never got the name).
"""
import json
import re

from flask import abort, g, request

import ak_ai
import ak_app as A
import ak_home as H
import ak_symcheck
from ak_app import app, esc

EXTRAS = (("fever", "Fever"), ("headache", "Headache"), ("cough", "Cough"), ("breathlessness", "Short of breath"),
          ("vomiting", "Vomiting"), ("dizziness", "Dizzy"), ("weakness", "Weak"), ("rash", "Rash"), ("pain", "Pain"))
SEV = {"mild": "Mild", "moderate": "Medium", "severe": "Severe"}
DURS = ("Since today", "1 to 3 days", "About a week", "More than a week", "On and off for months")
LIST = "/check/history"
MAX_LIST = 60

HC_CSS = (".hcp .facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:12px 0}"
          ".hcp .facts>div{background:#FFF8F4;border:1px solid var(--line);border-radius:12px;padding:8px 10px}"
          ".hcp .facts small{display:block;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:700}"
          ".hcp .hc-res p{margin:.4em 0}.hcp .hc-x{display:flex;flex-wrap:wrap;gap:6px}.hcp>.noprint,.hcp>.rx-btns{margin-top:12px}"
          ".hc-mini{display:inline-block;font-size:12px;padding:2px 9px;margin-top:5px}"
          "@media print{body:has(.hcp) header.bar,body:has(.hcp) nav.tabs,body:has(.hcp) .foot,body:has(.hcp) .noprint,"
          "body:has(.hcp) .toast{display:none!important}.hcp .card{box-shadow:none;break-inside:avoid}}")
A.CSS_PARTS.append(HC_CSS)


# ------------------------------------------------------------------ saving, from the health check page
def who_label(f):
    """Who the check was for, in the patient's own words: Me, a My family member's name and relation, or Someone else."""
    import ak_tools  # noqa: PLC0415
    w = f.get("who", "me")
    if w == "else":
        return "Someone else"
    if w.isdigit():
        m = next((x for x in ak_symcheck._members() if str(x["id"]) == w), None)
        if m:
            rel = ak_tools.rel_word(m)
            return (m["name"] + (f" ({rel})" if rel else ""))[:120]
    return "Me"


def urgency_of(chip):
    """The words inside the urgency chip ("See a doctor today")."""
    return re.sub(r"<[^>]+>", "", chip or "").strip()[:40] or None


def save_box(f, posted):
    on = f.get("save") == "1" if posted else True
    return ('<label style="flex-direction:row;align-items:center;gap:8px;font-weight:500"><input type="checkbox" name="save" '
            f'value="1" style="width:auto"{" checked" if on else ""}><span>Save this check in My health checks '
            '(only you can see it)</span></label>')


def save(f, *, symptom, age, sex, extras, cond, chip, result):
    """Saves the result when the box is ticked. Returns the new id, an error message, or None (not ticked)."""
    if f.get("save") != "1":
        return None
    try:
        a = int(age) if str(age).strip().isdigit() else None
    except ValueError:
        a = None
    row = {"for_who": who_label(f), "age": a if a is not None and 0 <= a <= 120 else None,
           "sex": (sex or "")[:30] or None, "symptom": symptom[:300],
           "how_long": f.get("dur") if f.get("dur") in DURS else None,
           "how_bad": f.get("sev") if f.get("sev") in SEV else None,
           "other_symptoms": ",".join(extras)[:200] or None, "conditions": (cond or "")[:200] or None,
           "urgency": urgency_of(chip), "result": (result or "").strip()[:12000] or "—"}
    try:
        out = A.db("POST", "health_checks", body=row, prefer="return=representation")
        return int(out[0]["id"]) if out else "saved"
    except A.Fail as e:
        return str(e) or "Request failed"


def saved_line(res):
    """The line under a result: saved (with a link to it), or why it was not saved."""
    if res is None:
        return ""
    if isinstance(res, int) or res == "saved":
        href = f"{LIST}/{res}" if isinstance(res, int) else LIST
        return (f'<p class="muted sm" id="hcsaved">✓ <span>Saved. Only you can see it.</span> '
                f'<a class="link" href="{href}">Open it in My health checks</a></p>')
    return (f'<p class="muted sm" id="hcsaved"><span>This check was not saved.</span> {esc(res)} '
            f'<a class="link" href="{LIST}">My health checks</a></p>')


def has_any():
    try:
        return bool(A.db_get("health_checks", user_id=f"eq.{g.user['id']}", select="id", limit="1"))
    except A.Fail:
        return False


def history_link():
    """Under the form on /check, once something is saved."""
    if not has_any():
        return ""
    return (f'<div class="row"><a class="btn ghost sm" href="{LIST}" id="hclink">📋 My health checks</a></div>')


# ------------------------------------------------------------------ the pages
def _who_html(w):
    m = re.fullmatch(r"(.+) \(([^()]+)\)", w or "")
    if m:  # name (relation): the relation in its own node, so it is translated
        return f'{esc(m.group(1))} (<span>{esc(m.group(2))}</span>)'
    return f"<span>{esc(w or 'Me')}</span>"


def _chip(u):
    return A.urgency_chip("Urgency: " + u)[1] if u else ""


def _mini(u):
    """A small urgency chip under a list row (the big one squeezes the row on a phone)."""
    chip = _chip(u)
    m = re.search(r'class="chip (\w+)"', chip)
    return f'<span class="chip {m.group(1)} hc-mini">{esc(u)}</span>' if m else ""


def _extras(r):
    lab = dict(EXTRAS)
    return [lab[x] for x in (r.get("other_symptoms") or "").split(",") if x in lab]


@app.get(LIST)
@A.authed
def health_checks_list():
    allr = request.args.get("all") == "1"
    rows = A.db_get("health_checks", user_id=f"eq.{g.user['id']}", order="created_at.desc",
                    select="id,created_at,for_who,symptom,urgency", limit="300" if allr else str(MAX_LIST + 1))
    more = not allr and len(rows) > MAX_LIST
    rows = rows[:MAX_LIST] if more else rows
    items = [(f"{LIST}/{r['id']}", H.I_CLIP, esc(r["symptom"]),
              f'<span>{A.fmt_dt(r["created_at"])}</span> · {_who_html(r.get("for_who"))}'
              + (f'<br>{_mini(r["urgency"])}' if r.get("urgency") else ""))
             for r in rows]
    body = ("<h2>My health checks</h2>"
            '<p class="muted">Smart health checks you saved. Open one to read it again, print it or share it with a doctor. '
            "Only you can see them.</p>"
            '<div class="row"><a class="btn" href="/check">+ New health check</a></div>'
            + (H.rows(items) if items else
               '<div class="card"><p>No saved health checks yet.</p><p class="muted sm">After a Smart health check, keep '
               '"Save this check" ticked and it appears here.</p></div>')
            + (f'<div class="row"><a class="btn ghost sm" href="{LIST}?all=1">Show older checks</a></div>' if more else "")
            + '<p class="muted sm">Made by AI from the answers given. A health check is not a diagnosis.</p>')
    return A.page(body, "/helper", True)


SHARE_HI = {"Health check · AK Healthcare": "हेल्थ चेक · एके हेल्थकेयर", "Date": "तारीख", "For": "किसके लिए", "Age": "उम्र",
            "Sex": "लिंग", "Problem": "तकलीफ़", "For how long": "कब से", "How bad": "कितनी तेज़", "Other symptoms": "और तकलीफ़ें",
            "Existing conditions": "पहले से बीमारियाँ", "Result": "नतीजा", "Me": "मैं",
            "foot": "यह AI ने इन जवाबों से बनाया है। यह बीमारी की पहचान नहीं है और डॉक्टर की सलाह नहीं है। इमरजेंसी में {num} पर कॉल करें।"}


def share_text(r, hi=None):
    """The whole check as text for the phone's share sheet; in Hindi when the app is in Hindi (labels and the app's own
    words; what the patient typed and the AI's result stay as saved). 30 Dec, detail audit 17."""
    if hi is None:
        hi = A.cur_lang() == "hi"
    L = (lambda w: SHARE_HI.get(w, w)) if hi else (lambda w: w)
    V = __import__("ak_hindi").tr if hi else (lambda w: w)  # fixed values: Mild, 1 to 3 days, Female, Fever …
    sos = __import__("ak_world").here_sos()
    num = sos[1] if sos else "108"
    who = r.get("for_who") or "Me"
    out = [L("Health check · AK Healthcare"), f'{L("Date")}: {A.fmt_dt(r["created_at"])}', f'{L("For")}: {L(who) if who == "Me" else who}']
    bits = [x for x in ((f'{L("Age")}: {r["age"]}' if r.get("age") is not None else None),
                        (f'{L("Sex")}: {V(r["sex"])}' if r.get("sex") else None)) if x]
    if bits:
        out.append(" · ".join(bits))
    out.append(f'{L("Problem")}: {r["symptom"]}')
    bits = [x for x in ((f'{L("For how long")}: {V(r["how_long"])}' if r.get("how_long") else None),
                        (f'{L("How bad")}: {V(SEV[r["how_bad"]])}' if r.get("how_bad") in SEV else None)) if x]
    if bits:
        out.append(" · ".join(bits))
    if _extras(r):
        out.append(L("Other symptoms") + ": " + ", ".join(V(x) for x in _extras(r)))
    if r.get("conditions"):
        out.append(f'{L("Existing conditions")}: {r["conditions"]}')
    if r.get("urgency"):
        out.append(f'{L("Result")}: {V(r["urgency"])}')
    out += ["", re.sub(r"\*\*(.+?)\*\*", r"\1", r.get("result") or "").strip(), ""]
    out.append(SHARE_HI["foot"].format(num=num) if hi else
               f"Made by AI from these answers. It is not a diagnosis and not a doctor's advice. In an emergency call {num}.")
    return "\n".join(out)


SHARE_JS = """<script>(function(){var b=document.getElementById('hcshare'),d=document.getElementById('hctext');if(!b||!d)return;
var t=JSON.parse(d.textContent);b.onclick=function(){if(navigator.share){navigator.share({title:'Health check',text:t}).catch(function(){});}
else{window.open('https://wa.me/?text='+encodeURIComponent(t),'_blank','noopener');}};})();</script>"""


@app.get(f"{LIST}/<int:cid>")
@A.authed
def health_check_view(cid):
    got = A.db_get("health_checks", id=f"eq.{cid}", user_id=f"eq.{g.user['id']}")
    if not got:
        return A.go(LIST, "That health check was not found.", True)
    r = got[0]
    chip = _chip(r.get("urgency"))
    fact = lambda lab, val: f'<div><small>{lab}</small><b>{val}</b></div>'
    facts = (fact("For", _who_html(r.get("for_who")))
             + (fact("Age", str(r["age"])) if r.get("age") is not None else "")
             + (fact("Sex", f'<span>{esc(r["sex"])}</span>') if r.get("sex") else "")
             + (fact("For how long", f'<span>{esc(r["how_long"])}</span>') if r.get("how_long") else "")
             + (fact("How bad", f'<span>{SEV[r["how_bad"]]}</span>') if r.get("how_bad") in SEV else ""))
    xs = "".join(f'<span class="chip">{x}</span>' for x in _extras(r))
    sos = ('<div class="card noprint" style="border-color:var(--bad)"><b>If this is happening now, call 108 first.</b>'
           '<div class="row"><a class="btn emergency" href="tel:108">Call 108</a></div></div>') if ak_symcheck.is_emergency(chip) else ""
    body = (
        "<h2>Health check</h2>"
        f'<div class="hcp">{sos}'
        f'<div class="card"><div class="between"><div class="muted sm"><span>{A.fmt_dt(r["created_at"])}</span></div>{chip}</div>'
        f'<div class="lbl" style="margin-top:8px">What was bothering</div><p><b>{esc(r["symptom"])}</b></p>'
        f'<div class="facts">{facts}</div>'
        + (f'<div class="lbl">Other symptoms</div><div class="hc-x">{xs}</div>' if xs else "")
        + (f'<div class="lbl" style="margin-top:8px">Existing conditions</div><p>{esc(r["conditions"])}</p>' if r.get("conditions") else "")
        + "</div>"
        f'<div class="card hc-res"><h3>Result</h3>{A.render_answer(r.get("result") or "")}'
        + ak_ai.AI_NOTE + '<p class="muted sm">It is not a diagnosis. In an emergency call 108.</p></div>'
        '<div class="noprint">' + ak_symcheck.next_buttons(r["symptom"] + " " + (r.get("conditions") or "")) + "</div>"
        '<div class="rx-btns row noprint"><button type="button" class="btn" onclick="print()">🖨️ Print</button>'
        '<button type="button" class="btn ghost" id="hcshare">📤 Share</button></div>'
        '<p class="muted sm noprint">Share sends this check as text. You choose WhatsApp, SMS or email, and who gets it.</p>'
        f'<details class="card noprint" id="hcdel"><summary><b>Delete this check</b></summary>'
        '<p class="sm">It is removed from My health checks. This cannot be undone.</p>'
        f'<form method="post" action="{LIST}/{cid}/delete" class="row"><button class="btn ghost">Yes, delete this check</button>'
        '<button type="button" class="btn ghost" onclick="this.closest(\'details\').open=false">No, keep it</button></form></details>'
        "</div>"
        f'<script type="application/json" id="hctext">{json.dumps(share_text(r)).replace("</", "<\\/")}</script>'
    )
    return A.page(body, "/helper", True, SHARE_JS)


@app.post(f"{LIST}/<int:cid>/delete")
@A.authed
def health_check_delete(cid):
    A.db("DELETE", "health_checks", {"id": f"eq.{cid}", "user_id": f"eq.{g.user['id']}"}, prefer="return=minimal")
    return A.go(LIST, "Health check deleted.")


# ------------------------------------------------------------------ Report for my doctor
def report_card(me, since_iso):
    """Health checks the patient did for themselves in the report's time ("Me" only), newest 10."""
    try:
        rows = A.db_get("health_checks", user_id=f"eq.{me}", for_who="eq.Me", created_at=f"gte.{since_iso}",
                        order="created_at.desc", select="created_at,symptom,urgency", limit="10")
    except A.Fail:
        return ""
    if not rows:
        return ""
    items = "".join(f'<div class="item"><div><b>{esc(r["symptom"])}</b><div class="muted sm"><span>{A.fmt_dt(r["created_at"])}</span></div></div>'
                    f'{_chip(r.get("urgency"))}</div>' for r in rows)
    return ('<div class="card"><h3>Health checks in the app</h3>' + items
            + '<p class="muted sm">Smart health checks the patient did in the app. Made by AI from their answers; not a diagnosis.</p></div>')


# ------------------------------------------------------------------ wiring: export, Find anything, Hindi
A.EXPORT_TABLES.append(("health_checks", "health_checks", "created_at.desc"))
A.PAGE_ICONS.setdefault(LIST, H.I_CLIP)

HI_PAIRS = (
    ("My health checks", "मेरी हेल्थ जाँच"),
    ("Checks you saved, to read again or show a doctor", "सेव की गई जाँच, फिर से पढ़ें या डॉक्टर को दिखाएँ"),
    ("Save this check in My health checks (only you can see it)", "यह जाँच मेरी हेल्थ जाँच में सेव करें (सिर्फ़ आप देख सकते हैं)"),
    ("Saved. Only you can see it.", "सेव हो गई। सिर्फ़ आप देख सकते हैं।"),
    ("Open it in My health checks", "मेरी हेल्थ जाँच में खोलें"),
    ("This check was not saved.", "यह जाँच सेव नहीं हुई।"),
    ("📋 My health checks", "📋 मेरी हेल्थ जाँच"),
    ("Smart health checks you saved. Open one to read it again, print it or share it with a doctor. Only you can see them.",
     "आपकी सेव की गई स्मार्ट हेल्थ जाँच। किसी को खोलकर फिर से पढ़ें, प्रिंट करें या डॉक्टर को भेजें। इन्हें सिर्फ़ आप देख सकते हैं।"),
    ("+ New health check", "+ नई हेल्थ जाँच"),
    ("No saved health checks yet.", "अभी कोई सेव की गई जाँच नहीं है।"),
    ('After a Smart health check, keep "Save this check" ticked and it appears here.',
     "स्मार्ट हेल्थ जाँच के बाद “यह जाँच सेव करें” पर टिक रहने दें, तो वह यहाँ दिखेगी।"),
    ("Show older checks", "पुरानी जाँच दिखाएँ"),
    ("Made by AI from the answers given. A health check is not a diagnosis.",
     "यह AI ने दिए गए जवाबों से बनाया है। हेल्थ जाँच बीमारी की पक्की पहचान नहीं है।"),
    ("Health check", "हेल्थ जाँच"),
    ("Me", "मैं"),
    ("Someone else", "कोई और"),
    ("For", "किसके लिए"),
    ("What was bothering", "क्या तकलीफ़ थी"),
    ("For how long", "कब से"),
    ("How bad", "कितनी तकलीफ़"),
    ("Other symptoms", "और लक्षण"),
    ("Existing conditions", "पहले से बीमारियाँ"),
    ("Result", "नतीजा"),
    ("🖨️ Print", "🖨️ प्रिंट करें"),
    ("📤 Share", "📤 भेजें"),
    ("Share sends this check as text. You choose WhatsApp, SMS or email, and who gets it.",
     "भेजें दबाने पर यह जाँच लिखकर जाती है। WhatsApp, SMS या ईमेल, और किसे भेजनी है, आप चुनते हैं।"),
    ("Delete this check", "यह जाँच हटाएँ"),
    ("It is removed from My health checks. This cannot be undone.", "यह मेरी हेल्थ जाँच से हट जाएगी। यह वापस नहीं आएगी।"),
    ("Yes, delete this check", "हाँ, यह जाँच हटाएँ"),
    ("No, keep it", "नहीं, रहने दें"),
    ("Health check deleted.", "हेल्थ जाँच हटा दी गई।"),
    ("That health check was not found.", "वह हेल्थ जाँच नहीं मिली।"),
    ("Saved health checks are private.", "सेव की गई हेल्थ जाँच प्राइवेट रहती हैं।"),
    ("When Save is ticked on the Smart health check, the result is kept under your account so you can read it again. Only you can see it, and you can delete it at any time.",
     "स्मार्ट हेल्थ जाँच में सेव पर टिक हो, तो नतीजा आपके अकाउंट में रखा जाता है ताकि आप उसे फिर पढ़ सकें। उसे सिर्फ़ आप देख सकते हैं, और कभी भी हटा सकते हैं।"),
    ("Your check-ins, sleep, walking, water, food, periods, health checks, mood checks and vaccines",
     "आपके चेक-इन, नींद, चलना, पानी, खाना, पीरियड्स, हेल्थ जाँच, मूड जाँच और टीके"),
    ("Health checks in the app", "ऐप में की गई हेल्थ जाँच"),
    ("Smart health checks the patient did in the app. Made by AI from their answers; not a diagnosis.",
     "मरीज़ ने ऐप में जो स्मार्ट हेल्थ जाँच कीं। AI ने उनके जवाबों से बनाईं; यह बीमारी की पक्की पहचान नहीं है।"),
    ("Your answers are sent to हमारी एआई सेवा to get the result. The app keeps the result only when Save is ticked, and only you can see it. It does not replace a doctor.",
     "नतीजे के लिए आपके जवाब हमारी एआई सेवा को भेजे जाते हैं। ऐप नतीजा तभी रखता है जब सेव पर टिक हो, और उसे सिर्फ़ आप देख सकते हैं। यह डॉक्टर की जगह नहीं लेता।"),
)


def _merge():
    import ak_home as HH  # noqa: PLC0415
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, HH.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(HH.HI)
    for en, hi in HI_PAIRS:
        if HH._hash(en) not in have:
            d[HH._hash(en)] = hi
    HH.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
