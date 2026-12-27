"""'Tap where it hurts': a realistic body (front and back) and a detailed head, split into small parts.

Only the touched part glows. The patient then picks what they feel there, and the Smart health check opens
pre-filled (for example "Toothache (teeth and gums)").

Drawing: a smooth body silhouette is painted with skin tones; each part is a simple polygon clipped to that
silhouette, so the outer edge stays smooth while the inside is split into many small, tappable parts.
Front views show the person facing you (their right is on your left); back views show their back.
"""
import json
from urllib.parse import quote

W = 240  # every drawing is symmetric around x = 120


def _mirror(pts):
    return [(W - x, y) for x, y in pts]


def _poly(pts):
    return "M" + " L".join(f"{x:g},{y:g}" for x, y in pts) + " Z"


def _smooth(pts):
    """Closed Catmull-Rom spline through the points, as cubic Bezier curves."""
    n = len(pts)
    d = f"M{pts[0][0]:g},{pts[0][1]:g}"
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:g},{p2[1]:g}"
    return d + " Z"


def _sym(half):
    """A closed outline from its right half (top to bottom, x >= 120) plus the mirrored left half."""
    return half + list(reversed(_mirror(half)))


# ------------------------------------------------------------------ whole body (viewBox 0 0 240 560)
TORSO_R = [(133, 76), (134, 90), (142, 97), (156, 101), (170, 105), (180, 110), (186, 118), (186, 128), (181, 138), (172, 148),
           (166, 158), (166, 175), (163, 195), (159, 215), (157, 232), (161, 250), (167, 268), (171, 288), (171, 305), (168, 330),
           (163, 360), (157, 390), (154, 404), (155, 420), (158, 442), (156, 465), (150, 490), (145, 512), (144, 526), (150, 538),
           (155, 547), (149, 553), (134, 553), (128, 548), (129, 530), (129, 512), (127, 485), (126, 455), (127, 425), (127, 405),
           (125, 380), (124, 350), (123, 325), (121, 310)]
ARM_R = [(172, 106), (184, 110), (192, 118), (196, 132), (197, 150), (197, 172), (198, 195), (199, 212), (201, 230), (203, 252),
         (203, 272), (200, 292), (199, 302), (203, 312), (205, 326), (204, 342), (200, 354), (194, 360), (188, 358), (185, 348),
         (184, 336), (181, 328), (178, 318), (182, 312), (185, 300), (184, 280), (182, 258), (180, 236), (178, 216), (176, 196),
         (174, 175), (172, 158), (170, 146), (168, 130), (168, 116)]
HEAD_R = [(120, 12), (132, 14), (141, 22), (145, 34), (146, 46), (144, 58), (140, 68), (132, 76), (126, 80), (120, 81)]

BODY_SHAPES = [_smooth(_sym(TORSO_R)), _smooth(ARM_R), _smooth(_mirror(ARM_R)), _smooth(_sym(HEAD_R)[:-1]),
               "M144,40 q7,-3 8,8 q-1,11 -8,9 Z", "M96,40 q-7,-3 -8,8 q1,11 8,9 Z"]

