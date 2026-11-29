"""Check a table transcribed for the first edition against the 1890
witnesses of the page it stands on. Cells are compared as a multiset, since
the OCRs read headers of several lines in another order.

    tablecheck.py SECTION
"""

import collections
import os
import re
import sys

import mega
import paths
import streams


def table_tokens(name):
    out = []
    with open(
        os.path.join(paths.TABLES_1867, f'tab-{name}.txt'), encoding='utf-8'
    ) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('@') or set(line) <= set('=-'):
                continue
            line = re.sub(r'<lb/>', ' ', line.lstrip(':'))
            line = re.sub(r'<[^>]+>', '', line)
            for cell in line.split('|'):
                out.extend(cell.split())
    return out


def toks(strings):
    out = []
    for s in strings:
        for m in streams.SUB.finditer(streams.key(s)):
            if re.search(r'\w', m.group(0)):
                out.append(m.group(0))
    return out


def check(sec, name, leaves, mega_pages):
    """Number of cells, how many witnesses support each, the weak ones."""
    et = toks(table_tokens(name))
    X = [
        w
        for p in ('body', 'notes')
        for w in streams.ocr_stream(paths.pages_pickle(sec), p)
        if w['leaf'] in leaves
    ]
    M = mega.stream(*mega_pages)
    witnesses = [
        toks(w['t'] for w in X),
        toks(w['a'] for w in X),
        toks(
            t['t'] for p in ('body', 'notes') for t in M[p] if t['kind'] == 'w'
        ),
    ]
    support = [0] * len(et)
    for other in witnesses:
        bag = collections.Counter(other)
        for i, t in enumerate(et):
            if bag[t] > 0:
                bag[t] -= 1
                support[i] += 1
    hist = {k: support.count(k) for k in range(4)}
    return len(et), hist, [et[i] for i, c in enumerate(support) if c <= 1]


if __name__ == '__main__':
    sec = sys.argv[1]
    for name, leaves, mega_pages in paths.SECTIONS[sec]['tables']:
        n, hist, weak = check(sec, name, leaves, mega_pages)
        print(f'tab-{name}: {n} cells, supported by 0..3 witnesses: {hist}')
        print('  weak:', ' '.join(weak))
