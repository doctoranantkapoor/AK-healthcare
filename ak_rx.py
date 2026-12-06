"""Medicine interaction alerts (2026-12-03, the owner asked for them after the 27-app comparison).

A short, hand-checked list of well-known serious pairs (blood thinners with painkillers, sildenafil with nitrates,
lithium, methotrexate, statins with clarithromycin, serotonin syndrome, opioids with sleeping pills ...), plus the
same medicine twice (paracetamol in Dolo and a cold tablet) and two medicines of the same kind (two NSAIDs).
Common Indian brand names are mapped to their generic names. Not a complete list: the doctor and pharmacist decide.

No-blame rule: the patient is never told to take, stop or change anything. The card on /meds says to keep taking
every medicine as prescribed and to show the pair to the doctor or pharmacist. Doctors see the same checks live while
writing a prescription (/notes/<booking>/write, via /api/rx-check), against the patient's own pre-visit medicine list.
Doctors can read the whole list at /rx-pairs to check it.
"""
import re

from flask import g, jsonify, request

import ak_app as A
from ak_app import app, esc

# ---------------------------------------------------------------- generic names (and other spellings)
GENERIC = {
    "paracetamol": ("paracetamol", "acetaminophen"),
    "aspirin": ("aspirin", "acetylsalicylic acid"),
    "clopidogrel": ("clopidogrel",), "prasugrel": ("prasugrel",), "ticagrelor": ("ticagrelor",),
    "warfarin": ("warfarin",), "acenocoumarol": ("acenocoumarol", "nicoumalone"), "apixaban": ("apixaban",),
    "rivaroxaban": ("rivaroxaban",), "dabigatran": ("dabigatran",),
    "ibuprofen": ("ibuprofen",), "diclofenac": ("diclofenac",), "naproxen": ("naproxen",), "aceclofenac": ("aceclofenac",),
    "ketorolac": ("ketorolac",), "mefenamic acid": ("mefenamic",), "etoricoxib": ("etoricoxib",), "piroxicam": ("piroxicam",),
    "nimesulide": ("nimesulide",), "indomethacin": ("indomethacin",), "celecoxib": ("celecoxib",), "ketoprofen": ("ketoprofen",),
    "metronidazole": ("metronidazole",), "fluconazole": ("fluconazole",), "itraconazole": ("itraconazole",),
    "ketoconazole": ("ketoconazole",), "co-trimoxazole": ("co trimoxazole", "cotrimoxazole", "sulfamethoxazole", "trimethoprim"),
    "ciprofloxacin": ("ciprofloxacin",), "levofloxacin": ("levofloxacin",), "ofloxacin": ("ofloxacin",), "norfloxacin": ("norfloxacin",),
    "doxycycline": ("doxycycline",), "tetracycline": ("tetracycline",),
    "clarithromycin": ("clarithromycin",), "erythromycin": ("erythromycin",), "linezolid": ("linezolid",),
    "rifampicin": ("rifampicin", "rifampin"), "amiodarone": ("amiodarone",), "verapamil": ("verapamil",), "digoxin": ("digoxin",),
    "sildenafil": ("sildenafil",), "tadalafil": ("tadalafil",), "vardenafil": ("vardenafil",),
    "glyceryl trinitrate": ("glyceryl trinitrate", "nitroglycerin", "nitroglycerine"),
    "isosorbide": ("isosorbide",), "nicorandil": ("nicorandil",),
    "enalapril": ("enalapril",), "ramipril": ("ramipril",), "lisinopril": ("lisinopril",), "perindopril": ("perindopril",),
    "captopril": ("captopril",), "telmisartan": ("telmisartan",), "losartan": ("losartan",), "olmesartan": ("olmesartan",),
    "valsartan": ("valsartan",), "irbesartan": ("irbesartan",),
    "spironolactone": ("spironolactone",), "eplerenone": ("eplerenone",), "amiloride": ("amiloride",),
    "potassium supplement": ("potassium chloride", "potassium citrate"),
    "hydrochlorothiazide": ("hydrochlorothiazide",), "chlorthalidone": ("chlorthalidone",), "furosemide": ("furosemide", "frusemide"),
    "lithium": ("lithium",), "methotrexate": ("methotrexate",),
    "simvastatin": ("simvastatin",), "atorvastatin": ("atorvastatin",), "lovastatin": ("lovastatin",),
    "fluoxetine": ("fluoxetine",), "sertraline": ("sertraline",), "escitalopram": ("escitalopram",), "citalopram": ("citalopram",),
    "paroxetine": ("paroxetine",), "fluvoxamine": ("fluvoxamine",), "venlafaxine": ("venlafaxine",),
    "desvenlafaxine": ("desvenlafaxine",), "duloxetine": ("duloxetine",),
    "tramadol": ("tramadol",), "tapentadol": ("tapentadol",), "codeine": ("codeine",), "morphine": ("morphine",),
    "oxycodone": ("oxycodone",), "fentanyl": ("fentanyl",), "buprenorphine": ("buprenorphine",),
    "alprazolam": ("alprazolam",), "clonazepam": ("clonazepam",), "diazepam": ("diazepam",), "lorazepam": ("lorazepam",),
    "etizolam": ("etizolam",), "chlordiazepoxide": ("chlordiazepoxide",), "nitrazepam": ("nitrazepam",), "zolpidem": ("zolpidem",),
    "pregabalin": ("pregabalin",), "gabapentin": ("gabapentin",),
    "omeprazole": ("omeprazole",), "esomeprazole": ("esomeprazole",),
    "theophylline": ("theophylline", "aminophylline"),
    "glimepiride": ("glimepiride",), "gliclazide": ("gliclazide",), "glibenclamide": ("glibenclamide", "glyburide"),
    "glipizide": ("glipizide",),
    "allopurinol": ("allopurinol",), "febuxostat": ("febuxostat",), "azathioprine": ("azathioprine",),
    "mercaptopurine": ("mercaptopurine",), "colchicine": ("colchicine",), "tizanidine": ("tizanidine",),
    "levothyroxine": ("levothyroxine", "thyroxine"),
    "calcium": ("calcium",), "iron": ("iron", "ferrous", "ferric"), "antacid": ("antacid", "aluminium hydroxide",
                                                                             "aluminum hydroxide", "magnesium hydroxide"),
    "sucralfate": ("sucralfate",), "domperidone": ("domperidone",),
    "tamsulosin": ("tamsulosin",), "prazosin": ("prazosin",), "doxazosin": ("doxazosin",), "terazosin": ("terazosin",),
    "alfuzosin": ("alfuzosin",), "carbamazepine": ("carbamazepine",), "phenytoin": ("phenytoin",),
    "birth control pill": ("ethinylestradiol", "ethinyl estradiol", "levonorgestrel", "desogestrel", "drospirenone",
                           "norethisterone", "oral contraceptive"),
}
# Salts that are also part of other medicines' names ("Atorvastatin Calcium"): they count only when nothing else matched.
SALTS = {"calcium"}

