"""/call-test: camera, microphone, sound and internet before a video call (improvement run 2026-12-21 10:43 AM; idea
from the NHS Near Me test call, which checks camera, microphone, speakers and connection and says what to do when one
fails). One tap checks the camera, microphone and internet; "Play a sound" + "Did you hear it?" checks the speaker.
Each check ends green / amber / red with plain steps to fix it. Nothing is recorded, stored or sent (no database change).
Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x")
    return x


p1, o1, anon = s("tok-p1"), s("tok-o1"), s()
import ak_app as A, ak_home as H, ak_calltest as C, ak_tools  # ak_app first: it loads the others
HERE = os.path.dirname(os.path.abspath(__file__))
NODE = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()

# ---------------------------------------------------------------- the page
r = p1.get(B + "/call-test")
t = r.text
check("page opens for a patient", r.status_code == 200 and "Test camera and microphone" in t, r.status_code)
check("says what it checks and that nothing is recorded", "Check your camera, microphone, sound and internet before your video call. Nothing is recorded or sent." in t)
for k, icon, name, first in C.ROWS:
    check(f"row: {name}", f'data-k="{k}"' in t and f"<b>{name}</b>" in t and f'id="ct-{k}" role="status">{first}</span>' in t)
check("one Start the test button", t.count('id="tgo"') == 1 and ">Start the test</button>" in t)
check("Play a sound + Did you hear it? Yes / No", all(x in t for x in ("▶ Play a sound", "Did you hear the sound?", "Yes, I heard it", "No, I heard nothing")))
for k, txt in C.FIX.items():
    check(f"steps to fix: {k}", f'data-f="{k}" hidden>{txt}</p>' in t)
check("summary lines are hidden until the test ends", 'id="ctok" hidden>✓ Everything works. You are ready for your video call.</div>' in t
      and 'id="ctbad" hidden>' in t and 'id="ctmore" hidden>' in t)
check("still not working → Feedback (no clinic phone number)", 'href="/feedback?kind=problem">Tell us on Feedback</a>' in t
      and not any(ph in t for ph in A.PRIVATE_PHONES) and "94152" not in t)
check("the tips card stays", "For a good call" in t and "Earphones help the doctor hear you clearly." in t)
check("back link to the Doctor tab", "← <span>Doctor</span>" in t or "Doctor</a>" in t[:6000], t[:200])
check("Doctor tab is lit", re.search(r'href="/doctor"[^>]*aria-current', t) is not None)
check("signed out → sign in", anon.get(B + "/call-test", allow_redirects=False).status_code in (302, 303))
check("the old page code is gone from ak_tools", not hasattr(ak_tools, "TEST_JS") and not hasattr(ak_tools, "call_test"))
check("only one /call-test route", [str(x) for x in A.app.url_map.iter_rules()].count("/call-test") == 1)

# ---------------------------------------------------------------- the internet check
r = p1.get(B + f"/api/net-test?n={C.NET_DOWN}")
check("download: the asked number of bytes, not cached", r.status_code == 200 and len(r.content) == C.NET_DOWN
      and r.headers.get("Cache-Control") == "no-store" and r.headers.get("Content-Type") == "application/octet-stream")
check("download bytes are random (not all the same)", len(set(r.content[:2000])) > 100)
check("never more than the limit", len(p1.get(B + "/api/net-test?n=99999999").content) == C.NET_MAX)
check("bad number → nothing", p1.get(B + "/api/net-test?n=abc").content == b"")
r = p1.post(B + "/api/net-test", data=b"x" * C.NET_UP, headers={"content-type": "application/octet-stream"})
check("upload: counts the bytes, keeps nothing", r.status_code == 200 and r.json() == {"n": C.NET_UP}, r.text[:100])
r = p1.post(B + "/api/net-test", data=b"x" * (C.NET_MAX + 10), headers={"content-type": "application/octet-stream"})
check("too big upload refused", r.status_code == 413, r.status_code)
check("signed out: download refused", anon.get(B + "/api/net-test?n=100").status_code == 401)
check("signed out: upload refused", anon.post(B + "/api/net-test", data=b"x").status_code == 401)
r = p1.get(B + "/api/net-test/ice")
j = r.json() if r.ok else {}
check("video connection servers (the same as a real call)", isinstance(j.get("ice"), list) and j["ice"] and "urls" in j["ice"][0]
      and r.headers.get("Cache-Control") == "no-store", r.text[:200])
check("signed out: no connection servers", anon.get(B + "/api/net-test/ice", allow_redirects=False).status_code in (302, 303))
check("the test page script does not send camera or microphone anywhere", "MediaRecorder" not in C.TEST_JS
      and C.TEST_JS.count("fetch(") == 2 and "/api/net-test" in C.TEST_JS)
check("the result is kept on this phone only (localStorage)", "localStorage.setItem('akct'" in C.TEST_JS)

# ---------------------------------------------------------------- Find anything
f = p1.get(B + "/find?q=internet").text
check("Find anything: 'internet' finds the test", "/call-test" in f and "internet" in __import__("ak_find").KEYS["/call-test"])

# ---------------------------------------------------------------- Hindi
d = json.loads(A.hi_json())
miss = [en for en, _ in C.HI_PAIRS if H._hash(en) not in d]
check("every new line has Hindi", not miss, miss)
js_words = set(re.findall(r"'([A-Z][^'<>]{3,})'", C.TEST_JS)) - {"RIFF", "WAVEfmt ", "NotFoundError", "OverconstrainedError",
                                                                  "NotReadableError", "AbortError", "TrackStartError", "POST"}
check("every result word the script writes has Hindi", all(H._hash(w) in d for w in js_words), [w for w in js_words if H._hash(w) not in d])
check("Hindi uses plain words", not any(w in hi for _, hi in C.HI_PAIRS for w in ("परामर्श", "उपकरण", "सुनिश्चित", "अनुमति")))
out = subprocess.run(["node", os.path.join(HERE, "clinic_hi.js")], capture_output=True, text=True, timeout=180,
                     env=dict(os.environ, HI_PAGES=json.dumps([["/call-test", "tok-p1"]]))).stdout
for line in out.strip().splitlines():
    page, _, left = line.partition(" ")
    rest = [w for w in json.loads(left.strip() or "[]") if not re.search("[\u0900-\u097F]", w)]
    check(f"Hindi page {page}: no English left", not rest, rest)
check("Hindi scan ran", bool(out.strip()), out[-300:])

# ---------------------------------------------------------------- in a browser (fake camera and microphone)
for mode in ("good", "deny", "offline", "rtc", "hi"):
    pw = subprocess.run(["node", os.path.join(HERE, "calltest_pw.js")], capture_output=True, text=True, timeout=240,
                        env=dict(os.environ, NODE_PATH=NODE, MODE=mode))
    for line in pw.stdout.strip().splitlines():
        if line.startswith("#"):
            continue
        if line.startswith("HI "):
            check("browser (hi): no English left after the test", json.loads(line[3:]) == [], line)
            continue
        name, _, res = line.rpartition(" ")
        check(f"browser ({mode}): " + name, res == "ok", line)
    check(f"browser test ran ({mode})", " ok" in pw.stdout, (pw.stdout + pw.stderr)[-400:])

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
