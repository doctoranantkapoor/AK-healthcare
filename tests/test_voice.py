"""Owner 2026-12-28: "एक ऑप्शन आना चाहिए आस्क द एआई। और कुछ लोगों को कम सुनाई पड़ता है, इसलिए एआई को लाउड होना चाहिए।",
"जितने भी पुराने प्रिस्क्रिप्शंस ... नए तरीके ... में चेंज कर दो" and "किसी को बताओ मत कि आस्क एआई कौन से एआई से ये सब पूछता है".

1. The clinic prescription page has "Ask AI about this prescription" (/helper?rx=<booking>): the prescription is picked
   and its whole text goes to the AI with the question.
2. Listen on an Ask AI answer plays a loud, slow AI voice (/api/speak, signed answers only; the next voice model when
   one is busy), with the phone's own voice as the fallback (voice_pw.js in Chromium).
3. Papers saved before the new pads are typed onto them by themselves when the patient opens My reports.
4. No screen names the AI company; the Privacy page still says the data goes to an outside AI service.
"""
import html, json, os, re, subprocess, sys, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ak_app as A
import ak_home as H
import ak_voice as VO
B = "http://localhost:5056"; ok = fail = 0
HI = json.loads(A.hi_json())


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w=None, hi=False):
    x = requests.Session()
    if w: x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aklq", "1")
    if hi: x.cookies.set("akl", "hi")
    return x


p1, p2, o1 = s("tok-p1"), s("tok-p2"), s("tok-o1")
txt = lambda h: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</?span[^>]*>", "", re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S)))))
JPG = lambda tag, n=0: b"\xff\xd8\xff\xe0" + b"\x00" * 40 + f"PAPER:{tag}".encode() + b"#%d" % n + b"\xff\xd9"

# ---- 1. Ask AI about this prescription ------------------------------------------------------------------------------
RX = {"complaint": "Fever and cough", "diagnosis": "Viral fever", "m0_name": "Paracetamol 650 mg", "m0_dose": "1 tablet",
      "m0_days": "3", "m0_morning": "1", "m0_night": "1", "advice": "Drink plenty of water."}
o1.post(B + "/notes/1/write", data=RX, allow_redirects=False)
v = p1.get(B + "/notes/1").text
check("prescription page: Ask AI about this prescription", 'href="/helper?rx=1"' in v and "Ask AI about this prescription" in v)
check("... next to Ask the doctor (one Ask AI place, no second explain page)", "Ask the doctor" in v and "/notes/1/read" not in v)
check("... not on the clinic's own view", 'href="/helper?rx=1"' not in o1.get(B + "/notes/1").text)
r = p1.get(B + "/notes/1/read", allow_redirects=False)
check("old /notes/<id>/read link opens Ask AI with the prescription", r.status_code in (302, 303) and r.headers.get("Location", "").endswith("/helper?rx=1"), r.headers.get("Location"))
h = p1.get(B + "/helper?rx=1").text
sel = re.search(r'<option value="(\d+)" selected>([^<]*)', h)
check("Ask AI: the prescription is picked and the question filled", sel and "Prescription" in sel.group(2)
      and "Please explain my prescription in simple words." in h, sel.group(0) if sel else h[:200])
check("Ask AI: another patient's ?rx= picks nothing", ' selected>Prescription' not in p2.get(B + "/helper?rx=1").text)
p1.post(B + "/helper", data={"q": "Please explain my prescription in simple words.", "report": sel.group(1) if sel else "", "data": "on"})
gem = json.dumps(requests.get(B + "/fake/gemini").json()[-1], ensure_ascii=False)
check("the AI gets the whole prescription: diagnosis, medicines, advice, medico-legal line",
      all(x in gem for x in ("Viral fever", "Paracetamol 650 mg", "Drink plenty of water.", "not valid for medico-legal purposes")), gem[-500:])
check("Hindi: the button and the question", HI.get(H._hash("Ask AI about this prescription")) == "इस पर्चे के बारे में एआई से पूछें"
      and bool(HI.get(H._hash("Please explain my prescription in simple words."))))

# ---- 2. the loud voice ---------------------------------------------------------------------------------------------
r = p1.post(B + "/helper", data={"q": "What is a normal BP?", "data": "on"})
hp = r.text
tag = (re.search(r'<[^>]*id="ans"[^>]*>', hp, re.S) or re.search("x^", "")) and re.search(r'<[^>]*id="ans"[^>]*>', hp, re.S).group(0) or ""
a = html.unescape((re.search(r'data-a="([^"]*)"', tag) or [None, ""])[1])
vs = html.unescape((re.search(r'data-vs="([^"]*)"', tag) or [None, ""])[1])
check("answer page: the answer is signed for the loud voice", bool(a) and re.fullmatch(r"[0-9a-f]{64}", vs) and "Take paracetamol 500 mg" not in a, tag[:200])  # the server's key: /api/speak below
check("answer page: Listen + the loud-voice note + a status line", 'id="listen"' in hp and 'id="loudnote"' in hp and 'id="loudsay"' in hp
      and "Loud, slow voice. Turn up your phone's volume too." in txt(hp))
