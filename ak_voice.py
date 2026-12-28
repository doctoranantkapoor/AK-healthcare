"""A loud, slow voice for Ask AI's answers (owner 2026-12-28: "कुछ लोगों को कम सुनाई पड़ता है, इसलिए एआई को लाउड होना चाहिए").

The phone's own voice (speechSynthesis) can never be louder than volume 1.0, and many Android voices are quiet. So
Listen asks the server for the answer as real sound (an AI voice, read slowly and clearly), and the page plays it through
Web Audio with a strong gain and a limiter (DynamicsCompressor), so it is clearly louder at the same phone volume and
does not crackle. If that fails (no internet, no AI key), the phone's own voice reads it at full volume, a bit slower.

POST /api/speak {a: the answer, s: its signature, i: part number} → audio/wav of that part; header X-Chunks = parts.
Only answers the app itself made can be read (the page carries an HMAC of the answer, ak_checks.sign), so the route
can't be used as a free reading machine. Nothing is stored.
"""
import base64
import io
import os
import re
import struct
import wave

from flask import Response, g, jsonify, request

import ak_app as A
import ak_checks
from ak_app import app

# tried in order; a missing or busy model moves on to the next
MODELS = ("gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-pro-preview-tts")
PART = 420  # characters read in one go, so the first sound comes quickly


def sig(answer):
    return ak_checks.sign("voice", answer)


def clean(t):
    t = re.sub(r"\*\*|[#_`]", "", t or "")
    return re.sub(r"^\s*[-*•]\s+", "", t, flags=re.M).strip()


def parts(text):
    """The answer cut at sentence ends into pieces of at most PART characters."""
    out, cur = [], ""
    for s in re.findall(r"[^.!?।\n]+[.!?।]?", clean(text)) or [clean(text)]:
        s = s.strip()
        if not s:
            continue
        while len(s) > PART:  # one very long sentence
            out.append(s[:PART]); s = s[PART:]
        if len(cur) + len(s) + 1 > PART and cur:
            out.append(cur); cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        out.append(cur)
    return out[:20]


def to_wav(pcm, rate=24000):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return b.getvalue()