# ---------------------------------------------------------------- common Indian brand names -> generic names
BRANDS = {
    "ecosprin": ("aspirin",), "disprin": ("aspirin",), "loprin": ("aspirin",),
    "clopilet": ("clopidogrel",), "clopitab": ("clopidogrel",), "plavix": ("clopidogrel",), "deplatt": ("clopidogrel",),
    "brilinta": ("ticagrelor",),
    "warf": ("warfarin",), "uniwarfin": ("warfarin",), "acitrom": ("acenocoumarol",), "eliquis": ("apixaban",),
    "xarelto": ("rivaroxaban",), "pradaxa": ("dabigatran",),
    "brufen": ("ibuprofen",), "ibugesic": ("ibuprofen",), "combiflam": ("ibuprofen", "paracetamol"),
    "voveran": ("diclofenac",), "voltaren": ("diclofenac",), "zerodol": ("aceclofenac",), "hifenac": ("aceclofenac",),
    "meftal": ("mefenamic acid",), "naprosyn": ("naproxen",), "nise": ("nimesulide",), "nimulid": ("nimesulide",),
    "sumo": ("nimesulide", "paracetamol"), "etoshine": ("etoricoxib",), "dolonex": ("piroxicam",), "ketorol": ("ketorolac",),
    "dolo": ("paracetamol",), "crocin": ("paracetamol",), "calpol": ("paracetamol",), "pacimol": ("paracetamol",),
    "saridon": ("paracetamol",), "sinarest": ("paracetamol",), "ultracet": ("tramadol", "paracetamol"),
    "sorbitrate": ("isosorbide",), "monotrate": ("isosorbide",), "ismo": ("isosorbide",),
    "nitrocontin": ("glyceryl trinitrate",), "angised": ("glyceryl trinitrate",), "nikoran": ("nicorandil",),
    "korandil": ("nicorandil",),
    "viagra": ("sildenafil",), "manforce": ("sildenafil",), "penegra": ("sildenafil",), "suhagra": ("sildenafil",),
    "tadacip": ("tadalafil",), "megalis": ("tadalafil",), "cialis": ("tadalafil",),
    "envas": ("enalapril",), "cardace": ("ramipril",), "listril": ("lisinopril",), "coversyl": ("perindopril",),
    "telma": ("telmisartan",), "losar": ("losartan",), "repace": ("losartan",), "olmezest": ("olmesartan",),
    "valzaar": ("valsartan",),
    "aldactone": ("spironolactone",), "lasilactone": ("furosemide", "spironolactone"), "eptus": ("eplerenone",),
    "potklor": ("potassium supplement",),
    "licab": ("lithium",), "lithosun": ("lithium",),
    "folitrax": ("methotrexate",), "imutrex": ("methotrexate",), "septran": ("co-trimoxazole",), "bactrim": ("co-trimoxazole",),
    "atorva": ("atorvastatin",), "storvas": ("atorvastatin",), "atorlip": ("atorvastatin",), "lipitor": ("atorvastatin",),
    "simvotin": ("simvastatin",), "zocor": ("simvastatin",),
    "claribid": ("clarithromycin",), "althrocin": ("erythromycin",), "forcan": ("fluconazole",), "zocon": ("fluconazole",),
    "canditral": ("itraconazole",), "itaspor": ("itraconazole",),
    "nexito": ("escitalopram",), "cipralex": ("escitalopram",), "fludac": ("fluoxetine",), "prozac": ("fluoxetine",),
    "serta": ("sertraline",), "zoloft": ("sertraline",), "pexep": ("paroxetine",), "duzela": ("duloxetine",),
    "venlor": ("venlafaxine",), "fluvoxin": ("fluvoxamine",),
    "tramazac": ("tramadol",), "contramal": ("tramadol",), "tapal": ("tapentadol",),
    "lizolid": ("linezolid",), "linospan": ("linezolid",),
    "omez": ("omeprazole",), "nexpro": ("esomeprazole",), "esoz": ("esomeprazole",),
    "lanoxin": ("digoxin",), "cordarone": ("amiodarone",), "tachyra": ("amiodarone",), "calaptin": ("verapamil",),
    "deriphyllin": ("theophylline",), "ciplox": ("ciprofloxacin",), "cifran": ("ciprofloxacin",),
    "alprax": ("alprazolam",), "restyl": ("alprazolam",), "rivotril": ("clonazepam",), "clonotril": ("clonazepam",),
    "lonazep": ("clonazepam",), "valium": ("diazepam",), "calmpose": ("diazepam",), "ativan": ("lorazepam",),
    "etizola": ("etizolam",), "zolfresh": ("zolpidem",), "lyrica": ("pregabalin",), "pregeb": ("pregabalin",),
    "gabapin": ("gabapentin",),
    "amaryl": ("glimepiride",), "glimy": ("glimepiride",), "diamicron": ("gliclazide",), "reclide": ("gliclazide",),
    "daonil": ("glibenclamide",), "glynase": ("glipizide",),
    "zyloric": ("allopurinol",), "azoran": ("azathioprine",), "zycolchin": ("colchicine",),
    "sirdalud": ("tizanidine",), "tizan": ("tizanidine",),
    "thyronorm": ("levothyroxine",), "eltroxin": ("levothyroxine",), "thyrox": ("levothyroxine",),
    "shelcal": ("calcium",), "calcimax": ("calcium",), "digene": ("antacid",), "gelusil": ("antacid",), "livogen": ("iron",),
    "domstal": ("domperidone",), "pan d": ("domperidone",), "rablet d": ("domperidone",), "razo d": ("domperidone",),
    "urimax": ("tamsulosin",), "minipress": ("prazosin",), "doxacard": ("doxazosin",),
    "r cin": ("rifampicin",), "forecox": ("rifampicin",),
    "ovral": ("birth control pill",), "mala d": ("birth control pill",), "yasmin": ("birth control pill",),
    "novelon": ("birth control pill",),
}