r = p1.post(B + "/api/speak", json={"a": a, "s": vs, "i": 0})
check("/api/speak: a WAV sound with the number of parts", r.status_code == 200 and r.headers.get("content-type", "").startswith("audio/wav")
      and r.content[:4] == b"RIFF" and r.headers.get("X-Chunks", "").isdigit() and r.headers.get("Cache-Control") == "no-store", (r.status_code, r.headers))
tts = requests.get(B + "/fake/tts").json()
check("... read slowly and clearly, loud and kind (first voice model)", tts and tts[-1][0] == "gemini-2.5-flash-preview-tts"
      and tts[-1][1].startswith("Say slowly and very clearly, in a loud, warm and kind voice: "), tts[-1:])
check("the voice reads only the filtered answer (no medicine dose from the AI)", "Only your doctor can say which medicine is right for you." in a and "every 6 hours" not in a, a)
check("/api/speak: a made-up text is refused (only the app's own answers)", p1.post(B + "/api/speak", json={"a": "Buy now!", "s": vs, "i": 0}).status_code == 403)
check("/api/speak: a bad part number is refused", p1.post(B + "/api/speak", json={"a": a, "s": vs, "i": 99}).status_code == 400)
check("/api/speak: signed out is refused", requests.post(B + "/api/speak", json={"a": a, "s": vs, "i": 0}, allow_redirects=False).status_code in (302, 303, 401))
requests.post(B + "/fake/tts", json={"busy": 1})
r = p1.post(B + "/api/speak", json={"a": a, "s": vs, "i": 0})
tts = requests.get(B + "/fake/tts").json()
check("first voice model busy → the next one reads it", r.status_code == 200 and tts[-1][0] == "gemini-3.1-flash-tts-preview", tts[-2:])
requests.post(B + "/fake/tts", json={"busy": 0})
long = " ".join(f"Sentence number {k} is here to make the answer long." for k in range(40))
ps = VO.parts(long)
check("a long answer is read in parts of at most 420 letters, cut at sentence ends", len(ps) > 2 and all(len(x) <= VO.PART for x in ps)
      and all(x.endswith(".") for x in ps), [len(x) for x in ps])
check("markdown is not read aloud", VO.clean("**Rest** and _water_\n- item") == "Rest and water\nitem")
for en in ("Loud, slow voice. Turn up your phone's volume too.", "Getting the loud voice ready…", "This phone cannot read aloud."):
    check(f"Hindi: {en}", bool(HI.get(H._hash(en))), en)

# ---- in Chromium: Listen plays the loud voice; the phone's own voice when it can't be made ---------------------------
p1.post(B + "/reports/add", data={"patient_name": "Test Patient", "title": "Old lab paper", "kind": "blood", "report_date": A.today()},
        files={"file": ("o.jpg", JPG("other", 55), "image/jpeg")}, allow_redirects=False)  # saved, never opened: an "old" paper
