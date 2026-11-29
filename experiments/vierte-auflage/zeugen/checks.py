"""Structure checks for a section: the MEGA refs and note numbers, MEGA's
italics against the pilot's spacing model for Sperrung, and where the page
breaks of MEW 23 fall in the 1890 text.

    checks.py SECTION
"""

import collections
import pickle
import re
import sys
from difflib import SequenceMatcher

import mega
import mewcheck
import paths
import rec
import streams


def footnotes(M):
    num = str.maketrans('SlIO', '8110')
    refs = [t['t'].translate(num) for t in M['body'] if t['kind'] == 'ref']
    notes = [t['t'].translate(num) for t in M['notes'] if t['kind'] == 'nnum']
    seq, last = [], 0
    for r in refs:
        m = re.fullmatch(r'(\d+)([a-z]?)', r)
        if m and (not last or last <= int(m.group(1)) <= last + 2):
            seq.append(r)
            last = int(m.group(1))
    plain = {int(s) for s in seq if s.isdigit()}
    first = min(plain) if plain else 1
    print(f'refs in order: {len(seq)} of {len(refs)} superior figures')
    print('  missing:', sorted(set(range(first, last + 1)) - plain))
    print(f'note starts: {len(notes)}:', ' '.join(notes))


def spaced(leaf, t, bigr):
    """As assemble.spaced, without loading the pilot's pages."""
    s = rec.sperr_score(leaf, t, bigr)
    core = re.sub(r'[^A-Za-zÄÖÜäöüß]', '', t['x'])
    if s is None:
        g = rec.glyph_gaps(leaf, t)
        return (
            len(core) >= 3
            and len(g) >= 2
            and sum(1 for x in g if x >= 0.13) / len(g) >= 0.75
        )
    return (s >= 0.085 and len(core) >= 3) or s >= 0.12


def sperrung(X, M):
    with open(f'{rec.W}/bigr.pkl', 'rb') as f:
        bigr = pickle.load(f)
    MW = streams.mega_words(M['body'])
    xk, xo = streams.subtokens([w['x'] for w in X])
    mk, mo = streams.subtokens([t['t'] for t in MW])
    pairs = {}
    for a, b, n in SequenceMatcher(
        None, xk, mk, autojunk=False
    ).get_matching_blocks():
        for k in range(n):
            pairs.setdefault(xo[a + k], mo[b + k])
    cnt = collections.Counter()
    disagree = []
    for i, j in pairs.items():
        w = X[i]
        if len(re.sub(r'[^A-Za-zÄÖÜäöüß]', '', w['x'])) < 3:
            continue
        x0, y0, x1, y1 = w['box']
        t = {'x': w['x'], 't': w['t'], 'x0': x0, 'y0': y0, 'x1': x1, 'y1': y1}
        try:
            sp = spaced(w['leaf'], t, bigr)
        except Exception:
            continue
        it = MW[j].get('ital', False)
        cnt[(sp, it)] += 1
        if sp != it:
            disagree.append(f"{w['leaf'] - 36}:{w['x']}({'S' if sp else 'K'})")
    print(
        'spacing model / MEGA italics:',
        {f'{a}/{b}': n for (a, b), n in cnt.items()},
    )
    print(
        '  differ (S: spacing only, K: italics only):', ' '.join(disagree[:40])
    )


HEAD = re.compile(
    r'^(\d{2,3})\s+\S.*(Abschnitt|Geld)'
    r'|.*(Kapitel|Ware|Vorwort|Nachwort).*?\s(\d{2,3})\s*$'
)


def mew_pages(X, sec):
    """MEW page numbers stand in its running heads; the first MEW word of a
    page that aligns to a 1890 word marks the break."""
    a, b = mewcheck.RANGES[sec]
    toks, page = [], None
    for ln in mewcheck.MEW[a - 1 : b]:
        s = ln.strip()
        m = HEAD.match(s)
        if m and len(s) < 60:
            page = int(m.group(1) or m.group(4))
            toks.append(('PB', page))
            continue
        for p in s.split():
            n = mewcheck.norm(p)
            if n:
                toks.append((n, page))
    ours, owner = [], []
    for i, w in enumerate(X):
        for p in w['x'].split():
            n = mewcheck.norm(p)
            if n:
                ours.append(n)
                owner.append(i)
    words = [t[0] for t in toks if t[0] != 'PB']
    mew2ours = {}
    for a_, b_, n in SequenceMatcher(
        None, ours, words, autojunk=False
    ).get_matching_blocks():
        for k in range(n):
            mew2ours[b_ + k] = owner[a_ + k]
    breaks, idx, pending = {}, 0, None
    for t in toks:
        if t[0] == 'PB':
            pending = t[1]
            continue
        if pending is not None and idx in mew2ours:
            breaks[pending] = mew2ours[idx]
            pending = None
        idx += 1
    pages = sorted(breaks)
    mono = all(breaks[p] < breaks[q] for p, q in zip(pages, pages[1:]))
    print(
        f'MEW page breaks placed: {len(pages)} ({pages[0]}–{pages[-1]}), in order: {mono}'
    )
    for p in pages[:5]:
        i = breaks[p]
        before = ' '.join(w['x'] for w in X[max(0, i - 3) : i])
        after = ' '.join(w['x'] for w in X[i : i + 3])
        print(f'  MEW {p}: … {before} | {after} …')


if __name__ == '__main__':
    sec = sys.argv[1]
    cfg = paths.SECTIONS[sec]
    M = mega.section(*cfg['mega'], cfg['stop'], cfg['start'])
    X = streams.ocr_stream(paths.pages_pickle(sec), 'body')
    footnotes(M)
    sperrung(X, M)
    mew_pages(X, sec)
