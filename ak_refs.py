"""Medical reference sites for the clinic's doctors (/refs) and a "more trusted reading" card for patients.

From the owner's screenshots (2026-12-06) of the best healthcare websites: UpToDate, OpenEvidence, PubMed, Cochrane
(clinicians' references), Drugs.com (interactions), MoHFW (India's official advisories); Mayo Clinic, Cleveland Clinic,
MedlinePlus for patients. These are plain links: the app sends nothing to these sites. The PubMed box sends only the words
typed into it, straight from the doctor's browser.
Patients never get a medicine site here (no-blame rule): only general health reading, with "ask your doctor".
"""
from flask import g

import ak_app as A
import ak_home
from ak_app import app

I_REF = "M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 19V5M10 9a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M14.2 10.8L16 12.6"

DOCTOR_SITES = [
    ("https://www.uptodate.com", "UpToDate", "Disease summaries and treatment guidance. Needs a subscription."),
    ("https://www.openevidence.com", "OpenEvidence", "Answers drawn from medical studies, with the sources. Sign up as a doctor."),
    ("https://pubmed.ncbi.nlm.nih.gov", "PubMed", "Medical research papers. Free."),
    ("https://www.cochranelibrary.com", "Cochrane Library", "Systematic reviews of treatments."),
    ("https://www.drugs.com/drug_interactions.html", "Drugs.com interaction checker", "Medicine pairs, doses and side effects."),
    ("https://www.mohfw.gov.in", "Ministry of Health and Family Welfare", "India's official advisories, programmes and schedules."),
]
PATIENT_SITES = [
    ("https://medlineplus.gov", "MedlinePlus", "From the U.S. National Library of Medicine."),
    ("https://www.mayoclinic.org/diseases-conditions", "Mayo Clinic", "Diseases and conditions, explained by a hospital."),
    ("https://my.clevelandclinic.org/health", "Cleveland Clinic", "Health library from a hospital."),
    ("https://www.mohfw.gov.in", "Ministry of Health and Family Welfare", "Government of India health advice."),
]


def ext_rows(sites, icon=ak_home.I_GLOBE):
    """Tappable rows that open another website in a new tab."""
    html = ak_home.rows([(u, icon, t, line) for u, t, line in sites])
    return html.replace('<a class="mrow" href="https', '<a class="mrow" target="_blank" rel="noopener" href="https')


def is_owner():
    u = getattr(g, "user", None) or {}
    return (u.get("email") or "").lower() in A.OWNER_EMAILS


@app.get("/refs")
@A.authed
def refs():
    if not is_owner():
        return A.go("/", "Only the clinic's doctors can open this page.", True)
    body = ("<h2>Medical reference sites</h2>"
            '<p class="muted">Quick links for checking a disease, a study or a medicine pair.</p>'
            '<div class="card"><h3>Search PubMed</h3>'
            '<form class="form" method="get" action="https://pubmed.ncbi.nlm.nih.gov/" target="_blank" rel="noopener">'
            '<label>Words to search<input name="term" maxlength="200" required placeholder="dengue platelet transfusion"></label>'
            '<button class="btn">Search</button></form>'
            '<p class="muted sm">Opens PubMed in a new tab. Never type a patient\'s name, phone or other details.</p></div>'
            + ak_home.sec("Sites") + ext_rows(DOCTOR_SITES, I_REF)
            + '<p class="muted sm">These sites are run by other organisations. The app sends them nothing.</p>')
    return A.page(body, "/", True)


def patient_card():
    """Under the articles list: trusted reading from hospitals and the government."""
    return (ak_home.sec("More trusted reading") + ext_rows(PATIENT_SITES)
            + '<p class="muted sm">These sites are in English. For your own treatment, always ask your doctor.</p>')


def clinic_row():
    return ("/refs", I_REF, "Medical reference sites", "UpToDate, PubMed, Cochrane, Drugs.com and more")


A.PAGE_ICONS.setdefault("/refs", I_REF)
A.PAGE_SUBS.setdefault("/refs", "Quick links for checking a disease, a study or a medicine pair.")
A.TAB_GROUPS["/"] = tuple(A.TAB_GROUPS["/"]) + ("refs",)
