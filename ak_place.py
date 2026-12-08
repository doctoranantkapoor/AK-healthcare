"""Where the patient lives (owner 2026-12-08): "when the people are creating account, ask them from which country, from which
place, from which state ... and their full address. It is compulsory." From the account's country the app knows:
- the patient is international (video call fee ₹2,500), without asking "India or abroad?";
- the emergency number of that country (ak_world.SOS);
- the patient's money: prices show "≈ 27 USD" next to the rupees (payment itself stays in rupees);
- the main language of that country, or of that Indian state (ak_lang suggests it).
New accounts give it on the sign-up form; existing patients are asked once (/my-place, `gate()`). Owners are never asked.
Each booking keeps the patient's place and time zone so the clinic sees "From: Kathmandu, Bagmati, Nepal" and the
patient's own time (migration 20261208120000_patient_place_languages)."""
import json
import re
import time
from datetime import datetime, timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests
from flask import request, g, redirect, make_response

import ak_app as A
import ak_home

app = A.app
esc = A.esc

# code | name | currency | main language the app offers ("en" where English is the usual language or no better one exists)
_C = """AF|Afghanistan|AFN|fa;AL|Albania|ALL|sq;DZ|Algeria|DZD|ar;AD|Andorra|EUR|es;AO|Angola|AOA|pt;AG|Antigua and Barbuda|XCD|en;
AR|Argentina|ARS|es;AM|Armenia|AMD|hy;AU|Australia|AUD|en;AT|Austria|EUR|de;AZ|Azerbaijan|AZN|az;BS|Bahamas|BSD|en;BH|Bahrain|BHD|ar;
BD|Bangladesh|BDT|bn;BB|Barbados|BBD|en;BY|Belarus|BYN|ru;BE|Belgium|EUR|nl;BZ|Belize|BZD|en;BJ|Benin|XOF|fr;BT|Bhutan|BTN|en;
BO|Bolivia|BOB|es;BA|Bosnia and Herzegovina|BAM|bs;BW|Botswana|BWP|en;BR|Brazil|BRL|pt;BN|Brunei|BND|ms;BG|Bulgaria|EUR|bg;
BF|Burkina Faso|XOF|fr;BI|Burundi|BIF|fr;CV|Cabo Verde|CVE|pt;KH|Cambodia|KHR|km;CM|Cameroon|XAF|fr;CA|Canada|CAD|en;
CF|Central African Republic|XAF|fr;TD|Chad|XAF|fr;CL|Chile|CLP|es;CN|China|CNY|zh;CO|Colombia|COP|es;KM|Comoros|KMF|fr;
CG|Congo|XAF|fr;CD|Congo (DR)|CDF|fr;CR|Costa Rica|CRC|es;CI|Côte d'Ivoire|XOF|fr;HR|Croatia|EUR|hr;CU|Cuba|CUP|es;
CY|Cyprus|EUR|el;CZ|Czechia|CZK|cs;DK|Denmark|DKK|da;DJ|Djibouti|DJF|fr;DM|Dominica|XCD|en;DO|Dominican Republic|DOP|es;
EC|Ecuador|USD|es;EG|Egypt|EGP|ar;SV|El Salvador|USD|es;GQ|Equatorial Guinea|XAF|es;ER|Eritrea|ERN|en;EE|Estonia|EUR|et;
SZ|Eswatini|SZL|en;ET|Ethiopia|ETB|am;FJ|Fiji|FJD|en;FI|Finland|EUR|fi;FR|France|EUR|fr;GA|Gabon|XAF|fr;GM|Gambia|GMD|en;
GE|Georgia|GEL|ka;DE|Germany|EUR|de;GH|Ghana|GHS|en;GR|Greece|EUR|el;GD|Grenada|XCD|en;GT|Guatemala|GTQ|es;GN|Guinea|GNF|fr;
GW|Guinea-Bissau|XOF|pt;GY|Guyana|GYD|en;HT|Haiti|HTG|fr;HN|Honduras|HNL|es;HK|Hong Kong|HKD|zh-TW;HU|Hungary|HUF|hu;
IS|Iceland|ISK|is;IN|India|INR|hi;ID|Indonesia|IDR|id;IR|Iran|IRR|fa;IQ|Iraq|IQD|ar;IE|Ireland|EUR|en;IL|Israel|ILS|he;
IT|Italy|EUR|it;JM|Jamaica|JMD|en;JP|Japan|JPY|ja;JO|Jordan|JOD|ar;KZ|Kazakhstan|KZT|kk;KE|Kenya|KES|sw;KI|Kiribati|AUD|en;
XK|Kosovo|EUR|sq;KW|Kuwait|KWD|ar;KG|Kyrgyzstan|KGS|ky;LA|Laos|LAK|lo;LV|Latvia|EUR|lv;LB|Lebanon|LBP|ar;LS|Lesotho|LSL|en;
LR|Liberia|LRD|en;LY|Libya|LYD|ar;LI|Liechtenstein|CHF|de;LT|Lithuania|EUR|lt;LU|Luxembourg|EUR|fr;MO|Macao|MOP|zh-TW;
MG|Madagascar|MGA|mg;MW|Malawi|MWK|en;MY|Malaysia|MYR|ms;MV|Maldives|MVR|en;ML|Mali|XOF|fr;MT|Malta|EUR|en;
MH|Marshall Islands|USD|en;MR|Mauritania|MRU|ar;MU|Mauritius|MUR|en;MX|Mexico|MXN|es;FM|Micronesia|USD|en;MD|Moldova|MDL|ro;
MC|Monaco|EUR|fr;MN|Mongolia|MNT|mn;ME|Montenegro|EUR|sr;MA|Morocco|MAD|ar;MZ|Mozambique|MZN|pt;MM|Myanmar|MMK|my;
NA|Namibia|NAD|en;NR|Nauru|AUD|en;NP|Nepal|NPR|ne;NL|Netherlands|EUR|nl;NZ|New Zealand|NZD|en;NI|Nicaragua|NIO|es;
NE|Niger|XOF|fr;NG|Nigeria|NGN|en;KP|North Korea|KPW|ko;MK|North Macedonia|MKD|mk;NO|Norway|NOK|no;OM|Oman|OMR|ar;
PK|Pakistan|PKR|ur;PW|Palau|USD|en;PS|Palestine|ILS|ar;PA|Panama|PAB|es;PG|Papua New Guinea|PGK|en;PY|Paraguay|PYG|es;
PE|Peru|PEN|es;PH|Philippines|PHP|fil;PL|Poland|PLN|pl;PT|Portugal|EUR|pt;PR|Puerto Rico|USD|es;QA|Qatar|QAR|ar;
RO|Romania|RON|ro;RU|Russia|RUB|ru;RW|Rwanda|RWF|rw;KN|Saint Kitts and Nevis|XCD|en;LC|Saint Lucia|XCD|en;
VC|Saint Vincent and the Grenadines|XCD|en;WS|Samoa|WST|en;SM|San Marino|EUR|it;ST|São Tomé and Príncipe|STN|pt;
SA|Saudi Arabia|SAR|ar;SN|Senegal|XOF|fr;RS|Serbia|RSD|sr;SC|Seychelles|SCR|en;SL|Sierra Leone|SLE|en;SG|Singapore|SGD|en;
SK|Slovakia|EUR|sk;SI|Slovenia|EUR|sl;SB|Solomon Islands|SBD|en;SO|Somalia|SOS|so;ZA|South Africa|ZAR|en;KR|South Korea|KRW|ko;
SS|South Sudan|SSP|en;ES|Spain|EUR|es;LK|Sri Lanka|LKR|si;SD|Sudan|SDG|ar;SR|Suriname|SRD|nl;SE|Sweden|SEK|sv;
CH|Switzerland|CHF|de;SY|Syria|SYP|ar;TW|Taiwan|TWD|zh-TW;TJ|Tajikistan|TJS|tg;TZ|Tanzania|TZS|sw;TH|Thailand|THB|th;
TL|Timor-Leste|USD|pt;TG|Togo|XOF|fr;TO|Tonga|TOP|en;TT|Trinidad and Tobago|TTD|en;TN|Tunisia|TND|ar;TR|Türkiye|TRY|tr;
TM|Turkmenistan|TMT|tk;TV|Tuvalu|AUD|en;UG|Uganda|UGX|en;UA|Ukraine|UAH|uk;AE|United Arab Emirates|AED|ar;
GB|United Kingdom|GBP|en;US|United States|USD|en;UY|Uruguay|UYU|es;UZ|Uzbekistan|UZS|uz;VU|Vanuatu|VUV|en;VA|Vatican City|EUR|it;
VE|Venezuela|VES|es;VN|Vietnam|VND|vi;YE|Yemen|YER|ar;ZM|Zambia|ZMW|en;ZW|Zimbabwe|USD|en"""
COUNTRIES = {}  # code -> (name, currency, language)
for _row in _C.replace("\n", "").split(";"):
    _k, _n, _cur, _lg = _row.split("|")
    COUNTRIES[_k] = (_n, _cur, _lg)

