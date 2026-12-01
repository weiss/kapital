"""Word streams of the witnesses and their alignment to the 1890 words."""

import collections
import pickle
import re
from difflib import SequenceMatcher

import paths  # noqa: F401 (puts the pilot's modules on sys.path)
import mewcheck

SUB = re.compile(r'[^\W_]+|[^\w\s]')
REFTAIL = re.compile(
    r'^(.*?[^\W\d_.]|.*?[.,;:!?"“”\'’])'
    r'((?=[^)]*[0-9*?!°¹²³⁴⁵⁶⁷⁸⁹⁰‘“”\'"])'
    r'[0-9*?!°¹²³⁴⁵⁶⁷⁸⁹⁰‘“”\'"sSlIoOa]{1,4}\))'
    r'([.,;:!?]*)$'
)
NOTESTART = re.compile(r'^[0-9*?!°¹²³⁴⁵⁶⁷⁸⁹⁰‘“\'".,sSlIoOa]{1,4}\)$')


def key(s):
    """Comparison form: ß and the ſs glyph as ss, the MEGA OCR's kk for ck,
    one form of quotes and dashes, l. c. and u. s. w. however read, no
    spaces."""
    s = s.replace('ı', 'i').replace('ß', 'ss').replace('ſ', 's')
    s = s.replace('kk', 'ck')
    s = re.sub(r'[„“”"«»]', '"', s)
    s = re.sub(r'[‚‘’\'`]', "'", s)
    s = re.sub(r'[–—]', '–', s)
    s = re.sub(r'(?<!\S)-(?!\S)', '–', s)
    s = re.sub(
        r'\b(?:[A-ZÄÖÜ] ){2,}[A-ZÄÖÜ]\b',
        lambda m: m.group(0).replace(' ', ''),
        s,
    )
    s = re.sub(r'\bI\.\s?e\.', 'l.c.', s)
    s = re.sub(r'(?<![\w.])[1lI]\.\s?c\.', 'l.c.', s)
    s = re.sub(r'\bu\.\s?[s8]\.\s?w\.', 'u.s.w.', s)
    return s.replace(' ', '')


def key_sp(s):
    """key() that keeps the spaces between words."""
    return key(s.replace(' ', ' \x00 ')).replace('\x00', ' ')


def alnum(k):
    return re.sub(r'[\W_]', '', k)


def strip_ref(s):
    m = REFTAIL.match(s)
    return m.group(1) + m.group(3) if m else s


