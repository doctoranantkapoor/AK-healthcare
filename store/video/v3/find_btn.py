# Find solid red buttons in the captured full-page screenshots (3x). Prints boxes in CSS px (390-wide page).
import sys, json, numpy as np
from PIL import Image
S = json.load(open(sys.argv[1]))
out = {}
for key, page, scroll in S:
    im = np.asarray(Image.open(f'/tmp/claude-0/video/shots/{page}-full.png').convert('RGB')).astype(int)
    R, G, B = im[..., 0], im[..., 1], im[..., 2]
    red = (R > 170) & (G < 90) & (B < 90)
    H, W = red.shape
    boxes = []; y = 0
    rows = red.sum(1)
    inb = False
    for yy in range(H):
        if rows[yy] > 90 and not inb: inb = True; y0 = yy
        elif rows[yy] <= 90 and inb:
            inb = False
            if yy - y0 >= 75:
                xs = np.where(red[y0:yy].sum(0) > (yy - y0) * 0.5)[0]
                if len(xs): boxes.append([round(xs.min()/3), round(y0/3), round(xs.max()/3), round(yy/3)])
    lo, hi = (scroll[1] if isinstance(scroll, list) else scroll), (scroll[1] if isinstance(scroll, list) else scroll) + 720
    out[key] = [b + [lo <= b[1] and b[3] <= hi] for b in boxes]
    print(key, 'end-scroll', lo, [b for b in out[key]])
