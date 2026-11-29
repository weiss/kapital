"""Read the OCR text layer of the MEGA II/10 PDF into token streams.

Text and notes are told apart by font size, superior figures become refs or
note numbers, the page breaks of 1890 (|n|) become tokens, margin line
numbers, running heads and page numbers are dropped.
"""

import collections
import re
import statistics
import sys

import pymupdf

import paths

PB = re.compile(r'[|\\]*[|\\]([0-9]{1,3}|[IVXL]{1,7})[|\\]')
NUMLIKE = r'[0-9IlSO*]'


def spans(page):
    out = []
    for b in page.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            for sp in l['spans']:
                if not sp['text'].strip():
                    continue
                x0, y0, x1, y1 = sp['bbox']
                out.append(
                    {
                        'text': sp['text'],
                        'size': sp['size'],
                        'ital': bool(sp['flags'] & 2) or 'Ital' in sp['font'],
                        'x0': x0,
                        'y0': y0,
                        'x1': x1,
                        'y1': y1,
                        'base': l['bbox'][3],
                    }
                )
    return out


def group_lines(sps):
    sps = sorted(sps, key=lambda s: (s['base'], s['x0']))
    lines = []
    for s in sps:
        if lines and abs(s['base'] - lines[-1][-1]['base']) < 3.5:
            lines[-1].append(s)
        else:
            lines.append([s])
    return [sorted(l, key=lambda s: s['x0']) for l in lines]


def body_size(sps):
    """The largest font size with a real share of the page; notes may
    outweigh the text."""
    sizes = collections.Counter()
    for s in sps:
        sizes[round(s['size'], 1)] += len(s['text'])
    total = sum(sizes.values())
    if not total:
        return None
    near = {
        z: sum(n for y, n in sizes.items() if abs(y - z) <= 0.35) for z in sizes
    }
    return max(z for z in sizes if near[z] >= 0.06 * total)


def is_line_number(s, body):
    t = s['text'].strip()
    return (
        re.fullmatch(r'\d{1,2}', t)
        and int(t) % 5 == 0
        and s['size'] > 0.65 * body
        and (s['x0'] > 405 or s['x1'] < 68)
    )


def page_lines(pno, doc):
    sps = spans(doc[pno])
    body = body_size(sps)
    if body is None:
        return [], 10
    # a superior note number sits on a baseline of its own
    merged = []
    for l in group_lines(sps):
        prev = merged[-1] if merged else None
        if (
            prev
            and len(prev) == 1
            and re.fullmatch(r'\s*[0-9*]{1,3}\s*', prev[0]['text'])
            and prev[0]['size'] < 0.7 * body
            and 0 < l[0]['base'] - prev[0]['base'] < 13
            and prev[0]['x1'] <= l[0]['x0'] + 2
        ):
            merged[-1] = prev + l
        else:
            merged.append(l)
    lines = []
    for l in merged:
        txt = ''.join(s['text'] for s in l).strip()
        if l[0]['y1'] < 68 or l[0]['y0'] > 625 and re.fullmatch(r'\d+', txt):
            continue
        l = [s for s in l if not is_line_number(s, body)]
        if l and l[-1]['x1'] > 410:
            m = re.search(r'\s+(\d{1,2})\s*$', l[-1]['text'])
            if m and int(m.group(1)) % 5 == 0:
                l[-1] = dict(l[-1], text=l[-1]['text'][: m.start()] + ' ')
        if l and l[0]['x0'] < 66:
            m = re.match(r'\s*(\d{1,2})\s+', l[0]['text'])
            if m and int(m.group(1)) % 5 == 0:
                l[0] = dict(l[0], text=l[0]['text'][m.end() :])
        if not l:
            continue
        main = [s for s in l if s['size'] > 0.85 * body or len(s['text']) > 3]
        size = statistics.median(s['size'] for s in main or l)
        lines.append(
            {'spans': l, 'small': size < 0.88 * body, 'base': l[0]['base']}
        )
    first = notes_start(lines)
    for i, l in enumerate(lines):
        l['note'] = i >= first
    return lines, body


def notes_start(lines):
    """Index of the first note line. Preferred: the run of small lines that
    lasts to the foot of the page; else a small line after a gap or one that
    starts with a note number."""
    small = [l['small'] for l in lines]
    n = len(lines)
    pitch = [b['base'] - a['base'] for a, b in zip(lines, lines[1:])]
    med = statistics.median(pitch) if pitch else 12
    tail = [
        i
        for i in range(1, n)
        if all(small[i:]) and not small[i - 1] and n - i >= 2
    ]
    cands = [
        i for i in range(n) if small[i] and sum(small[i:]) >= 0.8 * (n - i)
    ]
    gapped = [i for i in cands if i > 0 and pitch[i - 1] > 1.3 * med]
    starts = [
        i
        for i in cands
        if re.match(
            r'\s*[0-9IlSOn*]{0,3}\s?[0-9a-z]?\s*\)',
            ''.join(s['text'] for s in lines[i]['spans'])[:8],
        )
    ]
    return (tail or gapped or starts or [n])[0]


