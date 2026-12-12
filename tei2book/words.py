"""The blocks of running text in a TEI tree, their words, and which of these
are foreign.

A word counts as foreign when most of the words around it are on the list of
foreign words in variants/modern_map.json. A word also common in another
language (Oct, Commission) and an English possessive count as foreign also when
the words next to them do. Words the table knows as German only (not
"foreign?") stay German, short ones (mass) unless next to a foreign word.
"""

import json
import re
from pathlib import Path

from .dom import TEI

ROOT = Path(__file__).resolve().parent.parent
TABLE = json.loads(
    (ROOT / 'variants' / 'modern_map.json').read_text(encoding='utf-8')
)
FOREIGN = set(TABLE['foreign'])
AMBIGUOUS = {
    k for k, v in TABLE['map'].items() if v[1] == 'foreign?' or k in FOREIGN
}
GERMAN = {
    k for k, v in TABLE['map'].items() if v[1] in ('sz', 'word', 'compound')
} - FOREIGN
ORDINAL = {'st', 'nd', 'rd', 'th'}
BLOCKS = {
    TEI + t
    for t in (
        'p',
        'note',
        'head',
        'item',
        'cell',
        'l',
        'titlePart',
        'docImprint',
        'byline',
        'docAuthor',
        'trailer',
        'quote',
        'bibl',
        'fw',
        'label',
    )
}
BREAKS = {TEI + 'lb', TEI + 'pb'}
# letters for use in a character class
LETTER = "A-Za-zÄÖÜäöüßÀ-ÖØ-öø-ÿ\u0370-\u03ff\u1f00-\u1fff"
WORD = re.compile(
    r"[A-Za-zÄÖÜäöüßàâçéèêëîïôûùœæ]+(?:[’']s(?![A-Za-zÄÖÜäöüß]))?"
)


def blocks(root):
    text = root.find(TEI + 'text')
    for e in text.iter():
        if isinstance(e.tag, str) and e.tag in BLOCKS:
            yield e


def segments(block):
    """(element, 'text'|'tail') pairs of a block in reading order, without
    nested blocks' content."""
    out = []

    def walk(e):
        if e.text:
            out.append((e, 'text'))
        for c in e:
            if isinstance(c.tag, str) and c.tag in BLOCKS:
                pass
            elif isinstance(c.tag, str):
                walk(c)
            if c.tail:
                out.append((c, 'tail'))

    walk(block)
    return out


def is_foreign(w):
    return len(w) > 1 and (w in FOREIGN or re.split("[’']", w)[0] in FOREIGN)


def foreign_flags(words):
    flags = []
    for i, w in enumerate(words):
        win = [x for x in words[max(0, i - 3) : i + 4] if len(x) > 1]
        f = sum(1 for x in win if is_foreign(x))
        flag = f * 2 > len(win)
        if flag and w in GERMAN:
            near = words[max(0, i - 1) : i] + words[i + 1 : i + 2]
            flag = len(w) < 6 and any(is_foreign(x) for x in near)
        flags.append(flag)
    for i, w in enumerate(words):
        if flags[i]:
            continue
        before, after = words[max(0, i - 2) : i], words[i + 1 : i + 3]
        if w in AMBIGUOUS:
            flags[i] = bool(
                before[-1:]
                and before[-1] in ORDINAL
                or any(
                    len(side) == 2 and all(is_foreign(x) for x in side)
                    for side in (before, after)
                )
                or w == 'that'
                and any(is_foreign(x) for x in after)
            )
        elif re.search("[’']s$", w) and is_foreign(w):
            flags[i] = any(is_foreign(x) for x in after)
    return flags