# India's states and union territories, with the language most people there read (Matra Bhasha). "en" where English is
# the usual shared language (several north-eastern states) or the app has no good machine translation yet (Goa).
IN_STATES = [
    ("AN", "Andaman and Nicobar Islands", "hi"), ("AP", "Andhra Pradesh", "te"), ("AR", "Arunachal Pradesh", "hi"),
    ("AS", "Assam", "as"), ("BR", "Bihar", "hi"), ("CH", "Chandigarh", "hi"), ("CT", "Chhattisgarh", "hi"),
    ("DH", "Dadra and Nagar Haveli and Daman and Diu", "gu"), ("DL", "Delhi", "hi"), ("GA", "Goa", "en"),
    ("GJ", "Gujarat", "gu"), ("HR", "Haryana", "hi"), ("HP", "Himachal Pradesh", "hi"), ("JK", "Jammu and Kashmir", "ur"),
    ("JH", "Jharkhand", "hi"), ("KA", "Karnataka", "kn"), ("KL", "Kerala", "ml"), ("LA", "Ladakh", "hi"),
    ("LD", "Lakshadweep", "ml"), ("MP", "Madhya Pradesh", "hi"), ("MH", "Maharashtra", "mr"), ("MN", "Manipur", "en"),
    ("ML", "Meghalaya", "en"), ("MZ", "Mizoram", "en"), ("NL", "Nagaland", "en"), ("OR", "Odisha", "or"),
    ("PY", "Puducherry", "ta"), ("PB", "Punjab", "pa"), ("RJ", "Rajasthan", "hi"), ("SK", "Sikkim", "ne"),
    ("TN", "Tamil Nadu", "ta"), ("TG", "Telangana", "te"), ("TR", "Tripura", "bn"), ("UP", "Uttar Pradesh", "hi"),
    ("UK", "Uttarakhand", "hi"), ("WB", "West Bengal", "bn"),
]
STATE_BY_NAME = {n: (c, lg) for c, n, lg in IN_STATES}
STATE_BY_CODE = {c: (n, lg) for c, n, lg in IN_STATES}
_CLEAN = re.compile(r"[\x00-\x1f\x7f<>]")


