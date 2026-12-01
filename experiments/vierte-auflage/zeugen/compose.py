"""Compose the decided 1890 text of a section: the words with Sperrung, refs
and their notes, page breaks, paragraphs and headings.

    compose.py SECTION…

prints the structure found and what could not be placed.
"""

import collections
import json
import re
import statistics
import sys
from difflib import SequenceMatcher

import mega
import paths
import streams
import tablecheck

R = '⁽R⁾'
NNUM = re.compile(r'^[^\s(]{1,4}\)$')
HEADWORD = re.compile(
    r'^(?:[0-9lI]{1,2}[.)]|[A-D][.)]|[a-e]\))\s'
    r'|.*\b(?:Buch|Abschnitt|Kapitel|Vorwort|Nachwort|Auflage)\b'
)
NUMBERED = re.compile(r'^(?:[0-9lI]{1,2}[.)]|[A-D][.)]|[a-e]\))\s')
BARE = re.compile(r'^\S+ (?:Buch|Abschnitt|Kapitel)\.$')
PAGES = {'front': ('roman', 4), 'k1': ('arabic', 36), 'k8': ('arabic', 36)}


def roman(n):
    out = ''
    for v, s in (
        (50, 'L'),
        (40, 'XL'),
        (10, 'X'),
        (9, 'IX'),
        (5, 'V'),
        (4, 'IV'),
        (1, 'I'),
    ):
        while n >= v:
            out += s
            n -= v
    return out


def page_of(sec, leaf):
    kind, off = PAGES[sec]
    return roman(leaf - off) if kind == 'roman' else str(leaf - off)


def mega_words(toks):
    """streams.mega_words with the ref figures, note numbers and page breaks
    that precede or follow each word."""
    out, pending = [], {}
    for t in toks:
        if t['kind'] == 'w':
            out.append(dict(t, **pending))
            pending = {}
        elif t['kind'] == 'ref' and out:
            out[-1].setdefault('refs', []).append(t['t'])
        elif t['kind'] == 'nnum':
            pending['nnum'] = t['t']
        elif t['kind'] == 'pb':
            pending['pb'] = t['n']
    return out


def sub_spans(s):
    """Character spans of the sub-word tokens of s, or None where key()
    changes their number."""
    n = len(streams.SUB.findall(streams.key(s)))
    spans = [m.span() for m in streams.SUB.finditer(s.replace('ı', 'i'))]
    return spans if len(spans) == n else None


def align(X, MW):
    """For each MEGA word the 1890 word and sub-token its last matched
    sub-token falls on; for each 1890 word the MEGA words it shares
    sub-tokens with."""
    xk, xo = streams.subtokens([w['x'] for w in X])
    mk, mo = streams.subtokens([t['t'] for t in MW])
    first = {}
    for k, i in enumerate(xo):
        first.setdefault(i, k)
    last, x2m, m2x = {}, collections.defaultdict(list), {}
    sm = SequenceMatcher(None, xk, mk, autojunk=False)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            i, j = xo[a + k], mo[b + k]
            last[j] = (i, a + k - first[i])
            if j not in x2m[i]:
                x2m[i].append(j)
            m2x.setdefault(j, i)
    return last, x2m, m2x


# ---------------------------------------------------------------- labels


def label_cands(t):
    """Readings of a ref figure or note number as (number, suffix) with a
    score; a figure whose last digit was lost may stand for a longer one."""
    t = t.strip().rstrip(')')
    out = {}
    for v in {
        t.translate(str.maketrans('SsIlOoBi', '55110081')),
        t.translate(str.maketrans('SsIlOoBi', '85110081')),
    }:
        m = re.fullmatch(r'(\d+)(a?)', v)
        if not m:
            continue
        n, suf = int(m.group(1)), m.group(2)
        out[(n, suf)] = max(out.get((n, suf), 0), 1.0)
        if not suf:
            out.setdefault((n, 'a'), 0.5)
            if len(v) >= 2 and v.endswith('3'):
                out.setdefault((int(v[:-1]), 'a'), 0.6)
            for d in range(10):
                out.setdefault((n * 10 + d, ''), 0.4)
    return out