# (name with {S} for the side, symptom group, polygon on the viewer's right; mirrored copy gets the other side)
FRONT_PARTS = [
    ("Head and face", "zoom", [(80, 0), (160, 0), (160, 77), (80, 77)], None),
    ("Neck and throat", "throat", [(104, 77), (136, 77), (139, 101), (101, 101)], None),
    ("{S} shoulder", "joint", [(136, 77), (162, 92), (212, 96), (212, 140), (178, 140), (160, 118), (140, 109), (139, 101)], "m"),
    ("{S} side of the chest", "chest", [(120, 101), (139, 101), (140, 109), (160, 118), (178, 140), (170, 176), (120, 176)], "m"),
    ("{S} upper arm", "gen", [(178, 140), (215, 140), (215, 216), (170, 216)], "m"),
    ("{S} forearm", "gen", [(170, 216), (215, 216), (215, 302), (172, 302)], "m"),
    ("{S} hand and fingers", "gen", [(172, 302), (220, 302), (220, 370), (172, 370)], "m"),
    ("{S} elbow", "joint", ("e", 189, 216, 13, 13), "m"),
    ("{S} wrist", "joint", ("e", 192, 302, 13, 10), "m"),
    ("Upper middle of the stomach", "abd", [(107, 176), (133, 176), (133, 234), (107, 234)], None),
    ("Upper {s} side of the stomach", "abd", [(133, 176), (176, 176), (176, 234), (133, 234)], "m"),
    ("Lower middle of the stomach (below the navel)", "abd", [(107, 234), (133, 234), (133, 276), (107, 276)], None),
    ("Lower {s} side of the stomach", "abd", [(133, 234), (176, 234), (176, 276), (133, 276)], "m"),
    ("Groin", "gen", [(106, 276), (134, 276), (134, 312), (106, 312)], None),
    ("{S} hip", "joint", [(134, 276), (182, 276), (182, 312), (134, 312)], "m"),
    ("{S} thigh", "gen", [(120, 312), (185, 312), (185, 405), (120, 405)], "m"),
    ("{S} shin and calf", "gen", [(120, 405), (185, 405), (185, 524), (120, 524)], "m"),
    ("{S} foot and toes", "gen", [(120, 524), (185, 524), (185, 560), (120, 560)], "m"),
    ("{S} knee", "joint", ("e", 141, 405, 16, 16), "m"),
    ("{S} ankle", "joint", ("e", 139, 523, 14, 10), "m"),
]
BACK_PARTS = [
    ("Back of the head", "zoom", [(80, 0), (160, 0), (160, 77), (80, 77)], None),
    ("Back of the neck", "back", [(104, 77), (136, 77), (139, 101), (101, 101)], None),
    ("{S} shoulder", "joint", [(136, 77), (162, 92), (212, 96), (212, 140), (178, 140), (160, 118), (140, 109), (139, 101)], "m"),
    ("{S} shoulder blade", "back", [(120, 101), (139, 101), (140, 109), (160, 118), (178, 140), (170, 178), (120, 178)], "m"),
    ("{S} upper arm (back)", "gen", [(178, 140), (215, 140), (215, 216), (170, 216)], "m"),
    ("{S} forearm", "gen", [(170, 216), (215, 216), (215, 302), (172, 302)], "m"),
    ("Back of the {s} hand", "gen", [(172, 302), (220, 302), (220, 370), (172, 370)], "m"),
    ("{S} elbow", "joint", ("e", 189, 216, 13, 13), "m"),
    ("{S} wrist", "joint", ("e", 192, 302, 13, 10), "m"),
    ("Middle of the back (spine)", "back", [(106, 178), (134, 178), (134, 238), (106, 238)], None),
    ("{S} side of the back (kidney area)", "back", [(134, 178), (180, 178), (180, 250), (134, 250)], "m"),
    ("Lower back", "back", [(106, 238), (134, 238), (134, 250), (180, 250), (180, 282), (60, 282), (60, 250), (106, 250)], None),
    ("{S} buttock", "gen", [(120, 282), (185, 282), (185, 330), (120, 330)], "m"),
    ("Back of the {s} thigh", "gen", [(120, 330), (185, 330), (185, 405), (120, 405)], "m"),
    ("{S} calf", "gen", [(120, 405), (185, 405), (185, 524), (120, 524)], "m"),
    ("{S} heel", "gen", [(120, 524), (185, 524), (185, 560), (120, 560)], "m"),
    ("Back of the {s} knee", "joint", ("e", 141, 405, 16, 16), "m"),
    ("{S} ankle and heel cord", "joint", ("e", 139, 523, 14, 10), "m"),
]

