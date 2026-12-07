"""Owner's rule 2026-12-07: every feedback message and problem report goes to Chandni Kapoor (o4 here). She gets a push,
reads everyone's messages and marks them done; Dr. Anant (o1 stands in) still reads them; other owners and patients
see only their own. Patients cannot book her."""
import requests
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); return x


p1, p2, anil, sid, ch = s("tok-p1"), s("tok-p2"), s("tok-o1"), s("tok-o2"), s("tok-o4")
G = lambda x, u: x.get(B + u, allow_redirects=False)
pushes = lambda: requests.get(B + "/fake/pushes").json()["pushes"]

r = p1.post(B + "/feedback", data={"kind": "problem", "message": "The sugar page did not open", "page": "/sugar"}, allow_redirects=False)
check("patient sends a problem", r.status_code in (302, 303), r.status_code)
p2.post(B + "/feedback", data={"kind": "idea", "message": "Please add a step counter"}, allow_redirects=False)
pu = [x for x in pushes() if x.get("t") == "fb"]
check("Chandni gets a push for each message", len(pu) == 2 and all(x["who"] == "owner4@example.com" for x in pu), pu)
check("push says what kind and who", any("Something went wrong" in x["title"] and x["body"].startswith("Test Patient: The sugar page") for x in pu), pu)
check("push opens the feedback page", all(x["url"] == "/feedback" for x in pu), pu)
check("nobody else gets the push", not any(x["who"] in ("owners", "owner1@example.com", "owner2@example.com") for x in pu), pu)

h = G(ch, "/feedback").text
check("Chandni reads everyone's feedback", "Everyone's feedback" in h and "The sugar page did not open" in h and "step counter" in h)
check("Chandni sees who sent it", "Test Patient" in h and "New Patient" in h)
check("Chandni can mark it done", "Mark done" in h)
h = G(ch, "/").text
check("Chandni's Home has Feedback and problems with the new count", "Feedback and problems" in h and '2 <span>new</span>' in h)
r = ch.post(B + "/feedback/status", data={"id": "1", "status": "done"}, allow_redirects=False)
check("Chandni marks one done", r.status_code in (302, 303))
check("new count drops to 1", '1 <span>new</span>' in G(ch, "/").text.split("Feedback and problems")[1][:400])

h = G(anil, "/feedback").text
check("Dr. Anant still reads everyone's feedback", "Everyone's feedback" in h and "step counter" in h)
h = G(sid, "/feedback").text
check("another owner sees only their own", "Everyone's feedback" not in h and "step counter" not in h)
check("another owner has no Feedback row on Home", "Feedback and problems" not in G(sid, "/").text)
sid.post(B + "/feedback/status", data={"id": "2", "status": "done"}, allow_redirects=False)
check("another owner cannot mark it done", '1 <span>new</span>' in G(ch, "/").text.split("Feedback and problems")[1][:400])
h = G(p1, "/feedback").text
check("patient sees only their own message", "Your messages" in h and "sugar page" in h and "step counter" not in h)
check("patient has no Feedback row on Home", "Feedback and problems" not in G(p1, "/").text)

h = G(p1, "/doctors").text + G(p1, "/doctor").text + G(p1, "/visits").text + G(p1, "/telehealth").text
check("patients cannot book Chandni (no doctor page, no booking option)", "Chandni" not in h)

print(f"{ok} passed, {fail} failed")
