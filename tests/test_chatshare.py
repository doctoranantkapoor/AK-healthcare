"""Owner's rule 2026-12-07: a patient's message to Dr. Anil (or Dr. Siddharth) reaches every owner account, but only
that doctor can answer. The same for "AI answers to check". Both Anil Kapoor accounts are Dr. Anil."""
import requests
B = "http://localhost:5056"; ok = fail = 0
P1 = "11111111-1111-4111-8111-111111111111"


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); return x


p1, p2, anil, sid, sid2, o4 = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-o2"), s("tok-o3"), s("tok-o4")
G = lambda x, u: x.get(B + u, allow_redirects=False)
J = lambda x, u, d: x.post(B + u, json=d, headers={"Accept": "application/json"}, allow_redirects=False)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]

# --- patient writes to both doctors
r = J(p1, "/api/chat/d/anil/text", {"text": "Hello, who are you?"})
check("patient sends to Dr. Anil", r.ok and r.json().get("msg"), r.text)
r = J(p1, "/api/chat/d/sid/text", {"text": "My tooth hurts"})
check("patient sends to Dr. Siddharth", r.ok and r.json().get("msg"), r.text)
pu = pushes()
check("message to Dr. Anil notifies every owner", any(x["who"] == "owners" and "→ Dr. Anil Kapoor" in x["title"] and x["url"] == f"/chat/p/{P1}_anil" for x in pu), pu)
check("message to Dr. Siddharth notifies every owner", any(x["who"] == "owners" and "→ Dr. Siddharth Kapoor" in x["title"] for x in pu), pu)

# --- an owner who is not a doctor: reads both, answers neither
h = G(o4, "/chat").text
check("owner sees the chat for Dr. Anil", "For Dr. Anil Kapoor" in h and f"/chat/p/{P1}_anil" in h)
check("owner sees the chat for Dr. Siddharth", "For Dr. Siddharth Kapoor" in h and f"/chat/p/{P1}_sid" in h)
r = G(o4, f"/chat/p/{P1}_anil")
check("owner opens Dr. Anil's chat (read only)", r.status_code == 200 and "Only Dr. Anil Kapoor can answer this chat" in r.text, r.status_code)
m = G(o4, f"/api/chat/p/{P1}_anil/msgs").json()
check("owner reads the message", any(x["body"] == "Hello, who are you?" for x in m["msgs"]) and m["can_send"] is False, m)
r = J(o4, f"/api/chat/p/{P1}_anil/text", {"text": "I am not the doctor"})
check("owner cannot answer Dr. Anil's chat", r.status_code == 403 and "Only Dr. Anil Kapoor" in r.text, (r.status_code, r.text))
r = J(o4, f"/api/chat/p/{P1}_sid/text", {"text": "no"})
check("owner cannot answer Dr. Siddharth's chat", r.status_code == 403, r.status_code)
r = o4.post(B + f"/api/chat/p/{P1}_anil/voice?secs=2", data=b"x" * 50, headers={"Content-Type": "audio/webm"})
check("owner cannot send a voice message", r.status_code == 403, r.status_code)

# --- Dr. Anil: answers his own chat, only reads Dr. Siddharth's
h = G(anil, "/chat").text
check("Dr. Anil sees both chats", f"/chat/p/{P1}_anil" in h and f"/chat/p/{P1}_sid" in h)
check("Dr. Anil can answer his chat", G(anil, f"/api/chat/p/{P1}_anil/msgs").json()["can_send"] is True)
r = J(anil, f"/api/chat/p/{P1}_anil/text", {"text": "I am Dr. Anil Kapoor"})
check("Dr. Anil answers", r.ok and r.json().get("msg", {}).get("me") is True, r.text)
check("Dr. Anil cannot answer Dr. Siddharth's chat", J(anil, f"/api/chat/p/{P1}_sid/text", {"text": "x"}).status_code == 403)
check("Dr. Anil reads Dr. Siddharth's chat", any(x["body"] == "My tooth hurts" for x in G(anil, f"/api/chat/p/{P1}_sid/msgs").json()["msgs"]))
r = G(anil, f"/chat/p/{P1}")
check("old address (no doctor) opens Dr. Anil's own chat", r.status_code == 200 and "chat with Dr. Anil Kapoor" in r.text, r.status_code)

