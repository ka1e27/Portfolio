"""Make the smaller copies of the site's images that the pages load.

    python tools/responsive_images.py      (from the repo root; needs Pillow)

index.html names each photo once, by its original in images/web/:

    <img class="img-el" data-src="images/web/maze-side.jpg" width="2000" height="1000" ...>

This writes WebP copies at a few widths, the last one full size, to images/web/r/ and lists them on
the tag as data-w="720 1200 2000". The page's loader hands the browser that list and it picks the
one that fits the screen (at most two pixels per point; more can't be seen). The original opens in
the enlarged view, and loads if a copy is missing.

Run it after adding, replacing or removing an image. Copies are remade only when their original
has changed (images/web/r/made-from.json holds each original's hash), and copies nothing uses are
deleted. To ask for other widths, edit data-w on the tag and run it again: "480 960" suits a small
picture, "720 1440" one that runs the full width of the page.
"""
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import hashlib, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, 'index.html')
WEB = os.path.join(ROOT, 'images', 'web')
OUT = os.path.join(WEB, 'r')
MADE = os.path.join(OUT, 'made-from.json')
DEFAULT = [720, 1200]

TAG = re.compile(r'<img\b[^>]*\bdata-src="images/web/([^"/]+)"[^>]*>')
WIDTHS = re.compile(r' data-w="([\d ]*)"')


def widths_for(size, asked):
    """The asked widths that are really smaller than the original, then the original's own width."""
    return [w for w in asked if w < size * .9] + [size]


def quality(width):
    """Only screens with two pixels per point load the widest copies, and compression doesn't show there."""
    return 80 if width <= 1500 else 70


def make(name, widths):
    with Image.open(os.path.join(WEB, name)) as im:
        icc = im.info.get('icc_profile')
        im = im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'P') else 'RGB')
    for w in widths:
        copy = im if w == im.width else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        copy.save(os.path.join(OUT, f'{os.path.splitext(name)[0]}-{w}.webp'), quality=quality(w), method=6, **({'icc_profile': icc} if icc else {}))


def main():
    page = open(PAGE, encoding='utf-8', newline='').read()
    os.makedirs(OUT, exist_ok=True)
    try:
        made = json.load(open(MADE, encoding='utf-8'))
    except (OSError, ValueError):
        made = {}

    # what each image is asked to come in: the union over every place it appears
    asked, sizes = {}, {}
    for m in TAG.finditer(page):
        name, w = m.group(1), WIDTHS.search(m.group(0))
        asked.setdefault(name, set()).update(map(int, w.group(1).split()) if w and w.group(1).strip() else DEFAULT)
    want, jobs = {}, {}
    for name, ws in sorted(asked.items()):
        path = os.path.join(WEB, name)
        if not os.path.exists(path):
            print('missing original:', name); continue
        with Image.open(path) as im:
            sizes[name] = im.width
        want[name] = widths_for(sizes[name], sorted(ws))
        sha = hashlib.sha1(open(path, 'rb').read()).hexdigest()[:12]
        stem = os.path.splitext(name)[0]
        todo = [w for w in want[name] if made.get(name) != sha or not os.path.exists(os.path.join(OUT, f'{stem}-{w}.webp'))]
        if todo:
            jobs[name] = todo
        made[name] = sha
    with ThreadPoolExecutor() as pool:
        list(pool.map(make, jobs, jobs.values()))

    # copies nothing asks for any more
    keep = {f'{os.path.splitext(n)[0]}-{w}.webp' for n, ws in want.items() for w in ws}
    gone = [f for f in os.listdir(OUT) if f.endswith('.webp') and f not in keep]
    for f in gone:
        os.remove(os.path.join(OUT, f))
    json.dump({n: made[n] for n in sorted(want)}, open(MADE, 'w', encoding='utf-8', newline='\n'), indent=0)

    # write the widths that exist onto the tags
    def tag(m):
        ws = want.get(m.group(1), [])
        t = WIDTHS.sub('', m.group(0))
        return t.replace(f'data-src="images/web/{m.group(1)}"', f'data-src="images/web/{m.group(1)}" data-w="{" ".join(map(str, ws))}"', 1) if ws else t
    new = TAG.sub(tag, page)
    if new != page:
        open(PAGE, 'w', encoding='utf-8', newline='').write(new)

    size = sum(os.path.getsize(os.path.join(OUT, f)) for f in keep)
    print(f'{len(want)} images, {len(keep)} copies ({size / 1e6:.1f} MB), {sum(map(len, jobs.values()))} made now, {len(gone)} removed')


if __name__ == '__main__':
    main()
