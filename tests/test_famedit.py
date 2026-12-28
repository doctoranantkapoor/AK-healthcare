"""Change a family member's details (owner said yes 2026-12-28): /family → Change → /family/<id>/edit → Save changes.
The vaccine records follow a new name; two people can't share one name; only the patient's own members. Run with NEWF=1."""
import json, os, re, subprocess, sys, requests
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
B = "http://localhost:5056"; ok = fail = 0


def check(n, c, x=""):
    global ok, fail
    if c: ok += 1; print("PASS", n)
    else: fail += 1; print("FAIL", n, str(x)[:300])


def s(w, hi=False):
    x = requests.Session(); x.cookies.set("who", w); x.cookies.set("at", "x"); x.cookies.set("aklq", "1")
    if hi: x.cookies.set("akl", "hi")
    return x


p1, p2 = s("tok-p1"), s("tok-p2")
G = lambda x, u: x.get(B + u, allow_redirects=False)
P = lambda x, u, d: x.post(B + u, data=d, allow_redirects=False)
import ak_app as A, ak_home as H, ak_famedit as FE, ak_find as F  # ak_app first: it loads the others
writes = lambda: json.loads(requests.get(B + "/fake/writes").text)
loc = lambda r: r.headers.get("Location", "")


def ids(page):
    return re.findall(r'href="/family/(\d+)/edit"', page)


def flash(x, page="/family"):
    return x.get(B + page).text


# ---------------------------------------------------------------- set up: two members for tok-p1, one vaccine record
r = P(p1, "/family/add", {"name": "Riya Kapoor", "relation": "child", "sex": "female", "birth_date": "2018-05-01"})
check("add still works", r.status_code in (302, 303) and loc(r).endswith("/family"), loc(r))
P(p1, "/family/add", {"name": "Arjun Kapoor", "relation": "sibling", "sex": "male"})
fam = p1.get(B + "/family").text
mine = ids(fam)
check("/family: every member has a Change button", len(mine) >= 2 and fam.count(">Change</a>") == len(mine), mine)
check("... next to Remove (asked in the page as before)", fam.count(">Remove</button>") == len(mine) and "Remove this person?" in fam)
riya = re.search(r'<b>Riya Kapoor</b>.*?href="/family/(\d+)/edit"', fam, re.S).group(1)
P(p1, "/vaccines/add", {"person": "Riya Kapoor", "vaccine": "BCG", "dose": "Single dose", "given_on": "2018-05-02"})
P(p1, "/vaccines/add", {"person": "Riya Kapoor", "vaccine": "MMR", "dose": "1st dose", "given_on": "2019-05-02"})
P(p1, "/vaccines/add", {"person": "Me", "vaccine": "Tetanus (Td)", "given_on": "2020-01-10"})

# ---------------------------------------------------------------- the change page
e = p1.get(B + f"/family/{riya}/edit").text
check("change page: heading and form", "Change family member" in e and f'action="/family/{riya}/edit"' in e and "Save changes" in e, e[:300])
check("... filled in: name, relation, sex, date of birth", 'value="Riya Kapoor"' in e and '<option value="child" selected>' in e
      and '<option value="female" selected>' in e and 'value="2018-05-01"' in e)
check("... says vaccine records follow, bookings keep their name", "Their vaccine records move to the new name too." in e)
check("... back link to My family", 'href="/family"' in e and "My family" in e)
check("... no 'next' field and no Add button", 'name="next"' not in e and ">Add</button>" not in e)
check("... the Other boxes stay hidden while Other is not chosen", re.search(r'<label class="oth" hidden>How are they related', e))
check("back link rule: /family/<id>/edit → My family", F.parent(f"/family/{riya}/edit") == ("/family", "My family"))

r = G(p2, f"/family/{riya}/edit")
check("another patient can't open it", r.status_code in (302, 303) and loc(r).endswith("/family"), loc(r))
check("... told 'That person was not found.'", "That person was not found." in flash(p2))
n0 = len(writes())
r = P(p2, f"/family/{riya}/edit", {"name": "Hacked", "relation": "child"})
check("another patient can't change it (nothing written)", loc(r).endswith("/family") and len(writes()) == n0, writes()[n0:])
r = G(p1, "/family/999999/edit")
check("an unknown id goes back to My family", loc(r).endswith("/family"))

# ---------------------------------------------------------------- checks on the form
r = P(p1, f"/family/{riya}/edit", {"name": "", "relation": "child"})
check("no name → back to the change page with the reason", loc(r).endswith(f"/family/{riya}/edit") and "Write the name and choose the relation." in flash(p1, f"/family/{riya}/edit"))
r = P(p1, f"/family/{riya}/edit", {"name": "Riya Kapoor", "relation": "child", "birth_date": "2999-01-01"})
check("a future date of birth is refused", "That date of birth is not valid." in flash(p1, f"/family/{riya}/edit"))
r = P(p1, f"/family/{riya}/edit", {"name": "Riya Kapoor", "relation": "other", "relation_other": ""})
check("Other without words is refused", "Write how they are related to you." in flash(p1, f"/family/{riya}/edit"))
for nm in ("Arjun Kapoor", "arjun kapoor", "Me", "me"):
    n0 = len(writes())
    r = P(p1, f"/family/{riya}/edit", {"name": nm, "relation": "child"})
    check(f"name already used is refused: {nm}", loc(r).endswith(f"/family/{riya}/edit") and len(writes()) == n0
          and "You already have someone with this name. Please use another name." in flash(p1, f"/family/{riya}/edit"))