def lkey(lab):
    return (lab[0], lab[1])


def chain(cands, restart=False):
    """The best increasing sequence of labels over the occurrences, one label
    or None each; consecutive labels skip at most two numbers, and the
    numbering may start anew."""
    best = [dict() for _ in cands]  # label -> (score, prev occ, prev label)
    for k, cs in enumerate(cands):
        for lab, sc in cs.items():
            top = (sc, None)
            for k2 in range(max(0, k - 40), k):
                for lab2, (s2, _, _) in best[k2].items():
                    if restart and lab == (1, ''):
                        gap = 1  # numbering starts anew (prefaces)
                    elif lkey(lab2) >= lkey(lab):
                        continue
                    else:
                        gap = lab[0] - lab2[0] - (0 if lab[1] else 1)
                    if gap > 2:
                        continue
                    if s2 + sc - 0.4 * gap > top[0]:
                        top = (s2 + sc - 0.4 * gap, (k2, lab2))
            best[k][lab] = (top[0], *(top[1] or (None, None)))
    end = max(
        (
            (s, k, lab)
            for k in range(len(cands))
            for lab, (s, _, _) in best[k].items()
        ),
        default=None,
    )
    out = [None] * len(cands)
    while end:
        _, k, lab = end
        out[k] = lab
        _, pk, plab = best[k][lab]
        end = (0, pk, plab) if pk is not None else None
    return out


def assign(cands, labels):
    """Each label of the list to at most one occurrence, in order; a label
    left out costs. Returns the index of the label per occurrence."""
    n, m = len(cands), len(labels)
    NEG = float('-inf')
    # best[k][e]: occurrence k takes label e
    best = [[NEG] * m for _ in range(n)]
    back = [[None] * m for _ in range(n)]
    prefix = [(NEG, None)] * m  # max over earlier k of best + 0.4 e, e' <= e
    for k, cs in enumerate(cands):
        for e, lab in enumerate(labels):
            sc = cs.get(lab)
            if sc is None:
                continue
            p = prefix[e - 1] if e else (NEG, None)
            if p[0] > NEG and p[0] - 0.4 * (e - 1) > -0.4 * e:
                best[k][e] = sc + p[0] - 0.4 * (e - 1)
                back[k][e] = p[1]
            else:
                best[k][e] = sc - 0.4 * e
        run = (NEG, None)
        new = list(prefix)
        for e in range(m):
            v = best[k][e] + 0.4 * e if best[k][e] > NEG else NEG
            if v > run[0]:
                run = (v, (k, e))
            if run[0] > new[e][0]:
                new[e] = run
            if e and new[e - 1][0] > new[e][0]:
                new[e] = new[e - 1]
        prefix = new
    end, top = None, NEG
    for k in range(n):
        for e in range(m):
            v = best[k][e] - 0.4 * (m - 1 - e)
            if v > top:
                top, end = v, (k, e)
    out = [None] * n
    while end:
        k, e = end
        out[k] = e
        end = back[k][e]
    return out


def note_starts(toks):
    """MEGA's first words of three letters or more of each note, by its
    number (short ones are mostly l. c., which the OCRs read in many ways)."""
    out = {}
    for k, t in enumerate(toks):
        if t['kind'] in ('nnum', 'ref'):
            ws = []
            for u in toks[k + 1 : k + 12]:
                if u['kind'] in ('nnum', 'ref'):
                    break
                if u['kind'] == 'w' and len(streams.alnum(u['t'])) >= 3:
                    ws.append(u['t'])
            out.setdefault(t['t'], ws[:3])
    return out


def fmt_label(lab):
    return f'{lab[0]}{lab[1]})'


# ---------------------------------------------------------------- items