FRONT_DECO = (
    # hair, small face, collarbones, chest, navel, hip lines, knees, fingers and toes
    '<path d="M95,38 Q93,12 120,10 Q147,12 145,38 Q141,24 120,22 Q99,24 95,38 Z" fill="#3B2A22"/>'
    '<path class="deco" d="M104,39 q6,-3 11,0 M125,39 q6,-3 11,0" stroke="#5a3d2e" stroke-width="1.4"/>'
    '<ellipse cx="110" cy="45" rx="3.2" ry="1.7" fill="#fff"/><ellipse cx="130" cy="45" rx="3.2" ry="1.7" fill="#fff"/>'
    '<circle cx="110" cy="45" r="1.3" fill="#4a3020"/><circle cx="130" cy="45" r="1.3" fill="#4a3020"/>'
    '<path class="deco" d="M120,47 l-2,9 h4"/><path d="M113,64 q7,4 14,0 q-7,2 -14,0 Z" fill="#c9645f"/>'
    '<path class="deco" d="M114,102 Q98,105 76,110 M126,102 Q142,105 164,110"/>'
    '<path class="deco" d="M118,150 Q100,160 80,148 M122,150 Q140,160 160,148"/>'
    '<circle cx="96" cy="146" r="1.8" fill="#b98472"/><circle cx="144" cy="146" r="1.8" fill="#b98472"/>'
    '<path class="deco" d="M120,162 V226" opacity=".5"/><ellipse cx="120" cy="236" rx="2.4" ry="3.4" fill="#c8957c"/>'
    '<path d="M74,272 Q120,262 166,272 L170,300 Q150,306 128,316 Q120,320 112,316 Q90,306 70,300 Z" fill="#8FA3B8" opacity=".9"/>'
    '<ellipse class="deco" cx="99" cy="405" rx="8" ry="10"/><ellipse class="deco" cx="141" cy="405" rx="8" ry="10"/>'
    '<path class="deco" d="M190,346 v10 M195,344 v12 M200,340 v10 M50,346 v10 M45,344 v12 M40,340 v10"/>'
    '<path class="deco" d="M136,548 v-6 M141,549 v-6 M146,549 v-5 M104,548 v-6 M99,549 v-6 M94,549 v-5"/>'
)
BACK_DECO = (
    '<path d="M95,40 Q92,10 120,9 Q148,10 145,40 Q147,66 140,72 Q120,78 100,72 Q93,66 95,40 Z" fill="#3B2A22"/>'
    '<path class="deco" d="M120,102 V276" opacity=".6"/>'
    '<path class="deco" d="M104,126 Q92,140 96,166 M136,126 Q148,140 144,166"/>'
    '<path class="deco" d="M98,240 q22,8 44,0" opacity=".5"/>'
    '<path d="M72,270 Q120,262 168,270 L171,306 Q146,318 122,322 L118,322 Q94,318 69,306 Z" fill="#8FA3B8" opacity=".9"/>'
    '<path class="deco" d="M120,300 V320"/>'
    '<path class="deco" d="M100,410 q-8,4 -14,0 M140,410 q8,4 14,0"/>'
    '<path class="deco" d="M136,520 q4,10 0,22 M104,520 q-4,10 0,22"/>'
)

# ------------------------------------------------------------------ head and face (viewBox 30 24 180 276)
FACE_R = [(120, 58), (140, 60), (158, 68), (170, 82), (176, 100), (178, 122), (177, 146), (173, 170), (166, 192), (155, 212),
          (140, 228), (128, 236), (120, 238)]
NECK_R = [(120, 222), (142, 222), (146, 262), (170, 280), (210, 294), (210, 300), (120, 300)]
EAR_R = [(176, 112), (184, 107), (191, 114), (193, 128), (191, 146), (185, 160), (177, 164)]
HAIR_FRONT = [(62, 112), (59, 92), (64, 72), (80, 52), (102, 40), (126, 37), (150, 42), (170, 56), (180, 74), (182, 94), (179, 112),
              (175, 100), (170, 88), (158, 78), (140, 72), (122, 70), (104, 73), (86, 79), (72, 88), (66, 100)]
HAIR_BACK = [(120, 30), (146, 34), (166, 48), (178, 72), (182, 104), (181, 138), (176, 168), (166, 190), (148, 203), (120, 208),
             (92, 203), (74, 190), (64, 168), (59, 138), (58, 104), (62, 72), (74, 48), (94, 34)]

FACE_SHAPES = [_smooth(_sym(FACE_R)[:-1]), _smooth(_sym(NECK_R)[:-1]), _smooth(EAR_R), _smooth(_mirror(EAR_R))]

FACE_FRONT_PARTS = [
    ("Forehead", "head", [(62, 60), (178, 60), (178, 104), (62, 104)], None),
    ("{S} temple", "head", [(160, 96), (196, 96), (196, 140), (160, 140)], "m"),
    ("{S} cheek", "gen", [(120, 104), (160, 104), (160, 140), (196, 140), (196, 182), (120, 182)], "m"),
    ("Lips and mouth", "mouth", [(92, 182), (148, 182), (152, 213), (88, 213)], None),
    ("{S} side of the jaw", "jaw", [(148, 182), (196, 182), (196, 236), (144, 236), (152, 213)], "m"),
    ("Chin", "gen", [(88, 213), (152, 213), (144, 242), (96, 242)], None),
    ("Throat", "throat", [(70, 236), (170, 236), (230, 300), (10, 300)], None),
    ("Nose", "nose", [(114, 104), (126, 104), (132, 148), (137, 170), (103, 170), (108, 148)], None),
    ("{S} eye", "eye", ("e", 142, 116, 20, 15), "m"),
]
FACE_BACK_PARTS = [
    ("Top of the head", "head", [(30, 0), (210, 0), (210, 112), (30, 112)], None),
    ("Back of the head", "head", [(30, 112), (210, 112), (210, 214), (30, 214)], None),
    ("Back of the neck", "back", [(10, 214), (230, 214), (230, 300), (10, 300)], None),
]

