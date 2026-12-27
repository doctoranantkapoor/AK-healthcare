"""The app in every patient's own language (owner 2026-12-08: "add languages, like the main language for Nepal ... Russia
... like India's Matra Bhasha is Hindi", "not only Nepali and Russian, add also other countries and places languages",
"if you cannot add many languages, you can add other option. So they can write the language").

- English is the app's own text. Hindi is the hand-made dictionary in ak_app/ak_home (checked by people), unchanged.
- Every other language (LANGS, ~80, plus any language typed under "Other language") is translated by the AI the first
  time someone reads a page in it, saved in the database table i18n_text, and then shared by everyone (no more AI calls).
- Privacy: only the app's own words are ever sent: the server accepts a text only when it is found in the app's source
  code (`known()`), so names, readings, notes and messages typed by patients are never sent to the AI or stored.
- Safety: a translation may not add numbers that are not in the English (no invented doses); otherwise English stays.
  Pages in these languages say "Translated by AI" with a link back to English (the official words).
- The language of the patient's country or Indian state is offered once (banner) and listed first (/language).
Migration 20261208120000_patient_place_languages (i18n_text, i18n_get, i18n_put)."""
import ast
import html
import json
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import quote

import requests
from flask import request, g, redirect, make_response

import ak_app as A
import ak_home
from ak_plus import maybe_user

app = A.app
esc = A.esc