# ---------------------------------------------------------------- the change itself
n0 = len(writes())
r = P(p1, f"/family/{riya}/edit", {"name": "  Riya   S. Kapoor ", "relation": "other", "relation_other": "Grandchild", "sex": "female",
                                    "birth_date": "2018-06-01"})
check("Save changes → My family, 'Saved'", loc(r).endswith("/family") and "Saved" in flash(p1), loc(r))
w = writes()[n0:]
fw = [x for x in w if x["table"] == "family_members"]
vw = [x for x in w if x["table"] == "vaccinations"]
check("one change to the family member, only the allowed columns", len(fw) == 1 and fw[0]["method"] == "PATCH"
      and set(fw[0]["body"]) == {"name", "relation", "birth_date", "sex", "relation_other", "sex_other"}, fw)
check("... the new values (spaces tidied)", fw and fw[0]["body"]["name"] == "Riya S. Kapoor" and fw[0]["body"]["relation_other"] == "Grandchild"
      and fw[0]["body"]["birth_date"] == "2018-06-01" and fw[0]["body"]["sex_other"] is None, fw)
check("the vaccine records move to the new name (one update, only `person`)", len(vw) == 1 and vw[0]["method"] == "PATCH"
      and vw[0]["body"] == {"person": "Riya S. Kapoor"}, vw)
fam = p1.get(B + "/family").text
check("/family shows the new name and relation", "<b>Riya S. Kapoor</b>" in fam and "Grandchild" in fam and "<b>Riya Kapoor</b>" not in fam)
v = p1.get(B + "/vaccines").text
card = (re.search(r"<h3>Riya S\. Kapoor</h3>(.*?)</div></div></div>", v, re.S) or re.search(r"<h3>Riya S\. Kapoor</h3>(.*)", v, re.S))
check("/vaccines: BCG and MMR now under the new name", card and "BCG" in card.group(1) and "MMR" in card.group(1) and "<h3>Riya Kapoor</h3>" not in v)
check("... other people's records untouched", re.search(r"<h3>Me</h3>.*Tetanus", v, re.S))
check("/vaccines: the new name is in 'Who got it?'", '<option value="Riya S. Kapoor">' in v)
e = p1.get(B + f"/family/{riya}/edit").text
check("change page shows Other with its words", '<option value="other" selected>' in e and 'value="Grandchild"' in e
      and re.search(r'<label class="oth">How are they related', e))
t = p1.get(B + "/telehealth").text
check("booking 'Who is this for?' shows the new name", "Riya S. Kapoor (Grandchild)" in t)

n0 = len(writes())
r = P(p1, f"/family/{riya}/edit", {"name": "Riya S. Kapoor", "relation": "child", "sex": "", "birth_date": ""})
w = writes()[n0:]
check("same name: no vaccine update", not [x for x in w if x["table"] == "vaccinations"], w)
check("back to Child clears the Other words; date and sex can be emptied",
      w and w[0]["body"]["relation_other"] is None and w[0]["body"]["birth_date"] is None and w[0]["body"]["sex"] is None, w)
check("own name in other case is fine (not 'already used')", "Saved" in flash(p1))

# ---------------------------------------------------------------- the add form is the same form
fam = p1.get(B + "/family").text
check("add form unchanged: heading, next field, Add button, privacy line", "Add a family member" in fam and 'name="next"' in fam
      and ">Add</button>" in fam and "Only you can see this list." in fam)
r = P(p1, "/family/add", {"name": "Nani", "relation": "other", "relation_other": "Grandmother", "next": "/visits"})
check("add with Other words and next= still goes back to the booking", "/visits" in loc(r), loc(r))
w = [x for x in writes() if x["table"] == "family_members" and x["method"] == "POST"][-1]
check("... add sends no empty Other words (as before)", w["body"].get("relation_other") == "Grandmother" and "sex_other" not in w["body"], w)

# ---------------------------------------------------------------- database file, Hindi
sql = open(os.path.join(ROOT, "supabase/migrations/20261228180000_vaccines_follow_family_name.sql")).read()
check("migration: patients may update only `person` on their vaccine records", "grant update (person) on public.vaccinations to authenticated;" in sql)
d = json.loads(A.hi_json())
miss = [en for en, _ in FE.HI_PAIRS if H._hash(en) not in d]
check("Hindi: every new line has Hindi", not miss, miss)
r = subprocess.run(["node", os.path.join(HERE, "famedit_pw.js")], capture_output=True, text=True, timeout=180, env=dict(os.environ, FID=riya))
for line in r.stdout.splitlines():
    if line.startswith(("OK ", "NO ")):
        check("browser: " + line[3:], line.startswith("OK "), line)
if r.returncode or not r.stdout.strip():
    check("browser test ran", False, r.stderr[-800:])
print(f"\n{ok} passed, {fail} failed")
