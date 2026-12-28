"""Daily trackers, detail audit 11 (improvement run 2026-12-28 10:43; ideas from Daylio, Apple Health, Clue, WaterMinder).

1. Ask before deleting, in the app's own words (and in Hindi). Delete buttons on the health and records pages used a
   browser pop-up ("Delete this?") that stayed in English for Hindi users, and two lists (food log, mood results)
   deleted at once without asking. Now a form with `data-ask` and a hidden `<span class="askq">question</span>` opens
   one in-page question (`ASK_DLG` + `ASK_JS`): the question, an optional line (`askn`), "Yes, delete" (or the form's
   own `asky` words) and "No, keep it" (focused first). The words are in the page itself, so the Hindi dictionary
   translates them on load. No script: the form is sent as before. Booking pages keep their own steps (owner's rule).
2. The daily check-in (/pulse) shows the last 7 days: each day's feeling, score and a bar, how many days were checked
   in and the average score (like Daylio's mood chart). Feeling unwell or sick on 3 or more of the 7 days brings a
   gentle line with Smart health check and See a doctor. Nothing new is stored: no database change.
"""
import json
from datetime import timedelta

import ak_app as A
import ak_home as H

# ------------------------------------------------------------------ 1. ask before deleting
NOTE_GONE = "This cannot be undone."
ask = A.ask  # the hidden words a `data-ask` form carries (question, Yes button, line); defined in ak_app for its own pages


ASK_DLG = ('<dialog id="askd" class="askd" aria-labelledby="askt"><h3 id="askt"></h3><p class="muted sm asknote" hidden></p>'
           '<div class="row"><button type="button" class="btn sm askyes">Yes, delete</button>'
           '<button type="button" class="btn ghost sm askno">No, keep it</button></div>'
           '<span class="askdy" hidden>Yes, delete</span></dialog>')
ASK_JS = ASK_DLG + """<script>(function(){var d=document.getElementById('askd');if(!d)return;var f0=null,b0=null;
function t(e,c){var s=e.querySelector(c);return s?s.textContent.replace(/\\s+/g,' ').trim():''}
document.addEventListener('submit',function(e){var f=e.target;if(!f||!f.hasAttribute||!f.hasAttribute('data-ask')||f._ok)return;
e.preventDefault();var q=t(f,'.askq');f0=f;b0=e.submitter||null;
if(typeof d.showModal!=='function'){if(confirm(q)){f._ok=1;f.submit()}return}
d.querySelector('#askt').textContent=q;var n=t(f,'.askn'),p=d.querySelector('.asknote');p.textContent=n;p.hidden=!n;
d.querySelector('.askyes').textContent=t(f,'.asky')||t(d,'.askdy');d.showModal();d.querySelector('.askno').focus()},true);
d.querySelector('.askyes').addEventListener('click',function(){var f=f0;d.close();if(!f)return;f._ok=1;
if(f.requestSubmit){try{f.requestSubmit(b0&&b0.form===f?b0:undefined);return}catch(x){}}f.submit()});
d.querySelector('.askno').addEventListener('click',function(){d.close()});
d.addEventListener('close',function(){if(f0&&!f0._ok&&b0)b0.focus()});
})();</script>"""
A.ASK_JS = ASK_JS  # page() adds it when a page has a data-ask form

A.CSS_PARTS.append(
    ".askd{border:0;border-radius:20px;padding:20px 18px 18px;width:min(92vw,380px);max-width:none;color:var(--ink);"
    "background:#fff;box-shadow:0 20px 50px rgba(43,27,33,.28)}"
    ".askd::backdrop{background:rgba(43,27,33,.45)}.askd h3{margin:0 0 6px;font-size:18px;line-height:1.35}"
    ".askd .asknote{margin:0}.askd .row{margin-top:16px;gap:10px;flex-wrap:wrap}"
    # the daily check-in's week
    ".pw-row{display:grid;grid-template-columns:minmax(78px,auto) 30px 1fr 34px;gap:8px;align-items:center;padding:7px 0;"
    "border-bottom:1px solid var(--line)}.pw-row:last-of-type{border-bottom:0}.pw-d{font-weight:700;font-size:14px;line-height:1.25}"
    ".pw-d small{display:block;font-weight:600;color:var(--muted);font-size:12.5px}.pw-e{font-size:22px;text-align:center}"
    ".pw-bar{height:10px;border-radius:99px;background:#F8E2E9;overflow:hidden}.pw-bar i{display:block;height:100%;"
    "background:var(--brand);border-radius:99px}.pw-row b.mono{text-align:right}.pw-row .muted{text-align:right}"
    ".pw-sum{margin:10px 0 0}.pw-low{margin-top:12px;padding:12px;border-radius:14px;background:#FFF8EC;border:1px solid #F2D9A8}"
    ".pw-low .row{margin-top:8px}"
)


# ------------------------------------------------------------------ 2. the check-in's last 7 days
def _moods():
    return {v: (e, t) for v, e, t in A.PULSE_Q[0][2]}


def _answers(r):
    a = r.get("answers") or {}
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except ValueError:
            a = {}
    return a if isinstance(a, dict) else {}


