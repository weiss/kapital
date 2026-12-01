"""Align the 1890 OCR with the MEGA text layer and the further witnesses and
decide each difference.

    align.py SECTION…

writes result-SECTION.json to the working directory and prints the counts
per class.
"""

import collections
import json
import sys
from difflib import SequenceMatcher

import decide
import e1867
import mega
import mega_ocr
import paths
import streams
import tablecheck


def moved_blocks(st):
    """Pairs of large one-sided regions, one in each stream or both in the
    notes, that hold the same text: what one side counts as text and the
    other as notes, or notes in another order."""
    big_x, big_m = [], []
    for part, d in st.items():
        for k, ((i1, i2), (j1, j2)) in enumerate(d['regs']):
            if i2 - i1 >= 12 and j2 - j1 <= 0.5 * (i2 - i1):
                big_x.append((part, k))
            if j2 - j1 >= 12 and i2 - i1 <= 0.5 * (j2 - j1):
                big_m.append((part, k))
    pairs, used = [], set()
    for px, kx in big_x:
        (i1, i2), _ = st[px]['regs'][kx]
        xs = ' '.join(st[px]['xw'][i1:i2])
        best = None
        for pm, km in big_m:
            if (pm, km) == (px, kx) or (pm, km) in used:
                continue
            _, (j1, j2) = st[pm]['regs'][km]
            ms = ' '.join(st[pm]['mw'][j1:j2])
            q = SequenceMatcher(None, xs, ms, autojunk=False).quick_ratio()
            if q > 0.55 and (best is None or q > best[0]):
                best = (q, pm, km)
        if best:
            used.add(best[1:])
            pairs.append((px, kx) + best[1:])
    return pairs


def run(sec):
    cfg = paths.SECTIONS[sec]
    a, b = cfg['mega']
    M = mega.section(a, b, cfg['stop'], cfg['start'])
    m2text = mega_ocr.text(range(a, b + 1))
    etext = dict(zip(('body', 'notes'), e1867.texts(sec)))
    st = {}
    for part in ('body', 'notes'):
        X = streams.ocr_stream(paths.pages_pickle(sec), part)
        MW = streams.mega_words(M[part])
        xw = [w['x'] for w in X]
        mw = [t['t'] for t in MW]
        st[part] = {
            'X': X,
            'MW': MW,
            'xw': xw,
            'mw': mw,
            'regs': streams.regions(xw, mw),
            'mew': streams.mew_support(xw, sec),
            'wit': {
                'm2': streams.Witness(xw, m2text),
                'e': streams.Witness(xw, etext[part], slack=2),
            },
        }
    cross = moved_blocks(st)
    drop = {c[:2] for c in cross} | {c[2:] for c in cross}
    res = {}
    for part, d in st.items():
        X, MW = d['X'], d['MW']
        regs = []
        for k, ((i1, i2), (j1, j2)) in enumerate(d['regs']):
            if (part, k) in drop:
                continue
            if i2 - i1 == j2 - j1 > 1:
                regs.extend(
                    [[i, i + 1], [j, j + 1]]
                    for i, j in zip(range(i1, i2), range(j1, j2))
                )
            else:
                regs.append([[i1, i2], [j1, j2]])
        recs = [decide.classify(r, X, MW, d['mew'], d['wit']) for r in regs]
        for px, kx, pm, km in cross:
            if px != part:
                continue
            (i1, i2), _ = d['regs'][kx]
            _, (j1, j2) = st[pm]['regs'][km]
            Ms = st[pm]['MW'][j1:j2]
            for (c0, c1), r in streams.regions(
                d['xw'][i1:i2], st[pm]['mw'][j1:j2]
            ):
                rr = decide.classify(
                    [[c0 + i1, c1 + i1], r], X, Ms, d['mew'], d['wit']
                )
                rr['moved'] = True
                rr['mpart'] = pm
                rr['mr'] = [rr['mr'][0] + j1, rr['mr'][1] + j1]
                recs.append(rr)
        res[part] = {'words': len(X), 'mega_words': len(MW), 'recs': recs}
    # tables transcribed for the first edition
    for name, leaves, _ in cfg['tables']:
        bag = set(tablecheck.toks(tablecheck.table_tokens(name)))
        for part in res:
            for x in res[part]['recs']:
                if x['leaf'] not in leaves:
                    continue
                tk = tablecheck.toks([x['t'], x['a'], x['m']])
                if len(tk) >= 2 and sum(t in bag for t in tk) >= 0.6 * len(tk):
                    x.update(cls=f'table_1867_{name}', auto=True, take=None)
    return res


def summary(res):
    for part, r in res.items():
        manual = sum(not x['auto'] for x in r['recs'])
        print(
            part, r['words'], r['mega_words'], len(r['recs']), 'manual', manual
        )
        c = collections.Counter((x['auto'], x['cls']) for x in r['recs'])
        for (auto, cls), n in sorted(
            c.items(), key=lambda kv: (kv[0][0], -kv[1])
        ):
            print(f"  {'auto' if auto else 'MANUAL':6} {cls:30} {n}")


if __name__ == '__main__':
    for sec in sys.argv[1:]:
        res = run(sec)
        with open(paths.result_json(sec), 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        print(sec)
        summary(res)
