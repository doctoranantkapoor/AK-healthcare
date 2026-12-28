"""Owner 2026-12-28 10:19 PM: his eye papers stayed on "Reading your paper…" and never reached the pad, and Ask AI said
"several eye drops" without naming them. Found: the paper reader gave up after 60 s while the strong model was still
writing every number of an eye-field printout, and the next models were refused at once (many papers read at the same
time). Fixed: shorter answers for printouts, more time, a second try when the AI is busy, cut-off answers still used, a
server log line for each failed try, one reading per paper at a time, a Try again button; and in Ask AI the medicines
written on the patient's own paper are read out ("Written on the paper: …"), never new ones."""
import io, json, os, re, sys, contextlib, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app as A
import ak_ai
import ak_papers as PP
B = "http://localhost:5056"; ok = fail = 0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


# 1. cut-off answers are still used
L = ak_ai.loads_loose
full = '{"medical": true, "kind": "scan", "about": "Eye field test", "lines": [{"text": "MD -9.0 dB"}, {"text": "PSD 3.3 dB"}]}'
check("a whole JSON answer is read", L(full) == json.loads(full))
check("an answer cut off inside the last line keeps the lines before it", L(full[:-15]) == {"medical": True, "kind": "scan", "about": "Eye field test", "lines": [{"text": "MD -9.0 dB"}]}, L(full[:-15]))
check("a fenced answer is read", L("```json\n" + full + "\n```") == json.loads(full))
check("text with no JSON gives nothing", L("Sorry, I cannot read this.") is None)
check("quotes inside a value are kept", L('{"a": "1 \\"drop\\"", "b": [1, 2') == {"a": '1 "drop"', "b": [1, 2]})

# 2. the AI call: a busy reply is tried again, a cut-off answer is used, and each failed try is written to the server log
class R:
    def __init__(self, code, js): self.status_code, self._js, self.ok = code, js, 200 <= code < 300
    def json(self): return self._js