# ---------------------------------------------------------------- groups
ANTICOAG = {"warfarin", "acenocoumarol", "apixaban", "rivaroxaban", "dabigatran"}
VKA = {"warfarin", "acenocoumarol"}
NSAID = {"ibuprofen", "diclofenac", "naproxen", "aceclofenac", "ketorolac", "mefenamic acid", "etoricoxib", "piroxicam",
         "nimesulide", "indomethacin", "celecoxib", "ketoprofen"}
ANTIPLATELET = {"aspirin", "clopidogrel", "prasugrel", "ticagrelor"}
RAISE_WARFARIN = {"metronidazole", "fluconazole", "co-trimoxazole", "ciprofloxacin", "clarithromycin", "erythromycin", "amiodarone"}
PDE5 = {"sildenafil", "tadalafil", "vardenafil"}
NITRATE = {"glyceryl trinitrate", "isosorbide", "nicorandil"}
ACE_ARB = {"enalapril", "ramipril", "lisinopril", "perindopril", "captopril", "telmisartan", "losartan", "olmesartan",
           "valsartan", "irbesartan"}
RAISE_K = {"spironolactone", "eplerenone", "amiloride", "potassium supplement"}
THIAZIDE = {"hydrochlorothiazide", "chlorthalidone"}
STATIN = {"simvastatin", "atorvastatin", "lovastatin"}
STRONG_BLOCKER = {"clarithromycin", "erythromycin", "itraconazole", "ketoconazole"}
SEROTONIN = {"fluoxetine", "sertraline", "escitalopram", "citalopram", "paroxetine", "fluvoxamine", "venlafaxine",
             "desvenlafaxine", "duloxetine"}
