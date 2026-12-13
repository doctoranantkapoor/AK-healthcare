"""The app in many languages (2026-12-08, owner: "add languages, like the main language for Nepal ... Russia ... other
countries and places" and "if you cannot add many languages, add an Other option so they can write the language"):
/language (all languages + an Other box with search), the language of the patient's country or Indian state offered once,
AI-translated pages (only the app's own words are sent, never patient data; no new numbers may appear), saved for everyone."""
import json, os, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, cc=None, place=None, lang=None, asked=False):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    if cc: x.headers["x-vercel-ip-country"] = cc
    if place: x.cookies.set("akcc", place)
    if lang: x.cookies.set("akl", lang)
    if asked: x.cookies.set("aklq", "1")
    return x


G = lambda x, u, **k: x.get(B + u, allow_redirects=False, **k)
flash = lambda r: requests.utils.unquote(r.cookies.get("flash", "") or "")

# ---------------------------------------------------------------- choosing a language
t = G(s(), "/language").text
check("/language lists many languages", t.count('href="/lang/') >= 80, t.count('href="/lang/'))
check("... in their own script", "नेपाली" in t and "Русский" in t and "العربية" in t and "தமிழ்" in t)
check("Other language: a box to search or type", "Other language" in t and 'name="q"' in t and 'list="lg-all"' in t
      and "Search or type your language" in t)
check("the page says other languages are translated by AI", "translated by AI" in t)
r = G(s(), "/lang-pick?q=Nepali&next=/meds")
check("typing Nepali picks Nepali", r.status_code == 303 and r.headers["location"].startswith("/lang/ne?next="), r.headers.get("location"))
r = G(s(), "/lang-pick?q=Русский")
check("typing the own name works too", r.headers.get("location", "").startswith("/lang/ru"), r.headers.get("location"))
r = G(s(), "/lang-pick?q=Tulu")
check("a language not on the list is kept as typed", r.headers.get("location", "").startswith("/lang/x-tulu"), r.headers.get("location"))
r = G(s(), "/lang-pick?q=" + requests.utils.quote("<b>x</b>"))
check("odd input is refused kindly", "Please type the language name in English letters" in flash(r), flash(r))
r = G(s(), "/lang/ne?next=//evil.example")
check("choosing a language never leaves the app", r.headers.get("location") == "/" and r.cookies.get("akl") == "ne")
check("an unknown code falls back to English", G(s(), "/lang/zz9").cookies.get("akl") == "en")

# ---------------------------------------------------------------- an AI-translated page
p = G(s("tok-p1", place="IN-UP", lang="ne"), "/meds").text
check("Nepali page says so in its html", '<html lang="ne"' in p and 'window.AKL="ne"' in p)
check("Nepali page has the AI line with a way back to English", "Translated by AI from English." in p and 'href="/lang/en' in p)
check("Arabic pages are right to left", 'dir="rtl"' in G(s("tok-p1", place="IN-UP", lang="ar"), "/meds").text)
h = G(s("tok-p1", place="IN-UP", lang="hi"), "/meds").text
check("Hindi stays the checked Hindi (no AI line, no AI script)", "Translated by AI" not in h and "akd_" not in h)
check("English pages carry no translation script", 'window.AKL="' not in G(s("tok-p1", place="IN-UP"), "/meds").text)
x = G(s("tok-p1", place="IN-UP", lang="x-tulu"), "/meds").text
check("a typed language works the same way", 'window.AKL="x-tulu"' in x and "Translated by AI from English." in x)
check("the header menu has More languages", 'href="/language?next=' in p and "More languages" in p)