def line_tokens(line, body):
    """Words of a line; superior figures become refs or note numbers."""
    toks = []
    for s in line['spans']:
        txt = s['text']
        small = s['size'] < (0.6 if line['note'] else 0.78) * body
        if small and re.fullmatch(rf'\s*{NUMLIKE}{{1,3}}[a-z]?\s*', txt):
            kind = 'nnum' if line['note'] and not toks else 'ref'
            toks.append({'kind': kind, 't': txt.strip()})
            continue
        for w in re.findall(r'\S+|\s+', txt):
            if w.isspace():
                toks.append({'kind': 'sp'})
            else:
                toks.append({'kind': 'w', 't': w, 'ital': s['ital']})
    # glue the pieces that a span change split without a space
    out = []
    for t in toks:
        if (
            t['kind'] == 'w'
            and out
            and out[-1]['kind'] == 'w'
            and not out[-1].get('end')
        ):
            out[-1]['t'] += t['t']
            out[-1]['ital'] = out[-1]['ital'] and t['ital']
        elif t['kind'] == 'sp':
            if out and out[-1]['kind'] == 'w':
                out[-1]['end'] = True
        else:
            out.append(dict(t))
    for k, t in enumerate(out):
        t.pop('end', None)
        if (
            k
            and out[k - 1]['kind'] in ('ref', 'nnum')
            and t['kind'] == 'w'
            and t['t'].startswith(')')
        ):
            t['t'] = t['t'][1:]
    out = [t for t in out if t['kind'] != 'w' or t['t']]
    # a note number read as a quote mark: "')"
    if (
        line['note']
        and out
        and out[0]['kind'] == 'w'
        and re.match(r"^['‘’`]?\)", out[0]['t'])
    ):
        out[0]['t'] = out[0]['t'][out[0]['t'].index(')') :]
        out.insert(0, {'kind': 'nnum', 't': '?'})
    return out


def stream(first, last):
    """Body and note token streams for PDF pages first..last (1-based)."""
    doc = pymupdf.open(paths.MEGA_PDF)
    res = {'body': [], 'notes': []}
    for pno in range(first - 1, last):
        lines, body = page_lines(pno, doc)
        for line in lines:
            part = 'notes' if line['note'] else 'body'
            toks = line_tokens(line, body)
            for t in toks:
                t['mpage'] = pno - 39
            res[part].extend(toks)
            res[part].append({'kind': 'eol'})
    for part in res:
        res[part] = split_pb(dehyphen(res[part]))
    return res


def dehyphen(toks):
    """Join words broken at the line end; the hyphen stays before a capital."""
    out = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t['kind'] == 'eol':
            i += 1
            continue
        if (
            t['kind'] == 'w'
            and t['t'].endswith('-')
            and len(t['t']) > 1
            and i + 1 < len(toks)
            and toks[i + 1]['kind'] == 'eol'
        ):
            j = i + 2
            while j < len(toks) and toks[j]['kind'] == 'eol':
                j += 1
            if j < len(toks) and toks[j]['kind'] == 'w':
                nxt = toks[j]
                stem = t['t'] if nxt['t'][:1].isupper() else t['t'][:-1]
                out.append(
                    dict(
                        t,
                        t=stem + nxt['t'],
                        ital=t['ital'] and nxt['ital'],
                        hy=True,
                    )
                )
                i = j + 1
                continue
        out.append(t)
        i += 1
    return out


def split_pb(toks):
    """Page breaks of 1890 as tokens of their own, before the word they
    split."""
    out = []
    for t in toks:
        if t['kind'] != 'w' or not re.search(r'[|\\]', t['t']):
            out.append(t)
            continue
        parts = PB.split(t['t'])
        for k in range(1, len(parts), 2):
            out.append({'kind': 'pb', 'n': parts[k], 'mpage': t['mpage']})
        txt = re.sub(r'[|\\]', '', parts[0] + ''.join(parts[2::2]))
        if txt:
            out.append(dict(t, t=txt))
    return out


def section(first, last, stop_pb, start_pb=None):
    """The streams between two page breaks of 1890. Notes before the first
    ref of the section and after its last are dropped."""
    s = stream(first, last)
    if start_pb:
        b = s['body']
        k = next(
            i
            for i, t in enumerate(b)
            if t['kind'] == 'pb' and t['n'] == start_pb
        )
        s['body'] = b[k:]
        n0 = next(
            (
                int(t['t'])
                for t in s['body']
                if t['kind'] == 'ref' and t['t'].isdigit()
            ),
            None,
        )
        if n0:
            nt = s['notes']
            k = next(
                (
                    i
                    for i, t in enumerate(nt)
                    if t['kind'] == 'nnum'
                    and re.fullmatch(r'\d+', t['t'])
                    and int(t['t']) >= n0
                ),
                0,
            )
            s['notes'] = nt[k:]
    res = {}
    last_ref = 0
    for part in ('body', 'notes'):
        out = []
        for t in s[part]:
            if t['kind'] == 'pb' and t['n'] == stop_pb:
                break
            if part == 'body' and t['kind'] == 'ref' and t['t'].isdigit():
                if last_ref == 0 or int(t['t']) <= last_ref + 3:
                    last_ref = max(last_ref, int(t['t']))
            if (
                part == 'notes'
                and t['kind'] == 'nnum'
                and re.fullmatch(r'[\dSlIO]+', t['t'])
                and int(t['t'].translate(str.maketrans('SlIO', '8110')))
                > last_ref
            ):
                break
            out.append(t)
        res[part] = out
    return res


if __name__ == '__main__':
    s = stream(int(sys.argv[1]), int(sys.argv[2]))
    for part in s:
        print(part, len(s[part]))
        print(
            ' '.join(
                (
                    t['t']
                    if t['kind'] == 'w'
                    else f"[{t['kind']}:{t.get('t', t.get('n'))}]"
                )
                for t in s[part][:150]
            )
        )