# code: (English name, own name, group)
LANGS = {
    "hi": ("Hindi", "हिन्दी", "India"), "bn": ("Bengali", "বাংলা", "India"), "ta": ("Tamil", "தமிழ்", "India"),
    "te": ("Telugu", "తెలుగు", "India"), "mr": ("Marathi", "मराठी", "India"), "gu": ("Gujarati", "ગુજરાતી", "India"),
    "kn": ("Kannada", "ಕನ್ನಡ", "India"), "ml": ("Malayalam", "മലയാളം", "India"), "pa": ("Punjabi", "ਪੰਜਾਬੀ", "India"),
    "or": ("Odia", "ଓଡ଼ିଆ", "India"), "as": ("Assamese", "অসমীয়া", "India"), "ur": ("Urdu", "اردو", "India"),
    "ne": ("Nepali", "नेपाली", "Asia"), "si": ("Sinhala", "සිංහල", "Asia"), "my": ("Burmese", "မြန်မာ", "Asia"),
    "th": ("Thai", "ไทย", "Asia"), "vi": ("Vietnamese", "Tiếng Việt", "Asia"), "id": ("Indonesian", "Bahasa Indonesia", "Asia"),
    "ms": ("Malay", "Bahasa Melayu", "Asia"), "fil": ("Filipino", "Filipino", "Asia"), "km": ("Khmer", "ខ្មែរ", "Asia"),
    "lo": ("Lao", "ລາວ", "Asia"), "zh": ("Chinese (Simplified)", "简体中文", "Asia"), "zh-TW": ("Chinese (Traditional)", "繁體中文", "Asia"),
    "ja": ("Japanese", "日本語", "Asia"), "ko": ("Korean", "한국어", "Asia"), "mn": ("Mongolian", "Монгол", "Asia"),
    "kk": ("Kazakh", "Қазақша", "Asia"), "uz": ("Uzbek", "Oʻzbekcha", "Asia"), "ky": ("Kyrgyz", "Кыргызча", "Asia"),
    "tg": ("Tajik", "Тоҷикӣ", "Asia"), "tk": ("Turkmen", "Türkmençe", "Asia"),
    "ar": ("Arabic", "العربية", "Middle East"), "fa": ("Persian", "فارسی", "Middle East"), "ps": ("Pashto", "پښتو", "Middle East"),
    "he": ("Hebrew", "עברית", "Middle East"), "tr": ("Turkish", "Türkçe", "Middle East"), "az": ("Azerbaijani", "Azərbaycanca", "Middle East"),
    "hy": ("Armenian", "Հայերեն", "Middle East"), "ka": ("Georgian", "ქართული", "Middle East"),
    "ru": ("Russian", "Русский", "Europe"), "uk": ("Ukrainian", "Українська", "Europe"), "be": ("Belarusian", "Беларуская", "Europe"),
    "pl": ("Polish", "Polski", "Europe"), "cs": ("Czech", "Čeština", "Europe"), "sk": ("Slovak", "Slovenčina", "Europe"),
    "hu": ("Hungarian", "Magyar", "Europe"), "ro": ("Romanian", "Română", "Europe"), "bg": ("Bulgarian", "Български", "Europe"),
    "sr": ("Serbian", "Српски", "Europe"), "hr": ("Croatian", "Hrvatski", "Europe"), "bs": ("Bosnian", "Bosanski", "Europe"),
    "sl": ("Slovenian", "Slovenščina", "Europe"), "mk": ("Macedonian", "Македонски", "Europe"), "sq": ("Albanian", "Shqip", "Europe"),
    "el": ("Greek", "Ελληνικά", "Europe"), "de": ("German", "Deutsch", "Europe"), "fr": ("French", "Français", "Europe"),
    "es": ("Spanish", "Español", "Europe"), "pt": ("Portuguese", "Português", "Europe"), "it": ("Italian", "Italiano", "Europe"),
    "nl": ("Dutch", "Nederlands", "Europe"), "sv": ("Swedish", "Svenska", "Europe"), "no": ("Norwegian", "Norsk", "Europe"),
    "da": ("Danish", "Dansk", "Europe"), "fi": ("Finnish", "Suomi", "Europe"), "is": ("Icelandic", "Íslenska", "Europe"),
    "et": ("Estonian", "Eesti", "Europe"), "lv": ("Latvian", "Latviešu", "Europe"), "lt": ("Lithuanian", "Lietuvių", "Europe"),
    "sw": ("Swahili", "Kiswahili", "Africa"), "am": ("Amharic", "አማርኛ", "Africa"), "so": ("Somali", "Soomaali", "Africa"),
    "ha": ("Hausa", "Hausa", "Africa"), "yo": ("Yoruba", "Yorùbá", "Africa"), "ig": ("Igbo", "Igbo", "Africa"),
    "zu": ("Zulu", "isiZulu", "Africa"), "xh": ("Xhosa", "isiXhosa", "Africa"), "af": ("Afrikaans", "Afrikaans", "Africa"),
    "rw": ("Kinyarwanda", "Ikinyarwanda", "Africa"), "mg": ("Malagasy", "Malagasy", "Africa"),
}
GROUPS = ("India", "Asia", "Middle East", "Europe", "Africa")
RTL = {"ar", "fa", "ps", "he", "ur"}
# more names for the "Other language" search box (any other language can be typed too)
MORE = ("Awadhi", "Bhojpuri", "Bodo", "Chhattisgarhi", "Dogri", "Garhwali", "Kashmiri", "Khasi", "Konkani", "Kumaoni",
        "Maithili", "Manipuri", "Mizo", "Rajasthani", "Santali", "Sindhi", "Tulu", "Dzongkha", "Tibetan", "Dhivehi", "Kurdish",
        "Uyghur", "Tatar", "Bashkir", "Chechen", "Basque", "Catalan", "Galician", "Welsh", "Irish", "Scottish Gaelic", "Maltese",
        "Luxembourgish", "Frisian", "Faroese", "Breton", "Corsican", "Esperanto", "Latin", "Yiddish", "Haitian Creole", "Quechua",
        "Guarani", "Aymara", "Maori", "Samoan", "Tongan", "Fijian", "Hawaiian", "Tok Pisin", "Javanese", "Sundanese", "Cebuano",
        "Ilocano", "Hmong", "Shona", "Chichewa", "Sesotho", "Setswana", "Tigrinya", "Oromo", "Wolof", "Fula", "Lingala",
        "Kikuyu", "Luganda", "Twi", "Ewe", "Kirundi", "Tsonga")
OTHER_RE = re.compile(r"x-[a-z]{2,20}(-[a-z]{2,20}){0,2}")

