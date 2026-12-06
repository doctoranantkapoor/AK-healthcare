"""The public front page (signed out) and the "What do you need help with?" chooser on the /doctor hub.

Design compared on 2026-12-06 with clinic templates (Curely, MediPro, VitalCare), Cleveland Clinic, MedlinePlus, Practo
and 1mg: lead with the doctors and one clear Book button, a 3-step "how it works", small section labels, plain words,
red and white. No star ratings or reviews: the patients' ratings are private, and nothing may be invented.
"""
from flask import request

import ak_app as A
import ak_doctors as D
import ak_home as H

def _ico(d, cls="fr-i"):
    return (f'<span class="{cls}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{d}"/></svg></span>')


FRONT_CSS = """
.fr{display:flex;flex-direction:column;gap:30px}
.fr-eye{display:inline-flex;align-items:center;gap:7px;align-self:flex-start;font-size:12px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#B71C1C;background:#fff;border:1px solid #F6D5D5;border-radius:99px;padding:5px 12px}
.fr-eye::before{content:"";width:7px;height:7px;border-radius:50%;background:#D32F2F}
.fr-hero{display:flex;flex-direction:column;gap:12px;background:radial-gradient(120% 120% at 100% 0%,#F9D3D3 0,transparent 55%),linear-gradient(160deg,#fff 0%,#FDECEC 100%);border:1px solid var(--line);border-radius:28px;padding:24px 20px;box-shadow:var(--shadow)}
.fr-hero h1{font-size:clamp(32px,9vw,50px);line-height:1.04;letter-spacing:-.03em}.fr-hero h1 em{font-style:normal;color:#D32F2F}
.fr-hero .lead{font-size:17.5px;line-height:1.5;color:#4E3A3C}
.fr-cta{display:grid;grid-template-columns:1fr 1fr;gap:10px}.fr-cta .btn{min-height:54px;font-size:16.5px;border-radius:14px}
.fr-ticks{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:14px;font-weight:700;color:#6F5557}
.fr-ticks span::before{content:"✓ ";color:#D32F2F;font-weight:900}
.fr-docs{display:flex;align-items:center;gap:10px;background:#fff;border:1px solid var(--line);border-radius:16px;padding:10px 12px}
.fr-docs .stack{display:flex}.fr-docs .stack .dav{width:42px;height:42px;font-size:14px;border:3px solid #fff}.fr-docs .stack .dav+.dav{margin-left:-12px}
.fr-docs b{display:block;font-size:15px}.fr-docs small{color:var(--muted);font-size:13px}
.fr-sec{display:flex;flex-direction:column;gap:12px}.fr-sec>h2{font-size:clamp(24px,6.4vw,32px);line-height:1.15}
.fr-sec>.sub{color:var(--muted);margin-top:-6px}
.fr-doc{display:flex;flex-direction:column;gap:12px;background:#fff;border:1px solid var(--line);border-radius:22px;padding:18px;box-shadow:var(--shadow)}
.fr-doc .top{display:flex;align-items:center;gap:14px}.fr-doc .dav{width:64px;height:64px;font-size:22px}
.fr-doc .top b{font-size:19px;display:block}.fr-doc .top small{color:var(--muted);font-size:14px}
.fr-fees{display:flex;flex-direction:column;gap:6px}
.fr-fee{display:flex;justify-content:space-between;align-items:center;gap:10px;background:#FFF7F7;border:1px solid var(--line);border-radius:12px;padding:10px 12px;font-weight:700}
.fr-fee span{color:#4E3A3C}.fr-fee b{color:#B71C1C}
.fr-doc .row .btn{flex:1}
.fr-steps{list-style:none;margin:0;padding:0;display:grid;gap:10px;counter-reset:s}
.fr-steps li{counter-increment:s;display:flex;gap:14px;align-items:flex-start;background:#fff;border:1px solid var(--line);border-radius:18px;padding:14px}
.fr-steps li::before{content:counter(s);flex:none;width:36px;height:36px;border-radius:50%;background:linear-gradient(145deg,#E53935,#B71C1C);color:#fff;font-weight:900;display:grid;place-items:center;font-size:17px}
.fr-steps b{display:block;font-size:16.5px}.fr-steps small{color:var(--muted);font-size:14px;line-height:1.4}
.fr-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.fr-t{display:flex;flex-direction:column;gap:6px;background:#fff;border:1px solid var(--line);border-radius:18px;padding:14px;min-height:128px}
.fr-t b{font-size:15.5px;line-height:1.25}.fr-t small{color:var(--muted);font-size:13.5px;line-height:1.35}
.fr-i{width:42px;height:42px;border-radius:13px;background:#FDECEC;color:#D32F2F;display:grid;place-items:center;flex:none}.fr-i svg{width:23px;height:23px}
.fr-arts{display:grid;gap:10px}
.fr-end{background:linear-gradient(145deg,#D32F2F 0%,#B71C1C 100%);color:#fff;border-radius:26px;padding:26px 20px;text-align:center;display:flex;flex-direction:column;gap:10px;align-items:center}
.fr-end h2{color:#fff}.fr-end .btn{background:#fff;color:#B71C1C;box-shadow:none;min-height:52px;font-size:16.5px}.fr-end .btn.ghost{background:transparent;color:#fff;border:1px solid rgba(255,255,255,.75)}
.fr-sos{border:1.5px solid #B42318;border-radius:16px;padding:12px 16px;display:flex;justify-content:space-between;align-items:center;gap:12px;background:#fff}
@media (min-width:760px){.fr-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.fr-two{display:grid;grid-template-columns:1fr 1fr;gap:12px}.fr-steps{grid-template-columns:repeat(3,minmax(0,1fr))}.fr-steps li{flex-direction:column}.fr-cta{max-width:440px}}
"""