def items_of(X, MW, recs):
    """The 1890 words of a part as items: a word outside the differences, or
    the decided text of a difference (open ones as the pilot's reading)."""
    start = {}
    for r in recs:
        i1, i2 = r['xr']
        start[i1] = r
    out, i = [], 0
    while i < len(X):
        r = start.get(i)
        if r and r['xr'][1] > i:
            i2 = r['xr'][1]
            if r['auto'] and r.get('take'):
                text = r['take']
            else:
                text = ' '.join(w['x'] for w in X[i:i2])
            out.append({'text': text, 'i0': i, 'i1': i2, 'rec': r})
            i = i2
        else:
            out.append({'text': X[i]['x'], 'i0': i, 'i1': i + 1})
            i += 1
    for it in out:
        # the OCR's underscore stands for a space the print has
        it['text'] = it['text'].replace('_', ' ')
    return out


def lines_of(X):
    """Indices of the 1890 words grouped into print lines."""
    lines, cur = [], []
    for i, w in enumerate(X):
        if cur:
            p = X[cur[-1]]
            pleaf, pbox = p.get('box2', (p['leaf'], p['box']))
            if w['leaf'] != pleaf or (w['box'][1] + w['box'][3]) / 2 > pbox[3]:
                lines.append(cur)
                cur = []
        cur.append(i)
    if cur:
        lines.append(cur)
    return lines


