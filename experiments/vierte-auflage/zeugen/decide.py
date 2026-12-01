"""Decide each region where the 1890 OCR and the MEGA text differ.

A decision is a dict with the readings (t: Tesseract, a: ABBYY, x: the
pilot's choice, m: MEGA text layer), the class (cls), the text to take
(take, or None) and whether it was decided automatically (auto). The rules
are tried in this order: ref and punctuation after a word, fractions, a vote
of all witnesses, the older rules; then the scan decides the punctuation
where the readings differ, and the glyphs are made those of the print.
"""

import collections
import os
import re
import subprocess
import tempfile
from difflib import SequenceMatcher

import paths  # noqa: F401 (puts the pilot's modules on sys.path)
import frac
import punct
import rec
from streams import alnum, key, mnorm

R = '⁽R⁾'


def record(ws, mm, union=False, **kw):
    r = {
        'x': ' '.join(w['x'] for w in ws),
        't': ' '.join(w['t'] for w in ws),
        'a': ' '.join(w['a'] for w in ws),
        'm': ' '.join(t['t'] for t in mm),
        'leaf': ws[0]['leaf'] if ws else None,
        'box': ws[0]['box'] if ws else None,
    }
    r['ubox'] = r['box']
    if union and ws:
        line = [
            w
            for w in ws
            if w['leaf'] == r['leaf'] and abs(w['box'][1] - r['box'][1]) < 30
        ]
        if line:
            r['ubox'] = (
                min(w['box'][0] for w in line),
                min(w['box'][1] for w in line),
                max(w['box'][2] for w in line),
                max(w['box'][3] for w in line),
            )
    r.update(kw)
    return r


def lexical(s):
    return all(
        rec.lexscore(c) >= 3 or rec.lexscore(c.replace('ß', 'ss')) >= 3
        for c in re.findall(r'[^\W\d_]+', s)
    )


def confusable(ocr, m):
    """m is reachable from the OCR reading by one known OCR confusion."""
    return any(
        alnum(key(v)) == alnum(key(m))
        for v in rec.variants(re.sub(r'[\W_]', '', ocr))
    )


# accents

BASE = str.maketrans('éèêëàâáôòóûùúîïíçñÉÈÊÀ', 'eeeeaaaooouuuiiicnEEEA')
ACC = re.compile(r'[éèêëàâáôòóûùúîïíçñÉÈÊÀ]')


def base(s):
    s = s.translate(BASE)
    return re.sub(r'[^a-zA-ZäöüÄÖÜß]', '', s.replace('&', 'e'))


def reread(leaf, box, langs=('fra', 'ita', 'spa')):
    """The word read again with Romance-language models."""
    from PIL import Image

    x0, y0, x1, y1 = box
    im = rec.image(leaf)
    crop = Image.fromarray(
        im[max(0, y0 - 14) : y1 + 8, max(0, x0 - 8) : x1 + 8]
    )
    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
        crop.save(f.name)
    try:
        return [
            subprocess.run(
                ['tesseract', f.name, '-', '-l', lang, '--psm', '7'],
                capture_output=True,
                text=True,
            ).stdout.strip()
            for lang in langs
        ]
    finally:
        os.unlink(f.name)


def merge_letters(ocr, mega_):
    """The OCR string with the letters of the matching MEGA words."""
    a, b = ocr.split(), mega_.split()
    if len(a) != len(b):
        return None
    out = []
    for x, y in zip(a, b):
        m = re.match(r'^(\W*)(.*?)(\W*)$', x)
        cy = re.sub(r'^\W+|\W+$', '', y).replace('ß', 'ss')
        if base(m.group(2)) != base(cy):
            return None
        out.append(m.group(1) + cy + m.group(3))
    return ' '.join(out)


def accent_choice(st, sa, sm_, leaf, box):
    """(class, take) where the readings differ only in accents, else None.
    The MEGA OCR adds accents the print lacks, Tesseract (deu) misses many."""
    if not ACC.search(sm_ + st + sa) and '&' not in st:
        return None
    if len(re.sub(r'\W', '', sm_)) < 2:
        return 'accent_open', None
    bm = base(sm_)
    if not bm or bm not in (base(st), base(sa)):
        return None
    cands = [re.sub(r'[\W_]', '', c) for c in reread(leaf, box)]
    frame = sa if base(sa) == bm else st
    if any(re.sub(r'[\W_]', '', sm_) in c for c in cands):
        return 'accent_reread_mega', merge_letters(frame, sm_)
    if all(base(c) == bm and not ACC.search(c) for c in cands):
        return 'accent_reread_none', merge_letters(frame, sm_.translate(BASE))
    return 'accent_open', None