r = subprocess.run(["node", os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice_pw.js")], capture_output=True, text=True, timeout=240)
try:
    W = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    W = {"crash": r.stdout[-500:] + r.stderr[-500:]}
L, F, Hh = W.get("loud", {}), W.get("fallback", {}), W.get("hindi", {})
check("browser: no crash, no page errors", "crash" not in W and not [e for e in W.get("errors", []) if "Transition" not in e], W.get("crash") or W.get("errors"))
check("browser: Listen asks for the loud voice and plays it (button turns to Stop, then back)", L.get("calls") == [200] and L.get("during") == "Stop"
      and (L.get("ac") or {}).get("starts", 0) >= 1 and L.get("after") == "Listen" and not L.get("say"), L)
check("browser: made louder (gain 2.8) with a limiter so it does not crackle", abs(((L.get("ac") or {}).get("gain") or 0) - 2.8) < 0.01 and (L.get("ac") or {}).get("comp"), L.get("ac"))
check("browser: 'Getting the loud voice ready…' while it loads", L.get("status") == "Getting the loud voice ready…", L.get("status"))
fs = F.get("say") or [{}]
check("browser: voice can't be made → the phone's own voice, full volume, a bit slower", F.get("calls") == [503] and fs[0].get("volume") == 1
      and abs((fs[0].get("rate") or 0) - 0.85) < 0.01 and "Only your doctor can say" in (fs[0].get("text") or ""), F)
check("browser: the phone's voice keeps a space between list lines", "do Rest and check again." in (fs[0].get("text") or ""), fs[0].get("text"))
check("browser: My reports types the old papers once, reloads, and does not read them again", W.get("oldAfter") == 0
      and W.get("oldReads", 0) >= 1 and W.get("oldAgain") == W.get("oldReads"), {k: W.get(k) for k in ("oldBefore", "oldAfter", "oldReads", "oldAgain")})
check("browser, Hindi: Stop, the status line and the note in Hindi", Hh.get("during") == "बंद करें" and Hh.get("status") == "तेज़ आवाज़ तैयार हो रही है…"
      and "तेज़ और धीमी आवाज़" in (Hh.get("note") or ""), Hh)

# ---- 3. old papers are typed onto the new pads ---------------------------------------------------------------------
r = p2.post(B + "/reports/add", data={"patient_name": "New Patient", "title": "Old paper", "kind": "prescription", "report_date": A.today()},
            files={"file": ("p.jpg", JPG("anil", 77), "image/jpeg")}, allow_redirects=False)
rid = int(re.search(r"/reports/(\d+)", r.headers.get("Location", "")).group(1))
p2.post(B + "/ai-agree", data={"ok": "on", "next": "/reports"}, allow_redirects=False)
lst = p2.get(B + "/reports").text
check("My reports: an unread old paper is typed onto the new pad by itself", 'id="oldpp"' in lst and str(rid) in re.search(r'data-ids="([^"]*)"', lst).group(1)
      and "Typing your saved papers onto the new pad" in txt(lst), txt(lst)[:300])
j = p2.post(B + f"/api/reports/{rid}/read").json()
check("... the page reads it (one at a time) and reloads", j.get("ok"), j)
lst = p2.get(B + "/reports").text
check("... then it is not asked again", 'id="oldpp"' not in lst)
pg = p2.get(B + f"/reports/{rid}").text
check("... and it opens on Dr. Anil's pad", 'class="pad"' in pg or 'id="rxsheet"' in pg, re.findall(r'<div class="[^"]*pad[^"]*"', pg)[:3])
check("Hindi: the typing line", bool(HI.get(H._hash("Typing your saved papers onto the new pad…"))))

# ---- 4. the AI company's name is not shown ------------------------------------------------------------------------
pages = ["/helper", "/check", "/teeth", "/insights", "/journey", "/privacy", "/terms", "/help", "/ai-agree", "/reports"]
seen = {u: p1.get(B + u).text for u in pages}
named = [u for u, t in seen.items() if re.search(r"Gemini|जेमिनी|ChatGPT|OpenAI", re.sub(r"<script.*?</script>", "", t, flags=re.S))]
check("no page names the AI company (Gemini, ChatGPT, OpenAI)", not named, named)
hi = s("tok-p1", hi=True)
check("no Hindi line names it either", not [k for k, x in HI.items() if re.search(r"Gemini|जेमिनी", x)],
      [x for x in HI.values() if re.search(r"Gemini|जेमिनी", x)][:3])
pv = txt(seen["/privacy"])
check("Privacy still says the data goes to an outside AI service", "an outside AI service that the app uses" in pv)
check("Privacy page: headed 'Your privacy stays with you' (owner 28 Dec)", "Your privacy stays with you</h" in seen["/privacy"]
      and HI.get(H._hash("Your privacy stays with you")) == "आपकी प्राइवेसी आपके पास रहेगी")
# owner 2026-12-28: "मैं चाहता हूँ ओनर्स ... लोगों के प्रिस्क्रिप्शन देख सकते हैं": a paper saved from Ask AI is seen by the clinic, like My reports
p1.post(B + "/helper", data={"q": "What does this say?", "data": "on"}, files={"file": ("q.jpg", JPG("otherrx", 31), "image/jpeg")})
last = max(requests.get(B + "/fake/reports").json(), key=lambda x: x.get("id", 0))
check("a paper saved from Ask AI is shared with the clinic's doctors (the patient can untick it)", last.get("shared") is True
      and last.get("notes") == "Saved from Ask AI.", {k: last.get(k) for k in ("id", "title", "shared", "notes")})
check("... and the owners' Patient reports list shows it", last.get("title", "x") in txt(o1.get(B + "/reports/all").text), last.get("title"))
check("Ask AI says so before attaching", "Your doctors at AK Healthcare can see it too; to keep it only for yourself, untick that on the report." in txt(p1.get(B + "/helper").text))
src = subprocess.run(["grep", "-rln", "Google Gemini", "--include=ak_*.py", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))],
                     capture_output=True, text=True).stdout.strip()
check("no 'Google Gemini' left in the app's code", not src, src)

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