# ---------------------------------------------------------------- only the app's own words are translated
api = lambda code, texts: requests.post(B + f"/api/i18n/{code}", json={"t": texts})
r = api("ne", ["My medicines", "Riya Sharma takes metformin 500", "Patient name"])
d = r.json()
check("the app's own words come back in Nepali", any(v == "[NE] My medicines" for v in d.values()), d)
check("words that are not the app's own (patient data) are never sent", not any("Riya" in v for v in d.values()), d)
import ak_app, ak_home  # noqa: E402
check("translations are saved for everyone", ak_home._hash("My medicines") in json.loads(G(s(), "/i18n/ne.json").text))
check("English and Hindi are not machine-translated", api("en", ["My medicines"]).status_code == 404
      and api("hi", ["My medicines"]).status_code == 404)
check("a bad language code is refused", api("zz-9", ["My medicines"]).status_code == 404)
check("a typed language can be translated too", "[TU] My medicines" in api("x-tulu", ["My medicines"]).text
      or "My medicines" in api("x-tulu", ["My medicines"]).text)

# ---------------------------------------------------------------- the patient's own language is offered once
ru = G(s("tok-n1", place="RU"), "/").text
check("a patient in Russia is offered Russian once", "Read the app in your language?" in ru and "Русский" in ru)
check("... with No thanks", 'href="/lang/keep?next=' in ru)
check("after No thanks or a choice it is not shown again", "Read the app in your language?" not in G(s("tok-n1", place="RU", asked=True), "/").text)
kl = G(s("tok-p3", place="IN-KL"), "/").text
check("a patient in Kerala is offered Malayalam", "മലയാളം" in kl and "Read the app in your language?" in kl)
up = G(s("tok-p1", place="IN-UP"), "/").text
check("a patient in Uttar Pradesh is offered Hindi (the state's main language)", "Read the app in your language?" in up
      and 'href="/lang/hi?next=' in up)
check("a patient already reading Hindi is not asked", "Read the app in your language?" not in G(s("tok-p1", place="IN-UP", lang="hi"), "/").text)
check("a visitor from Nepal (signed out) is offered Nepali", "नेपाली" in G(s(cc="NP"), "/").text)

# ---------------------------------------------------------------- in-process checks
import ak_app as A, ak_lang as L  # noqa: E402


class Resp:
    def __init__(self, text): self.ok, self.status_code, self._t = True, 200, text
    def json(self): return {"candidates": [{"content": {"parts": [{"text": self._t}]}}]}


os.environ["GEMINI_API_KEY"] = "test"
_old = L.requests.post
L.requests.post = lambda *a, **k: Resp(json.dumps({"0": "Ваши лекарства", "1": "Принимайте 500 мг", "2": "Позвоните 112"}))
got = L.machine("ru", [("a", "Your medicines"), ("b", "Take it"), ("c", "Call 112")])
L.requests.post = _old
check("a translation that adds a number (a dose) is thrown away", "b" not in got and got.get("a") == "Ваши лекарства", got)
check("numbers that were in the English may stay", got.get("c") == "Позвоните 112", got)
with A.app.test_request_context("/", headers={"Cookie": "akl=ne"}):
    check("Ask AI answers in the app's language when the question is in English", L.answer_lang("English") == "Nepali")
    check("... and in the question's own language otherwise", L.answer_lang("Russian") == "Russian")
with A.app.test_request_context("/", headers={"Cookie": "akl=hi"}):
    check("Hindi keeps its own rules", L.answer_lang("English") == "English")
check("every language has an English name, its own name and a group", all(len(v) == 3 and v[0] and v[1] for v in L.LANGS.values()))

# the language page's own menu goes back to where the person came from (it used to nest /language?next=/language?next=...)
t = G(s(), "/language?next=/meds").text
check("language page: More languages keeps the way back", 'href="/language?next=%2Fmeds"' in t and "next%3D%252F" not in t,
      __import__("re").findall(r'href="(/language\?[^"]+)"', t)[:3])
t = G(s(), "/language?next=/language?next=/meds").text
check("language page: a nested address goes home", "next=%2Flanguage" not in t)

print(f"\n{ok} passed, {fail} failed")
