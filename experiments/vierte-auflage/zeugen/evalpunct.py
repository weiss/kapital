"""Accuracy of punct.read on words whose punctuation all witnesses agree on.

evalpunct.py SECTION…
"""

import collections
import random
import re
import sys

import mega
import paths
import punct
import streams

for sec in sys.argv[1:]:
    cfg = paths.SECTIONS[sec]
    M = mega.section(*cfg['mega'], cfg['stop'], cfg['start'])
    res = collections.Counter()
    bad = collections.Counter()
    for part in ('body', 'notes'):
        X = streams.ocr_stream(paths.pages_pickle(sec), part)
        MW = streams.mega_words(M[part])
        inreg = set()
        for (i1, i2), _ in streams.regions(
            [w['x'] for w in X], [t['t'] for t in MW]
        ):
            inreg.update(range(i1, i2))
        cand = [
            i
            for i, w in enumerate(X)
            if i not in inreg
            and w['t'] == w['a'] == w['x']
            and 'box2' not in w
            and re.fullmatch(r'[^\W\d_]{2,}[.,;:!?)“]*', w['x'])
        ]
        random.seed(1)
        for i in random.sample(cand, min(400, len(cand))):
            w = X[i]
            truth = re.sub(r'^[^\W\d_]+', '', w['x'])
            got = punct.read(w['leaf'], w['box'], w['xh'])
            res[got == truth] += 1
            if got != truth:
                bad[(truth, got)] += 1
    n = sum(res.values())
    print(f'{sec}: {res[True]} of {n} right ({res[True] / n:.1%})')
    print('  wrong (truth, read):', bad.most_common(20))
