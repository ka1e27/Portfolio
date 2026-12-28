"""Cut the "Push" maps out of the prop heat-map sheets, for the boat page's three-prop figure.

    python tools/prop_maps.py          (from the repo root; needs Pillow and numpy)

Reads   images/web/dreams-prop-map-<name>.png    the full sheets, which open in the enlarged view
Writes  images/web/dreams-prop-push-<name>.png   one prop from each, seen from the front, cut out

A sheet is what comes back with each prop run: pressure, push and lost power, seen from behind (top
row) and from the front (bottom row). This takes the push map's front view, clears the white around
it so it sits on the page in both themes, and draws all three on one color scale. Each sheet is drawn
on its own scale (printed under the map), so the plain prop's colors are read back through the bar
on its sheet and drawn again on SCALE. Nothing else in the picture changes.

After it, run tools/responsive_images.py.
"""
from collections import deque
from PIL import Image
import numpy as np
import os

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'images', 'web')
SHEETS = {'loops-before': 1.0, 'loops-best': 1.0, 'plain': 1.5}   # the end of each sheet's push scale, N/cm2
SCALE = 1.0                                                       # the one they all get
BOX = (664, 670, 994, 1090)      # the push map's front view: the same window on every sheet, so the sizes compare
BAR = (1127, 626, 997)           # row, first and last column of the push map's color bar
UP = 2                           # drawn at twice the sheet's size, for sharp screens


def rescale(px, bar, end):
    """The same data on a scale that ends at SCALE instead of `end`."""
    if end == SCALE:
        return px
    flat = px.reshape(-1, 3)
    colored = (flat.max(1) - flat.min(1)) > 14            # fins; the hub and the outlines are gray
    c = flat[colored]
    at = np.concatenate([((part[:, None] - bar[None]) ** 2).sum(2).argmin(1) for part in np.array_split(c, 40)])
    value = (at / (len(bar) - 1) * 2 - 1) * end
    to = np.clip((value / SCALE + 1) / 2, 0, 1) * (len(bar) - 1)
    out = flat.copy()
    out[colored] = np.clip(c + bar[to.round().astype(int)] - bar[at], 0, 255)
    return out.reshape(px.shape)


def cut_out(px):
    """Clear the white around the prop and inside its loops, keep the thin outline, and enlarge."""
    h, w, _ = px.shape
    light, line = px.min(2), 118.                          # line: how dark the outline is where it is solid
    share = ((255 - light) / (255 - line)).clip(0, 1)      # how much of a pixel is outline, over white
    back = light >= 240                                    # the map's palest gray is 232, so this is background
    alpha = np.where(back, share, 1.)
    # where a gap is thinner than a pixel, its white shows only as gray with an outline on both sides
    side = lambda n: np.minimum(*[np.roll(light, k * n, 1) for k in (1, 2)])
    slit = (np.maximum(side(1), side(-1)) < light - 30) & (np.ptp(px, 2) < 14)
    todo = deque(zip(*np.where(back)))
    while todo:                                            # and down the soft outer side of the outline
        y, x = todo.popleft()
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if not (0 <= ny < h and 0 <= nx < w) or back[ny, nx]:
                continue
            if (slit[ny, nx] and ny != y) or (line < light[ny, nx] < light[y, x] and np.ptp(px[ny, nx]) < 40):
                back[ny, nx] = True
                alpha[ny, nx] = share[ny, nx]
                todo.append((ny, nx))
    over = px - 255 * (1 - alpha[..., None])               # the color with the white taken out, times alpha
    big = [np.asarray(Image.fromarray(c.astype('float32')).resize((w * UP, h * UP), Image.BICUBIC)) for c in (*over.transpose(2, 0, 1), alpha * 255)]
    a = big[3].clip(0, 255)
    rgb = [np.where(a > 1, c / np.maximum(a, 1) * 255, 0) for c in big[:3]]
    return Image.fromarray(np.dstack([*rgb, a]).clip(0, 255).round().astype('uint8'), 'RGBA')


for name, end in SHEETS.items():
    sheet = Image.open(os.path.join(WEB, f'dreams-prop-map-{name}.png')).convert('RGB')
    row, first, last = BAR
    bar = np.asarray(sheet)[row, first:last].astype(float)
    px = np.asarray(sheet.crop(BOX)).astype(float)
    im = cut_out(rescale(px, bar, end))
    out = os.path.join(WEB, f'dreams-prop-push-{name}.png')
    im.save(out, optimize=True)
    print(os.path.relpath(out), im.size, f'{os.path.getsize(out) // 1024} kB')