calls = []
def fake(url, **kw):
    calls.append(url.split("/models/")[1].split(":")[0])
    if len(calls) == 1:
        return R(429, {"error": {"message": "Resource has been exhausted (e.g. check quota)."}})
    return R(200, {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": full[:-15]}]}}]})

import requests as _rq, time as _t
real_post, real_sleep = _rq.post, _t.sleep
_rq.post, _t.sleep = fake, (lambda s: None)
os.environ.setdefault("GEMINI_API_KEY", "test-key")
buf = io.StringIO()
try:
    with A.app.test_request_context("/"), contextlib.redirect_stdout(buf):
        x, err = ak_ai.gemini_parts("PAPER CHECK test", [{"text": "Read this paper."}], json_mode=True, models=("gemini-2.5-pro", "gemini-2.5-flash"), log="paper")
finally:
    _rq.post, _t.sleep = real_post, real_sleep
check("busy (429) is tried again on the same model, then the answer is used", calls == ["gemini-2.5-pro", "gemini-2.5-pro"] and not err and x and x.get("about") == "Eye field test", (calls, err, x))
check("the server log says the AI was busy (no patient data)", "[ai paper] gemini-2.5-pro: busy 429" in buf.getvalue(), buf.getvalue())

calls.clear()
def fake2(url, **kw):
    calls.append(url.split("/models/")[1].split(":")[0])
    if "pro" in url:
        raise _rq.exceptions.ReadTimeout("slow")
    return R(400, {"error": {"message": "Bad thinking budget"}})
_rq.post = fake2; buf = io.StringIO()
try:
    with A.app.test_request_context("/"), contextlib.redirect_stdout(buf):
        x, err = ak_ai.gemini_parts("PAPER CHECK test", [{"text": "x"}], json_mode=True, models=("gemini-2.5-pro", "gemini-2.5-flash"), log="paper")
finally:
    _rq.post = real_post
check("a slow model and a refusing model: an error, and both are in the log", x is None and err and "no reply (ReadTimeout)" in buf.getvalue() and "error 400 Bad thinking budget" in buf.getvalue(), (err, buf.getvalue()))

# 3. the paper reader: more time, shorter answers for printouts, eye drops' eye
src = open(os.path.join(ROOT, "ak_papers.py")).read()
check("the reader waits up to 95 s for the strong model and 100 s in all", "wait=100, each=95" in src and 'log="paper"' in src)
check("printouts with charts are read as their summary, not every number", "never every number of a chart" in PP.SYSTEM and "at most 25 short lines" in PP.SYSTEM)
check("eye drops: which eye and how many drops", "which eye or ear" in PP.SYSTEM and "QID" in PP.SYSTEM)
check("one reading per paper at a time, two papers at once at most", "READING" in src and "BoundedSemaphore(2)" in src and '"busy": True' in src)
check("the page waits when the same paper is read on another page, and has Try again", "j.busy" in PP.READ_JS and "Try again now" in PP.READ_JS)
check("papers tried before this fix are tried again now (new next-day key)", "akold2-" in src and "'akold-'" not in src)
vj = json.load(open(os.path.join(ROOT, "vercel.json")))
check("the server may run a reading for up to 300 s", vj.get("functions", {}).get("app.py", {}).get("maxDuration") == 300, vj)


def s(w):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aklq", "1"); return x


p1 = s("tok-p1")
JPG = lambda tag, n=0: b"\xff\xd8\xff\xe0" + b"\x00" * 40 + f"PAPER:{tag}".encode() + b"#%d" % n + b"\xff\xd9"
r = p1.post(B + "/reports/add", data={"patient_name": "Test Patient", "title": "", "kind": "xray", "report_date": A.today()},
            files={"file": ("p.jpg", JPG("anil", 77), "image/jpeg")}, allow_redirects=False)
rid = int(re.search(r"/reports/(\d+)", r.headers.get("Location", "")).group(1)) if r.status_code in (302, 303) else 0
j = p1.post(B + f"/api/reports/{rid}/read").json()
check("a new paper is still read and typed onto its pad", j.get("ok") and j.get("go") == f"/reports/{rid}", j)
j2 = p1.post(B + f"/api/reports/{rid}/read").json()
check("asking again for a paper already read just shows it", j2.get("ok") and j2.get("go") == f"/reports/{rid}", j2)

# 4. Ask AI reads out the medicines written on the patient's own paper
r = p1.post(B + "/helper", data={"q": "EYEDROPS what is written here?", "data": "on"}, files={"file": ("e.jpg", JPG("other", 31), "image/jpeg")})
body = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))
check("the AI is told it may read out the paper's medicines (PAPER RULE)", "PAPERRULE" in body)  # the fake AI adds this word when it got the rule
check("Ask AI names the eye drops written on the paper", "Timolol 0.5% eye drops, 1 drop twice a day in both eyes" in body, body[:900])
check("... and the capsule written on the paper", "Cap Vitamin A 1 a day for 30 days" in body)
check("a medicine that is NOT on the paper is still removed", "Crocin" not in body and "Only your doctor can say which medicine is right for you." in body)
r = p1.post(B + "/helper", data={"q": "EYEDROPS what should I take?", "data": "on"})
body = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", r.text))
check("without a paper, no medicine names get through (no-blame rule unchanged)", "Timolol" not in body and "Crocin" not in body, body[:600])
check("without a paper, the AI is not given the PAPER RULE", "PAPERRULE" not in body)
check("safe_text: a 'Written on the paper' line passes only for a paper", "Timolol" in ak_ai.safe_text("Written on the paper: Timolol 0.5% eye drops, 1 drop twice a day.", rx=True)
      and "Timolol" not in ak_ai.safe_text("Written on the paper: Timolol 0.5% eye drops, 1 drop twice a day.", rx=False))

import ak_home as HM
H = json.loads(A.hi_json())
miss = [e for e in ("Try again now", "The app types it out, names it and dates it as written, and adds its medicines to your reminders. This can take up to two minutes.") if HM._hash(e) not in H]
check("Hindi: the new lines have Hindi", not miss, miss)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
