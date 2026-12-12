"""Lines set off from the text, for the rules that EPUB and PDF share: a
calculation has lining figures, and a paragraph stays with what it
introduces."""

import re

from .dom import H

BLOCK_LINES = ('c', 'et', 'right')


def is_calc(e, patterns):
    """A calculation set off from the text: it has an operator or a sum under
    a rule."""
    s = ' '.join(''.join(e.itertext()).split())
    s = re.sub(patterns['no_calc'], '', s)
    return bool(re.search(r'[=+×]', s)) or (
        any('u' in (x.get('class') or '').split() for x in e.iter())
        and any(c.isdigit() for c in s)
    )


def setoff(e):
    c = (e.get('class') or '').split()
    return (
        e.tag == H + 'div'
        and 'list' in c
        or (e.tag == H + 'p' and c[:1] and c[0] in BLOCK_LINES)
    )


def sec_title(e, patterns):
    """A paragraph that serves as a heading."""
    return e.tag == H + 'p' and bool(
        re.match(patterns['section_title'], ''.join(e.itertext()))
    )
