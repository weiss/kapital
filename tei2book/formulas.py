"""Formulas in a subset of TeX, as XHTML."""

import re

from .dom import add_text, el


def read_group(src, i):
    assert src[i] == '{', (src, i)
    depth, j = 0, i
    while True:
        depth += {'{': 1, '}': -1}.get(src[j], 0)
        if depth == 0:
            return src[i + 1 : j], j + 1
        j += 1


def split_top(src, sep):
    parts, depth, last, i = [], 0, 0, 0
    while i < len(src):
        c = src[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        elif depth == 0 and src.startswith(sep, i):
            parts.append(src[last:i])
            i += len(sep)
            last = i
            continue
        i += 1
    parts.append(src[last:])
    return parts


def read_arg(src, i):
    while i < len(src) and src[i] == ' ':
        i += 1
    if src[i] == '{':
        return read_group(src, i)
    if src[i] == '\\':
        m = re.match(r'\\[A-Za-z]+', src[i:])
        return m.group(0), i + len(m.group(0))
    return src[i], i + 1


def tex_text(parent, s, roman):
    s = s.replace('&lt;', '<').replace('&gt;', '>').replace('~', '\u00a0')
    s = re.sub(r'(?<=\S) - (?=\S|$)', ' – ', s)
    if roman:
        s = re.sub(r'^- ', '– ', s)
    add_text(parent, s)


def braced(rows, body, parent, roman):
    """Text under overlapping brackets. rows names the brackets of each row,
    above (^) and below (_) the text, nearest row first, e.g. '^tu _ab _c'; body
    holds 'text :ids' segments separated by '|'.
    """
    rows = rows.split()
    segs = []
    for seg in split_top(body, '|'):
        text, _, ids = seg.rpartition(':') if ':' in seg else (seg, '', '')
        segs.append((text.strip(), set(ids.replace(' ', ''))))
    box = el(parent, 'span', 'brz')
    box.set('data-rows', ' '.join(rows))
    above = [r[1:] for r in rows if r[0] == '^'][::-1]
    below = [r[1:] for r in rows if r[0] == '_']
    for n, (text, ids) in enumerate(segs):
        s = el(box, 'span', 'bseg')
        s.set('data-on', ' '.join(sorted(ids)))

        def bar(row, side):
            on = ids & set(row)
            cls = ['bar', side] + (['on'] if on else [])
            cls += (
                ['l']
                if any(
                    n == min(k for k, x in enumerate(segs) if b in x[1])
                    for b in on
                )
                else []
            )
            cls += (
                ['r']
                if any(
                    n == max(k for k, x in enumerate(segs) if b in x[1])
                    for b in on
                )
                else []
            )
            el(s, 'span', ' '.join(cls)).text = '\u00a0'

        for row in above:
            bar(row, 'up')
        render_tex(text, el(s, 'span', 'btx'), roman)
        for row in below:
            bar(row, 'dn')


def render_tex(src, parent, roman=False):
    i, buf = 0, ''

    def flush():
        nonlocal buf
        if buf:
            tex_text(parent, buf, roman)
            buf = ''

    while i < len(src):
        if src.startswith('\\frac', i):
            flush()
            a, i = read_arg(src, i + 5)
            b, i = read_arg(src, i)
            fr = el(parent, 'span', 'frac')
            render_tex(a.strip(), el(fr, 'span', 'num'), roman)
            el(fr, 'span', 'fs').text = '/'
            render_tex(b.strip(), el(fr, 'span', 'den'), roman)
        elif src.startswith('\\mathrm', i):
            flush()
            a, i = read_arg(src, i + 7)
            render_tex(a.strip(), parent, True)
        elif src.startswith('\\ldots', i):
            flush()
            add_text(parent, '…')
            i += 6
        elif src.startswith('\\begin{cases}', i):
            flush()
            end = src.index('\\end{cases}', i)
            rows = split_top(src[i + 13 : end], '\\\\')
            box = el(parent, 'span', 'cases')
            for r in rows:
                render_tex(r.strip(), el(box, 'span', 'row'), roman)
            i = end + 11
        elif src.startswith('\\bcases', i) or src.startswith('\\rows', i):
            flush()
            kind = 'cases bb' if src.startswith('\\bcases', i) else 'cases nb'
            a, i = read_arg(src, i + (7 if kind == 'cases bb' else 5))
            box = el(parent, 'span', kind)
            for r in split_top(a, '\\\\'):
                render_tex(r.strip(), el(box, 'span', 'row'), roman)
        elif src.startswith('\\braced', i):
            flush()
            a, i = read_arg(src, i + 7)
            b, i = read_arg(src, i)
            braced(a, b, parent, roman)
        elif src.startswith('\\lab', i):
            flush()
            a, i = read_arg(src, i + 4)
            b, i = read_arg(src, i)
            box = el(parent, 'span', 'lab')
            el(box, 'span', 'lt').text = a
            el(box, 'span', 'lbr').text = '\u00a0'
            render_tex(b, el(box, 'span', 'ln'), roman)
        elif src.startswith('\\nt', i):
            flush()
            a, i = read_arg(src, i + 3)
            b, i = read_arg(src, i)
            box = el(parent, 'span', 'lab nt')
            el(box, 'span', 'lt').text = a
            render_tex(b, el(box, 'span', 'ln'), roman)
        elif src.startswith('\\ov', i):
            flush()
            a, i = read_arg(src, i + 3)
            render_tex(a, el(parent, 'span', 'ov'), roman)
        elif src.startswith('\\br', i) and not src.startswith('\\brace', i):
            flush()
            a, i = read_arg(src, i + 3)
            box = el(parent, 'span', 'stack')
            for r in split_top(a, '\\\\'):
                render_tex(r.strip(), el(box, 'span', 'row'), roman)
        elif src[i] == '{':
            flush()
            g, i = read_group(src, i)
            parts = split_top(g, '\\atop')
            if len(parts) == 2:
                box = el(parent, 'span', 'stack')
                for r in parts:
                    render_tex(r.strip(), el(box, 'span', 'row'), roman)
            else:
                render_tex(g, parent, roman)
        elif src[i] in '_^':
            flush()
            tag = 'sub' if src[i] == '_' else 'sup'
            a, i = read_arg(src, i + 1)
            render_tex(a, el(parent, tag), roman)
        else:
            buf += src[i]
            i += 1
    flush()