def ocr_stream(pkl, part):
    """The 1890 words of one part ('body' or 'notes') in reading order, with
    the readings of Tesseract (t), ABBYY (a) and the pilot's choice (x).
    Line-end hyphens are joined (kept before a capital); note numbers and
    ref figures glued to words are dropped, the figure kept as 'ref' of its
    word and the note number as 'nlab' of the word after it."""
    with open(pkl, 'rb') as f:
        pages = pickle.load(f)
    words = []
    for leaf in sorted(pages):
        tls = pages[leaf][part]
        starts = sorted(tl[0]['x0'] for tl in tls)
        left = starts[len(starts) // 4] if starts else 0
        for tl in tls:
            indented = tl[0]['x0'] > left + 25
            for k, t in enumerate(tl):
                w = {
                    'x': t['x'],
                    't': t['t'],
                    'a': t['a'] if t.get('a') else t['t'],
                    'leaf': leaf,
                    'box': (t['x0'], t['y0'], t['x1'], t['y1']),
                    'xh': t.get('xh') or 30,
                    'eol': k == len(tl) - 1,
                }
                if (
                    part == 'notes'
                    and k == 0
                    and not re.search(r'\d[.,]\d', t['x'])
                    and (
                        NOTESTART.match(t['x'])
                        or indented
                        and len(t['x']) <= 4
                        and re.search(r'[\d)*®°,]', t['x'])
                    )
                ):
                    w['nstart'] = True
                words.append(w)
    out = []
    for w in words:
        p = out[-1] if out else None
        if (
            p
            and p['eol']
            and p['x'].endswith('-')
            and len(p['x']) > 1
            and not w.get('nstart')
        ):
            keep = w['x'][:1].isupper()
            for f in ('x', 't', 'a'):
                stem = p[f] if keep or not p[f].endswith('-') else p[f][:-1]
                p[f] = stem + w[f]
            p['eol'] = w['eol']
            p['box2'] = (w['leaf'], w['box'])
            continue
        out.append(dict(w))
    for k, w in enumerate(out):
        if w.get('nstart'):
            if k + 1 < len(out):
                out[k + 1]['nlab'] = w['x']
            continue
        m = REFTAIL.match(w['x'])
        if m:
            w['ref'] = m.group(2)
        for f in ('x', 't', 'a'):
            w[f] = strip_ref(w[f])
    return [w for w in out if w['x'] and not w.get('nstart')]


def mega_words(toks):
    """The words of a MEGA stream; a following ref is noted on the word."""
    out = []
    for t in toks:
        if t['kind'] == 'w':
            out.append(dict(t))
        elif t['kind'] == 'ref' and out:
            out[-1]['refafter'] = True
    return out


def subtokens(strings):
    keys, owner = [], []
    for i, s in enumerate(strings):
        for m in SUB.finditer(key(s)):
            keys.append(m.group(0))
            owner.append(i)
    return keys, owner


def regions(xw, mw):
    """Pairs of (1890 word range, MEGA word range) that differ."""
    xk, xo = subtokens(xw)
    mk, mo = subtokens(mw)
    sm = SequenceMatcher(None, xk, mk, autojunk=False)
    regs = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            continue
        if i2 > i1:
            wi = [xo[i1], xo[i2 - 1] + 1]
        else:
            wi = [xo[i1 - 1], xo[i1 - 1] + 1] if i1 > 0 else [0, 1]
        if j2 > j1:
            wj = [mo[j1], mo[j2 - 1] + 1]
        else:
            wj = [mo[j1 - 1], mo[j1 - 1] + 1] if j1 > 0 else [0, 1]
        regs.append([wi, wj])
    # the alignment of sub-word tokens can cut a word; extend both sides to
    # whole words via the matching blocks and merge what then overlaps
    x2m = collections.defaultdict(set)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            x2m[xo[a + k]].add(mo[b + k])
    m2x = collections.defaultdict(set)
    for xi, js in x2m.items():
        for j in js:
            m2x[j].add(xi)
    changed = True
    while changed:
        changed = False
        regs.sort()
        merged = []
        for r in regs:
            for xi in range(*r[0]):
                for j in x2m.get(xi, ()):
                    if not r[1][0] <= j < r[1][1]:
                        r[1] = [min(r[1][0], j), max(r[1][1], j + 1)]
                        changed = True
            for j in range(*r[1]):
                for xi in m2x.get(j, ()):
                    if not r[0][0] <= xi < r[0][1]:
                        r[0] = [min(r[0][0], xi), max(r[0][1], xi + 1)]
                        changed = True
            if merged and (
                r[0][0] < merged[-1][0][1] or r[1][0] < merged[-1][1][1]
            ):
                m = merged[-1]
                m[0] = [min(m[0][0], r[0][0]), max(m[0][1], r[0][1])]
                m[1] = [min(m[1][0], r[1][0]), max(m[1][1], r[1][1])]
                changed = True
            else:
                merged.append(r)
        regs = merged
    return regs


class Witness:
    """A further text aligned to the 1890 words. read() gives its tokens
    between the matched anchors around a region, or None where the anchors
    are far or the texts diverge (e.g. where 1867 differs)."""

    def __init__(self, xw, text, slack=4):
        self.xk, self.xo = subtokens(xw)
        self.wk = [m.group(0) for m in SUB.finditer(key_sp(text))]
        sm = SequenceMatcher(None, self.xk, self.wk, autojunk=False)
        self.map = {}
        for a, b, n in sm.get_matching_blocks():
            for k in range(n):
                self.map[a + k] = b + k
        self.first = {}
        self.last = {}
        for i, o in enumerate(self.xo):
            self.first.setdefault(o, i)
            self.last[o] = i
        self.slack = slack

    def read(self, i1, i2):
        if i1 not in self.first or i2 - 1 not in self.last:
            return None
        a, b = self.first[i1], self.last[i2 - 1] + 1
        l = a - 1
        while l >= 0 and l not in self.map:
            l -= 1
        r = b
        while r < len(self.xk) and r not in self.map:
            r += 1
        if l < 0 or r >= len(self.xk) or a - l > 6 or r - b > 6:
            return None
        left, right = self.xk[l + 1 : a], self.xk[b:r]
        if any(re.search(r'\w', t) for t in left + right):
            return None
        seg = self.wk[self.map[l] + 1 : self.map[r]]
        # unmatched punctuation just outside the region belongs to it there
        for _ in left:
            if seg and not re.search(r'\w', seg[0]):
                seg = seg[1:]
        for _ in right:
            if seg and not re.search(r'\w', seg[-1]):
                seg = seg[:-1]
        if len(seg) > 2 * (b - a) + self.slack:
            return None
        return ''.join(seg)


def mew_support(xw, sec):
    """For each 1890 word the normalized MEW tokens aligned to it."""
    mt = mewcheck.mew_tokens(sec)
    ours, owner = [], []
    for i, w in enumerate(xw):
        for p in w.split():
            n = mewcheck.norm(p)
            if n:
                ours.append(n)
                owner.append(i)
    sm = SequenceMatcher(None, ours, mt, autojunk=False)
    sup = collections.defaultdict(list)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            for k in range(i2 - i1):
                sup[owner[i1 + k]].append(mt[j1 + k])
        elif op == 'replace':
            for w in sorted({owner[i] for i in range(i1, i2)}):
                sup[w].extend(mt[j1:j2])
                sup[w].append('|')
    return sup


def mnorm(s):
    return ''.join(mewcheck.norm(p) for p in s.split())