def clean(v, n):
    return re.sub(r"\s+", " ", _CLEAN.sub(" ", str(v or ""))).strip()[:n]


def ip_country():
    c = (request.headers.get("x-vercel-ip-country") or "").strip().upper()
    return c if c in COUNTRIES else ""


# ------------------------------------------------------------------ the account's country, kept in a cookie
COOKIE = "akcc"  # "IN-UP", "NP" ... (only shows things: prices, emergency number, language; the fee is decided from the DB)


def cc_value(p):
    c = (p or {}).get("country") or ""
    if c == "IN" and p.get("region") in STATE_BY_NAME:
        return "IN-" + STATE_BY_NAME[p["region"]][0]
    return c


def acct_cc():
    """(country, Indian state code) of the signed-in account, or ("", "")."""
    v = g.get("akcc_new") or ""
    if not v:
        try:
            v = request.cookies.get(COOKIE, "")
        except RuntimeError:
            v = ""
    m = re.fullmatch(r"([A-Z]{2})(?:-([A-Z]{2}))?", v or "")
    if not m or m.group(1) not in COUNTRIES:
        return "", ""
    return m.group(1), (m.group(2) or "")


def set_cc(resp, p):
    v = cc_value(p)
    if v:
        resp.set_cookie(COOKIE, v, max_age=60 * 60 * 24 * 365, samesite="Lax", secure=True, path="/")
    return resp


