import os, re, json, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def h(s):
    t = re.sub(r"\s+", " ", s).strip()
    x = 2166136261
    b = t.encode("utf-16-le")
    for i in range(0, len(b), 2):
        x ^= b[i] | (b[i+1] << 8)
        x = (x * 16777619) & 0xFFFFFFFF
    d = "0123456789abcdefghijklmnopqrstuvwxyz"; o = ""
    while True:
        o = d[x % 36] + o; x //= 36
        if not x: break
    return o
def hidict():
    import ak_app as A
    return json.loads(A.hi_json())