def speak(text):
    """(wav bytes, None) or (None, error)."""
    import requests  # noqa: PLC0415
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, "off"
    body = {"contents": [{"role": "user", "parts": [{"text": "Say slowly and very clearly, in a loud, warm and kind voice: " + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Kore"}}}}}
    for model in MODELS:
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key, "content-type": "application/json"}, json=body, timeout=(6, 30))
        except requests.RequestException:
            continue
        if not r.ok:
            continue
        try:
            p = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
            pcm = base64.b64decode(p["data"])
        except (KeyError, IndexError, ValueError, TypeError):
            continue
        m = re.search(r"rate=(\d+)", p.get("mimeType", ""))
        return to_wav(pcm, int(m.group(1)) if m else 24000), None
    return None, "busy"


@app.post("/api/speak")
@A.authed
def api_speak():
    d = request.get_json(silent=True) or {}
    a, s = str(d.get("a") or "")[:8000], str(d.get("s") or "")
    if not a or not ak_checks.ok_sig(s, "voice", a):
        return jsonify(ok=False), 403
    ps = parts(a)
    try:
        i = int(d.get("i") or 0)
    except (TypeError, ValueError):
        i = 0
    if not ps or not 0 <= i < len(ps):
        return jsonify(ok=False), 400
    wav, err = speak(ps[i])
    if not wav:
        return jsonify(ok=False, error=err), 503
    return Response(wav, mimetype="audio/wav", headers={"X-Chunks": str(len(ps)), "Cache-Control": "no-store"})


NOTE = '<p class="muted sm" id="loudnote">🔊 <span>Loud, slow voice. Turn up your phone\'s volume too.</span></p>'

# Listen: the loud AI voice first, then the phone's own voice at full volume (the page's langOf() picks its language)
JS = r"""<script>(function(){
var lb=document.getElementById('listen'),ans=document.getElementById('ans'),say=document.getElementById('loudsay');
if(!lb||!ans)return;var AC=window.AudioContext||window.webkitAudioContext,synth=window.speechSynthesis;
var on=false,ctx=null,out=null,srcs=[],n=1,at=0;
function msg(t){if(say){say.textContent=t;say.hidden=!t;}}
function done(){on=false;lb.textContent='Listen';msg('');}
function stop(){srcs.forEach(function(s){try{s.stop();}catch(e){}});srcs=[];if(synth)synth.cancel();done();}
function phone(){/* the phone's own voice, as loud as it can be */
 if(!synth){done();msg('This phone cannot read aloud.');return;}
 var text=(ans.dataset.a||'').replace(/\*\*/g,'').replace(/^[\s]*[-*•]\s+/gm,'').replace(/[#_`]/g,'');
 var lang=window.akLangOf?window.akLangOf(text):'en-IN',vs=synth.getVoices(),v=null,i;
 for(i=0;i<vs.length;i++){if(vs[i].lang.replace('_','-')===lang){v=vs[i];break;}}
 if(!v){for(i=0;i<vs.length;i++){if(vs[i].lang.slice(0,2)===lang.slice(0,2)){v=vs[i];break;}}}
 var ps=text.match(/[^.!?।\n]+[.!?।]?/g)||[text],ch=[],c='';
 ps.forEach(function(p){p=p.trim();if(!p)return;if((c+' '+p).length>170){if(c)ch.push(c);c=p;}else{c=c?c+' '+p:p;}});if(c)ch.push(c);
 synth.cancel();msg('');
 ch.forEach(function(x,k){var u=new SpeechSynthesisUtterance(x.trim());u.lang=lang;if(v)u.voice=v;u.volume=1;u.rate=0.85;
  if(k===ch.length-1){u.onend=done;u.onerror=done;}synth.speak(u);});}
function get(k){return fetch('/api/speak',{method:'POST',credentials:'same-origin',headers:{'content-type':'application/json'},
 body:JSON.stringify({a:ans.dataset.a,s:ans.dataset.vs,i:k})}).then(function(r){if(!r.ok)throw new Error('voice');n=+r.headers.get('x-chunks')||1;return r.arrayBuffer();})
 .then(function(b){return new Promise(function(ok,no){ctx.decodeAudioData(b,ok,no);});});}
function play(k,p){p.then(function(buf){if(!on)return;msg('');
 var s=ctx.createBufferSource();s.buffer=buf;s.connect(out);var t=Math.max(ctx.currentTime+0.05,at);s.start(t);at=t+buf.duration;srcs.push(s);
 if(k+1<n){play(k+1,get(k+1));}else{s.onended=function(){if(on)done();};}
 }).catch(function(){if(!on)return;if(k===0){phone();}else{done();}});}
lb.onclick=function(){
 if(on){stop();return;}
 on=true;lb.textContent='Stop';srcs=[];at=0;
 if(!AC||!ans.dataset.vs){phone();return;}
 try{if(!ctx){ctx=new AC();var gn=ctx.createGain();gn.gain.value=2.8;var cp=ctx.createDynamicsCompressor();
  cp.threshold.value=-20;cp.knee.value=4;cp.ratio.value=14;cp.attack.value=0.002;cp.release.value=0.2;gn.connect(cp);cp.connect(ctx.destination);out=gn;}
  if(ctx.resume)ctx.resume();}catch(e){phone();return;}
 msg('Getting the loud voice ready…');play(0,get(0));};
})();</script>"""

HI_PAIRS = (
    ("Loud, slow voice. Turn up your phone's volume too.", "तेज़ और धीमी आवाज़। अपने फ़ोन की आवाज़ भी बढ़ा लें।"),
    ("Getting the loud voice ready…", "तेज़ आवाज़ तैयार हो रही है…"),
    ("This phone cannot read aloud.", "यह फ़ोन पढ़कर नहीं सुना सकता।"),
    ("Ask AI about this prescription", "इस पर्चे के बारे में एआई से पूछें"),
    ("Please explain my prescription in simple words.", "कृपया मेरा पर्चा आसान शब्दों में समझाइए।"),
    # owner 2026-12-28: "किसी को बताओ मत कि आस्क एआई कौन से एआई से ये सब पूछता है" — the AI company's name is not shown
    ("Also use my readings and medicines (sent to our AI service)", "मेरी रीडिंग और दवाइयाँ भी इस्तेमाल करें (हमारी एआई सेवा को भेजी जाएँगी)"),
    ("Teeth photos are sent to an outside AI service that the app uses to look at. They are saved only if you send them to Dr. Siddharth Kapoor, in a private folder that only you and he can open.", "दाँतों की फ़ोटो देखने के लिए ऐप की बाहरी एआई सेवा को भेजी जाती हैं। वे तभी सेव होती हैं जब आप उन्हें डॉ. सिद्धार्थ कपूर को भेजते हैं, एक निजी फ़ोल्डर में जिसे केवल आप और वे खोल सकते हैं।"),
    ("When you ask a question, the question and your own health record (readings, medicines and doses taken, allergies, reports and doctor notes, bookings and check-ins) go to an outside AI service that the app uses to get an answer. Your name, phone number and email are not sent. On the Ask AI page you can untick Use my health record for more privacy.", "जब आप सवाल पूछते हैं, तो सवाल और आपका अपना हेल्थ रिकॉर्ड (रीडिंग, दवाइयाँ और ली गई खुराकें, एलर्जी, रिपोर्ट और डॉक्टर के नोट, बुकिंग और चेक-इन) जवाब के लिए ऐप की बाहरी एआई सेवा को जाते हैं। आपका नाम, फ़ोन नंबर और ईमेल नहीं भेजे जाते। ज़्यादा प्राइवेसी के लिए Ask AI पेज पर टिक हटा सकते हैं।"),
    ("When you pick a report, the photo or PDF is sent to our AI service with your question. Leave it on No report for more privacy.", "रिपोर्ट चुनेंगे तो उसकी फ़ोटो या PDF आपके सवाल के साथ हमारी एआई सेवा को जाएगी। ज़्यादा प्राइवेसी चाहिए तो कोई रिपोर्ट न चुनें।"),
    ("X-rays, ultrasounds and test reports you add are stored under your account in a private folder. Only you can open them. If you leave the box ticked, the doctors at AK Healthcare can also read the report and write a note on it. Untick it to keep a report only to yourself. A report is sent to an outside AI service that the app uses only when you pick it in the AI helper.", "आपके जोड़े गए एक्स-रे, अल्ट्रासाउंड और टेस्ट रिपोर्ट आपके अकाउंट में एक निजी फ़ोल्डर में रखे जाते हैं। उन्हें केवल आप खोल सकते हैं। अगर आप बॉक्स टिक रखते हैं, तो AK Healthcare के डॉक्टर भी रिपोर्ट पढ़ सकते हैं और उस पर नोट लिख सकते हैं। रिपोर्ट केवल अपने तक रखने के लिए टिक हटाएँ। रिपोर्ट केवल तब ऐप की बाहरी एआई सेवा को भेजी जाती है जब आप उसे AI सहायक में चुनते हैं।"),
    ("Your answers are sent to our AI service to build the plan. The plan is saved only in your account. It is general advice, not a diagnosis.", "आपके जवाब योजना बनाने के लिए हमारी एआई सेवा को भेजे जाते हैं। योजना केवल आपके अकाउंट में सेव होती है। यह सामान्य सलाह है, बीमारी की पहचान नहीं।"),
    ("Your answers are sent to our AI service to get the result. The app keeps the result only when Save is ticked, and only you can see it. It does not replace a doctor.", "नतीजे के लिए आपके जवाब हमारी एआई सेवा को भेजे जाते हैं। ऐप नतीजा तभी रखता है जब सेव पर टिक हो, और उसे सिर्फ़ आप देख सकते हैं। यह डॉक्टर की जगह नहीं लेता।"),
    ("Your photos are sent to our AI service to look at. They are saved only if you send them to Dr. Siddharth Kapoor.", "आपकी फ़ोटो देखने के लिए हमारी एआई सेवा को भेजी जाती हैं। वे तभी सेव होती हैं जब आप उन्हें डॉ. सिद्धार्थ कपूर को भेजते हैं।"),
    ("Your readings, medicines and visits are sent to our AI service for this. They are not saved by the AI.", "इसके लिए आपकी रीडिंग, दवाइयाँ और विज़िट हमारी एआई सेवा को भेजी जाती हैं। AI उन्हें सेव नहीं करता।"),
    ("Your readings, medicines, allergies, reports and visits are sent to our AI service with your question. Your name, phone and email are not. Untick for more privacy.", "आपकी रीडिंग, दवाएँ, एलर्जी, रिपोर्ट और बुकिंग आपके सवाल के साथ हमारी एआई सेवा को जाती हैं। आपका नाम, फ़ोन और ईमेल नहीं जाते। ज़्यादा प्राइवेसी चाहिए तो टिक हटा दें।"),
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
