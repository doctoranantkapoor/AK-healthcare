"""Get ready for your video call (improvement run 2026-12-15 6:43 PM).

Idea from MDLIVE and Cigna's "prepare for your virtual visit" steps, the US government's telehealth.hhs.gov
"Preparing for a video visit", and the American Heart Association's telehealth checklist: telehealth apps give the
patient a short list to get ready, so the call starts on time and the doctor can see and hear them.

- On a CONFIRMED video-call booking, until the call is finished or its time has passed, the booking page shows
  "Get ready for your video call": 7 short things the patient can tick (quiet place with light, phone charged,
  internet, medicines and reports near you, what to ask the doctor, test camera and microphone, tap Allow, open
  the page 10 minutes early). Links go to the pre-visit form (#intake), /reports and /call-test.
- "Ready: 3/7" counts the ticks; with all ticked it says "✓ You are ready for your call."
- The ticks stay on this phone only (localStorage akrd-<booking id>). Nothing is sent or stored on the server,
  so there is no database change. Not shown before the clinic confirms the call (the page then has one job:
  call the clinic / pay), nor on clinic visits.
"""
import json

import ak_app as A
import ak_home as H

ITEMS = [
    ("light", "Sit in a quiet place with good light. Face a window or a lamp.", ""),
    ("charge", "Charge your phone, or keep the charger near you.", ""),
    ("net", "Use Wi-Fi or a place with a good mobile signal.", ""),
    ("meds", "Keep your medicines and reports near you.", '<a class="link" href="/reports">Add a report</a>'),
    ("ask", "Write down what you want to ask the doctor.", '<a class="link" href="#intake">Write it for the doctor</a>'),
    ("cam", "Test your camera and microphone.", '<a class="link" href="/call-test">Test now</a>'),
    ("allow", "When the phone asks, tap Allow for the camera and microphone.", ""),
    ("early", "Open this page 10 minutes before your time and tap Start video call.", ""),
]


def show(b, finished):
    """A confirmed video call that is not over yet (the same window as the Start video call button)."""
    if b.get("kind") != "video" or b.get("status") != "confirmed" or finished:
        return False
    import ak_calls  # noqa: PLC0415
    return A.now() <= ak_calls.call_window(b)[1]


def card(b, finished):
    if not show(b, finished):
        return ""
    bid = int(b["id"])
    rows = "".join(
        f'<li><label class="rdi"><input type="checkbox" data-k="{k}"><span>{t}</span></label>'
        + (f'<div class="rdl">{link}</div>' if link else "") + "</li>"
        for k, t, link in ITEMS)
    return (f'<div class="card rdc" id="ready" data-b="{bid}"><h3>Get ready for your video call</h3>'
            '<p class="muted sm">Tick each one when it is done. It helps your call go well.</p>'
            f'<ul class="rdlist">{rows}</ul>'
            f'<div class="rdsum"><span>Ready:</span> <b class="rdn">0</b>/{len(ITEMS)}</div>'
            '<div class="rdok" hidden>✓ You are ready for your call.</div>'
            '<div class="muted sm">Your ticks stay on this phone only.</div></div>' + READY_JS)


READY_JS = r"""<script>(function(){var c=document.getElementById('ready');if(!c)return;
var key='akrd-'+c.getAttribute('data-b'),box=c.querySelectorAll('input[data-k]'),s={};
try{s=JSON.parse(localStorage.getItem(key)||'{}')||{};}catch(e){s={};}
function draw(){var n=0;for(var i=0;i<box.length;i++){if(box[i].checked)n++;box[i].closest('li').classList.toggle('on',box[i].checked);}
c.querySelector('.rdn').textContent=n;c.querySelector('.rdok').hidden=n<box.length;}
for(var i=0;i<box.length;i++){box[i].checked=!!s[box[i].getAttribute('data-k')];
box[i].addEventListener('change',function(){s[this.getAttribute('data-k')]=this.checked?1:0;
try{localStorage.setItem(key,JSON.stringify(s));}catch(e){}draw();});}
draw();})();</script>"""

A.CSS_PARTS.append(
    ".rdlist{list-style:none;margin:8px 0 6px;padding:0;display:flex;flex-direction:column;gap:6px}"
    ".rdlist li{border:1px solid var(--line);border-radius:12px;padding:10px 12px;background:#fff}"
    ".rdlist li.on{background:#F1F8F3;border-color:#B7DCC2}"
    ".rdlist label.rdi{display:flex;flex-direction:row;gap:12px;align-items:flex-start;margin:0;font-size:15px;"
    "font-weight:500;color:var(--ink);cursor:pointer}"
    ".rdlist label.rdi input{flex:none;margin-top:1px}"
    ".rdl{margin:4px 0 0 34px;font-size:14px}"
    ".rdsum{font-weight:700;margin:4px 0}"
    ".rdok{margin:6px 0;padding:8px 12px;border-radius:12px;background:#F1F8F3;border:1px solid #B7DCC2;color:#1E6B3A;font-weight:700}"
)

HI_PAIRS = [
    ("Get ready for your video call", "वीडियो कॉल की तैयारी"),
    ("Tick each one when it is done. It helps your call go well.", "जो काम हो जाए, उस पर टिक करें। इससे आपकी कॉल अच्छी होगी।"),
    ("Sit in a quiet place with good light. Face a window or a lamp.",
     "शांत जगह पर बैठें, जहाँ अच्छी रोशनी हो। खिड़की या बल्ब की तरफ़ मुँह करके बैठें।"),
    ("Charge your phone, or keep the charger near you.", "फ़ोन चार्ज कर लें, या चार्जर पास रखें।"),
    ("Use Wi-Fi or a place with a good mobile signal.", "वाई-फ़ाई चलाएँ, या ऐसी जगह बैठें जहाँ नेटवर्क अच्छा हो।"),
    ("Keep your medicines and reports near you.", "अपनी दवाएँ और रिपोर्ट पास रखें।"),
    ("Write down what you want to ask the doctor.", "डॉक्टर से जो पूछना है, उसे लिख लें।"),
    ("Write it for the doctor", "डॉक्टर के लिए यहाँ लिखें"),
    ("Test your camera and microphone.", "अपना कैमरा और माइक जाँच लें।"),
    ("Test now", "अभी जाँचें"),
    ("When the phone asks, tap Allow for the camera and microphone.", "फ़ोन पूछे तो कैमरा और माइक के लिए ‘Allow’ दबाएँ।"),
    ("Open this page 10 minutes before your time and tap Start video call.",
     "अपने समय से 10 मिनट पहले यह पेज खोलें और ‘वीडियो कॉल शुरू करें’ दबाएँ।"),
    ("Ready:", "तैयार:"),
    ("✓ You are ready for your call.", "✓ आप कॉल के लिए तैयार हैं।"),
    ("Your ticks stay on this phone only.", "आपके टिक सिर्फ़ इसी फ़ोन पर रहते हैं।"),
]

H.HI = json.dumps({**json.loads(H.HI), **{H._hash(en): hi for en, hi in HI_PAIRS}}, ensure_ascii=False, separators=(",", ":"))