def acct_abroad():
    """True when the account says the patient lives outside India (the place loaded for this booking, else the cookie)."""
    p = g.get("place")
    if p is not None:
        return bool(p.get("country")) and p["country"] != "IN"
    c, _ = acct_cc()
    return bool(c) and c != "IN"


def where_cc():
    """The country to use for prices and the emergency number: where the visitor is, else where the account lives."""
    ip = ip_country()
    if ip and ip != "IN":
        return ip
    c, _ = acct_cc() if getattr(g, "user", None) else ("", "")
    return c or ip


# ------------------------------------------------------------------ the form part (sign-up and /my-place)
def fields(v=None):
    v = v or {}
    cc = v.get("country") or ip_country() or "IN"
    names = sorted(((c, n) for c, (n, _, _) in COUNTRIES.items() if c != "IN"), key=lambda x: x[1])
    opts = "".join(f'<option value="{c}"{" selected" if c == cc else ""}>{esc(n)}</option>' for c, n in [("IN", "India")] + names)
    reg = v.get("region") or ""
    sopts = '<option value="">Choose your state</option>' + "".join(
        f'<option{" selected" if n == reg else ""}>{esc(n)}</option>' for _, n, _ in sorted(IN_STATES, key=lambda s: s[1]))
    india = cc == "IN"
    return (
        '<fieldset class="plc"><legend>Where do you live?</legend>'
        '<p class="muted sm">So the doctor knows where you are, and the app shows your emergency number, your time and your money. '
        'Only you and the clinic see it.</p>'
        f'<label>Country<select name="country" id="plc-c" autocomplete="country" required>{opts}</select></label>'
        f'<label id="plc-si"{"" if india else " hidden"}>State<select name="region_in" autocomplete="address-level1"'
        f'{" required" if india else " disabled"}>{sopts}</select></label>'
        f'<label id="plc-so"{" hidden" if india else ""}>State, province or region<input name="region" maxlength="80" autocomplete="address-level1"'
        f' value="{esc("" if india else reg)}"{" disabled" if india else " required"}></label>'
        f'<label>City, town or village<input name="city" maxlength="80" autocomplete="address-level2" required value="{esc(v.get("city") or "")}"></label>'
        '<label>Full address<textarea name="address" rows="3" minlength="5" maxlength="300" autocomplete="street-address" required'
        f' placeholder="House number, street, area, PIN or postal code">{esc(v.get("address") or "")}</textarea></label>'
        '</fieldset>' + PLACE_JS
    )


PLACE_JS = """<script>(function(){var c=document.getElementById('plc-c');if(!c)return;
var si=document.getElementById('plc-si'),so=document.getElementById('plc-so');
function f(){var i=c.value==='IN',a=si.querySelector('select'),b=so.querySelector('input');si.hidden=!i;so.hidden=i;
a.disabled=!i;a.required=i;b.disabled=i;b.required=!i}c.addEventListener('change',f);f()})();</script>"""