A.AKL.update({k: v[1] for k, v in LANGS.items() if k != "hi"})


def is_lang(c):
    return c in LANGS or c == "en" or bool(OTHER_RE.fullmatch(c or ""))


def lang_name(c):
    """English name for the AI ("Nepali"); a typed language keeps the words that were typed."""
    if c in LANGS:
        return LANGS[c][0]
    if OTHER_RE.fullmatch(c or ""):
        return " ".join(w.capitalize() for w in c[2:].split("-"))
    return "English"


def own_name(c):
    if c == "en":
        return "English"
    return LANGS[c][1] if c in LANGS else lang_name(c)


def answer_lang(detected):
    """Language for an Ask AI answer: the question's language, or the app's language when the question was in English."""
    c = A.cur_lang()
    if c in ("en", "hi"):
        return detected
    if (detected or "").strip().lower() in ("", "english", "hinglish"):
        return lang_name(c)
    return detected


def suggested():
    """The main language of the patient's state (India) or country, when it is not English."""
    import ak_place
    cc, st = ak_place.acct_cc() if getattr(g, "user", None) else ("", "")
    if not cc:
        cc = ak_place.ip_country()
    if cc == "IN":
        lg = ak_place.STATE_BY_CODE.get(st, ("", ""))[1] if st else ""
    else:
        lg = ak_place.COUNTRIES.get(cc, ("", "", ""))[2]
    return lg if lg and lg != "en" else ""


# ------------------------------------------------------------------ the app's own words (from its source code)
_TAG = re.compile(r"<[^>]*>")
_CODE = re.compile(r"[{}]|=>|\bfunction\b|\bvar |\bdocument\.|\bwindow\.|\w\(|https?://|^[\w.-]+@[\w.-]+$")
_KNOWN = {}
_KLOCK = threading.Lock()


def _norm(t):
    return re.sub(r"\s+", " ", t).strip()


def _pieces(s):
    for part in _TAG.split(s):
        t = _norm(html.unescape(part))
        if 2 <= len(t) <= 600 and re.search(r"[A-Za-z]{2}", t) and not _CODE.search(t):
            yield t


def known():
    """{hash: English text} of every piece of text in the app's code (built once per server)."""
    if not _KNOWN:
        with _KLOCK:
            if not _KNOWN:
                d = {}
                for f in sorted(Path(__file__).resolve().parent.glob("ak_*.py")):
                    try:
                        tree = ast.parse(f.read_text(encoding="utf-8"))
                    except (OSError, SyntaxError, ValueError):
                        continue
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Constant) and isinstance(node.value, str):
                            for t in _pieces(node.value):
                                d[ak_home._hash(t)] = t
                d["_n"] = str(len(d))
                _KNOWN.update(d)
    return _KNOWN


# ------------------------------------------------------------------ saved translations
_CACHE = {}  # lang -> (time, {hash: text})


def saved(lang):
    hit = _CACHE.get(lang)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    d = {}
    try:
        r = A.http("POST", "/rest/v1/rpc/i18n_get", None, data=json.dumps({"p_lang": lang}))
        if r.ok and isinstance(r.json(), dict):
            d = r.json()
    except requests.RequestException:
        d = hit[1] if hit else {}
    _CACHE[lang] = (time.time(), d)
    return d


def put(lang, rows):
    import ak_calls
    try:
        A.http("POST", "/rest/v1/rpc/i18n_put", None,
               data=json.dumps({"p_secret": ak_calls.server_secret(), "p_lang": lang, "p_rows": rows}))
    except requests.RequestException:
        pass
    hit = _CACHE.get(lang)
    if hit:
        hit[1].update(rows)


