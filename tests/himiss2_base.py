"""List English text nodes on new pages (GET + POST results) that have no Hindi line."""
import re, sys, json, requests
from html.parser import HTMLParser
from hih import h
B = "http://localhost:5056"
d = requests.get(B + "/i18n/hi.json").json()

class P(HTMLParser):
    def __init__(s):
        super().__init__(); s.skip = 0; s.out = []
    def handle_starttag(s, t, a):
        if t in ("script", "style"): s.skip += 1
    def handle_endtag(s, t):
        if t in ("script", "style"): s.skip -= 1
    def handle_data(s, data):
        if s.skip: return
        t = re.sub(r"\s+", " ", data).strip()
        if re.search(r"[A-Za-z]{2}", t): s.out.append(t)

def sess(tok):
    x = requests.Session(); x.cookies.set("who", tok); x.cookies.set("at", "x"); return x
