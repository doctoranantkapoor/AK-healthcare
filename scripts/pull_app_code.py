"""Download the live app source (ak_app.py) from the Supabase app_code table.

Usage: python3 scripts/pull_app_code.py
Checks the SHA-1 against CODE_SHA1 in legacy/supabase_loader.py and warns on mismatch.
"""
import hashlib, pathlib, re, requests

root = pathlib.Path(__file__).resolve().parent.parent
loader = (root / "legacy" / "supabase_loader.py").read_text()
url = re.search(r'SB_URL = "([^"]+)"', loader).group(1)
key = "".join(re.findall(r'"(ey[^"]*|cm9s[^"]*)"', loader))
want = re.search(r'CODE_SHA1 = "([0-9a-f]+)"', loader).group(1)

r = requests.get(url + "/rest/v1/app_code", params={"select": "body", "order": "part"},
                 headers={"apikey": key, "Authorization": "Bearer " + key}, timeout=30)
r.raise_for_status()
src = "".join(x["body"] for x in r.json())
got = hashlib.sha1(src.encode("utf-8")).hexdigest()
(root / "ak_app.py").write_text(src)
print(f"wrote ak_app.py ({len(src)} chars, sha1 {got})")
if got != want:
    print(f"WARNING: sha1 differs from legacy/supabase_loader.py CODE_SHA1 {want}")