A.CSS_PARTS.append("""
.plc{border:1px solid var(--line);border-radius:16px;padding:12px 14px;margin:4px 0;display:flex;flex-direction:column;gap:10px;min-width:0}
.plc legend{font-weight:800;padding:0 6px}.plc p{margin:0}
.loc{display:block;font-size:13px;font-weight:600;color:#6F5557}.fee .loc{margin-top:2px}
.pl-staff{font-size:14px;color:#4E3A3C;margin-top:6px;line-height:1.45}.pl-staff b{color:#231213}
.pl-staff details{margin-top:2px}.pl-staff summary{cursor:pointer;color:#B71C1C;font-weight:700}
""")


def read_place(f):
    """(place dict, error message) from a submitted form."""
    cc = clean(f.get("country"), 2).upper()
    if cc not in COUNTRIES:
        return None, "Please choose your country."
    reg = clean(f.get("region_in") if cc == "IN" else f.get("region"), 80)
    if cc == "IN" and reg not in STATE_BY_NAME:
        return None, "Please choose your state."
    if not reg:
        return None, "Please write your state, province or region."
    city = clean(f.get("city"), 80)
    if len(city) < 1:
        return None, "Please write your city, town or village."
    addr = clean(f.get("address"), 300)
    if len(addr) < 5:
        return None, "Please write your full address."
    return {"country": cc, "region": reg, "city": city, "address": addr}, ""


def save(place, token=None, uid=None):
    """Saves the place on the patient's own profile row (with the sign-up token when there is no session yet)."""
    me = g.get("user") or {}
    uid, token = uid or me.get("id"), token or me.get("token")
    if not uid or not token:
        return False
    try:
        r = A.http("POST", "/rest/v1/profiles", token, params={"on_conflict": "user_id"}, data=json.dumps(dict(place, user_id=uid)),
                   headers={"Prefer": "resolution=merge-duplicates,return=minimal"})
    except Exception:
        return False
    return r.ok


def my_place():
    """The signed-in patient's place from the database ({} when not given yet)."""
    if g.get("place") is None:
        try:
            rows = A.db_get("profiles", user_id=f"eq.{g.user['id']}", select="country,region,city,address,tz")
        except A.Fail:
            rows = []
        g.place = rows[0] if rows else {}
    return g.place


def place_line(p):
    if not p or not p.get("country"):
        return ""
    return ", ".join(x for x in (p.get("city"), p.get("region"), COUNTRIES[p["country"]][0]) if x)


# ------------------------------------------------------------------ existing patients: asked once
EXEMPT = ("/my-place", "/booking/", "/call", "/j/", "/api/", "/lang", "/language", "/textsize", "/lock", "/security",
          "/account/delete", "/i18n", "/cf-", "/push", "/logout", "/fake/", "/notes/", "/chat/")


def gate():
    if request.method != "GET" or request.path.startswith(EXEMPT):
        return None
    if (g.user.get("email") or "").lower() in A.OWNER_EMAILS or request.cookies.get(COOKIE):
        return None
    p = my_place()
    if p.get("country"):
        g.akcc_new = cc_value(p)  # remember it in the cookie (after_request) so the database is not asked again
        return None
    nxt = request.full_path.rstrip("?")
    return redirect("/my-place?next=" + quote(nxt, safe=""), code=303)


A.PLACE_GATE.append(gate)


@app.after_request
def place_cookie(resp):
    v = g.get("akcc_new")
    if v and request.cookies.get(COOKIE) != v:
        resp.set_cookie(COOKIE, v, max_age=60 * 60 * 24 * 365, samesite="Lax", secure=True, path="/")
    return resp


def safe_next(nxt):
    nxt = nxt or "/"
    return nxt if nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt and not nxt.startswith("/my-place") else "/"


