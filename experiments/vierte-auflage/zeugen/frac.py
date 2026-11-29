"""Read the case fractions of the 1890 print (superior numerator, long slash,
inferior denominator) and its per-cent sign ⁰/₀ from the scan. Output follows
the DTA: ½ ¼ ¾, else \\frac{a}{b}; per cent as %."""

import collections
import os
import re
import subprocess
import tempfile

import numpy as np
from PIL import Image
from scipy import ndimage

import paths  # noqa: F401 (puts the pilot's modules on sys.path)
import rec

VULGAR = {('1', '2'): '½', ('1', '4'): '¼', ('3', '4'): '¾'}


def _run(img, psm, scale, triple, binar, chars):
    h, w = img.shape
    a = np.where(img < 170, 0, 255).astype(np.uint8) if binar else img
    if triple:
        gap = np.full((h, w // 2 + 4), 255, np.uint8)
        a = np.hstack([a, gap, a, gap, a])
    h, w = a.shape
    pad = np.full((h + 40, w + 40), 255, np.uint8)
    pad[20 : 20 + h, 20 : 20 + w] = a
    big = Image.fromarray(pad).resize(
        ((w + 40) * scale, (h + 40) * scale), Image.LANCZOS
    )
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
        big.save(f.name)
    try:
        out = subprocess.run(
            ['tesseract', f.name, '-', '--psm', str(psm)]
            + ['-c', f'tessedit_char_whitelist={chars}'],
            capture_output=True,
            text=True,
        ).stdout
    finally:
        os.unlink(f.name)
    return out.replace(' ', '').strip()


def _ocr(img, chars='0123456789'):
    """Digits of a small crop and how many settings agree. A single digit is
    read three times side by side under several settings and voted on."""
    h, w = img.shape
    if w >= 0.9 * h:
        return _run(img, 7, 4, False, False, chars), 2
    votes = collections.Counter()
    for cfg in (
        (7, 4, True, False),
        (7, 3, True, True),
        (13, 4, True, True),
        (8, 4, False, True),
    ):
        o = _run(img, *cfg, chars)
        if o:
            c, n = collections.Counter(o).most_common(1)[0]
            if n >= (2 if cfg[2] else 1):
                votes[c] += 1
    if not votes:
        return '', 0
    return votes.most_common(1)[0]


def read(leaf, box, prefix=None):
    """(integer, numerator, denominator, confidence) for the fraction in the
    word box, or None. The digits of the scan's two rows are told apart by
    height: integer digits are about 1.5 times as tall as those of the
    fraction."""
    im = rec.image(leaf)
    x0, y0, x1, y1 = box
    y0, y1 = max(0, y0 - 18), y1 + 10
    x0, x1 = max(0, x0 - 8), x1 + 45
    crop = im[y0:y1, x0:x1]
    lab, _ = ndimage.label(crop < 170, structure=np.ones((3, 3)))
    comps = []
    for k, sl in enumerate(ndimage.find_objects(lab)):
        ys, xs = sl
        hh, ww = ys.stop - ys.start, xs.stop - xs.start
        area = int((lab[sl] == k + 1).sum())
        if area < 15 or hh < 8 or ww > 2.5 * hh or ww < 0.36 * hh:
            continue
        comps.append(
            {
                'k': k + 1,
                'y0': ys.start,
                'y1': ys.stop,
                'x0': xs.start,
                'x1': xs.stop,
                'h': hh,
                'w': ww,
                'cy': (ys.start + ys.stop) / 2,
            }
        )
    if len(comps) < 2:
        return None
    mh = max(c['h'] for c in comps)
    lo = (
        min(c['h'] for c in comps if c['h'] >= 14)
        if any(c['h'] >= 14 for c in comps)
        else mh
    )
    if mh >= 1.4 * lo:
        big = [c for c in comps if c['h'] >= 0.8 * mh]
        small = [c for c in comps if c['h'] < 0.8 * mh and c['h'] >= 0.5 * lo]
        top = min(c['y0'] for c in big)
        bot = max(c['y1'] for c in big)
        hd = bot - top
        ints = big
        num = [c for c in small if c['cy'] < top + 0.5 * hd]
        den = [c for c in small if c['cy'] > bot - 0.4 * hd]
    else:
        ints = []
        cs = sorted(comps, key=lambda c: c['cy'])
        gaps = [
            (b['cy'] - a['cy'], i) for i, (a, b) in enumerate(zip(cs, cs[1:]))
        ]
        if not gaps:
            return None
        g, i = max(gaps)
        if g < 0.4 * mh:
            return None
        num, den = cs[: i + 1], cs[i + 1 :]
    if not num or not den:
        return None
    for grp in (num, den):
        amax = max(c['w'] * c['h'] for c in grp)
        grp[:] = [c for c in grp if c['w'] * c['h'] >= 0.5 * amax]
    den = [c for c in den if c['x0'] > min(c['x0'] for c in num)]
    if not den:
        return None
    den.sort(key=lambda c: c['x0'])
    keep = [den[0]]
    for c in den[1:]:
        if c['x0'] - keep[-1]['x1'] < 0.6 * keep[-1]['h'] + 4:
            keep.append(c)
    den = keep
    ints = [c for c in ints if c['x1'] <= min(c['x0'] for c in num) + 3]

    def grab(cs, chars='0123456789'):
        a = min(c['y0'] for c in cs)
        b = max(c['y1'] for c in cs)
        l = min(c['x0'] for c in cs)
        r = max(c['x1'] for c in cs)
        sub = np.where(
            np.isin(lab[a:b, l:r], [c['k'] for c in cs]), crop[a:b, l:r], 255
        )
        return _ocr(sub.astype(np.uint8), chars)

    nt, na = grab(num, '0123456789o')
    dt, da = grab(den, '0123456789o')
    nt, dt = nt.replace('o', '0'), dt.replace('o', '0')
    if prefix is not None and ints:
        it = prefix
    else:
        it = grab(ints)[0] if ints else ''
    if not (nt.isdigit() and dt.isdigit()) or (it and not it.isdigit()):
        return None
    return it, nt, dt, min(na, da)


def render(it, nt, dt):
    if nt == '0' and dt == '0':
        return (it + ' %') if it else '%'
    if (nt, dt) in VULGAR:
        return it + VULGAR[(nt, dt)]
    return it + '\\frac{%s}{%s}' % (nt, dt)


DENS = {2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 25, 50, 100}


def plausible(it, nt, dt):
    if nt == dt == '0':
        return True
    if not 0 < int(nt) < int(dt):
        return False
    return int(dt) in DENS or len(dt) >= 3


def prefix_of(t, a):
    """Integer part both OCRs agree on (digits before the fraction glyphs)."""
    pt = re.match(r'\d+(?:[.,]\d+)?|', t).group(0)
    pa = re.match(r'\d+(?:[.,]\d+)?|', a.replace('l', '1')).group(0)
    if pt and pa.startswith(pt):
        return pt
    return None