# --- Dr. Siddharth (both accounts): answers his own, only reads Dr. Anil's
for name, x in (("Dr. Siddharth", sid), ("Dr. Siddharth (second account)", sid2)):
    check(f"{name} cannot answer Dr. Anil's chat", J(x, f"/api/chat/p/{P1}_anil/text", {"text": "x"}).status_code == 403)
    check(f"{name} reads Dr. Anil's chat", any(m["body"] == "I am Dr. Anil Kapoor" for m in G(x, f"/api/chat/p/{P1}_anil/msgs").json()["msgs"]))
r = J(sid2, f"/api/chat/p/{P1}_sid/text", {"text": "Please come to the clinic"})
check("Dr. Siddharth answers his chat", r.ok, r.text)

# --- the doctors' replies reach the patient; other owners see the doctor's side on the right
m = G(p1, "/api/chat/d/anil/msgs").json()["msgs"]
check("patient sees Dr. Anil's reply", any(x["body"] == "I am Dr. Anil Kapoor" and not x["me"] for x in m), m)
m = G(o4, f"/api/chat/p/{P1}_anil/msgs").json()["msgs"]
check("owner sees the doctor's reply on the clinic side", any(x["body"] == "I am Dr. Anil Kapoor" and x["me"] for x in m), m)
h = G(o4, "/chat").text
check("list shows 'Doctor:' (not 'You:') to other owners", "Doctor: Please come to the clinic" in h or "Doctor: I am Dr. Anil Kapoor" in h)

# --- patients never see other patients' chats
check("another patient cannot open the clinic chat", G(p2, f"/api/chat/p/{P1}_anil/msgs").status_code == 404)
check("another patient's /chat/p page sends them away", G(p2, f"/chat/p/{P1}_anil").status_code in (302, 303))

# --- clinic list on Home
h = G(o4, "/").text
check("owner's Clinic list has Patient chats and AI answers to check", 'href="/chat"' in h and 'href="/checks"' in h)

# --- AI answers to check: every owner reads, only that doctor answers
q, a = "Is a fever of 101 serious?", "A fever of 101 F is common. Rest, drink water and see a doctor if it lasts."
sig = requests.post(B + "/fake/sign", json={"q": q, "a": a}).json()["sig"]
r = p1.post(B + "/checks/new", data={"q": q, "a": a, "sig": sig, "doctor": "anil"}, allow_redirects=False)
cid = r.headers.get("Location", "").rsplit("/", 1)[-1]
check("patient sends an AI answer to Dr. Anil", r.status_code in (302, 303) and cid.isdigit(), (r.status_code, r.headers.get("Location")))
check("every owner is told about the check", any(x["who"] == "owners" and "for Dr. Anil Kapoor" in x["title"] for x in pushes()), pushes())
h = G(o4, "/checks").text
check("owner sees the check in the list", f"/checks/{cid}" in h and "For Dr. Anil Kapoor" in h)
h = G(o4, f"/checks/{cid}").text
check("owner opens it read only", "Only Dr. Anil Kapoor can answer this." in h and f'action="/checks/{cid}/answer"' not in h)
o4.post(B + f"/checks/{cid}/answer", data={"verdict": "correct"}, allow_redirects=False)
sid.post(B + f"/checks/{cid}/answer", data={"verdict": "correct"}, allow_redirects=False)
st = requests.get(B + "/fake/checks").json()[cid]
check("owner and Dr. Siddharth could not answer it", st["status"] == "waiting", st)
check("Dr. Anil sees the answer form", f'action="/checks/{cid}/answer"' in G(anil, f"/checks/{cid}").text)
anil.post(B + f"/checks/{cid}/answer", data={"verdict": "correct"}, allow_redirects=False)
st = requests.get(B + "/fake/checks").json()[cid]
check("Dr. Anil answered it", st["status"] == "answered" and st["verdict"] == "correct", st)
check("another patient cannot open the check", G(p2, f"/checks/{cid}").status_code in (302, 303))
print(f"\n{ok} passed, {fail} failed")