SYS = ("You translate the words of a patient health app (buttons, labels and short sentences) from English into {lang}. "
       "You get a JSON object; return only a JSON object with the same keys and the {lang} translation as each value. "
       "Rules: use simple, polite words a patient understands. Keep exactly as they are: numbers and digits (write them "
       "with 0-9), times, dates, prices with ₹, phone and emergency numbers such as 108 or 112, units (mg/dL, mmHg, bpm, kg, cm, %), "
       "email and web addresses, AK Healthcare, Kapoor Clinic, doctors' names (Dr. Anil Kapoor, Dr. Siddharth Kapoor), UPI, "
       "ABHA, and symbols such as →, ✓, ·, ₹. Never add words, advice, medicine names or doses that are not in the English. "
       "If a value is only a name, a code or a number, return it unchanged. If {lang} is not a real human language, "
       "return every English value unchanged.")
_DIG = re.compile(r"\d+")
_SPEND = {"t": 0.0, "n": 0}
SPEND_PER_HOUR = 400  # AI translation calls per server per hour, so a flood of requests can't run up the bill


def machine(lang, items):
    """{hash: translation} for [(hash, English)] (at most 60 per call). Bad or risky lines are left out."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key or not items:
        return {}
    if time.time() - _SPEND["t"] > 3600:
        _SPEND.update(t=time.time(), n=0)
    if _SPEND["n"] >= SPEND_PER_HOUR:
        return {}
    _SPEND["n"] += 1
    src = {str(i): t for i, (_, t) in enumerate(items)}
    body = {"systemInstruction": {"parts": [{"text": SYS.format(lang=lang_name(lang))}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(src, ensure_ascii=False)}]}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 8000, "temperature": 0.2}}
    out = {}
    for model in ("gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-flash-latest"):
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key, "content-type": "application/json"}, json=body, timeout=(6, 40))
        except requests.RequestException:
            continue
        if not r.ok:
            if r.status_code in (404, 429, 500, 503):
                continue
            break
        try:
            parts = ((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
            got = json.loads("".join(p.get("text", "") for p in parts))
        except (ValueError, AttributeError):
            continue
        if isinstance(got, dict):
            out = got
            break
    res = {}
    for i, (h, en) in enumerate(items):
        tx = out.get(str(i))
        if not isinstance(tx, str):
            continue
        tx = _norm(tx)
        if not tx or len(tx) > 4 * len(en) + 60:
            continue
        if not set(_DIG.findall(tx)) <= set(_DIG.findall(en)):  # no new numbers (a dose, a phone number) may appear
            continue
        res[h] = tx
    return res


@app.post("/api/i18n/<code>")
def api_i18n(code):
    """The page sends the English words it could not find; the app's own words come back in that language."""
    if not is_lang(code) or code in ("en", "hi"):
        return {"error": "language"}, 404
    texts = (request.get_json(silent=True) or {}).get("t") or []
    kn, have = known(), saved(code)
    want = {}
    for t in texts[:200]:
        if not isinstance(t, str):
            continue
        t = _norm(t)
        h = ak_home._hash(t)
        if kn.get(h) == t:
            want[h] = t
    out = {h: have[h] for h in want if h in have}
    todo = [(h, t) for h, t in want.items() if h not in have][:60]
    if todo:
        got = machine(code, todo)
        if got:
            put(code, got)
            out.update(got)
    return app.response_class(json.dumps(out, ensure_ascii=False), mimetype="application/json")


def dict_response(code):
    if not is_lang(code) or code in ("en", "hi"):
        return make_response("{}", 404)
    r = make_response(json.dumps(saved(code), ensure_ascii=False, separators=(",", ":")))
    r.mimetype = "application/json"
    r.headers["Cache-Control"] = "public, max-age=300, s-maxage=300"
    return r


