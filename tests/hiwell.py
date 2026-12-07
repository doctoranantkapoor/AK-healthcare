"""English text nodes on sleep / move / breathe pages with no Hindi line (NEWF=1 harness, fresh start)."""
from himiss2_base import P, sess, B, d, h
p1, o1 = sess("tok-p1"), sess("tok-o1")
for x in (p1, o1): x.get(B + "/lang/hi")
miss = {}
def scan_text(html, u):
    pp = P(); pp.feed(html)
    for t in pp.out:
        if h(t) not in d and t not in miss: miss[t] = u
def scan(x, u): scan_text(x.get(B + u).text, u)
def post(x, u, data): scan_text(x.post(B + u, data=data).text, u)
for u in ("/sleep", "/move", "/breathe", "/health", "/health/daily", "/health/body", "/health/unwell", "/health/tests", "/health/records", "/report"): scan(p1, u)
post(p1, "/sleep/save", {"h": "7", "m": "30", "q": "3", "night": "0"})
post(p1, "/sleep/save", {"h": "5", "m": "0", "q": "1", "night": "1"})
post(p1, "/sleep/save", {"h": "20"})
scan(p1, "/sleep")
post(p1, "/sleep/save", {"h": "9", "m": "0", "night": "1"}); scan(p1, "/sleep")
post(p1, "/sleep/save", {"h": "11", "m": "0", "night": "1"}); post(p1, "/sleep/save", {"h": "11", "m": "0", "night": "0"}); scan(p1, "/sleep")
post(p1, "/sleep/save", {"h": "4", "m": "0", "night": "1"}); post(p1, "/sleep/save", {"h": "4", "m": "0", "night": "0"}); scan(p1, "/sleep")
post(p1, "/move/add", {"d": "10"}); scan(p1, "/move")
post(p1, "/move/save", {"minutes": "x"}); post(p1, "/move/save", {"minutes": "9999"})
post(p1, "/move/save", {"minutes": "200", "steps": "5000"}); scan(p1, "/move")
for u in ("/report", "/report?days=90"): scan(p1, u)
for t, u in miss.items(): print(u + "\t" + t)