# punctuation between equal letters

RUN = re.compile(r'[^\W_]+')


def vkey(s):
    s = s.replace('ß', 'ss').replace('ſ', 's').replace('kk', 'ck')
    s = re.sub(r'[„“”"«»*‘’\'`]', '"', s)
    s = re.sub(r'[–—]', '–', s)
    s = re.sub(r'(?<!\S)-(?!\S)', '–', s)
    s = re.sub(r'[\^|®°<>•~_]', '', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return re.sub(r'\s+(?=[.,;:!?])', '', s)


def vote(st, sa, sm_):
    """Majority of the punctuation and spacing between equal letter runs;
    None on a conflict."""
    ws = [vkey(z) for z in (st, sa, sm_)]
    runs_m = RUN.findall(ws[2])
    low = [r.lower() for r in runs_m]
    use = [w for w in ws if [r.lower() for r in RUN.findall(w)] == low]
    if len(use) < 2:
        return None
    gs = [RUN.split(w) for w in use]
    out = []
    for k in range(len(runs_m) + 1):
        vals = [g[k] for g in gs]
        best = max(set(vals), key=vals.count)
        if vals.count(best) < 2:
            return None
        out.append(best)
        if k < len(runs_m):
            out.append(runs_m[k])
    return ''.join(out)


def requote(s):
    s = re.sub(r'(?<=[^\W\d_])"(?=[^\W\d_])', "'", s)
    s = re.sub(r'(^|(?<=[\s(]))"', '„', s)
    return s.replace('"', '“')


# fractions

VULG = {
    '½': '1/2',
    '¼': '1/4',
    '¾': '3/4',
    '⅓': '1/3',
    '⅔': '2/3',
    '⅛': '1/8',
    '⅜': '3/8',
    '⅝': '5/8',
    '⅞': '7/8',
    '⅙': '1/6',
    '⅚': '5/6',
    '⅕': '1/5',
}
FRACJUNK = re.compile(r"^\d*(?:[.,]\d+)?\s?[^\w\s]*/")


def fkey(z):
    for k, v in VULG.items():
        z = z.replace(k, ' ' + v)
    z = re.sub(r'\\frac\{(\d+)\}\{(\d+)\}', r' \1/\2', z)
    z = re.sub(r'\s+(?=\d+/)', ' ', z)
    return re.sub(r'[^\d/ %]', '', z).strip()


def classify_fraction(reg, X, M, wit):
    (i1, i2), (j1, j2) = reg
    ws, mm = X[i1:i2], M[j1:j2]
    hits = [
        k
        for k, w in enumerate(ws)
        if FRACJUNK.match(w['t']) or FRACJUNK.match(w['a'])
    ]
    if not hits:
        return None
    e = wit['e'].read(i1, i2)
    parts = []
    conf = 9
    for k, w in enumerate(ws):
        if k not in hits:
            parts.append(w['t'])
            continue
        res = frac.read(w['leaf'], w['box'], frac.prefix_of(w['t'], w['a']))
        if not res or not frac.plausible(*res[:3]):
            # the reader failed; 1867 decides if ABBYY has its digits
            m = re.search(r'(\d+)/(\d+)', fkey(e) if e else '')
            digits = re.sub(r'\D', '', w['a'])
            if (
                m
                and len(ws) == 1
                and m.group(1) in digits
                and m.group(2) in digits
            ):
                return record(
                    ws, mm, e=e, cls='fraction_1867_abbyy', take=e, auto=True
                )
            return None
        conf = min(conf, res[3])
        parts.append(frac.render(*res[:3]))
    tail = re.search(r'[.,;:)\]“"]+$', ' '.join(t['t'] for t in mm))
    take = ' '.join(parts) + (tail.group(0).replace('"', '“') if tail else '')
    r = record(ws, mm, e=e)
    if e is not None and fkey(e) == fkey(take):
        r.update(cls='fraction_1867', take=take, auto=True)
    elif e is not None and re.search(r'[½¼¾]|frac', e):
        r.update(cls='fraction_conflict_1867', take=None, auto=False)
    elif conf >= 3:
        r.update(cls='fraction_read', take=take, auto=True)
    else:
        r.update(cls='fraction_open', take=None, auto=False)
    return r


# ref, quotes and punctuation after a word

QUOTES = re.compile(r"44|4\*|4'|[*'\"“”‘’„]")
LC = re.compile(r'^([\[(]?)[1lI\]|]\.?\s?[ce]{1,2}\.')


def tail_canon(t, kind):
    """(letters, tail): the tail is the sequence of refs (R), quotes and
    punctuation after the last letter, in the forms the OCRs give them (ABBYY
    reads “ as 44, 4*, 4'); None if it holds anything else."""
    m = re.match(r'^(.*[^\W\d_])(.*)$', t.replace(' ', ''))
    if not m:
        return None, None
    core, tail = m.group(1), m.group(2).replace('¤', 'R')
    if kind in ('a', 'm2'):
        tail = re.sub(r'\d{1,3}[a-z]?\)', 'R', tail)
    elif kind == 't':
        tail = re.sub(
            r"[^\w\s.,;:!?()]{0,4}\d{0,3}[^\w\s.,;:()\"“”]{0,3}\)", 'R', tail
        )
    tail = QUOTES.sub('“', tail)
    if re.search(r'[^R.,;:!?()“\]\[-]', tail):
        return core, None
    return core, tail


def loco_citato(w, mm, nxt):
    """'l. c.' in its many misreadings, where MEGA has it."""
    mt = ' '.join(t['t'] for t in mm)
    mk = re.sub(r'^["“”\'*]*\d{0,3}[)\]]?\s*', '', key(mt))
    t = w['t']
    core = re.sub(r'[^\w]', '', t).replace(']', '')
    looks_lc = (
        LC.match(
            t.replace('"', '').replace(')', '', 1) if t.startswith('"') else t
        )
        or LC.match(w['a'])
        or re.fullmatch(r'["“)]*[(\[]?[1lI\]|]\.?\s?[ce]{1,2}\.?', t)
    )
    if (
        mm
        and re.fullmatch(r'[1lI]?[ce]{0,2}', core)
        and re.match(r'^\(?l\.c\.', mk)
        and looks_lc
    ):
        paren = '(' if mk.startswith('(') else ''
        rest = mk[len(paren) + 4 :]
        if re.search(r'\w', rest):
            rest = re.sub(r'[\w.]+', '', rest)
        return paren + 'l. c.' + rest
    if (
        re.fullmatch(r'\(?[1lI\]|]\.', t)
        and nxt.startswith(('c', 'e'))
        and re.match(r'^\(?[1lI]\.', mk)
    ):
        return ('(' if t.startswith('(') else '') + 'l.'
    km = key(mt)
    if mm and km.startswith(('l.c.', '(l.c.')):
        m = LC.match(t) or LC.match(w['a'])
        if m:
            return m.group(1) + 'l. c.' + km[4 + km.startswith('(') :]
    return None


def classify_refpunct(reg, X, M, wit):
    """One-word regions: 'l. c.', refs detached from their word, and a vote
    on the tail (ref, quotes, punctuation) where the letters agree."""
    (i1, i2), (j1, j2) = reg
    if i2 - i1 != 1:
        return None
    w, mm = X[i1], M[j1:j2]
    lc = loco_citato(w, mm, X[i2]['x'] if i2 < len(X) else '')
    if lc is not None:
        return record([w], mm, cls='loco_citato', take=lc, auto=True)
    if not mm:
        return None
    if not re.search(r'[^\W\d_]{2}', w['t']) and not re.search(
        r'[^\W\d_]{2}', w['a']
    ):
        mt = ''.join(t['t'] for t in mm)
        if (
            j1 > 0
            and M[j1 - 1].get('refafter')
            and not re.search(r'\w', mt)
            and '/' not in mt + w['t'] + w['a']
        ):
            return record(
                [w],
                mm,
                m=mt,
                cls='ref_detached',
                take=R + QUOTES.sub('“', mt),
                auto=True,
            )
        return None
    mtext = ''.join(t['t'] + ('¤' if t.get('refafter') else '') for t in mm)

    def head(z):
        return QUOTES.sub(
            '“', re.match(r'^[^\w]*', z.replace(' ', '')).group(0)
        )

    if len({head(w['t']), head(w['a']), head(mtext)}) > 1:
        return None
    m2 = wit['m2'].read(i1, i2)
    tails, cores = {}, {}
    for kind, txt in (('t', w['t']), ('a', w['a']), ('m', mtext), ('m2', m2)):
        if not txt:
            continue
        core, tail = tail_canon(txt, kind)
        if core is None:
            continue
        cores[kind] = alnum(key(core))
        if tail is not None:
            tails[kind] = tail
    if len({v.lower() for v in cores.values()}) > 1:
        return None
    votes = collections.Counter(tails.values())
    if not votes:
        return None
    best, n = votes.most_common(1)[0]
    if 'R' in tails.get('m', '') and 'R' not in best:
        # the MEGA refs are reliable; keep the others' punctuation around it
        mt = tails['m']
        pre = mt[: mt.index('R')]
        others = [v for k, v in tails.items() if k != 'm']
        best = mt
        if others and max(others.count(v) for v in others) >= 2:
            maj = max(set(others), key=others.count)
            if maj.startswith(pre):
                best = pre + 'R' + maj[len(pre) :]
        n = 2
    if tails.get('t', '').count('..') and best.count('.') < 2:
        # the MEGA layer loses spaced leader dots
        best, n = tails['t'], 2
    second = votes.most_common(2)[1][1] if len(votes) > 1 else 0
    if n < 2 or second == n and best != tails.get('m'):
        return None
    m = re.match(r'^(.*[^\W\d_])', w['t'].replace(' ', ''))
    letters = m.group(1) if m else w['x']
    if (
        cores.get('m')
        and alnum(key(letters)) != cores['m']
        and cores.get('a') == cores['m']
    ):
        letters = re.match(r'^(.*[^\W\d_])', w['a']).group(1)
    return record(
        [w],
        mm,
        m2=m2,
        cls='ref_punct_vote',
        take=letters + best.replace('R', R),
        auto=True,
        tails=tails,
    )


# the scan decides the punctuation


def img_punct(w, cache={}):
    k = (w['leaf'], tuple(w['box']))
    if k not in cache:
        try:
            cache[k] = punct.read(w['leaf'], w['box'], w.get('xh') or 30)
        except Exception:
            cache[k] = None
    return cache[k]


def proj(s):
    """Punctuation after the last letter."""
    m = re.match(r'^.*[^\W\d_]', s or '')
    return re.sub(r'[^.,;:!?]', '', (s or '')[m.end() :] if m else '')


def hpat(tail):
    """Refs as H) (the figures stand high, the paren is full size), closing
    quotes as H; punctuation kept."""
    t = re.sub(rf'{R}|R|\d{{1,3}}[a-z]?\)', 'H)', tail)
    t = re.sub(r'[“”"‘’\'*ʰ]', 'H', t)
    t = re.sub(r'[^H.,;:!?)]', '', t)
    return re.sub(r'H+', 'H', t)


def image_check(r, reg, X):
    """Where the readings differ in the punctuation of a one-word decision,
    take the one the scan shows."""
    (i1, i2), _ = reg
    take = r.get('take')
    if i2 - i1 != 1 or 'box2' in X[i1] or take is None or ' ' in take.strip():
        return r
    st, sa, sm_ = r['t'], r['a'], r['m']
    cands = {proj(z) for z in (st, sa, sm_) if z}
    if len(cands) < 2 and proj(take) in cands:
        return r
    got = img_punct(X[i1])
    if not got or '¿' in got:
        return r
    pg = re.sub(r'[^.,;:!?]', '', got)
    src = next((z for z in (st, sa, sm_) if z and proj(z) == pg), None)
    if not pg or src is None or proj(take) == pg:
        return r
    # the R of the placeholder is no letter of the word
    m1 = re.match(r'^(.*[^\W\d_])(.*)$', take.replace(R, '¤'))
    m2 = re.match(r'^(.*[^\W\d_])(.*)$', src)
    if not m1 or not m2:
        return r
    tail, newtail = m1.group(2), m2.group(2)
    slots = [k for k, ch in enumerate(tail) if ch in '.,;:!?']
    if '¤' in tail and '¤' not in newtail and len(slots) == len(pg):
        # the scan's punctuation into the places the take has for it
        chars = list(tail)
        for k, ch in zip(slots, pg):
            chars[k] = ch
        newtail = ''.join(chars)
    elif '¤' in tail and '¤' not in newtail:
        marks = ''.join(ch for ch in tail if ch not in '.,;:!?')
        newtail = (
            marks + pg if tail.index('¤') < min(slots or [99]) else pg + marks
        )
    r.update(
        take=(m1.group(1) + newtail.replace('"', '“')).replace('¤', R),
        img=got,
        cls=r['cls'] + '+img',
        auto=True,
    )
    return r


def image_order(r, reg, X):
    """For an open punctuation case: the reading whose order of refs, quotes
    and punctuation matches the scan's pattern, or None."""
    (i1, i2), _ = reg
    if i2 - i1 != 1 or 'box2' in X[i1]:
        return None
    got = img_punct(X[i1])
    if got:
        got = re.sub(r'¿(?=ʰ)|(?<=ʰ)¿', 'ʰ', got)
    if not got or '¿' in got:
        return None
    gp = hpat(got)
    srcs = [r.get('m_ref') or r['m'], r['a'], r['t']]
    if not gp or any(c in z for z in srcs for c in '!?'):
        return None
    opts = {}
    tails = r.get('tails') or {}
    for kind in ('m', 'a', 't', 'm2'):
        if kind in tails:
            opts.setdefault(hpat(tails[kind]), tails[kind])
    for kind, z in zip(('m', 'a', 't'), srcs):
        _, tl = tail_canon(z, kind)
        if tl is not None:
            tl = re.sub(r'“+', '“', tl)
            opts.setdefault(hpat(tl), tl)
    hit = [tl for p, tl in opts.items() if p == gp]
    if len(hit) != 1:
        return None
    tl = re.sub(r'“+', '“', re.sub(r'[*\'‘’ʰ"]', '“', hit[0])).replace('R', R)
    m = re.match(r'^(.*[^\W\d_])', (r.get('take') or r['x']).replace(R, '¤'))
    if not m:
        return None
    body = m.group(1).replace('¤', R)
    hm = re.match(r'^\W*', r['m']).group(0)
    ha = re.match(r'^\W*', r['a']).group(0)
    if not re.match(r'^\W', body) and hm and ha:
        body = hm.replace('"', '„') + body
    return body + tl


# glyphs as the print has them

DQ = set('„“”"«»*')
SQ = set("‚‘’'`")
DASH = set('—–-')


def _cls(ch):
    if ch in DQ or ch in SQ:
        return 'Q'
    if ch in DASH:
        return 'D'
    return ch.lower()


def _glyph_map(c, t):
    a, b = [_cls(x) for x in c], [_cls(x) for x in t]
    m = {}
    for i, j, n in SequenceMatcher(
        None, a, b, autojunk=False
    ).get_matching_blocks():
        for k in range(n):
            m[i + k] = t[j + k]
    return m


def fix_glyphs(c, t, a_='', m_=''):
    """Quotes, apostrophes and dashes of c as the print has them: Tesseract's
    glyph where it reads one, unless it says single where ABBYY is silent
    and MEGA says double; else by position."""
    m = _glyph_map(c, t)
    ma = _glyph_map(c, a_) if a_ else {}
    mm = _glyph_map(c, m_) if m_ else {}
    for i, g in list(m.items()):
        if (
            g in SQ
            and mm.get(i) in DQ
            and ma.get(i) not in SQ
            and not (
                0 < i < len(c) - 1 and c[i - 1].isalpha() and c[i + 1].isalpha()
            )
        ):
            m[i] = '„' if g == '‚' else '“'
            c = c[:i] + m[i] + c[i + 1 :]
    for i, g in list(m.items()):
        if g in SQ and c[i] in DQ and ma.get(i) not in SQ:
            m[i] = '„' if g == '‚' else '“'
    out = []
    for i, ch in enumerate(c):
        prev = c[i - 1] if i else ' '
        nxt = c[i + 1] if i + 1 < len(c) else ' '
        word_start = (
            not prev.isalnum() and prev not in '.,;:!?' and nxt.isalnum()
        )
        g = m.get(i)
        if ch in DQ or ch in SQ:
            if ch in SQ and prev.isalpha() and nxt.isalpha():
                ch = '’'
            elif g in ('„', '“', '‚', '‘'):
                ch = g
            elif (
                ch in SQ
                and prev.isalpha()
                and nxt == ' '
                and g in ("'", '’', None)
            ):
                ch = '’'
            elif ch in SQ:
                ch = '‚' if word_start else '‘'
            else:
                ch = '„' if word_start else '“'
        elif ch in DASH:
            standalone = (
                (prev == ' ' or prev.isdigit())
                and (nxt == ' ' or nxt.isdigit())
                and not (prev.isdigit() and nxt.isdigit() and g == '-')
            )
            if g == '—' or standalone and (ch != '-' or prev == ' '):
                ch = '—'
        out.append(ch)
    s = ''.join(out)
    s = re.sub(r'(?<![\w.])([(\[]?)[1I\]|]\.\s?c\.', r'\1l. c.', s)
    return re.sub(r'(?<![\w.])([(\[]?)I\.\s?e\.', r'\1l. c.', s)


def split_at(take, n):
    """take with a space after its n-th letter or digit."""
    cnt = 0
    for i, ch in enumerate(take):
        if ch.isalnum():
            cnt += 1
            if cnt == n:
                return take[: i + 1] + ' ' + take[i + 1 :].lstrip('’\'')
    return take


def finalize(r, reg, X):
    take = r.get('take')
    if not take:
        return r
    st, sa, sm_ = r['t'], r['a'], r['m']
    take = fix_glyphs(take, st, sa, sm_).replace('ı', 'i')
    take = re.sub(r'(?<!\S)ä(?=[\s,]|$)', 'à', take)
    # spacing as MEGA has it where both forms are words
    if (
        ' ' in take
        and ' ' not in sm_.strip()
        and re.search(r'[^\W\d_] [^\W\d_]', take)
    ):
        joined = re.sub(r'(?<=[^\W\d_]) (?=[^\W\d_])', '', take)
        if alnum(key(joined)).lower() == alnum(key(sm_)).lower() and lexical(
            joined
        ):
            take = joined
    (i1, i2), _ = reg
    nxt = X[i2]['x'] if i2 < len(X) else ''
    if re.fullmatch(r'[(\[]?[1I\]|l]\.', take) and nxt.startswith('c'):
        take = take[:-2] + 'l.' if len(take) > 2 else 'l.'
    # the case of the first letter after MEGA where the scan OCRs disagree
    at, aa, am, ak = (alnum(key(z)) for z in (st, sa, sm_, take))
    if (
        ak
        and am
        and ak.lower() == am.lower()
        and ak != am
        and at.lower() == aa.lower()
        and at != aa
    ):
        k = next(i for i, ch in enumerate(take) if ch.isalpha())
        take = take[:k] + next(ch for ch in sm_ if ch.isalpha()) + take[k + 1 :]
    parts = sm_.replace('ß', 'ss').split()
    if (
        ' ' not in take
        and len(parts) == 2
        and alnum(key(take)).lower() == alnum(key(sm_)).lower()
    ):
        a_, b_ = parts
        if a_.endswith('-') and b_.startswith('und'):
            # an elliptic hyphen: "Whig- und"
            stem = a_[:-1]
            if take.startswith(stem):
                take = a_ + ' ' + take[len(stem) :]
        elif (
            not a_.endswith('-')
            and lexical(a_)
            and lexical(b_)
            and len(alnum(a_)) > 1
            and len(alnum(b_)) > 1
        ):
            take = split_at(take, len(re.sub(r'\W', '', a_)))
    # stray marks (pencil) that MEGA does not have
    take = re.sub(r'(?<=\S)\s+[*×+^`\'‘’]+(?=\s|$)', '', take)
    if sm_ and not re.search(r'[„“"«»]', sm_):
        take = re.sub(r'(?<=\S)\s+[„“”]+(?=\s|$)', '', take)
    if (
        sm_
        and re.search(r'[^\W\d_][’\'][^\W\d_]', take)
        and not re.search(r"[’']", sm_)
    ):
        take = re.sub(r'(?<=[^\W\d_])[’\'](?=[^\W\d_])', ' ', take)
    r['take'] = take
    return r


def classify(reg, X, M, mew, wit):
    for f in (classify_refpunct, classify_fraction, classify_vote):
        r = f(reg, X, M, wit)
        if r is not None:
            break
    else:
        r = classify_rules(reg, X, M, mew)
    j1, j2 = reg[1]
    r['m_ref'] = ''.join(
        t['t'] + ('¤' if t.get('refafter') else '') for t in M[j1:j2]
    )
    r = image_check(r, reg, X)
    if not r['auto'] and r['cls'] in ('punct_open', 'punct_check'):
        t2 = image_order(r, reg, X)
        if t2:
            r.update(take=t2, auto=True, cls=r['cls'] + '+imgorder')
    r['xr'], r['mr'] = list(reg[0]), list(reg[1])
    return finalize(r, reg, X)


def classify_vote(reg, X, M, wit):
    """Vote of Tesseract, ABBYY, MEGA (text layer and own OCR together as one
    vote) and 1867 where it agrees locally."""
    (i1, i2), (j1, j2) = reg
    ws, mm = X[i1:i2], M[j1:j2]
    if not ws or any(t.get('refafter') for t in mm):
        return None
    r = record(ws, mm, union=True)
    st, sa, sm_ = r['t'], r['a'], r['m']
    m2 = wit['m2'].read(i1, i2)
    e = wit['e'].read(i1, i2)
    r.update(m2=m2, e=e)
    kt, ka, km = key(st), key(sa), key(sm_)
    votes = collections.Counter([kt, ka])
    if e is not None:
        votes[e] += 1
    if m2 is None or m2 == km:
        votes[km] += 1
    else:
        votes[km] += 0.5
        votes[m2] += 0.5
    cands = {kt: st, ka: sa, km: sm_.replace('ß', 'ss')}
    if m2 is not None and m2 not in cands:
        cands[m2] = None
    ranked = [k for k, _ in votes.most_common() if k in cands]
    if not ranked:
        return None
    best = ranked[0]
    nb = votes[best]
    second = max((v for k, v in votes.items() if k != best), default=0)
    mega_k = km if m2 is None or m2 == km else None
    if kt == ka and e is not None and e == mega_k and e != kt:
        return print_vs_mega_1867(r, i2, X)
    if nb < 2.5 or nb - second < 1.5 or cands.get(best) is None:
        return None
    take = cands[best]
    for src in (st, sa):
        if key(src) == best and not re.search(r'[\\|]', src):
            take = src
            break
    if kt == ka and best != kt:
        if re.search(r'\d', kt + best) or e != best:
            r.update(cls='vote_against_print', take=None, auto=False)
        else:
            r.update(cls='vote_against_print_1867', take=take, auto=True)
        return r
    r.update(cls=f'vote_{nb:g}', take=take, auto=True)
    return r


def stray(st, sm_, last):
    """The print has marks that MEGA and 1867 do not, where type does not
    stand: apart from the word, a lone quote before it, a hyphen within the
    line or after punctuation. Specks and pencil."""
    pm = re.sub(r'[\w\s]', '', sm_)
    px = re.sub(r'[\w\s]', '', st)
    if len(px) <= len(pm) or any(px.count(ch) < pm.count(ch) for ch in pm):
        return False
    return bool(
        re.search(r'\s[^\w\s„(]+(\s|$)', st)
        or re.match(r"^[‚‘’'`]+\w", st)
        and not re.search(r"[‚‘’'`]", sm_)
        or re.search(r'\w-$', st)
        and not sm_.endswith('-')
        and not last['eol']
        or re.search(r'[.,;:]-$', st)
    )


def print_vs_mega_1867(r, i2, X):
    """Both scan OCRs read alike, MEGA and 1867 agree against them: a joint
    OCR error, a correction by MEGA (the print stays), or a misprint of
    1890."""
    sx, st, sm_ = r['x'], r['t'], r['m']
    mfix = sm_.replace('ß', 'ss')
    junky = re.search(r'[^\w\s.,;:!?()„“"\'’\-–—]', st) or re.search(
        r'\w[’\']\w', st
    )
    at, am = alnum(key(st)), alnum(key(sm_))
    if re.search(r'\d', at + am):
        r.update(cls='print_vs_mega_1867_number', take=sx, auto=True)
    elif at == am:
        pm = re.sub(r'[\w\s]', '', sm_)
        px = re.sub(r'[\w\s]', '', st)
        missing = (
            len(pm) > len(px)
            and all(pm.count(ch) >= px.count(ch) for ch in set(px))
            and not re.search(r'[„“"«»‚‘\']', pm)
        )
        r.update(
            cls='print_vs_mega_1867_punct',
            take=mfix if junky or missing or stray(st, sm_, X[i2 - 1]) else sx,
            auto=True,
        )
    elif junky or confusable(st, sm_) or confusable(st.replace('b', 'h'), sm_):
        r.update(cls='joint_ocr_error_1867', take=mfix, auto=True)
    elif (
        len(am) > len(at)
        and am.startswith(at)
        and lexical(st)
        and len(sm_.split()) > len(st.split())
        and not (i2 < len(X) and alnum(key(X[i2]['x'])) == am[len(at) :])
    ):
        r.update(cls='ocr_dropped_word', take=mfix, auto=True)
    elif lexical(st):
        r.update(cls='print_kept_mega_1867_differ', take=sx, auto=True)
    elif lexical(sm_):
        r.update(cls='druckfehler_candidate', take=mfix, auto=True)
    else:
        r.update(cls='errata_open', take=None, auto=False)
    return r


REFJUNK = re.compile(r'[^\W\d_][^\s\w]{0,2}(?:\s?[\d*?!°®•]{1,3}[)\]])')
JUNK = re.compile(
    r'(?<=\S)\s+(?:[^\w\s]{0,2}\w?[^\w\s]{1,3}|\d{1,2}\)?)(?=\s|$)'
    r'|[^\wäöüÄÖÜ\s.,;:"„“”\'’]{0,3}\d{0,3}\)(?=[.,;:!?"“]*$)'
    r'|(?<=[^\W\d_])[*°®>]{1,3}(?=[.,;:!?"“]*$)'
)


def classify_rules(reg, X, M, mew):
    """The rules before the vote, with MEW 23 as a further check."""
    (i1, i2), (j1, j2) = reg
    ws, mm = X[i1:i2], M[j1:j2]
    r = record(ws, mm, union=True)
    sx, st, sa, sm_ = r['x'], r['t'], r['a'], r['m']
    mews = ''.join(t for i in range(i1, i2) for t in mew.get(i, []) if t != '|')
    r['mew'] = mews
    if any(t.get('refafter') for t in mm) or (
        REFJUNK.search(st) and REFJUNK.search(sa) and not REFJUNK.search(sm_)
    ):
        st, sa, sx = (JUNK.sub('', z) for z in (st, sa, sx))
    kx, kt, ka, km = key(sx), key(st), key(sa), key(sm_)
    digits = re.search(r'\d', kt + ka)
    mfix = sm_.replace('ß', 'ss')

    def done(c, take=None, auto=True):
        r.update(cls=c, take=take, auto=auto)
        return r

    if kx == km:
        return done('agree', sx)
    if km in (kt, ka):
        pick, other = (st, sa) if km == kt else (sa, st)
        ap, ao = alnum(key(pick)), alnum(key(other))
        if ap != ao:
            lp, lo = lexical(pick), lexical(other)
            if lo and not lp and len(ao) > 1:
                return done('lex_overrides_majority', other)
            trivial = ap.lower() == ao.lower() or re.sub(
                r'[Il1|]', 'I', ap
            ) == re.sub(r'[Il1|]', 'I', ao)
            if lo and lp and not trivial:
                return done('confusion_check', None, False)
        return done('mega_picks_ocr', pick)
    if km.isupper() and km.lower() == kx.lower():
        return done('heading_case', sx)
    acc = accent_choice(st, sa, sm_, r['leaf'], r['ubox'])
    if acc is not None:
        return done(acc[0], acc[1], acc[1] is not None)
    if re.search(r'[=½¼¾]|\d\s*/|/\s*\d', sx + sa + sm_):
        return done('formula', None, False)
    at, aa, am = alnum(kt), alnum(ka), alnum(km)
    if at == aa == am or alnum(kx) == am:
        if kt == ka:
            vx, vm = vkey(sx), vkey(sm_)

            def strip(v):
                return re.sub(r'(?<=\s)[^\w\s„“"]{1,3}(?=\s|$)', '', v).strip()

            if strip(vx) == strip(vm) or vx.replace('"', '') == vm.replace(
                '"', ''
            ):
                return done('punct_style', requote(strip(vx)))
            px = re.sub(r'[^.,;:]', '', strip(vx))
            pm = re.sub(r'[^.,;:]', '', strip(vm))
            if px and pm and px != pm and len(px) == len(pm):
                return done('punct_check', None, False)
            return done('punct_print', requote(strip(vx)))
        v = vote(st, sa, sm_)
        if v is not None:
            return done('punct_vote', requote(v))
        return done('punct_open', None, False)
    if at == aa:
        if digits:
            # numbers corrected by MEGA are not taken over
            if not re.search(r'[®°*§|]|^\W+$', st):
                return done('mega_number_differs', sx)
            return done('number', None, False)
        lx, lm = lexical(sx), lexical(sm_)
        if mews and mews == mnorm(sx) and mews != mnorm(sm_):
            return done('mew_confirms_print', sx)
        if lx and (not lm or mnorm(sx) == mnorm(sm_)):
            return done('mega_ocr_error', sx)
        if not lx and lm and confusable(st, sm_):
            return done('joint_ocr_error', mfix)
        if lx and lm:
            return done('mega_differs_both_words', None, False)
        return done('print_suspect', None, False)
    # the scan OCRs disagree and MEGA matches neither
    if digits:
        return done('number_3way', None, False)
    nm = mnorm(sm_)

    def umlauts(z):
        z = z.replace('ae', 'ä').replace('oe', 'ö').replace('ue', 'ü')
        return re.sub(r'[^äöüÄÖÜ]', '', z).lower()

    for o in (st, sa):
        if re.search(r'[\\|]', o):
            continue
        if lexical(o) and mnorm(o) == nm and umlauts(o) == umlauts(sm_):
            core = re.sub(r'^\W+|\W+$', '', o)
            hm = re.match(r'^\W*', sm_).group(0).replace('"', '„')
            tm = re.search(r'\W*$', sm_).group(0).replace('"', '“')
            return done('mega_ortho_confirms', hm + core + tm)
    if lexical(sm_) and (
        mews == nm or confusable(st, sm_) or confusable(sa, sm_)
    ):
        return done('mega_resolves', mfix)
    if mews and mews in (mnorm(st), mnorm(sa)):
        return done('mew_resolves', st if mews == mnorm(st) else sa)
    return done('open', None, False)