FACE_DECO = (
    # brows, eyes, nose, lips with teeth showing, ear folds
    '<path d="M84,104 Q98,95 113,101" stroke="#3B2A22" stroke-width="4" fill="none" stroke-linecap="round"/>'
    '<path d="M156,104 Q142,95 127,101" stroke="#3B2A22" stroke-width="4" fill="none" stroke-linecap="round"/>'
    '<path d="M84,121 Q98,111 112,121 Q98,130 84,121 Z" fill="#fff" stroke="#8a5a48" stroke-width=".8"/>'
    '<path d="M128,121 Q142,111 156,121 Q142,130 128,121 Z" fill="#fff" stroke="#8a5a48" stroke-width=".8"/>'
    '<circle cx="98" cy="121" r="5.2" fill="#6b4226"/><circle cx="142" cy="121" r="5.2" fill="#6b4226"/>'
    '<circle cx="98" cy="121" r="2.3" fill="#1d120c"/><circle cx="142" cy="121" r="2.3" fill="#1d120c"/>'
    '<circle cx="99.6" cy="119.4" r="1.2" fill="#fff"/><circle cx="143.6" cy="119.4" r="1.2" fill="#fff"/>'
    '<path class="deco" d="M115,108 Q112,140 108,158 Q110,168 120,169 Q130,168 132,158 Q128,140 125,108"/>'
    '<ellipse cx="113" cy="163" rx="3.2" ry="2" fill="#a86a58"/><ellipse cx="127" cy="163" rx="3.2" ry="2" fill="#a86a58"/>'
    '<path d="M96,195 Q108,186 120,190 Q132,186 144,195 Q132,193 120,194 Q108,193 96,195 Z" fill="#c45e58"/>'
    '<path d="M100,196 Q120,200 140,196 L138,203 Q120,206 102,203 Z" fill="#fbf7f1" stroke="#d8cfc4" stroke-width=".6"/>'
    '<path d="M108,197 v6 M114,198 v6 M120,198 v6 M126,198 v6 M132,197 v6" stroke="#ddd5ca" stroke-width=".6"/>'
    '<path d="M98,198 Q120,217 142,198 Q120,207 98,198 Z" fill="#d6736b"/>'
    '<path class="deco" d="M182,118 q6,8 3,20 q-2,8 -5,10 M58,118 q-6,8 -3,20 q2,8 5,10"/>'
    '<path class="deco" d="M104,214 q16,6 32,0" opacity=".45"/>'
)
FACE_BACK_DECO = '<path class="deco" d="M120,120 v80" opacity=".35"/><path class="deco" d="M104,250 q16,6 32,0" opacity=".5"/>'

SYMPTOMS = {
    "gen": ["Pain", "Swelling", "Injury", "Itching or rash", "Numbness or tingling"],
    "joint": ["Pain", "Swelling", "Stiffness", "Injury", "Cannot move it well"],
    "head": ["Headache", "Pain", "Injury", "Dizziness", "Swelling"],
    "hair": ["Hair fall", "Itchy scalp or dandruff", "Scalp pain", "Rash on the scalp", "Bald patch"],
    "eye": ["Pain", "Redness", "Itching or watering", "Blurred vision", "Swelling"],
    "ear": ["Earache", "Ringing in the ear", "Hearing loss", "Discharge", "Itching"],
    "nose": ["Blocked nose", "Runny nose", "Nosebleed", "Pain", "Loss of smell"],
    "mouth": ["Mouth ulcer or sore", "Pain", "Swelling", "Bleeding", "Dry or cracked lips"],
    "teeth": ["Toothache", "Bleeding gums", "Sensitive to hot or cold", "Swollen gums", "Broken or loose tooth"],
    "jaw": ["Pain", "Clicking or locking", "Swelling", "Pain when chewing", "Injury"],
    "throat": ["Sore throat", "Pain when swallowing", "Swelling or lump", "Hoarse voice", "Cough"],
    "chest": ["Pain", "Tightness or pressure", "Breathlessness", "Palpitations", "Cough"],
    "abd": ["Pain", "Cramps", "Bloating", "Burning", "Swelling or lump"],
    "back": ["Pain", "Stiffness", "Muscle spasm", "Injury", "Pain spreading down the leg"],
}


