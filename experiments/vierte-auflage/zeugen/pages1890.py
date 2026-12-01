"""Split the pages of the 1890 scan into text and notes and choose a reading
per word, with the pilot's rec.parse_page and rec.choose, plus:

- the notes begin below the short rule above them, where it can be found;
- lines that only ABBYY read (Tesseract with --psm 4 drops one now and then)
  are added.

    pages1890.py SECTION…
"""

import pickle
import re
import statistics
import sys

import numpy as np

import paths
import rec


def rule_y(leaf, x0, x1):
    """y of the short rule above the footnotes, or None. It is light and
    thin, maybe tilted, starts near the left edge of the column and has
    blank rows above and below."""
    im = rec.image(leaf)
    dark = im[:, max(0, x0 - 40) : x1 + 40] < 215
    h = dark.shape[0]
    for y in range(int(h * 0.06), h - 150):
        if not dark[y].any() or dark[y - 7 : y - 1].sum() > 30:
            continue
        end = y
        while end < y + 20 and dark[end].any():
            end += 1
        cols = dark[y:end].sum(axis=0)
        xs = np.nonzero(cols)[0]
        if not 120 < len(xs) < 520:
            continue
        if xs[0] > 160 or not 240 < xs[-1] - xs[0] < 480:
            continue
        if end == y + 20 or dark[end + 1 : end + 9].sum() > 40:
            continue
        return y
    return None


_tess_lines = rec.page_lines


def page_lines(leaf):
    tls = _tess_lines(leaf)
    boxes = [rec.box(tl) for tl in tls]
    for al in rec.abbyy_lines(leaf):
        b = rec.box(al)
        txt = ' '.join(w['t'] for w in al)
        if (
            b['y1'] - b['y0'] < 15
            or len(al) < 2
            or re.search('Digitized|Google', txt)
        ):
            continue
        if re.fullmatch(r'\W*[\dIVXLC]+\W*', txt.replace(' ', '')):
            continue
        if any(
            rec.vov(b, o) > 0.3
            and min(b['x1'], o['x1']) > max(b['x0'], o['x0'])
            for o in boxes
        ):
            continue
        lh = statistics.median(w['y1'] - w['y0'] for w in al)
        tls.append(
            [
                dict(w, a=w['t'], lh=lh, xh=0, line=('abbyy', b['y0']))
                for w in al
            ]
        )
    tls.sort(key=lambda l: (statistics.median(t['y1'] for t in l), l[0]['x0']))
    return tls


rec.page_lines = page_lines


def parse(leaf):
    r = rec.parse_page(leaf)
    lines = r['body'] + r['notes']
    if lines:
        xs0 = sorted(tl[0]['x0'] for tl in lines if len(tl) > 4)
        y = rule_y(leaf, xs0[len(xs0) // 2], r['bx1'])
        r['rule'] = y
        if y is not None:
            r['body'] = [tl for tl in lines if tl[0]['y0'] < y]
            r['notes'] = [tl for tl in lines if tl[0]['y0'] >= y]
    for tl in r['body'] + r['notes']:
        for t in tl:
            t['x'], t['s'] = rec.choose(t)
    return r


if __name__ == '__main__':
    for sec in sys.argv[1:]:
        a, b = paths.SECTIONS[sec]['leaves']
        out = {leaf: parse(leaf) for leaf in range(a, b + 1)}
        with open(paths.pages_pickle(sec), 'wb') as f:
            pickle.dump(out, f)
