"""The old "Explain every line" / "What my prescription means" pages (27-28 Dec 2026) were removed on 2026-12-28 at the
owner's request ("जब आस्क एआई कर रहा है तो ये क्यों डाला ... ये चीज़ हटा दो ... कोई भी डुप्लीकेट चीज़ मत रखो ऐप में"): Ask AI is the
one place to ask about a report or a prescription. Old links (in notifications or bookmarks) open Ask AI instead."""
from urllib.parse import quote

import ak_app as A
from ak_app import app


@app.route("/reports/<int:rid>/read", methods=["GET", "POST"])
@A.authed
def read_report(rid):
    return A.redirect(f"/helper?report={int(rid)}")


@app.route("/notes/<int:bid>/read", methods=["GET", "POST"])
@A.authed
def read_notes(bid):
    return A.redirect("/helper?q=" + quote("Please explain my prescription in simple words."))