def _doc_card(key):
    name, role, _, _ = D.DOCS[key]
    facts = D.facts_line(key)
    fees = "".join(f'<div class="fr-fee"><span>{lab}</span><b>{A.rupees(fee)}</b></div>' for lab, fee, _h in D.book_opts(key))
    return (f'<div class="fr-doc"><div class="top">{D.avatar(key)}<div><b>{name}</b><small><span>{role}</span>'
            + (f" · {facts}" if facts else "") + "</small></div></div>"
            f'<div class="fr-fees">{fees}</div>'
            f'<div class="row"><a class="btn" href="/login?mode=up">Book</a><a class="btn ghost" href="/doctors/{key}">See profile</a></div></div>')


def _latest_articles():
    try:
        import ak_plus
        return ak_plus.art_get(status="eq.published", order="published_at.desc", limit="3",
                               select="id,title,summary,topic,doctor,status,published_at,updated_at")
    except Exception:
        return []


def landing3():
    trust = "<small>Video calls and clinic visits</small>"
    tiles = "".join(f'<div class="fr-t">{_ico(i)}<b>{t}</b><small>{d}</small></div>' for i, t, d in (
        (H.I_PILL, "Medicine reminders", "On your phone at each dose time, even when the app is closed."),
        (H.I_PULSE, "My readings", "Blood pressure, sugar, weight and more, with simple charts."),
        (H.I_CHAT, "Chat with your doctor", "Message your doctor after your visit, by text or voice."),
        (H.I_DOC, "Prescriptions and reports", "Your doctor's notes and your test reports in one place."),
        (H.I_HELP, "Ask a health question", "AI answers in simple words, and a doctor can check them."),
        (H.I_ID, "Emergency card", "Blood group, allergies and medicines, ready for a hospital."),
    ))
    arts = _latest_articles()
    art_html = ""
    if arts:
        import ak_plus
        art_html = ('<section class="fr-sec"><span class="fr-eye">From our doctors</span><h2>Health articles</h2>'
                    f'<div class="fr-arts">{"".join(ak_plus.art_card(a) for a in arts)}</div>'
                    '<a class="link" href="/articles">All articles →</a></section>')
    body = (
        '<div class="fr">'
        '<section class="fr-hero"><span class="fr-eye">Your clinic, online</span>'
        "<h1>Your doctor and dentist, <em>in your phone</em></h1>"
        '<p class="lead">See Dr. Anil Kapoor or Dr. Siddharth Kapoor by video call or at the clinic. '
        "Keep your medicines, readings and reports safe in one place.</p>"
        '<div class="fr-cta"><a class="btn" href="/login?mode=up">Create free account</a><a class="btn ghost" href="/login">Sign in</a></div>'
        f'<div class="fr-docs"><span class="stack">{D.avatar("anil")}{D.avatar("sid")}</span><div><b>Dr. Anil Kapoor · Dr. Siddharth Kapoor</b>{trust}</div></div>'
        '<div class="fr-ticks"><span>Private to you</span><span>No ads</span><span>Hindi and English</span></div></section>'
        '<section class="fr-sec"><span class="fr-eye">Our doctors</span><h2>Meet your doctors</h2>'
        f'<div class="fr-two">{_doc_card("anil")}{_doc_card("sid")}</div></section>'
        '<section class="fr-sec"><span class="fr-eye">How it works</span><h2>See a doctor in 3 steps</h2><ol class="fr-steps">'
        "<li><div><b>Choose a doctor and a time</b><small>A video call from home, or a visit to the clinic.</small></div></li>"
        + ("<li><div><b>Pay online</b><small>UPI, card or net banking. Your booking is confirmed at once.</small></div></li>" if A.CF_ON
           else "<li><div><b>Pay</b><small>Pay by UPI. The clinic confirms your booking.</small></div></li>") +
        "<li><div><b>Meet your doctor</b><small>Then read your prescription in the app and chat with your doctor for 7 days.</small></div></li>"
        "</ol></section>"
        '<section class="fr-sec"><span class="fr-eye">One app for your health</span><h2>Everything in one place</h2>'
        f'<div class="fr-grid">{tiles}</div></section>'
        + art_html +
        '<section class="fr-end"><h2>Start in one minute</h2><div>Free to join. You pay only when you book a doctor.</div>'
        '<div class="row" style="justify-content:center"><a class="btn" href="/login?mode=up">Create free account</a><a class="btn ghost" href="/login">Sign in</a></div></section>'
        '<div class="fr-sos"><div><b>Emergency?</b><div class="muted sm">Call 112 for an ambulance or police.</div></div><a class="btn emergency" href="tel:112">Call 112</a></div>'
        '<p class="muted sm" style="text-align:center">AI answers can be wrong and are not a diagnosis. Only your doctor decides your medicines. '
        '<a class="link" href="/privacy">How we protect your privacy</a></p>'
        "</div>"
    )
    return A.page(body)


