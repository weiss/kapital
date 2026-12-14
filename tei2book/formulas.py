"""Formulas in a subset of TeX, as XHTML."""

import re

from .dom import add_text, el
from .tables import VULGAR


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


# commands with the number of their arguments
ARGUMENTS = {
    'frac': 2,
    'mathrm': 1,
    'bcases': 1,
    'rows': 1,
    'braced': 2,
    'lab': 2,
    'nt': 2,
    'ov': 1,
    'br': 1,
}
COMMAND = re.compile(
    r'\\(?:(ldots|begin\{cases\})'
    r'|(frac|mathrm|bcases|rows|braced|lab|nt|ov|br(?!ace)))'
)


def render_rows(rows, parent, cls, roman):
    box = el(parent, 'span', cls)
    for r in rows:
        render_tex(r.strip(), el(box, 'span', 'row'), roman)


def render_command(name, args, parent, roman):
    if name == 'frac' and all(
        re.fullmatch(r'\d{1,3}', a.strip()) for a in args
    ):
        num, den = (a.strip() for a in args)
        if f'{num}/{den}' in VULGAR:
            add_text(parent, VULGAR[f'{num}/{den}'])
        else:
            fr = el(parent, 'span', 'vf')
            el(fr, 'sup').text = num
            fr[0].tail = '/'
            el(fr, 'sub').text = den
    elif name == 'frac':
        fr = el(parent, 'span', 'frac')
        render_tex(args[0].strip(), el(fr, 'span', 'num'), roman)
        el(fr, 'span', 'fs').text = '/'
        render_tex(args[1].strip(), el(fr, 'span', 'den'), roman)
    elif name == 'mathrm':
        render_tex(args[0].strip(), parent, True)
    elif name == 'braced':
        braced(*args, parent, roman)
    elif name == 'ov':
        render_tex(args[0], el(parent, 'span', 'ov'), roman)
    elif name in ('lab', 'nt'):
        box = el(parent, 'span', 'lab' if name == 'lab' else 'lab nt')
        el(box, 'span', 'lt').text = args[0]
        if name == 'lab':
            el(box, 'span', 'lbr').text = '\u00a0'
        render_tex(args[1], el(box, 'span', 'ln'), roman)
    else:
        cls = {'bcases': 'cases bb', 'rows': 'cases nb', 'br': 'stack'}[name]
        render_rows(split_top(args[0], '\\\\'), parent, cls, roman)


def render_tex(src, parent, roman=False):
    i, text = 0, ''
    while i < len(src):
        m = COMMAND.match(src, i)
        if not m and src[i] not in '{_^':
            text += src[i]
            i += 1
            continue
        if text:
            tex_text(parent, text, roman)
            text = ''
        if m and m[2]:
            args, i = [], m.end()
            for _ in range(ARGUMENTS[m[2]]):
                arg, i = read_arg(src, i)
                args.append(arg)
            render_command(m[2], args, parent, roman)
        elif m and m[1] == 'ldots':
            add_text(parent, '…')
            i = m.end()
        elif m:
            end = src.index('\\end{cases}', i)
            rows = split_top(src[m.end() : end], '\\\\')
            render_rows(rows, parent, 'cases', roman)
            i = end + len('\\end{cases}')
        elif src[i] == '{':
            group, i = read_group(src, i)
            parts = split_top(group, '\\atop')
            if len(parts) == 2:
                render_rows(parts, parent, 'stack', roman)
            else:
                render_tex(group, parent, roman)
        else:
            tag = 'sub' if src[i] == '_' else 'sup'
            arg, i = read_arg(src, i + 1)
            render_tex(arg, el(parent, tag), roman)
    if text:
        tex_text(parent, text, roman)