@app.route("/my-place", methods=["GET", "POST"])
@A.authed
def my_place_page():
    nxt = safe_next(request.values.get("next"))
    err, vals = "", {}
    if request.method == "POST":
        place, err = read_place(request.form)
        if place:
            if not save(place):
                err = "Could not save. Please try again."
            else:
                g.place = place
                g.akcc_new = cc_value(place)
                return A.go(nxt, "Saved")
        vals = {k: request.form.get(k, "") for k in ("country", "city", "address")}
        vals["region"] = request.form.get("region_in" if vals["country"] == "IN" else "region", "")
    else:
        vals = my_place()
    first = not (my_place() or {}).get("country")
    bad = f'<div class="form-err" role="alert">{esc(err)}</div>' if err else ""
    body = (
        "<h2>Where do you live?</h2>"
        + ('<p class="muted">Please tell us once where you live. It is needed for every account.</p>' if first else "")
        + f'<form method="post" class="card form" action="/my-place"><input type="hidden" name="next" value="{esc(nxt)}">'
        + fields(vals) + bad + '<button class="btn">Save</button></form>'
    )
    return A.page(body, "/account", True)


A.PAGE_ICONS["/my-place"] = ak_home.I_GLOBE
A.PAGE_SUBS["/my-place"] = "Your country, state, city and address."
A.TAB_GROUPS["/account"] = tuple(A.TAB_GROUPS["/account"]) + ("my-place",)


# ------------------------------------------------------------------ money: the patient's own currency next to rupees
_RATES = {"t": 0.0, "r": {}}
RATES_SOURCE = "https://www.exchangerate-api.com"  # free daily rates (attribution asked for by the service)


def fetch_rates():
    r = requests.get("https://open.er-api.com/v6/latest/INR", timeout=4)
    d = r.json()
    return d.get("rates") if d.get("result") == "success" else None


def rates():
    if time.time() - _RATES["t"] > 6 * 3600 or not _RATES["r"]:
        try:
            got = fetch_rates()
        except Exception:
            got = None
        if got:
            _RATES.update(t=time.time(), r=got)
        else:
            _RATES["t"] = time.time() - 6 * 3600 + 600  # try again in 10 minutes
    return _RATES["r"] or {"NPR": 1.6, "BTN": 1.0}  # these two are fixed to the rupee


def local_amount(inr, cc=None):
    """"≈ 27 USD" for a patient outside India (cc = account or visitor country), else ""."""
    cc = cc if cc is not None else where_cc()
    if not cc or cc == "IN" or cc not in COUNTRIES:
        return ""
    cur = COUNTRIES[cc][1]
    rate = rates().get(cur)
    if not rate:
        return ""
    x = float(inr) * float(rate)
    if x >= 1000:
        s = f"{round(x, -1):,.0f}"
    elif x >= 20:
        s = f"{round(x):,.0f}"
    else:
        s = f"{x:.1f}"
    return f"≈ {s} {cur}"


def price(inr, cc=None):
    """Rupees, and under them the amount in the patient's money."""
    loc = local_amount(inr, cc)
    return A.rupees(inr) + (f'<span class="loc">{loc}</span>' if loc else "")


def money_note(cc=None):
    cc = cc if cc is not None else where_cc()
    if not cc or cc == "IN" or not local_amount(100, cc):
        return ""
    return ('<p class="muted sm">≈ amounts are in your money, from today\'s rate. You pay in Indian rupees; your bank changes '
            f'it into your money and its rate can be a little different. <a class="link" href="{RATES_SOURCE}" rel="noopener">'
            'Rates By Exchange Rate API</a></p>')


# ------------------------------------------------------------------ what the clinic sees on a booking
def booking_fields(place, tz_name):
    """Columns copied into a new booking: where the patient lives and their time zone."""
    return {"patient_country": place.get("country") or None, "patient_place": place_line(place)[:200] or None,
            "patient_address": (place.get("address") or "")[:300] or None, "patient_tz": tz_name or None}


