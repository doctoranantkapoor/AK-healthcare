"""English text nodes on the fingerprint-lock pages with no Hindi line (NEWF=1 harness, fresh start)."""
import requests
from himiss2_base import P, sess, B, d, h
exec(open("test_lock.py").read().split("p1, o1, o1b, o2 =")[0].split('B = "http')[0])
B = "http://localhost:5056"; ORIGIN = B
exec("\n".join(l for l in open("test_lock.py").read().split("p1, o1, o1b, o2 =")[0].splitlines() if l.startswith(("def ", "class ", "    ", "        ")) or l == ""))
o1, o1b, o2 = sess("tok-o1"), sess("tok-o1b"), sess("tok-o2")
for x in (o1, o1b, o2): x.get(B + "/lang/hi")
miss = {}
def scan(x, u):
    r = x.get(B + u)
    pp = P(); pp.feed(r.text)
    for t in pp.out:
        if h(t) not in d and t not in miss: miss[t] = u
for u in ("/security", "/account", "/"): scan(o1, u)
ph = Phone()
o = o1.post(B + "/security/add/begin").json()
print(o1.post(B + "/security/add/finish", json=ph.register(o)).json())
for u in ("/security", "/account", "/"): scan(o1, u)
scan(o1b, "/lock?next=/")
o1b.post(B + "/security/remove/1")
scan(o1b, "/lock")
scan(o2, "/security")
o2.post(B + "/security/reset/22222222-2222-4222-8222-222222222222")
scan(o2, "/security")
kid = 0
ph = Phone(); o = o1.post(B + "/security/add/begin").json(); o1.post(B + "/security/add/finish", json=ph.register(o))
import re
kid = re.search(r"/security/remove/(\d+)", o1.get(B + "/security").text).group(1)
o1.post(B + f"/security/remove/{kid}")
scan(o1, "/security")
for t, u in miss.items(): print(u + "\t" + t)
