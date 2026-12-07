"""What the app stores need (2026-12-07): "Delete my account" inside the app and a public page that explains it."""
import requests
B = "http://localhost:5056"; ok = fail = 0
def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])
def s(w):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); return x
G = lambda x, u: x.get(B + u, allow_redirects=False)
p1, p2, o1 = s("tok-p1"), s("tok-p2"), s("tok-o1")

a = G(p1, "/account").text
check("Me: 'Delete my account' link for patients", 'href="/account/delete"' in a)
check("Me: no delete link for owner accounts", 'href="/account/delete"' not in G(o1, "/account").text)

pub = requests.get(B + "/account/delete").text
check("public page explains how (for Google Play)", "How to delete it" in pub and "Delete my account" in pub and "What the clinic keeps" in pub, pub[:300])
f = G(p1, "/account/delete").text
check("signed in: form with tick box and lists", 'name="sure"' in f and "What is deleted" in f and "What the clinic keeps" in f and "/export" in f)
check("owner: can't delete from the app", 'name="sure"' not in G(o1, "/account/delete").text)

r = p2.post(B + "/account/delete", data={}, allow_redirects=False)
check("no tick: nothing deleted", r.status_code == 303 and "/account/delete" in r.headers["Location"])
r = o1.post(B + "/account/delete", data={"sure": "1"}, allow_redirects=False)
check("owner POST refused", r.status_code == 303 and r.headers["Location"].endswith("/account"))
check("owner still signed in", G(o1, "/account").status_code == 200)

r = p2.post(B + "/account/delete", data={"sure": "1"}, allow_redirects=False)
check("patient deleted: back to the front page", r.status_code == 303 and r.headers["Location"].endswith("/"), (r.status_code, r.headers.get("Location")))
check("deleted: says so", "Your account has been deleted." in r.headers.get("Set-Cookie", ""))
check("deleted: sign-in cookies cleared", "at=;" in r.headers.get("Set-Cookie", "") or 'at="";' in r.headers.get("Set-Cookie", ""), r.headers.get("Set-Cookie", ""))
check("deleted: the old sign-in no longer works", G(p2, "/account").status_code in (302, 303))
check("other patients untouched", G(p1, "/account").status_code == 200)

pv = requests.get(B + "/privacy").text
check("privacy page points to Delete my account", 'href="/account/delete"' in pv and "Delete my account" in pv)
ins = requests.get(B + "/install").text
check("install page: public, steps for every device", all(x in ins for x in ("iPhone or iPad", "Samsung", "Nokia", "Windows laptop or computer", "Mac", "Add to Home Screen")), ins[:300])
check("install page: one-tap button (shown by the browser when it can install)", 'id="instb"' in ins and "beforeinstallprompt" in ins)
check("install page linked in every footer", 'href="/install"' in pv)
check("Me: Install the app row", 'href="/install"' in G(p1, "/account").text)
check("signed in: install page keeps the menu", 'class="tabs"' in G(p1, "/install").text)
man = requests.get(B + "/manifest.webmanifest").json()
check("manifest: id, scope, description, maskable icon", man.get("id") == "/" and man.get("scope") == "/" and man.get("description") and any(i.get("purpose") == "maskable" for i in man["icons"]))
check("manifest: phone and wide screenshots", {s["form_factor"] for s in man.get("screenshots", [])} == {"narrow", "wide"}, man.get("screenshots"))
check("manifest: shortcuts", len(man.get("shortcuts", [])) >= 3)
r = requests.get(B + "/icon-512.png")
check("icon 512 served as PNG", r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n")
bad = [x["src"] for x in man["screenshots"] if requests.get(B + x["src"]).content[:4] != b"\x89PNG"]
check("every screenshot file exists (public/shots)", not bad, bad)
al = requests.get(B + "/.well-known/assetlinks.json")
check("Android link file is JSON", al.status_code == 200 and isinstance(al.json(), list) and "json" in al.headers.get("Content-Type", ""))
ct, ab = requests.get(B + "/contact").text, requests.get(B + "/about").text
check("contact + about: clinic name, address, registration and HFR", all(x in ct and x in ab for x in ("Kapoor Clinic", "Palia Kalan", "RMEE2108430", "IN0911572051")))
check("no doctor's mobile number on public pages", not any(c.isdigit() and len(c) == 10 for c in __import__("re").findall(r"\b\d{10}\b", ct + ab + ins + pub)))
print(f"\n{ok} passed, {fail} failed")