# ------------------------------------------------------------------ "What do you need help with?" on the /doctor hub
PROBLEMS = (
    ("fever", "Fever, cough or cold", "anil"),
    ("bp", "BP, sugar or thyroid", "anil"),
    ("child", "My child is unwell", "anil"),
    ("stomach", "Stomach, skin or pain", "anil"),
    ("mind", "Stress, sleep or mood", "anil"),
    ("teeth", "Tooth pain or teeth", "sid"),
)
HELP_CSS = """
.need .chips{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.need .chips a{display:flex;align-items:center;justify-content:center;text-align:center;line-height:1.25;min-height:52px;padding:8px 10px;border-radius:14px;border:1.5px solid var(--line);background:#fff;color:var(--ink);font-weight:700;font-size:15px;text-decoration:none}
.need .chips a[aria-current]{border-color:#D32F2F;background:#FDECEC;color:#B71C1C}
.need .chips a.sos{grid-column:1/-1;border-color:#B42318;color:#B42318}
.need .pick{display:flex;flex-direction:column;gap:10px;background:#FFF7F7;border:1px solid #F6D5D5;border-radius:16px;padding:12px 14px}
.need .pick .who{display:flex;align-items:center;gap:12px}
"""
A.CSS_PARTS.append(FRONT_CSS + HELP_CSS)  # ships in the one cached style sheet (/app.css)


def problem_card():
    pick = request.args.get("for", "")
    chips = "".join(f'<a href="/doctor?for={k}#need"{" aria-current=true" if k == pick else ""}>{lab}</a>' for k, lab, _d in PROBLEMS)
    chips += '<a class="sos" href="tel:112">Chest pain, breathing trouble or fainting: call 112</a>'
    found = next((p for p in PROBLEMS if p[0] == pick), None)
    res = ""
    if found:
        k, lab, doc = found
        name, role, _, _ = D.DOCS[doc]
        extra = ('<a class="link" href="/mind">Or first do the private mood and stress check</a>' if k == "mind" else "")
        res = (f'<div class="pick"><div class="who">{D.avatar(doc)}<div><b>{name}</b><div class="muted sm"><span>{role}</span></div></div></div>'
               f'<div><span>{lab}</span>: <span>this doctor can help you.</span></div>'
               f'<div class="row">{D.book_btns(doc)}</div>{extra}'
               '<div class="muted sm">If it is very bad or sudden, call 112.</div></div>')
    return ('<div class="card need" id="need"><h3>What do you need help with?</h3>'
            '<p class="muted sm">Tap one and we show you the right doctor.</p>'
            f'<div class="chips">{chips}</div>{res}</div>')