OPIOID = {"tramadol", "tapentadol", "codeine", "morphine", "oxycodone", "fentanyl", "buprenorphine"}
SEDATIVE = {"alprazolam", "clonazepam", "diazepam", "lorazepam", "etizolam", "chlordiazepoxide", "nitrazepam", "zolpidem",
            "pregabalin", "gabapentin"}
SULFONYLUREA = {"glimepiride", "gliclazide", "glibenclamide", "glipizide"}
BINDERS = {"calcium", "iron", "antacid", "sucralfate"}
QUINOLONE_TETRA = {"ciprofloxacin", "levofloxacin", "ofloxacin", "norfloxacin", "doxycycline", "tetracycline"}
QT_BLOCKER = {"clarithromycin", "erythromycin", "ketoconazole", "itraconazole", "fluconazole"}
ALPHA = {"tamsulosin", "prazosin", "doxazosin", "terazosin", "alfuzosin"}
INDUCER = {"rifampicin", "carbamazepine", "phenytoin"}

# ---------------------------------------------------------------- why (plain words; Hindi in ak_home.HI_PAIRS)
W_BLEED = "Higher risk of bleeding."
W_BP = "Can make blood pressure drop too low."
W_K = "Can raise potassium in the blood too much."
W_KIDNEY = "Can harm the kidneys and make the blood pressure medicine work less well."
W_LITHIUM = "Can raise lithium to a harmful level."
W_MTX = "Can make methotrexate harmful to the blood."
W_MUSCLE = "Can cause serious muscle damage."
W_SERO = "Can cause serotonin syndrome: shaking, fever, fast heartbeat, confusion."
W_CLOP = "Can make clopidogrel work less well."
W_DIG = "Can raise digoxin to a harmful level."
W_THEO = "Can raise theophylline to a harmful level."
W_BREATH = "Can cause deep sleepiness and slow breathing."
W_LOWSUGAR = "Can make blood sugar fall too low."
W_AZA = "Can make azathioprine harmful to the blood."
W_COLCH = "Can raise colchicine to a harmful level."
W_TIZ = "Can make blood pressure and heart rate drop a lot."
W_ABSORB = "Taken at the same time, one can stop the other from working well."
W_QT = "Can upset the heart's rhythm."
W_PILL = "Can make birth control pills fail."
W_THINNER_LESS = "Can make the blood thinner work less well."
W_PARA = "Paracetamol twice: too much paracetamol can harm the liver."
W_SAME = "The same medicine twice: too much of it can harm you."
W_NSAID2 = "Two painkillers of the same kind: higher risk of stomach bleeding and kidney harm."
W_SERO2 = "Two medicines for mood or nerves of the same kind: can cause serotonin syndrome."
W_SED2 = "Two sleeping or calming medicines: more sleepiness and slow breathing."
W_THIN2 = "Two blood thinners: higher risk of bleeding."