def _side_names(name, back):
    """Front views: viewer's right is the person's left. Back views: viewer's right is the person's right."""
    near, far = ("Right", "Left") if back else ("Left", "Right")
    return [name.replace("{S}", near).replace("{s}", near.lower()), name.replace("{S}", far).replace("{s}", far.lower())]


def _ellipse(cx, cy, rx, ry):
    return f"M{cx - rx:g},{cy:g} a{rx:g},{ry:g} 0 1,0 {2 * rx:g},0 a{rx:g},{ry:g} 0 1,0 {-2 * rx:g},0 Z"


def _shape(pts):
    return _ellipse(*pts[1:]) if pts[0] == "e" else _poly(pts)


def _mirror_shape(pts):
    return ("e", W - pts[1], pts[2], pts[3], pts[4]) if pts[0] == "e" else _mirror(pts)


def _parts_svg(parts, back, clip):
    out = []
    for name, group, pts, mirrored in parts:
        polys = [pts, _mirror_shape(pts)] if mirrored else [pts]
        names = _side_names(name, back) if mirrored else [name]
        for nm, pp in zip(names, polys):
            out.append(f'<path class="pt" d="{_shape(pp)}" clip-path="url(#{clip})" data-n="{nm}" data-g="{group}" '
                       f'tabindex="0" role="button" aria-label="{nm}"><title>{nm}</title></path>')
    return "".join(out)


def _extra_shape(name, group, d):
    return f'<path class="pt" d="{d}" data-n="{name}" data-g="{group}" tabindex="0" role="button" aria-label="{name}"><title>{name}</title></path>'


def _labels(back, y, xl=12, xr=228):
    a, b = ("Left", "Right") if back else ("Right", "Left")
    return (f'<text x="{xl}" y="{y}" class="side">{a}</text><text x="{xr}" y="{y}" class="side" text-anchor="end">{b}</text>')


def _view(vid, view_box, shapes_fill, deco, parts, extra, back, label_y, xl, xr, title):
    return (f'<figure class="bmf"><figcaption>{title}</figcaption><svg id="{vid}" class="bmv" viewBox="{view_box}" role="group" aria-label="{title}">'
            + shapes_fill + '<g class="glow" filter="url(#bm-glow)" pointer-events="none"></g>' + deco + parts + extra
            + _labels(back, label_y, xl, xr) + "</svg></figure>")


