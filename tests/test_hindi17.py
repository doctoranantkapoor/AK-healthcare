"""Hindi on every screen (improvement run 2026-12-30 10:43 AM, detail audit 17; ak_hindi.py). Run with NEWF=1."""
import json, os, subprocess, sys, requests
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:500])


def s(tok=None, hi=False):
    x = requests.Session(); x.cookies.set("aklq", "1")
    if tok: x.cookies.set("who", tok); x.cookies.set("at", "x")
    if hi: x.cookies.set("akl", "hi")
    return x


import ak_app as A, ak_home as H, ak_hindi as HD, ak_chkhist as CH  # ak_app first: it loads the others
dct = json.loads(A.hi_json())
served = requests.get(B + "/i18n/hi.json").json()

# ---------------------------------------------------------------- the dictionary
miss = [en for en, _ in HD.HI_PAIRS if H._hash(en) not in dct]
check("every line found by the scan has Hindi", not miss, miss)
check("the phone gets the same Hindi", all(served.get(H._hash(en)) == dct[H._hash(en)] for en, _ in HD.HI_PAIRS))
check("Hindi says अकाउंट, never खाता", not [v for en, v in HD.HI_PAIRS if "खाता" in dct[H._hash(en)]])
check("the brand in Hindi: 'एके हेल्थकेयर शेयर करें'", dct.get(H._hash("Share AK Healthcare")) == "एके हेल्थकेयर शेयर करें")
import ak_place as PL
check("state names keep no Hindi (the form sends the shown name)", not [n for _, n, _ in PL.IN_STATES if H._hash(n) in dct])
check("the out-of-date Delivery line is left for the owner (no Hindi)",
      H._hash("Your booking is confirmed as soon as your online payment goes through, and you can see it in the app straight away.") not in dct)
check("booking pages untouched: the X-ray body part hint has no new Hindi",
      H._hash("For example: chest, knee, tummy") not in json.loads(H.HI) or "For example: chest, knee, tummy" not in [e for e, _ in HD.HI_PAIRS])

# ---------------------------------------------------------------- the pages' own words are whole text nodes
rp = s("tok-p1").get(B + "/reports/1").text
check("report page: 'Patient:' and 'Doctor:' in their own span", "<span>Patient:</span>" in rp
      and "' · <span>Doctor:</span> {esc(r[\"doctor\"])}'" in open(os.path.join(ROOT, "ak_app.py")).read())