# ------------------------------------------------------------------ the script for AI-translated languages
MLG_JS = r"""<script>(function(){var L=window.AKL;if(!L)return;
function h(s){var x=2166136261;for(var i=0;i<s.length;i++){x^=s.charCodeAt(i);x=Math.imul(x,16777619)>>>0}return x.toString(36)}
var D={},T={SCRIPT:1,STYLE:1,TEXTAREA:1,CODE:1,NOSCRIPT:1},miss={},asked={},K='akd_'+L,first=true,rounds=0;
try{D=JSON.parse(localStorage.getItem(K)||'{}')||{}}catch(e){D={}}
function tr(s,node){var t=s.replace(/\s+/g,' ').trim();if(t.length<2||!/[A-Za-z]{2}/.test(t))return s;var k=h(t),v=D[k];
 if(!v){if(!asked[k])miss[k]=t;return s}if(window.AKSOSFIX)v=AKSOSFIX(t,v);return s.replace(s.trim(),function(){return v})}
function w(n){if(n.nodeType===3){var p=n.parentNode;if(!p||T[p.nodeName]||p.closest&&p.closest('[translate="no"]'))return;
  if(n.__ak!==undefined&&n.nodeValue===n.__ak)return;var v=n.nodeValue,r=tr(v);if(r!==v){n.nodeValue=r;n.__ak=r}}
 else if(n.nodeType===1){if(T[n.nodeName]||n.getAttribute('translate')==='no')return;
  ['placeholder','title','aria-label','alt'].forEach(function(a){var v=n.getAttribute(a);if(v&&!n['__a'+a]){var r=tr(v);if(r!==v){n.setAttribute(a,r);n['__a'+a]=1}}});
  if(n.nodeName==='INPUT'&&/^(submit|button)$/.test(n.type)){var q=n.value,z=tr(q);if(z!==q)n.value=z}
  for(var c=n.firstChild;c;c=c.nextSibling)w(c)}}
function save(){try{localStorage.setItem(K,JSON.stringify(D))}catch(e){try{localStorage.removeItem(K)}catch(x){}}}
function done(){if(first){first=false;document.dispatchEvent(new Event('akl'))}}
function ask(){var ks=Object.keys(miss);if(!ks.length||rounds>8){done();return}rounds++;var b=ks.slice(0,120),t=b.map(function(k){asked[k]=1;var v=miss[k];delete miss[k];return v});
 fetch('/api/i18n/'+L,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({t:t})}).then(function(r){return r.ok?r.json():{}})
 .then(function(d){var n=0;for(var k in d){D[k]=d[k];n++}if(n){save();w(document.body)}done();if(Object.keys(miss).length)ask()}).catch(done)}
fetch('/i18n/'+L+'.json?v='+(window.AKLV||'0')).then(function(r){return r.ok?r.json():{}}).then(function(d){for(var k in d)D[k]=d[k];save()}).catch(function(){})
.then(function(){w(document.body);ask();
 new MutationObserver(function(ms){ms.forEach(function(m){m.addedNodes.forEach(function(x){w(x)});if(m.type==='characterData')w(m.target)});
  if(Object.keys(miss).length&&!ask.t)ask.t=setTimeout(function(){ask.t=0;ask()},400)}).observe(document.body,{childList:true,subtree:true})});
})();</script>"""

A.CSS_PARTS.append("""
.mtb{display:flex;gap:8px;align-items:center;justify-content:center;flex-wrap:wrap;background:#FFF8F4;border-bottom:1px solid var(--line);
 padding:6px 16px;font-size:13.5px;color:#4B3A41}.mtb a{color:#6E1534;font-weight:700}
.lgs{display:flex;gap:10px;align-items:center;flex-wrap:wrap;background:#FBEEF2;border-bottom:1px solid #F0D9E0;padding:8px 16px;font-size:14.5px}
.lgs .btn{padding:6px 12px}.lgs a.link{color:#5C1029;font-weight:700}
.lgl{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
.lgl a{display:flex;flex-direction:column;border:1px solid var(--line);border-radius:14px;padding:10px 12px;background:#fff;color:#2B1B21;text-decoration:none}
.lgl a b{font-size:16px}.lgl a small{color:#6C5960}.lgl a[aria-current]{border-color:#8E1C42;background:#FFF8F4}
.lgo{display:flex;gap:8px;flex-wrap:wrap}.lgo input{flex:1 1 220px}
html[dir=rtl] .lgd .lgm{left:0;right:auto}
""")


def lang_url(code, nxt):
    return f"/lang/{code}?next={nxt}"