def tz_time(iso, tz_name):
    try:
        d = A.parse_ts(iso).astimezone(ZoneInfo(tz_name))
    except Exception:
        return ""
    return d.strftime("%a %d %b, %I:%M %p").replace(" 0", " ")


def staff_line(b):
    """"From: …", the patient's own time and the address (folded) on the clinic's booking card."""
    out = []
    if b.get("patient_place"):
        out.append(f'<div><span>From:</span> <b>{esc(b["patient_place"])}</b></div>')
    if b.get("patient_tz"):
        t = tz_time(b["starts_at"], b["patient_tz"])
        if t:
            city = b["patient_tz"].split("/")[-1].replace("_", " ")
            out.append(f'<div><span>Patient\'s time</span> ({esc(city)}): <b>{t}</b></div>')
    if b.get("patient_address"):
        out.append(f'<details><summary>Address</summary>{esc(b["patient_address"])}</details>')
    return f'<div class="pl-staff">{"".join(out)}</div>' if out else ""


WORDS = {
    "Where do you live?": "आप कहाँ रहते हैं?",
    "So the doctor knows where you are, and the app shows your emergency number, your time and your money. Only you and the clinic see it.":
        "ताकि डॉक्टर को पता रहे कि आप कहाँ हैं, और ऐप आपका इमरजेंसी नंबर, आपका समय और आपकी करेंसी दिखाए। इसे सिर्फ़ आप और क्लिनिक देखते हैं।",
    "Country": "देश",
    "State": "राज्य",
    "Choose your state": "अपना राज्य चुनें",
    "State, province or region": "राज्य, प्रांत या क्षेत्र",
    "City, town or village": "शहर, कस्बा या गाँव",
    "Full address": "पूरा पता",
    "House number, street, area, PIN or postal code": "मकान नंबर, गली, इलाका, पिन या पोस्टल कोड",
    "Please choose your country.": "कृपया अपना देश चुनें।",
    "Please choose your state.": "कृपया अपना राज्य चुनें।",
    "Please write your state, province or region.": "कृपया अपना राज्य, प्रांत या क्षेत्र लिखें।",
    "Please write your city, town or village.": "कृपया अपना शहर, कस्बा या गाँव लिखें।",
    "Please write your full address.": "कृपया अपना पूरा पता लिखें।",
    "Could not save. Please try again.": "सेव नहीं हो सका। कृपया फिर से कोशिश करें।",
    "Please tell us once where you live. It is needed for every account.": "कृपया एक बार बताएँ कि आप कहाँ रहते हैं। यह हर अकाउंट के लिए ज़रूरी है।",
    "Your country, state, city and address.": "आपका देश, राज्य, शहर और पता।",
    "Saved": "सेव हो गया",
    "Save": "सेव करें",
    "From:": "कहाँ से:",
    "Patient's time": "मरीज़ का समय",
    "Address": "पता",
    "Where I live": "मैं कहाँ रहता/रहती हूँ",
    "≈ amounts are in your money, from today's rate. You pay in Indian rupees; your bank changes it into your money and its rate can be a little different.":
        "≈ वाली रकम आपकी करेंसी में है, आज के रेट से। आप भारतीय रुपये में पैसे देते हैं; आपका बैंक उसे आपकी करेंसी में बदलता है और उसका रेट थोड़ा अलग हो सकता है।",
    "Rates By Exchange Rate API": "रेट: Exchange Rate API",
    "Please tell us where you live first.": "कृपया पहले बताएँ कि आप कहाँ रहते हैं।",
}
ak_home.HI = json.dumps({**json.loads(ak_home.HI), **{ak_home._hash(en): hi for en, hi in WORDS.items()}},
                        ensure_ascii=False, separators=(",", ":"))