SERIOUS, CHECK = "serious", "check"
# (group A, group B, level, why, label of A, label of B)
RULES = (
    (ANTICOAG, NSAID, SERIOUS, W_BLEED, "Blood thinners", "NSAID painkillers"),
    (ANTICOAG, ANTIPLATELET, SERIOUS, W_BLEED, "Blood thinners", "Aspirin and other antiplatelets"),
    (VKA, RAISE_WARFARIN, SERIOUS, W_BLEED, "Warfarin, acenocoumarol", "Some antibiotics, antifungals, amiodarone"),
    (ANTIPLATELET, NSAID, CHECK, W_BLEED, "Aspirin and other antiplatelets", "NSAID painkillers"),
    (PDE5, NITRATE, SERIOUS, W_BP, "Sildenafil, tadalafil", "Nitrates, nicorandil"),
    (PDE5, ALPHA, CHECK, W_BP, "Sildenafil, tadalafil", "Alpha blockers (tamsulosin, prazosin)"),
    (ACE_ARB, RAISE_K, SERIOUS, W_K, "ACE inhibitors and ARBs", "Spironolactone, potassium"),
    (ACE_ARB, NSAID, CHECK, W_KIDNEY, "ACE inhibitors and ARBs", "NSAID painkillers"),
    ({"lithium"}, NSAID | ACE_ARB | THIAZIDE, SERIOUS, W_LITHIUM, "Lithium", "NSAIDs, ACE inhibitors, ARBs, thiazides"),
    ({"methotrexate"}, {"co-trimoxazole"}, SERIOUS, W_MTX, "Methotrexate", "Co-trimoxazole"),
    (STATIN, STRONG_BLOCKER, SERIOUS, W_MUSCLE, "Simvastatin, atorvastatin", "Clarithromycin, erythromycin, itraconazole"),
    (SEROTONIN, {"tramadol", "linezolid"}, SERIOUS, W_SERO, "SSRI/SNRI medicines", "Tramadol, linezolid"),
    ({"clopidogrel"}, {"omeprazole", "esomeprazole"}, CHECK, W_CLOP, "Clopidogrel", "Omeprazole, esomeprazole"),
    ({"digoxin"}, {"amiodarone", "verapamil", "clarithromycin"}, SERIOUS, W_DIG, "Digoxin", "Amiodarone, verapamil, clarithromycin"),
    ({"theophylline"}, {"ciprofloxacin", "clarithromycin", "erythromycin", "fluvoxamine"}, SERIOUS, W_THEO,
     "Theophylline", "Ciprofloxacin, clarithromycin, erythromycin, fluvoxamine"),
    (OPIOID, SEDATIVE, SERIOUS, W_BREATH, "Opioid painkillers", "Sleeping and calming medicines, pregabalin"),
    (SULFONYLUREA, {"fluconazole", "co-trimoxazole", "clarithromycin"}, CHECK, W_LOWSUGAR,
     "Sulfonylureas (glimepiride, gliclazide)", "Fluconazole, co-trimoxazole, clarithromycin"),
    ({"azathioprine", "mercaptopurine"}, {"allopurinol", "febuxostat"}, SERIOUS, W_AZA, "Azathioprine", "Allopurinol, febuxostat"),
    ({"colchicine"}, STRONG_BLOCKER, SERIOUS, W_COLCH, "Colchicine", "Clarithromycin, erythromycin, itraconazole"),
    ({"tizanidine"}, {"ciprofloxacin", "fluvoxamine"}, SERIOUS, W_TIZ, "Tizanidine", "Ciprofloxacin, fluvoxamine"),
    ({"levothyroxine"}, BINDERS, CHECK, W_ABSORB, "Levothyroxine", "Calcium, iron, antacids"),
    (QUINOLONE_TETRA, BINDERS, CHECK, W_ABSORB, "Ciprofloxacin, doxycycline and similar", "Calcium, iron, antacids"),
    ({"domperidone"}, QT_BLOCKER, SERIOUS, W_QT, "Domperidone", "Clarithromycin, erythromycin, azole antifungals"),
    (INDUCER, {"birth control pill"}, SERIOUS, W_PILL, "Rifampicin, carbamazepine, phenytoin", "Birth control pills"),
    ({"rifampicin"}, ANTICOAG, SERIOUS, W_THINNER_LESS, "Rifampicin", "Blood thinners"),
)
# Two different medicines from the same group.
SAME_KIND = ((NSAID, SERIOUS, W_NSAID2, "NSAID painkillers"), (SEROTONIN, SERIOUS, W_SERO2, "SSRI/SNRI medicines"),
             (SEDATIVE, CHECK, W_SED2, "Sleeping and calming medicines"), (ANTICOAG, SERIOUS, W_THIN2, "Blood thinners"))