def menu(c, nxt):
    """Header language menu: English, Hindi, the suggested language, the current one, then all languages."""
    keys = ["en", "hi"]
    s = suggested()
    for k in (s, c):
        if k and k not in keys:
            keys.append(k)
    items = "".join(f'<a href="{lang_url(k, nxt)}"{" aria-current=true" if k == c else ""} translate="no">{esc(own_name(k))}</a>' for k in keys)
    items += f'<a href="/language?next={nxt}">More languages</a>'
    short = {"en": "EN", "hi": "हिं"}.get(c) or (own_name(c)[:3] if c in LANGS else lang_name(c)[:3])
    return items, short


def inject(b, c, nxt):
    """Page in an AI-translated language: lang/dir, the "Translated by AI" line and the translating script."""
    d = ' dir="rtl"' if c in RTL else ""
    b = b.replace('<html lang="en"', f'<html lang="{esc(c)}"{d}', 1)
    bar = (f'<div class="mtb" role="note"><span>Translated by AI from English.</span> '
           f'<a href="{lang_url("en", nxt)}" translate="no">English</a></div>')
    b = b.replace("</header>", "</header>" + bar, 1)
    v = int(time.time() // 3600)  # a new dictionary address every hour (the CDN keeps each for 5 minutes)
    return b.replace("</body>", f'<script>window.AKL="{esc(c)}";window.AKLV="{v}"</script>{MLG_JS}</body>', 1)


def banner(b, c, nxt):
    """Once: "Read the app in नेपाली?" for the patient's own language (from their country or state)."""
    try:
        if request.cookies.get("aklq") or g.get("lock_page"):
            return b
    except RuntimeError:
        return b
    s = suggested()
    if not s or s == c or s not in LANGS:
        return b
    ban = (f'<div class="lgs" role="region" aria-label="Language"><span>Read the app in your language?</span> '
           f'<a class="btn sm" href="{lang_url(s, nxt)}" translate="no">{esc(own_name(s))}</a>'
           f'<a class="link sm" href="/lang/keep?next={nxt}">No thanks</a></div>')
    return b.replace("</header>", "</header>" + ban, 1)


# ------------------------------------------------------------------ choose a language
@app.get("/language")
@maybe_user
def language_page():
    nxt = request.args.get("next") or "/"
    if not nxt.startswith("/") or nxt.startswith("//") or "\\" in nxt or nxt.startswith("/language"):
        nxt = "/"
    q = quote(nxt, safe="")
    c = A.cur_lang()
    s = suggested()

    def tile(k):
        en = "English" if k == "en" else LANGS[k][0]
        return (f'<a href="{lang_url(k, q)}"{" aria-current=true" if k == c else ""}><b translate="no">{esc(own_name(k))}</b>'
                f'<small translate="no">{esc(en)}</small></a>')
    top = ["en", "hi"] + ([s] if s and s not in ("en", "hi") else [])
    names = sorted({LANGS[k][0] for k in LANGS} | {LANGS[k][1] for k in LANGS} | set(MORE))
    groups = "".join(f'<h3>{g_}</h3><div class="lgl">{"".join(tile(k) for k in LANGS if LANGS[k][2] == g_)}</div>' for g_ in GROUPS)
    body = (
        "<h2>Language</h2>"
        f'<div class="card"><h3>For you</h3><div class="lgl">{"".join(tile(k) for k in top)}</div></div>'
        '<form class="card form" method="get" action="/lang-pick">'
        '<h3>Other language</h3><p class="muted sm">Search the list, or type the name of your language in English letters.</p>'
        f'<input type="hidden" name="next" value="{esc(nxt)}"><div class="lgo">'
        '<input name="q" list="lg-all" required maxlength="40" autocomplete="off" placeholder="Search or type your language" aria-label="Language">'
        f'<datalist id="lg-all">{"".join(f"<option value={chr(34)}{esc(n)}{chr(34)}>" for n in names)}</datalist>'
        '<button class="btn">Use it</button></div></form>'
        f'<div class="card">{groups}</div>'
        '<p class="muted sm">English is the app\'s own language. Hindi is checked by our team. Every other language is '
        'translated by AI (a computer program) the first time it is used, so a few words may sound unusual. If anything is not '
        'clear, switch to English. The doctor\'s prescription and notes stay in the words the doctor wrote.</p>'
    )
    return A.page(body, "/account", bool(g.user))


@app.get("/lang-pick")
def lang_pick():
    q = _norm(request.args.get("q") or "")[:40]
    nxt = request.args.get("next") or "/"
    if not nxt.startswith("/") or nxt.startswith("//") or "\\" in nxt:
        nxt = "/"
    low = q.lower()
    code = "en" if low in ("english", "en") else ""
    for k, (en, own, _) in LANGS.items():
        if low in (k.lower(), en.lower(), own.lower()):
            code = k
            break
    if not code:
        slug = "-".join(re.findall(r"[a-z]+", low))[:40]
        if not re.fullmatch(r"[a-z ()'-]{2,40}", low) or not OTHER_RE.fullmatch("x-" + slug):
            return A.go("/language?next=" + quote(nxt, safe=""), "Please type the language name in English letters, for example Tulu.", True)
        code = "x-" + slug
    return redirect(lang_url(code, quote(nxt, safe="")), code=303)


@app.get("/lang/keep")
def lang_keep():
    nxt = request.args.get("next") or "/"
    if not nxt.startswith("/") or nxt.startswith("//") or "\\" in nxt:
        nxt = "/"
    resp = make_response(redirect(nxt))
    resp.set_cookie("aklq", "1", max_age=60 * 60 * 24 * 365, samesite="Lax", secure=True, path="/")
    return resp


A.PAGE_ICONS["/language"] = ak_home.I_GLOBE
A.PAGE_SUBS["/language"] = "Read the app in your own language."
A.TAB_GROUPS["/account"] = tuple(A.TAB_GROUPS["/account"]) + ("language",)
A._SAFE.append("/language")

WORDS = {
    "More languages": "और भाषाएँ",
    "Translated by AI from English.": "AI से अंग्रेज़ी से अनुवाद किया गया।",
    "Read the app in your language?": "ऐप अपनी भाषा में पढ़ें?",
    "No thanks": "नहीं, धन्यवाद",
    "Language": "भाषा",
    "For you": "आपके लिए",
    "Other language": "दूसरी भाषा",
    "Search the list, or type the name of your language in English letters.": "सूची में खोजें, या अपनी भाषा का नाम अंग्रेज़ी अक्षरों में लिखें।",
    "Search or type your language": "अपनी भाषा खोजें या लिखें",
    "Use it": "यह चुनें",
    "India": "भारत", "Asia": "एशिया", "Middle East": "मध्य पूर्व", "Europe": "यूरोप", "Africa": "अफ़्रीका",
    "English is the app's own language. Hindi is checked by our team. Every other language is translated by AI (a computer program) the first time it is used, so a few words may sound unusual. If anything is not clear, switch to English. The doctor's prescription and notes stay in the words the doctor wrote.":
        "अंग्रेज़ी ऐप की अपनी भाषा है। हिन्दी हमारी टीम ने जाँची है। बाकी हर भाषा का अनुवाद पहली बार इस्तेमाल होने पर AI (एक कंप्यूटर प्रोग्राम) करता है, इसलिए कुछ शब्द अजीब लग सकते हैं। कुछ साफ़ न हो तो अंग्रेज़ी चुनें। डॉक्टर का पर्चा और नोट्स वैसे ही रहते हैं जैसे डॉक्टर ने लिखे।",
    "Please type the language name in English letters, for example Tulu.": "कृपया भाषा का नाम अंग्रेज़ी अक्षरों में लिखें, जैसे Tulu।",
    "Read the app in your own language.": "ऐप अपनी भाषा में पढ़ें।",
}
ak_home.HI = json.dumps({**json.loads(ak_home.HI), **{ak_home._hash(en): hi for en, hi in WORDS.items()}},
                        ensure_ascii=False, separators=(",", ":"))
