"""Change a family member's details (owner 2026-12-28: "Yes", the first gap of detail audit 12).

/family listed members with only Remove: a wrong name, relation, sex or date of birth meant removing the person and
adding them again, and their vaccine records stayed under the old name. MyChart and the NHS App let you edit a
linked person. Now each member has Change → /family/<id>/edit (the same form, filled in) → Save changes.
Vaccine records hang on the person's name (vaccinations.person), so a new name moves them too
(migration 20261228180000_vaccines_follow_family_name grants update of `person`; the "vaccines: own" policy already
limits it to the patient's own rows). Bookings keep the name they were made with (they are the clinic's record).
"""
import json

from flask import g, request

import ak_app as A
import ak_find as F
import ak_tools as T
from ak_app import app

CSS = ".fam-act{display:flex;gap:6px;flex-shrink:0;align-items:center}"
A.CSS_PARTS.append(CSS)
A.PAGE_ICONS.setdefault("/family/", A.PAGE_ICONS.get("/family"))
A.PAGE_SUBS.setdefault("/family/", "Fix a name, relation or date of birth.")
F.SUB = F.SUB + ((r"/family/\d+/edit", "/family", "My family"),)  # back link "← My family"


def _mine(fid):
    return next((m for m in T.members() if m["id"] == fid), None)


@app.get("/family/<int:fid>/edit")
@A.authed
def family_edit_page(fid):
    m = _mine(fid)
    if not m:
        return A.go("/family", "That person was not found.", True)
    body = "<h2>Change family member</h2>" + T.member_form(m)
    return A.page(body, "/account", True)


@app.post("/family/<int:fid>/edit")
@A.authed
def family_edit(fid):
    fam = T.members()
    m = next((x for x in fam if x["id"] == fid), None)
    if not m:
        return A.go("/family", "That person was not found.", True)
    back = f"/family/{fid}/edit"
    row, err = T.member_row(request.form)
    if err:
        return A.go(back, err, True)
    low = row["name"].lower()
    if low == "me" or any(x["id"] != fid and x["name"].lower() == low for x in fam):
        # two people with one name would mix their vaccine records
        return A.go(back, "You already have someone with this name. Please use another name.", True)
    uid, old = g.user["id"], m["name"]
    r = A.http("PATCH", "/rest/v1/family_members", g.user["token"], params={"id": f"eq.{fid}", "user_id": f"eq.{uid}"},
               data=json.dumps(row), headers={"Prefer": "return=minimal"})
    if r.status_code == 401:
        raise A.Fail("Please sign in again.", 401)
    if not r.ok:
        return A.go(back, "Could not save. Try again.", True)
    if row["name"] != old:
        try:
            A.db("PATCH", "vaccinations", {"user_id": f"eq.{uid}", "person": f"eq.{old}"}, body={"person": row["name"]},
                 prefer="return=minimal")
        except A.Fail as x:
            if x.status == 401:
                raise
            return A.go("/family", "Saved. The vaccine records still show the old name.", True)
    return A.go("/family", "Saved")


# ------------------------------------------------------------------ Hindi (merged only where the app has none yet)
HI_PAIRS = (
    ("Change", "बदलें"),
    ("Your family", "आपका परिवार"),
    ("Change family member", "परिवार के सदस्य की जानकारी बदलें"),
    ("Change details", "जानकारी बदलें"),
    ("Save changes", "बदलाव सेव करें"),
    ("Fix a name, relation or date of birth.", "नाम, रिश्ता या जन्म की तारीख ठीक करें।"),
    ("Their vaccine records move to the new name too. Bookings already made keep the name they were made with.",
     "उनके टीकों का रिकॉर्ड भी नए नाम पर चला जाएगा। जो बुकिंग पहले हो चुकी हैं, उनमें पुराना नाम ही रहेगा।"),
    ("That person was not found.", "यह व्यक्ति नहीं मिला।"),
    ("You already have someone with this name. Please use another name.",
     "इस नाम से एक व्यक्ति पहले से है। कृपया कोई दूसरा नाम लिखें।"),
    ("Saved. The vaccine records still show the old name.", "सेव हो गया। टीकों के रिकॉर्ड में अभी पुराना नाम दिख रहा है।"),
)


def _merge():
    import ak_home as HH  # noqa: PLC0415
    have = set()
    for part in (A.HI_0, A.HI_1, A.HI_2, A.HI_3, HH.HI, __import__("ak_hisimple").HI):
        have |= set(json.loads(part))
    d = json.loads(HH.HI)
    for en, hi in HI_PAIRS:
        if HH._hash(en) not in have:
            d[HH._hash(en)] = hi
    HH.HI = json.dumps(d, ensure_ascii=False, separators=(",", ":"))


_merge()