lbl = rp.split('<div class="lbl">', 1)[-1].split("</div>", 1)[0]
check("report page: the date reads 'Fri 20 Nov 2026', not 2026-11-20", "2026-11-20" not in lbl and "<span>Fri 20 Nov 2026</span>" in lbl, lbl)
mv = s("tok-p1").get(B + "/move").text
check("walking page: day names in their own span (सोम …)", any(f"<span>{d}</span>" in mv for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")))
import ak_well as W
from datetime import date, timedelta
td = date(2026, 12, 30)
check("sleep and walking day labels: Today, Yesterday, <span>Mon</span> 28", W.day_label(td, td) == "Today"
      and W.day_label(td - timedelta(days=1), td) == "Yesterday" and W.day_label(td - timedelta(days=2), td) == "<span>Mon</span> 28")
ab = s().get(B + "/abroad").text
check("abroad table: each country carries its code", 'data-cc="NP">Nepal' in ab and 'data-cc="AE">United Arab Emirates' in ab)

# ---------------------------------------------------------------- the share message goes out in Hindi
en = s("tok-p1").get(B + "/share").text
hi = s("tok-p1", hi=True).get(B + "/share").text
check("share message in English", "I use AK Healthcare for my readings" in en and "wa.me/?text=I%20use" in en)
check("share message in Hindi (WhatsApp text too)", "एके हेल्थकेयर ऐप देखें" in hi and "I use AK Healthcare" not in hi
      and "wa.me/?text=%E0%A4" in hi, hi[:300])
check("share: 'Link copied.' in Hindi", json.dumps("लिंक कॉपी हो गया।") in hi and "Link copied." in en)

# ---------------------------------------------------------------- a saved health check shared in Hindi
row = {"created_at": "2026-12-30T05:00:00+00:00", "for_who": "Me", "age": 34, "sex": "Female", "symptom": "बुखार और सिर दर्द",
       "how_long": "1 to 3 days", "how_bad": "moderate", "other_symptoms": "", "conditions": "", "urgency": "Not urgent",
       "result": "**Rest** and drink water."}
with A.app.test_request_context("/"):
    te = CH.share_text(row, hi=False)
    th = CH.share_text(row, hi=True)
check("health-check Share in English as before", te.startswith("Health check · AK Healthcare") and "For how long: 1 to 3 days" in te
      and "In an emergency call 108." in te, te)
check("health-check Share in Hindi", th.startswith("हेल्थ चेक · एके हेल्थकेयर") and "किसके लिए: मैं" in th and "लिंग: महिला" in th
      and "कब से: 1 से 3 दिन" in th and "इमरजेंसी में 108 पर कॉल करें।" in th and "Made by AI" not in th, th)
check("health-check Share keeps what was typed and the result as saved", "बुखार और सिर दर्द" in th and "Rest and drink water." in th)
with A.app.test_request_context("/", headers={"Cookie": "akl=hi"}):
    check("health-check Share follows the app's language", CH.share_text(row).startswith("हेल्थ चेक"))

# ---------------------------------------------------------------- in Chromium: nothing English left
pages = [["/refunds", None], ["/delivery", None], ["/privacy", None], ["/reports/1", "tok-p1"], ["/chat", "tok-p2"], ["/move", "tok-p1"],
         ["/sleep", "tok-p1"], ["/share", "tok-p1"], ["/meds/alarm?test=1", "tok-p1"], ["/vaccines", "tok-p1"], ["/buddies", "tok-p1"],
         ["/food", "tok-p1"], ["/insurance", "tok-p1"], ["/water", "tok-p1"], ["/abroad", None], ["/my-place?next=/account", "tok-p2"],
         ["/", "tok-p1"], ["/helper", "tok-p1"], ["/meds", "tok-p1"]]
r = subprocess.run(["node", os.path.join(HERE, "hindi17_pw.js")], capture_output=True, text=True, timeout=400,
                   env=dict(os.environ, HI_PAGES=json.dumps(pages)), cwd=HERE)
res = dict(json.loads(ln) for ln in r.stdout.splitlines() if ln.startswith("["))
check("browser scan ran on every page", len(res) == len(pages) and r.returncode == 0, (len(res), r.stderr[-400:]))
OK_LEFT = {"/delivery": {"Confirmation", "Your booking is confirmed as soon as your online payment goes through, and you can see it "},
           "/my-place?next=/account@tok-p2": {"Test road 2, Lakhimpur", "Main road, near the market"}}  # the address the patient typed
bad = {p: [x for x in v["text"] if x not in OK_LEFT.get(p, set())] for p, v in res.items()}
bad = {p: v for p, v in bad.items() if v}
check("no English text left on the scanned pages (names and brands aside)", not bad, bad)
battr = {p: v["attr"] for p, v in res.items() if v["attr"]}
check("typing hints and screen-reader labels in Hindi", not battr, battr)
titles = {p: v["title"] for p, v in res.items()}
check("tab names in Hindi (मेरी दवाएँ · एके हेल्थकेयर)", titles.get("/meds@tok-p1") == "मेरी दवाएँ · एके हेल्थकेयर"
      and titles.get("/refunds") == "रिफ़ंड और रद्द करने की नीति · एके हेल्थकेयर" and titles.get("/share@tok-p1", "").startswith("एके हेल्थकेयर"), titles)
check("no tab name left in English", not [t for t in titles.values() if not any("\u0900" <= ch <= "\u097f" for ch in t)], titles)
cs = res.get("/my-place?next=/account@tok-p2", {}).get("countries", [])
check("country list in Hindi: भारत, नेपाल, रूस", "IN=भारत" in cs and "NP=नेपाल" in cs and "RU=रूस" in cs, cs)
check("emergency-number table: country names in Hindi", "NP=नेपाल" in res.get("/abroad", {}).get("cc", []), res.get("/abroad"))

# English pages stay English (nothing swapped without Hindi on)
js = """const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const c = await b.newContext();
await c.addCookies([{ name: 'who', value: 'tok-p2', url: '%s' }, { name: 'at', value: 'x', url: '%s' }, { name: 'aklq', value: '1', url: '%s' }]);
const p = await c.newPage(); await p.goto('%s/my-place?next=/account', { waitUntil: 'networkidle' }); await p.waitForTimeout(500);
const o = await p.$eval('select[name=country]', s => [...s.options].filter(o => o.value === 'NP')[0].textContent);
console.log(o + '|' + document_title()); await b.close(); })();
function document_title() { return ''; }""" % (B, B, B, B)
r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=120, cwd=HERE)
check("English: country names stay English (Nepal)", r.stdout.strip().startswith("Nepal|"), (r.stdout, r.stderr[-300:]))

# saving the place in Hindi still works (the state list stays English, the country list sends its code)
js = """const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const c = await b.newContext({ locale: 'hi-IN' });
await c.addCookies([{ name: 'who', value: 'tok-p2', url: '%s' }, { name: 'at', value: 'x', url: '%s' }, { name: 'aklq', value: '1', url: '%s' }, { name: 'akl', value: 'hi', url: '%s' }]);
const p = await c.newPage(); await p.goto('%s/my-place?next=/account', { waitUntil: 'networkidle' }); await p.waitForTimeout(600);
await p.selectOption('select[name=country]', 'IN'); await p.selectOption('select[name=region_in]', 'Uttar Pradesh');
await p.fill('input[name=city]', 'Lakhimpur'); await p.fill('[name=address]', 'Main road, near the market');
await Promise.all([p.waitForNavigation({ waitUntil: 'networkidle' }), p.click('form button.btn')]);
console.log(p.url()); await b.close(); })();""" % (B, B, B, B, B)
r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=120, cwd=HERE)
check("Hindi: Where I live still saves (country and state)", r.stdout.strip().endswith("/account"), (r.stdout, r.stderr[-300:]))

print(f"test_hindi17.py: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