def _label(d, today):
    if d == today:
        return "Today"
    if d == today - timedelta(days=1):
        return "Yesterday"
    return f'<span>{d.strftime("%a")}</span> {d.day}'  # the day word alone, for Hindi


def week(rows, today=None):
    """rows: pulse_logs newest first (day, answers, score). The 'Last 7 days' card, or '' when none of the 7 days has one."""
    today = today or A.now().date()
    by = {str(r.get("day"))[:10]: r for r in rows}
    days = [today - timedelta(days=i) for i in range(7)]
    got = [by[d.isoformat()] for d in days if d.isoformat() in by]
    if not got:
        return ""
    moods = _moods()
    out = ""
    for d in days:
        r = by.get(d.isoformat())
        if not r:
            out += (f'<div class="pw-row"><span class="pw-d">{_label(d, today)}<small>Not checked in</small></span>'
                    '<span class="pw-e" aria-hidden="true"></span><div class="pw-bar"><i style="width:0"></i></div>'
                    '<b class="mono muted">—</b></div>')
            continue
        a = _answers(r)
        e, word = moods.get(str(a.get("mood")), ("", ""))
        sc = max(0, min(100, int(r.get("score") or 0)))
        out += (f'<div class="pw-row"><span class="pw-d">{_label(d, today)}' + (f"<small>{word}</small>" if word else "") + "</span>"
                f'<span class="pw-e" aria-hidden="true">{e}</span>'
                f'<div class="pw-bar" role="img" aria-label="{sc} / 100"><i style="width:{sc}%"></i></div><b class="mono">{sc}</b></div>')
    n = len(got)
    avg = round(sum(int(r.get("score") or 0) for r in got) / n)
    low = sum(1 for r in got if str(_answers(r).get("mood")) in ("1", "2"))  # Unwell or Sick
    summ = (f'<p class="sm pw-sum"><b>{n}</b> <span>of 7 days checked in</span> · '
            f'<span>average score</span> <b>{avg}</b></p>')
    warn = ""
    if low >= 3:
        warn = (f'<div class="pw-low"><p class="sm" style="margin:0"><b>{low}</b> <span>of the last 7 days you felt unwell or sick.</span> '
                '<span>A Smart health check or a talk with your doctor can help you find out why.</span></p>'
                '<div class="row"><a class="btn sm" href="/check">Smart health check</a>'
                '<a class="btn ghost sm" href="/doctor">See a doctor</a></div></div>')
    return f'<div class="card" id="week"><h3>Last 7 days</h3>{out}{summ}{warn}</div>'


# ------------------------------------------------------------------ Hindi
HI_PAIRS = (
    ("Yes, delete", "हाँ, मिटा दें"),
    ("No, keep it", "नहीं, रहने दें"),
    ("This cannot be undone.", "मिटाने के बाद यह वापस नहीं आएगा।"),
    ("Delete this reading?", "यह रीडिंग मिटा दें?"),
    ("Delete this medicine?", "यह दवा मिटा दें?"),
    ("Its reminders stop too.", "इसकी याद दिलाने वाली सूचनाएँ भी बंद हो जाएँगी।"),
    ("Delete this report and its file?", "यह रिपोर्ट और इसकी फ़ाइल मिटा दें?"),
    ("Remove this plan?", "यह प्लान हटा दें?"),
    ("Yes, remove", "हाँ, हटा दें"),
    ("Stop alerts to this person?", "इस व्यक्ति को सूचनाएँ भेजना बंद करें?"),
    ("Stop these alerts?", "ये सूचनाएँ बंद करें?"),
    ("Yes, stop", "हाँ, बंद करें"),
    ("They will no longer get a message when you miss a dose.", "दवा छूटने पर उन्हें अब कोई मैसेज नहीं जाएगा।"),
    ("You will no longer get a message when they miss a dose.", "उनकी दवा छूटने पर आपको अब कोई मैसेज नहीं आएगा।"),
    ("Delete this period?", "यह पीरियड मिटा दें?"),
    ("Delete this record?", "यह रिकॉर्ड मिटा दें?"),
    ("Remove this policy from the app?", "यह पॉलिसी ऐप से हटा दें?"),
    ("The policy itself does not change. Only the app forgets it.", "आपकी पॉलिसी नहीं बदलेगी। बस ऐप से इसकी जानकारी हट जाएगी।"),
    ("Delete this article?", "यह लेख मिटा दें?"),
    ("Remove this person?", "इस व्यक्ति को हटा दें?"),
    ("Delete this meal?", "यह खाना मिटा दें?"),
    ("Delete this result?", "यह नतीजा मिटा दें?"),
    ("Not checked in", "जाँच नहीं की"),
    ("of 7 days checked in", "दिन (7 में से) जाँच की"),
    ("average score", "औसत स्कोर"),
    ("of the last 7 days you felt unwell or sick.", "दिन (पिछले 7 में से) आपकी तबीयत ठीक नहीं थी या आप बीमार थे।"),
    ("A Smart health check or a talk with your doctor can help you find out why.",
     "स्मार्ट हेल्थ चेक करें या डॉक्टर से बात करें, इससे वजह पता चल सकती है।"),
)


def _merge():
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, H.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(H.HI)
    for en, hi in HI_PAIRS:
        if H._hash(en) not in have:
            d[H._hash(en)] = hi
    H.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