_KEYS = sorted([(" " + re.sub(r"[^a-z]+", " ", k).strip() + " ", gens) for k, gens in BRANDS.items()]
               + [(" " + re.sub(r"[^a-z]+", " ", s).strip() + " ", (gen,)) for gen, spell in GENERIC.items() for s in spell],
               key=lambda kv: -len(kv[0]))
_SKIN = re.compile(r"\b(gel|cream|ointment|lotion|eye drops?|ear drops?|mouthwash)\b", re.I)


def generics(name):
    """The generic names a medicine's name points to ('Ecosprin 75' -> {'aspirin'}). Creams and gels are skipped."""
    if not name or _SKIN.search(name):
        return set()
    padded = " " + re.sub(r"[^a-z]+", " ", name.lower()).strip() + " "
    found = set()
    for key, gens in _KEYS:
        if key in padded:
            found.update(gens)
    if found - SALTS:
        found -= SALTS
    return found


def check(names):
    """Pairs that can affect each other. names: the medicine names as written. Returns
    [{"a": name, "b": name, "level": "serious"|"check", "why": sentence}], serious first, each pair once."""
    meds = []
    seen_names = set()
    for n in names:
        n = (n or "").strip()
        if n and n.lower() not in seen_names:
            seen_names.add(n.lower())
            meds.append((n, generics(n)))
    out, done = [], set()

    def add(a, b, level, why):
        key = (min(a.lower(), b.lower()), max(a.lower(), b.lower()), why)
        if key not in done:
            done.add(key)
            out.append({"a": a, "b": b, "level": level, "why": why})

    for i in range(len(meds)):
        for j in range(i + 1, len(meds)):
            (na, ga), (nb, gb) = meds[i], meds[j]
            if not ga or not gb:
                continue
            for gen in sorted(ga & gb):
                add(na, nb, SERIOUS if gen == "paracetamol" else CHECK, W_PARA if gen == "paracetamol" else W_SAME)
            for grp, level, why, _ in SAME_KIND:
                if (ga & grp) and (gb & grp) and (ga & grp) != (gb & grp):
                    add(na, nb, level, why)
            for x, y, level, why, _, _ in RULES:
                if (ga & x and gb & y) or (ga & y and gb & x):
                    add(na, nb, level, why)
    out.sort(key=lambda r: r["level"] != SERIOUS)
    return out


def alert_rows(found):
    return "".join(
        f'<div class="rxa {r["level"]}"><span class="chip {"bad" if r["level"] == SERIOUS else "warn"}">'
        f'{"Serious" if r["level"] == SERIOUS else "Ask about it"}</span>'
        f'<div><b>{esc(r["a"])}</b> <span class="muted">+</span> <b>{esc(r["b"])}</b><div class="sm">{esc(r["why"])}</div></div></div>'
        for r in found)


RX_CSS = """<style>.rxa{display:flex;gap:10px;align-items:flex-start;padding:10px 0;border-top:1px solid var(--line)}
.rxa:first-of-type{border-top:0}.rxa .chip{flex:none;margin-top:2px}.rxcard{border-left:4px solid var(--brand)}
.rxlist td,.rxlist th{text-align:left;padding:8px 6px;border-top:1px solid var(--line);vertical-align:top;font-size:14px}
.rxlist{border-collapse:collapse;width:100%}</style>"""