def render(check_url="/check?symptom=", hi=None):
    """hi: the Hindi words (ak_symcheck.bodymap_hi()) when the app is in Hindi, so the feeling sent to the check is Hindi."""
    body_fill = "".join(f'<path d="{d}" fill="url(#bm-skin)" stroke="#d9a888" stroke-width=".8"/>' for d in BODY_SHAPES)
    face_fill = "".join(f'<path d="{d}" fill="url(#bm-face)" stroke="#d9a888" stroke-width=".8"/>' for d in FACE_SHAPES)
    clips = ('<clipPath id="bm-cb">' + "".join(f'<path d="{d}"/>' for d in BODY_SHAPES) + "</clipPath>"
             '<clipPath id="bm-cf">' + "".join(f'<path d="{d}"/>' for d in FACE_SHAPES) + "</clipPath>")
    defs = ('<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>'
            '<linearGradient id="bm-skin" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#E9B494"/><stop offset=".5" stop-color="#F7D6BF"/>'
            '<stop offset="1" stop-color="#E9B494"/></linearGradient>'
            '<radialGradient id="bm-face" cx=".5" cy=".42" r=".62"><stop offset="0" stop-color="#F9DCC6"/><stop offset="1" stop-color="#E6AD8B"/></radialGradient>'
            '<filter id="bm-glow" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur in="SourceGraphic" stdDeviation="3.6" result="b"/>'
            '<feMerge><feMergeNode in="b"/><feMergeNode in="b"/></feMerge></filter>'
            + clips + "</defs></svg>")
    ears_front = _extra_shape("Right ear", "ear", FACE_SHAPES[3]) + _extra_shape("Left ear", "ear", FACE_SHAPES[2])
    ears_back = _extra_shape("Left ear", "ear", FACE_SHAPES[3]) + _extra_shape("Right ear", "ear", FACE_SHAPES[2])
    hair_front = f'<path d="{_smooth(HAIR_FRONT)}" fill="#3B2A22"/>'
    hair_back = (f'<path d="{_smooth(HAIR_BACK)}" fill="#3B2A22"/><path class="deco" d="M86,70 q34,-24 68,0 M78,100 q42,-22 84,0" stroke="#5b4334" opacity=".8"/>'
                 + "".join(f'<path d="{d}" fill="url(#bm-face)" stroke="#d9a888" stroke-width=".8"/>' for d in FACE_SHAPES[2:])
                 + '<path class="deco" d="M182,118 q6,8 3,20 q-2,8 -5,10 M58,118 q-6,8 -3,20 q2,8 5,10"/>')
    teeth = _extra_shape("Teeth and gums", "teeth", "M99,195 Q120,199 141,195 L139,205 Q120,209 101,205 Z")
    hair_part = _extra_shape("Hair and scalp", "hair", _smooth(HAIR_FRONT))
    # two pictures side by side: front and back (body), front of the face and back of the head (head view)
    views = (
        '<div class="bm-pair" id="bm-pb">'
        + _view("bm-bf", "28 0 184 560", body_fill, FRONT_DECO, _parts_svg(FRONT_PARTS, False, "bm-cb"), "", False, 552, 32, 208, "Front view")
        + _view("bm-bb", "28 0 184 560", body_fill, BACK_DECO, _parts_svg(BACK_PARTS, True, "bm-cb"), "", True, 552, 32, 208, "Back view")
        + '</div><div class="bm-pair face" id="bm-pf" hidden>'
        + _view("bm-ff", "30 24 180 276", face_fill, hair_front + FACE_DECO, _parts_svg(FACE_FRONT_PARTS, False, "bm-cf"),
                hair_part + ears_front + teeth, False, 296, 34, 206, "Face")
        + _view("bm-fb", "30 24 180 276", face_fill, hair_back + FACE_BACK_DECO, _parts_svg(FACE_BACK_PARTS, True, "bm-cf"),
                ears_back, True, 296, 34, 206, "Back of the head")
        + "</div>"
    )
    css = """<style>
.bm-bar{display:flex;gap:8px;justify-content:center;flex-wrap:wrap}.bm-bar .btn[aria-pressed=true]{background:var(--accent);color:#fff;border-color:var(--accent)}
.bm-pair{display:flex;gap:6px;justify-content:center;align-items:flex-start}.bm-pair[hidden]{display:none}
.bm-pair.face{flex-wrap:wrap}.bm-pair.face .bmf{flex:1 1 240px;max-width:420px}
.bmf{flex:1 1 0;min-width:0;margin:0}.bmf figcaption{text-align:center;font:800 13px var(--body);letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:4px}
.bmv{display:block;margin:0 auto;width:100%;height:auto;max-height:78vh;touch-action:manipulation;-webkit-tap-highlight-color:transparent}
.bmv .pt{fill:transparent;stroke:rgba(150,90,65,.11);stroke-width:.5;cursor:pointer;transition:fill .15s;outline:none}
.bmv .pt:hover{fill:rgba(229,57,53,.13)}.bmv .pt:focus-visible{stroke:#D32F2F;stroke-width:1.4}
.bmv .pt.on{fill:rgba(255,60,40,.06);stroke:rgba(198,40,40,.55);stroke-width:.8}
.bmv .gl{fill:#FF3B22;stroke:none;animation:bmg 1.4s ease-in-out infinite}
@keyframes bmg{0%,100%{opacity:.4}50%{opacity:.95}}@media (prefers-reduced-motion:reduce){.bmv .gl{animation:none;opacity:.6}}
.bmv .deco{fill:none;stroke:rgba(150,85,60,.5);stroke-width:1;stroke-linecap:round}
.bmv .side{font:700 11px var(--body);fill:#8a6a5e;letter-spacing:.04em}
.bm-pick h3{font-size:20px}.bm-acts{display:flex;gap:8px;flex-wrap:wrap}.bm-acts a{text-decoration:none}
</style>"""
    html = (css + defs
            + '<div class="card"><div class="bm-bar"><button class="btn ghost sm" type="button" id="bm-whole" hidden>← Back to the whole body</button></div>'
            + views
            + '<div class="muted sm" style="text-align:center" id="bm-hint">Tap the head to choose a smaller part, like an eye, ear or teeth.</div></div>'
              '<div class="card bm-pick" id="bm-pick" aria-live="polite"><div class="lbl">Where does it bother you?</div>'
              '<h3 id="bm-name">Tap a part of the body</h3><div class="muted sm" id="bm-q"></div><div class="bm-acts" id="bm-acts"></div>'
              '<div class="card" id="bm-warn" hidden style="border-color:var(--bad)"><b>Chest pain can be serious.</b>'
              '<div class="muted sm">If it is severe, spreading to the arm or jaw, or you are short of breath or sweating, call 108 now.</div>'
              '<div class="row"><a class="btn emergency sm" href="tel:108">Call 108</a></div></div></div>')
    script = """<script>(function(){
var S=__SYMPTOMS__,URL=__URL__,H=__HI__,view='b';
var nm=document.getElementById('bm-name'),acts=document.getElementById('bm-acts'),q=document.getElementById('bm-q'),warn=document.getElementById('bm-warn'),hint=document.getElementById('bm-hint');
var bW=document.getElementById('bm-whole'),pb=document.getElementById('bm-pb'),pf=document.getElementById('bm-pf');
var GEN=['Pain','Swelling','Injury','Stiffness','Itching or rash','Numbness or tingling','Redness','Cramps','Bloating','Burning','Muscle spasm','Itching','Clicking or locking','Tightness or pressure'];
function show(){pb.hidden=view!=='b';pf.hidden=view!=='f';bW.hidden=view!=='f';
hint.textContent=view==='f'?'Tap a small part, like an eye, ear, the teeth or the hair.':'Tap the head to choose a smaller part, like an eye, ear or teeth.';}
function clear(){[].forEach.call(document.querySelectorAll('.bmv .pt.on'),function(e){e.classList.remove('on');});[].forEach.call(document.querySelectorAll('.bmv .glow'),function(g){g.innerHTML='';});}
function phrase(k,part){if(H){return (H.s[k]||k)+' ('+(H.p[part]||part)+')';}var p=part.toLowerCase();return GEN.indexOf(k)>-1?k+' in the '+p.replace(/^the /,''):k+' ('+p+')';}
function pick(el){var g=el.getAttribute('data-g'),n=el.getAttribute('data-n');
if(g==='zoom'){clear();view='f';show();nm.textContent='Tap a part of the head';acts.innerHTML='';q.textContent='';warn.hidden=true;pf.scrollIntoView({block:'start'});return;}
clear();el.classList.add('on');var c=el.cloneNode(false);c.removeAttribute('tabindex');c.removeAttribute('role');c.setAttribute('class','gl');
el.ownerSVGElement.querySelector('.glow').appendChild(c);
nm.textContent=n;q.textContent='What do you feel there?';warn.hidden=g!=='chest';
acts.innerHTML='';(S[g]||S.gen).concat(['Something else']).forEach(function(k){var a=document.createElement('a');a.className=k==='Something else'?'btn ghost sm':'btn sm';
a.textContent=k;a.href=URL+encodeURIComponent(k==='Something else'?(H?'तकलीफ़ ('+(H.p[n]||n)+')':'Problem with the '+n.toLowerCase()):phrase(k,n));acts.appendChild(a);});
if(window.innerWidth<700){document.getElementById('bm-pick').scrollIntoView({behavior:'smooth',block:'nearest'});}}
[].forEach.call(document.querySelectorAll('.bmv .pt'),function(el){el.addEventListener('click',function(){pick(el);});
el.addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(el);}});});
bW.onclick=function(){view='b';clear();show();nm.textContent='Tap a part of the body';acts.innerHTML='';q.textContent='';warn.hidden=true;};
show();})();</script>"""
    return html, (script.replace("__SYMPTOMS__", json.dumps(SYMPTOMS)).replace("__URL__", json.dumps(check_url))
                  .replace("__HI__", json.dumps(hi, ensure_ascii=False) if hi else "null"))
