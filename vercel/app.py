import hashlib
import requests
from flask import Flask
SB_URL = "https://xpzrzumjjgelhknsayxg.supabase.co"
SB_KEY = (
 "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InhwenJ6dW1qamdlbGhrbnNheXhnIiwi"
 "cm9sZSI6ImFub24iLCJpYXQiOjE3OTM2NzQ2MTMsImV4cCI6MjEwOTI1MDYxM30.VMiOM7Eu7C491Pv_IWfD-W3nyymHrbbBe915auyrVmY"
)
CODE_SHA1 = "12c794433066c26556ffa3350deffc18bf2d5a8e"
def _load():
 r = requests.get(SB_URL + "/rest/v1/app_code", params={"select": "body", "order": "part"}, headers={"apikey": SB_KEY, "Authorization": "Bearer " + SB_KEY}, timeout=20)
 r.raise_for_status()
 src = "".join(x["body"] for x in r.json())
 if hashlib.sha1(src.encode("utf-8")).hexdigest() != CODE_SHA1:
  raise RuntimeError("App code does not match its fingerprint")
 return src
_ns = {"__name__": "ak_app", "__file__": "ak_app.py"}
exec(compile(_load(), "ak_app.py", "exec"), _ns)
app = _ns["app"]