def meds_card(meds):
    """The card on /meds (patients). Empty when nothing on the list can affect anything else."""
    found = check([m["name"] for m in meds if m.get("active", True)])
    if not found:
        return ""
    return (RX_CSS + '<div class="card rxcard" id="rx"><h3>Medicines that can affect each other</h3>'
            '<p class="sm"><b>Keep taking every medicine as your doctor prescribed. Do not stop or change any of them yourself.</b> '
            '<span>Show this to your doctor or pharmacist. Doctors sometimes give these together on purpose and check you with tests.</span></p>'
            + alert_rows(found)
            + '<div class="row"><a class="btn sm" href="/doctor">Ask your doctor</a></div>'
            '<p class="muted sm">This checks common serious pairs only. It does not know every medicine.</p></div>')


@app.post("/api/rx-check")
@A.authed
def rx_check_api():
    """Used live by the doctor's prescription writer. Body: {"names": [...]}."""
    names = (request.get_json(silent=True) or {}).get("names") or []
    names = [str(n)[:120] for n in names if isinstance(n, str)][:40]
    return jsonify({"found": check(names)})


# Live check in the doctor's prescription writer: medicines being written + the patient's own list from the pre-visit form.
WRITER_JS = """<script>(function(){var box=document.getElementById('rxlive');if(!box)return;var t=null;
function names(){var a=[].slice.call(document.querySelectorAll('input[name$="_name"]')).map(function(i){return i.value.trim()}).filter(Boolean);
var now=(box.getAttribute('data-now')||'').split(/[,\\n;]+/).map(function(s){return s.trim()}).filter(Boolean);return a.concat(now);}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function run(){fetch('/api/rx-check',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({names:names()})})
.then(function(r){return r.json()}).then(function(d){var f=d.found||[];if(!f.length){box.hidden=true;box.innerHTML='';return;}
box.hidden=false;box.innerHTML='<h3>Medicines that can affect each other</h3>'+f.map(function(r){return '<div class="rxa"><span class="chip '+(r.level=='serious'?'bad':'warn')+'">'+(r.level=='serious'?'Serious':'Check')+'</span><div><b>'+esc(r.a)+'</b> + <b>'+esc(r.b)+'</b><div class="sm">'+esc(r.why)+'</div></div></div>'}).join('')+'<p class="muted sm">Includes the medicines the patient listed in the pre-visit form. Common serious pairs only: use your own judgement.</p>';})
.catch(function(){});}
document.addEventListener('input',function(e){if(e.target.name&&/_name$/.test(e.target.name)){clearTimeout(t);t=setTimeout(run,500);}});run();})();</script>"""


def writer_box(current_meds_text):
    return RX_CSS + f'<div class="card rxcard" id="rxlive" hidden data-now="{esc(current_meds_text or "")}"></div>'


@app.get("/rx-pairs")
@A.authed
def rx_pairs():
    """The whole list, for the clinic's doctors to check."""
    if (g.user.get("email") or "").lower() not in A.OWNER_EMAILS:
        return A.go("/", "Only the clinic's doctors can open this page.", True)
    rows = "".join(f'<tr><td>{esc(la)}</td><td>{esc(lb)}</td><td><span class="chip {"bad" if lv == SERIOUS else "warn"}">'
                   f'{"Serious" if lv == SERIOUS else "Check"}</span></td><td>{esc(w)}</td></tr>' for _, _, lv, w, la, lb in RULES)
    rows += "".join(f'<tr><td colspan="2">Two different {esc(lab)}</td><td><span class="chip {"bad" if lv == SERIOUS else "warn"}">'
                    f'{"Serious" if lv == SERIOUS else "Check"}</span></td><td>{esc(w)}</td></tr>' for _, lv, w, lab in SAME_KIND)
    rows += f'<tr><td colspan="2">Paracetamol in two medicines</td><td><span class="chip bad">Serious</span></td><td>{esc(W_PARA)}</td></tr>'
    brands = ", ".join(f"{b.title()} ({', '.join(g_)})" for b, g_ in sorted(BRANDS.items()))
    body = ("<h2>Medicine pairs the app checks</h2>"
            '<p class="muted">Patients see these on their medicine list; you see them while writing a prescription. '
            'Tell the developer about anything to add, remove or reword.</p>'
            + RX_CSS + f'<div class="card" style="overflow-x:auto"><table class="rxlist"><tr><th>Medicine</th><th>With</th><th>Level</th><th>What the patient reads</th></tr>{rows}</table></div>'
            f'<details class="card"><summary><h3>Brand names it knows ({len(BRANDS)})</h3></summary><p class="sm">{esc(brands)}</p></details>')
    return A.page(body, None, True)
