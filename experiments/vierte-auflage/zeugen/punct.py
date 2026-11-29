"""Read the punctuation after the last letter of a word from the scan, by the
position of its glyphs relative to baseline and x-height.

Output: . , ; : ! ? ) - as such, ʰ for anything standing high (a superior
ref figure or a closing quote), „ for a low quote, ¿ for a glyph it cannot
place. Commas and periods are told apart by aspect ratio (about 1.9 against
1.0) and by a light comma tail.
"""

import numpy as np
from scipy import ndimage

import paths  # noqa: F401 (puts the pilot's modules on sys.path)
import rec


def components(leaf, box, xh):
    x0, y0, x1, y1 = box
    im = rec.image(leaf)
    pad_y = int(1.2 * xh)
    cx0, cy0 = max(0, x0 - 4), max(0, y0 - pad_y)
    cx1, cy1 = min(im.shape[1], x1 + int(1.5 * xh)), min(
        im.shape[0], y1 + pad_y
    )
    crop = im[cy0:cy1, cx0:cx1]
    lab, _ = ndimage.label(crop < 165, structure=np.ones((3, 3)))
    comps = []
    for k, sl in enumerate(ndimage.find_objects(lab)):
        ys, xs = sl
        area = int((lab[sl] == k + 1).sum())
        if area < 10:
            continue
        comps.append(
            {
                'y0': ys.start + cy0,
                'y1': ys.stop + cy0,
                'x0': xs.start + cx0,
                'x1': xs.stop + cx0,
                'area': area,
            }
        )
    return comps


def baseline(comps, xh, box):
    """Baseline and x-height from the letters of the word."""
    inside = [
        c
        for c in comps
        if c['x1'] <= box[2] + 2
        and c['x0'] >= box[0] - 2
        and box[1] - 2 <= (c['y0'] + c['y1']) / 2 <= box[3] + 2
    ]
    letters = [c for c in inside if 0.6 * xh <= c['y1'] - c['y0'] <= 1.9 * xh]
    if len(letters) < 2:
        return None
    bottoms = sorted(c['y1'] for c in letters)
    base = bottoms[len(bottoms) // 2]
    tops = sorted(c['y0'] for c in letters if abs(c['y1'] - base) < 0.2 * xh)
    xtop = tops[len(tops) // 2] if tops else base - xh
    x = max(base - xtop, 0.6 * xh)
    letters = [
        c
        for c in letters
        if c['y0'] < base - 0.6 * x and c['y1'] > base - 0.25 * x
    ]
    if not letters:
        return None
    return base, x, letters


def read(leaf, box, xh):
    """Punctuation string after the last letter, or None if unreadable."""
    box = tuple(box)
    comps = components(leaf, box, xh)
    bl = baseline(comps, xh, box)
    if not bl:
        return None
    base, x, letters = bl
    last = max(c['x1'] for c in letters)
    # the word ends at the first wide gap after its last letter
    rest = sorted(
        (c for c in comps if c['x0'] >= last - 1 and c['x1'] <= box[2] + 8),
        key=lambda c: c['x0'],
    )
    tail, edge = [], last
    for c in rest:
        if c['x0'] - edge > 0.5 * x:
            break
        if c['y0'] < base - 2.1 * x or c['y1'] > base + 0.75 * x:
            continue
        tail.append(c)
        edge = max(edge, c['x1'])
    # columns of horizontally overlapping glyphs
    cols = []
    for c in tail:
        if cols:
            p = cols[-1][-1]
            ov = min(p['x1'], c['x1']) - max(p['x0'], c['x0'])
            if ov >= 0.5 * min(p['x1'] - p['x0'], c['x1'] - c['x0']):
                cols[-1].append(c)
                continue
        cols.append([c])
    out = []
    im = rec.image(leaf)
    for col in cols:
        ch = classify(col, base, x)
        if ch == '.' and len(col) == 1 and has_tail(im, col[0], x):
            ch = ','
        out.append(ch)
    return ''.join(out)


def has_tail(im, c, x):
    """A light comma tail below a period-like head."""
    below = im[c['y1'] : c['y1'] + int(0.35 * x), c['x0'] - 2 : c['x1'] + 2]
    if below.size == 0:
        return False
    rows = (below < 205).sum(axis=1)
    run = 0
    for n in rows:
        if n == 0:
            break
        run += 1
    return run >= max(3, int(0.12 * x))


def classify(col, base, x):
    col = sorted(col, key=lambda c: c['y0'])
    if (
        all(c['y1'] < base - 0.3 * x for c in col)
        and min(c['y0'] for c in col) < base - 0.9 * x
    ):
        return 'ʰ'
    if len(col) >= 2:
        span = max(c['y1'] for c in col) - min(c['y0'] for c in col)
        wid = max(c['x1'] for c in col) - min(c['x0'] for c in col)
        if (
            span > 1.35 * x
            and wid < 0.55 * x
            and max(c['y1'] for c in col) > base + 0.05 * x
            and max(c['y1'] - c['y0'] for c in col) >= 0.6 * x
        ):
            return ')'
        up, lo = col[0], col[-1]
        hu = up['y1'] - up['y0']
        if lo['y1'] - lo['y0'] < 0.5 * x and hu > 1.0 * x:
            return '!' if up['x1'] - up['x0'] < 0.45 * x else '?'
        if (
            hu < 0.45 * x
            and up['y1'] < base - 0.3 * x
            and lo['y1'] > base - 0.2 * x
        ):
            if lo['y1'] > base + 0.12 * x:
                return ';'
            return ':'
        if all(c['y1'] < base - 0.9 * x for c in col):
            return '“'
        if all(c['y0'] > base - 0.4 * x for c in col):
            return '„'
        return '¿'
    c = col[0]
    h, w = c['y1'] - c['y0'], c['x1'] - c['x0']
    top = (base - c['y0']) / x
    bot = (c['y1'] - base) / x
    if h > 1.3 * x and top > 0.9 and bot > 0.1:
        return ')'
    if c['y1'] < base - 0.8 * x:
        return 'ʰ'
    if w > 1.6 * h and h < 0.3 * x and abs(bot) < 0.8:
        return '-'
    ratio = h / max(w, 1)
    if ratio >= 1.45 and bot > -0.05 and h < 0.9 * x and top < 0.5:
        return ','
    if ratio <= 1.35 and h < 0.45 * x and abs(bot) < 0.15:
        return '.'
    return '¿'