def layout(X, lines):
    """Per line: indent from the left margin, gap to the right margin and
    the median x-height."""
    byleaf = collections.defaultdict(list)
    for ln in lines:
        byleaf[X[ln[0]]['leaf']].append(ln)
    out = {}
    for leaf, lns in byleaf.items():
        x0s = sorted(X[ln[0]]['box'][0] for ln in lns)
        x1s = sorted(
            X[ln[-1]].get('box2', (0, X[ln[-1]]['box']))[1][2] for ln in lns
        )
        left, right = x0s[len(x0s) // 4], x1s[-(len(x1s) // 4) - 1]
        for ln in lns:
            end = X[ln[-1]].get('box2', (0, X[ln[-1]]['box']))[1][2]
            out[ln[0]] = (
                X[ln[0]]['box'][0] - left,
                right - end,
                statistics.median(X[i]['xh'] for i in ln),
            )
    return out


def structure(X, lines):
    """Line roles: 'head' (with a block id), 'c' (centered), 'right', and
    paragraph starts. A heading starts with a centered or large line, or
    with a full line after a paragraph that is numbered and ends centered;
    centered lines continue it while it does not end with a period or is a
    bare label ("Erstes Kapitel.")."""
    lay = layout(X, lines)
    med = statistics.median(w['xh'] for w in X)
    info = []
    for ln in lines:
        a, b, xh = lay[ln[0]]
        t = ' '.join(X[i]['x'] for i in ln)
        info.append(
            {
                'a': a,
                'b': b,
                'big': xh > 1.5 * med,
                'centered': a > 90 and b > 90 and abs(a - b) < 150,
                'right': a > 600 and b < 120,
                'full': a < 40,
                'text': t,
            }
        )
    n = len(lines)
    role, head_id, hid = [None] * n, [None] * n, 0
    k = 0
    while k < n:
        f = info[k]
        after_par = (
            k == 0
            or info[k - 1]['b'] > 150
            or role[k - 1] == 'head'
            or re.search(r'[.!?][“"]?$', info[k - 1]['text'])
        )
        start = end = None
        if '=' not in f['text'] and (
            f['big'] or f['centered'] and HEADWORD.match(f['text'])
        ):
            start = end = k
        elif f['a'] < 120 and after_par and NUMBERED.match(f['text']):
            # a numbered heading set in full lines: it ends with a period on
            # a centered line or before an indented one
            for q in range(k, min(n, k + 4)):
                g = info[q]
                if q > k and not (g['centered'] or g['a'] < 120 > g['b']):
                    break
                nxt = info[q + 1] if q + 1 < n else None
                if g['text'].rstrip().endswith('.') and (
                    g['centered'] or nxt is None or 30 < nxt['a'] < 160
                ):
                    start, end = k, q
                    break
        if start is None:
            if f['centered']:
                role[k] = 'c'
            k += 1
            continue
        while end + 1 < n:
            g = info[end + 1]
            sofar = ' '.join(info[q]['text'] for q in range(start, end + 1))
            if (
                g['centered']
                and '=' not in g['text']
                and (not sofar.rstrip().endswith('.') or BARE.match(sofar))
                and not (
                    HEADWORD.match(g['text']) and BARE.match(sofar) is None
                )
            ):
                end += 1
            else:
                break
        hid += 1
        for q in range(start, end + 1):
            role[q], head_id[q] = 'head', hid
        k = end + 1
    para = [False] * n
    for k, f in enumerate(info):
        if role[k] is None and f['right'] and len(f['text'].split()) <= 4:
            role[k] = 'right'
        elif role[k] is None and f['a'] > 150 and f['b'] > 60:
            role[k] = 'c'
        if role[k] is None and (
            30 < f['a'] < 160 or k and role[k - 1] in ('head', 'c', 'right')
        ):
            para[k] = True
    return info, role, head_id, para


def table_span(X, name, leaves):
    """The 1890 word range of a table transcribed for the first edition:
    the lines on its leaves that are mostly its tokens, back to the line
    that announces it."""
    bag = set(tablecheck.toks(tablecheck.table_tokens(name)))
    lines = [ln for ln in lines_of(X) if X[ln[0]]['leaf'] in leaves]
    hit = []
    for k, ln in enumerate(lines):
        tk = tablecheck.toks([X[i]['x'] for i in ln])
        if tk and sum(t in bag for t in tk) >= 0.5 * len(tk):
            hit.append(k)
    if len(hit) < 3:
        return None
    # the longest run of hits with gaps of at most one line
    runs, cur = [], [hit[0]]
    for k in hit[1:]:
        if k - cur[-1] <= 2:
            cur.append(k)
        else:
            runs.append(cur)
            cur = [k]
    runs.append(cur)
    run = max(runs, key=len)
    a, b = run[0], run[-1]
    while a > 0 and run[0] - a < 10:
        prev = ' '.join(X[i]['x'] for i in lines[a - 1])
        if prev.rstrip().endswith(':'):
            break
        a -= 1
    return lines[a][0], lines[b][-1] + 1


def replace_tables(items, X, sec):
    for name, leaves, _ in paths.SECTIONS[sec]['tables']:
        span = table_span(X, name, leaves)
        if not span:
            continue
        i0, i1 = span
        ks = [
            k for k, it in enumerate(items) if it['i1'] > i0 and it['i0'] < i1
        ]
        first, last = items[ks[0]], items[ks[-1]]
        # words of a difference that reaches into the table stay outside
        before = [
            {'text': X[i]['x'], 'i0': i, 'i1': i + 1}
            for i in range(first['i0'], i0)
        ]
        after = [
            {'text': X[i]['x'], 'i0': i, 'i1': i + 1}
            for i in range(i1, last['i1'])
        ]
        items[ks[0] : ks[-1] + 1] = (
            before + [{'table': name, 'text': '', 'i0': i0, 'i1': i1}] + after
        )
    return items


# ---------------------------------------------------------------- refs


def place_refs(items, X, MW, last, part_m):
    """Insert R at each MEGA ref figure; returns per item the figure texts
    of its Rs in order."""
    owner = {}
    for n, it in enumerate(items):
        for i in range(it['i0'], it['i1']):
            owner[i] = n
    figs = collections.defaultdict(list)
    plain = collections.defaultdict(list)  # item -> [(pos, figure)]
    for j, t in enumerate(MW):
        for fig in t.get('refs', ()):
            r_items = [
                n
                for n, it in enumerate(items)
                if it.get('rec')
                and it['rec'].get('mpart', part_m) == part_m
                and it['rec']['mr'][0] <= j < it['rec']['mr'][1]
            ]
            if r_items:
                figs[r_items[0]].append(fig)
                continue
            if j not in last:
                continue
            i, k = last[j]
            n = owner[i]
            plain[n].append((i, k, fig))
    for n, it in enumerate(items):
        if n in figs:
            want = figs[n]
            have = it['text'].count(R)
            if have < len(want):
                txt = it['text']
                m = re.search(r'[.,;:!?]*$', txt)
                txt = (
                    txt[: m.start()] + R * (len(want) - have) + txt[m.start() :]
                )
                it['text'] = txt
            it['figs'] = want + ['?'] * (it['text'].count(R) - len(want))
        elif n in plain:
            txt = it['text']
            spans = sub_spans(txt)
            ins = []
            for i, k, fig in plain[n]:
                if spans and k < len(spans):
                    ins.append((spans[k][1], fig))
                else:
                    m = re.search(r'[.,;:!?]*$', txt)
                    ins.append((m.start(), fig))
            ins.sort()
            for pos, _ in reversed(ins):
                txt = txt[:pos] + R + txt[pos:]
            it['text'] = txt
            it['figs'] = [f for _, f in ins]
        else:
            # a take may carry Rs for figures MEGA has outside the region
            it['figs'] = ['?'] * it['text'].count(R)


# ---------------------------------------------------------------- section


def italic_of(it, X, MW, x2m, MWs):
    """Sperrung per word of an item, from MEGA's italics."""
    words = it['text'].split()
    if 'table' in it:
        return []
    r = it.get('rec')
    if r:
        M = MWs[r.get('mpart')] if r.get('mpart') else MW
        ms = [t for t in M[r['mr'][0] : r['mr'][1]] if re.search(r'\w', t['t'])]
        if len(ms) == len(words):
            return [t.get('ital', False) for t in ms]
        flags = {t.get('ital', False) for t in ms}
        return [flags == {True}] * len(words)
    js = [
        j
        for i in range(it['i0'], it['i1'])
        for j in x2m.get(i, ())
        if re.search(r'[^\W\d_]', MW[j]['t'])
    ]
    it_ = sum(MW[j].get('ital', False) for j in js)
    return [bool(js) and it_ * 2 > len(js)] * len(words)


def compose(sec):
    cfg = paths.SECTIONS[sec]
    res = json.load(open(paths.result_json(sec), encoding='utf-8'))
    M = mega.section(*cfg['mega'], cfg['stop'], cfg['start'])
    parts = {}
    MWs = {p: mega_words(M[p]) for p in ('body', 'notes')}
    for part in ('body', 'notes'):
        X = streams.ocr_stream(paths.pages_pickle(sec), part)
        MW = MWs[part]
        last, x2m, m2x = align(X, MW)
        items = replace_tables(items_of(X, MW, res[part]['recs']), X, sec)
        if part == 'body':
            place_refs(items, X, MW, last, part)
        for it in items:
            it['ital'] = italic_of(it, X, MW, x2m, MWs)
        parts[part] = {
            'X': X,
            'MW': MW,
            'items': items,
            'm2x': m2x,
        }
    report = []
    body, notes = parts['body'], parts['notes']
    # ref labels
    occ = [
        (n, q)
        for n, it in enumerate(body['items'])
        for q in range(it['text'].count(R))
    ]
    cands = [label_cands(body['items'][n]['figs'][q]) for n, q in occ]
    labs = chain(cands, restart=sec == 'front')
    E = []
    for (n, q), lab in zip(occ, labs):
        if lab:
            E.append(lab)
        body['items'][n].setdefault('labs', []).append(
            len(E) - 1 if lab else None
        )
    nums = [lab[0] for lab in E if not lab[1]]
    if nums:
        missing = sorted(set(range(nums[0], nums[-1] + 1)) - set(nums))
        if missing:
            report.append(f'refs missing: {missing}')
    junk = [
        body['items'][n]['figs'][q] for (n, q), lab in zip(occ, labs) if not lab
    ]
    if any(f != '?' for f in junk):
        report.append(
            'figures taken for no refs: '
            + ' '.join(f for f in junk if f != '?')
        )
    if '?' in junk:
        report.append(
            f'refs of a take without a MEGA figure: {junk.count("?")}'
        )
    # note starts: MEGA note numbers and the 1890 OCR's
    X, MW = notes['X'], notes['MW']
    owner = {}
    for n, it in enumerate(notes['items']):
        for i in range(it['i0'], it['i1']):
            owner[i] = n
    starts = collections.defaultdict(dict)
    for j, t in enumerate(MW):
        if 'nnum' in t and j in notes['m2x']:
            n = owner[notes['m2x'][j]]
            for lab, sc in label_cands(t['nnum']).items():
                starts[n][lab] = max(starts[n].get(lab, 0), sc)
            if t['nnum'] == '?':
                starts[n]['?'] = 1
        if t.get('refs') and j + 1 in notes['m2x']:
            # a note that starts within a line of notes
            n = owner[notes['m2x'][j + 1]]
            for lab, sc in label_cands(t['refs'][-1]).items():
                starts[n][lab] = max(starts[n].get(lab, 0), sc * 0.9)
    for i, w in enumerate(X):
        n = owner[i]
        cand = None
        if 'nlab' in w:
            cand = w['nlab']
        elif NNUM.match(w['x']) and i + 1 < len(X):
            cand = w['x']
        elif i and 'ref' in X[i - 1] and owner[i - 1] != n:
            cand = X[i - 1]['ref']
        if cand is None:
            continue
        for lab, sc in label_cands(cand).items():
            starts[n][lab] = max(starts[n].get(lab, 0), sc * 0.8)
        starts[n].setdefault('?', 1)
    order = sorted(starts)
    cl = []
    for n in order:
        c = {lab: sc for lab, sc in starts[n].items() if lab != '?'}
        if '?' in starts[n]:
            for lab in E:
                c.setdefault(lab, 0.3)
        cl.append(c)
    nlabs = assign(cl, E)
    note_at = {}
    for n, e in zip(order, nlabs):
        if e is not None:
            note_at[n] = e
    found = set(note_at.values())
    lost = [fmt_label(lab) for e, lab in enumerate(E) if e not in found]
    if lost:
        report.append(f'notes without a start: {" ".join(lost)}')
    texts = {}
    seq = sorted(note_at)
    for k, n in enumerate(seq):
        end = seq[k + 1] if k + 1 < len(seq) else len(notes['items'])
        texts[note_at[n]] = notes['items'][n:end]
    odd = []
    mstart = note_starts(M['notes'])
    for e, its in texts.items():
        lab = E[e]
        ref = mstart.get(f'{lab[0]}{lab[1]}')
        if ref is None:
            continue
        ours = [
            w
            for it in its
            for w in it['text'].split()
            if not NNUM.match(w) and len(streams.alnum(w)) >= 3
        ]
        a, b = (
            streams.alnum(streams.key(' '.join(z[:3]))).lower()
            for z in (ours, ref)
        )
        if SequenceMatcher(None, a, b).ratio() < 0.6:
            odd.append(fmt_label(lab))
    if odd:
        report.append(f'note starts unlike MEGA: {" ".join(odd)}')
    if seq and seq[0] > 0:
        report.append(
            'note text before the first start: '
            + ' '.join(it['text'] for it in notes['items'][: seq[0]])[:80]
        )
    # body layout
    X = body['X']
    lines = lines_of(X)
    info, role, head_id, para = structure(X, lines)
    line_of = {}
    for k, ln in enumerate(lines):
        for i in ln:
            line_of[i] = k
    return {
        'sec': sec,
        'items': body['items'],
        'X': X,
        'lines': lines,
        'line_of': line_of,
        'info': info,
        'role': role,
        'head_id': head_id,
        'para': para,
        'notes': texts,
        'labels': E,
        'report': report,
    }


def show(c):
    print(c['sec'])
    for line in c['report']:
        print(' ', line)
    seen = set()
    for k, ln in enumerate(c['lines']):
        if c['role'][k] == 'head' and c['head_id'][k] not in seen:
            seen.add(c['head_id'][k])
            ks = [
                q
                for q in range(len(c['lines']))
                if c['head_id'][q] == c['head_id'][k]
            ]
            print('  HEAD', ' / '.join(c['info'][q]['text'] for q in ks))
        elif c['role'][k] in ('c', 'right'):
            print(f"  {c['role'][k].upper():5}", c['info'][k]['text'][:70])
    print('  paragraphs', sum(c['para']), 'notes', len(c['notes']))


if __name__ == '__main__':
    for sec in sys.argv[1:]:
        show(compose(sec))
