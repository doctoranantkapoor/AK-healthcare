"""After-care sheets (2026-12-08): the doctor ticks up to 4 sheets in the visit-notes writer; the patient sees them under
the notes (and in print); everyone can read them at /aftercare. No medicine names; Hindi for every sentence."""
import os, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hih import h
from himiss2_base import P
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


anon, p1, p2, anil, sid = s(), s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-o2")
G = lambda x, u: x.get(B + u, allow_redirects=False)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]
TITLES = {"extraction": "After a tooth is taken out", "rct": "After root canal treatment", "filling": "After a filling",
          "scaling": "After teeth cleaning", "denture": "With new dentures", "wound": "Care of a wound with stitches"}

# ---------------------------------------------------------------- public pages
r = G(anon, "/aftercare")
check("/aftercare opens without signing in", r.status_code == 200, r.status_code)
check("it lists all six sheets", all(t in r.text for t in TITLES.values()), [t for t in TITLES.values() if t not in r.text])
check("grouped as Teeth and Wounds", ">Teeth<" in r.text and ">Wounds<" in r.text)
for k, t in TITLES.items():
    r = G(anon, f"/aftercare/{k}")
    check(f"/aftercare/{k} opens", r.status_code == 200 and t in r.text and "What to do" in r.text
          and "Call the clinic or come back if" in r.text and "112" in r.text, r.status_code)
check("extraction sheet has the real steps", "Bite firmly on the cotton pad" in G(anon, "/aftercare/extraction").text)
check("unknown sheet is 404", G(anon, "/aftercare/nope").status_code == 404)
check("dental sheets book Dr. Siddharth, wound books Dr. Anil",
      "service=sid" in G(anon, "/aftercare/rct").text and "service=anil" in G(anon, "/aftercare/wound").text)
check("/doctor hub has the After-care row", 'href="/aftercare"' in G(p1, "/doctor").text)

# ---------------------------------------------------------------- the writer
w = G(sid, "/notes/5/write").text
check("Dr. Siddharth's writer has the after-care boxes", "After-care steps for the patient" in w and w.count('name="care"') == 6)
check("dental sheets come first for Dr. Siddharth", w.find('value="extraction"') < w.find('value="wound"'))
w = G(anil, "/notes/1/write").text
check("the wound sheet comes first for Dr. Anil", 0 < w.find('value="wound"') < w.find('value="extraction"'))
check("the writer stops at 4 ticks (script)", "n>=4" in w)

before = len(pushes())
r = sid.post(B + "/notes/5/write", data={"diagnosis": "Decayed lower molar, removed",
                                         "care": ["extraction", "bogus", "extraction", "rct", "filling", "scaling", "denture"]},
             allow_redirects=False)
check("doctor saves notes with sheets", r.status_code in (302, 303) and r.headers.get("Location", "").endswith("/notes/5"), r.status_code)
v = G(p1, "/notes/5").text
check("patient sees the first 4 valid sheets", all(TITLES[k] in v for k in ("extraction", "rct", "filling", "scaling")))
check("the 5th sheet and the made-up key are dropped", TITLES["denture"] not in v and "bogus" not in v)
check("each sheet is shown once", v.count(TITLES["extraction"]) == 1, v.count(TITLES["extraction"]))
check("heading and safety line", "Care at home from your doctor" in v and "follow your doctor" in v)
pu = [x for x in pushes()[before:] if x.get("t") == "notes"]
check("push says after-care steps are ready", pu and "after-care steps" in pu[-1]["body"].lower(), pu)
check("booking page counts the sheets", "4 <span>after-care sheets</span>" in G(p1, "/booking/5").text)
w = G(sid, "/notes/5/write").text
check("the writer remembers the ticks", w.count(" checked>") >= 4 or w.count("checked") >= 4)

r = p1.post(B + "/notes/5/write", data={"diagnosis": "x", "care": ["wound"]}, allow_redirects=False)
check("a patient cannot write notes or sheets", r.status_code in (302, 303) and TITLES["wound"] not in G(p1, "/notes/5").text)
check("another patient cannot open these notes", TITLES["extraction"] not in G(p2, "/notes/5").text)

sid.post(B + "/notes/5/write", data={"diagnosis": "Decayed lower molar, removed"}, allow_redirects=False)
v = G(p1, "/notes/5").text
check("unticking all removes the sheets", TITLES["extraction"] not in v and "Care at home from your doctor" not in v)
r = sid.post(B + "/notes/5/write", data={"care": ["wound"]}, allow_redirects=False)
check("sheets alone are enough to save", r.status_code in (302, 303) and TITLES["wound"] in G(p1, "/notes/5").text)

# ---------------------------------------------------------------- reports before the visit (2026-12-08)
h6 = G(p1, "/booking/6").text
check("pre-visit card says how many reports the doctors can see", "<b>1</b> <span>report is shared with the clinic's doctors.</span>" in h6)
check("pre-visit card links to add a report", 'href="/reports">Add a report</a>' in h6)
w = G(anil, "/notes/6/write").text
check("doctor's writer lists the reports the patient shared", "Reports the patient shared" in w and "Full blood count" in w and 'href="/reports/1"' in w)
check("a report the patient did not share stays hidden", "Private scan" not in w)

# ---------------------------------------------------------------- no-blame and Hindi
import ak_care, ak_ai  # noqa: E402
txt = [en for en, _ in ak_care.HI_SHEETS]
check("no sentence names a medicine (no-blame filter leaves them alone)",
      all(ak_ai.safe_text(t) == t for t in txt), [t for t in txt if ak_ai.safe_text(t) != t])
d = requests.get(B + "/i18n/hi.json").json()
import ak_hisimple  # noqa: E402  the very simple Hindi lines (2026-12-13) replace the older ones on purpose
SIMPLE = dict(ak_hisimple.PAIRS)
check("every sheet sentence has its Hindi", all(d.get(h(en)) == SIMPLE.get(en, hi) for en, hi in ak_care.HI_SHEETS),
      [en for en, hi in ak_care.HI_SHEETS if d.get(h(en)) != SIMPLE.get(en, hi)])
for x in (p1, sid, anil): x.get(B + "/lang/hi")
miss = set()
for x, u in [(p1, "/aftercare")] + [(p1, f"/aftercare/{k}") for k in TITLES] + [(p1, "/notes/5"), (sid, "/notes/5/write"), (p1, "/doctor"), (p1, "/booking/6"), (anil, "/notes/6/write")]:
    pp = P(); pp.feed(G(x, u).text)
    miss |= {t for t in pp.out if h(t) not in d and not t.endswith("· AK Healthcare")
             and ("after-care" in t.lower() or "report" in t.lower() or any(t == en for en, _ in ak_care.HI_SHEETS))}
check("no English left on the new parts in Hindi", not miss, miss)
for x in (p1, sid, anil): x.get(B + "/lang/en")

print(f"{ok} passed, {fail} failed")
