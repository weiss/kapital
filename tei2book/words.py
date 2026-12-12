"""The blocks of running text in a TEI tree, their words, and which of these
are foreign."""

import re

from .dom import TEI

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


class WordList:
    """The words of an edition that tell its foreign passages.

    A word counts as foreign when most of the words around it are on the list
    of foreign words. A word also common in another language (Oct, Commission)
    and an English possessive count as foreign also when the words next to them
    do. Words known as German only stay German, short ones (mass) unless next
    to a foreign word.
    """

    def __init__(self, foreign=(), ambiguous=(), german=()):
        self.foreign = set(foreign)
        self.ambiguous = set(ambiguous)
        self.german = set(german)

    def is_foreign(self, w):
        return len(w) > 1 and (
            w in self.foreign or re.split("[’']", w)[0] in self.foreign
        )

    def foreign_flags(self, words):
        flags = []
        for i, w in enumerate(words):
            win = [x for x in words[max(0, i - 3) : i + 4] if len(x) > 1]
            f = sum(1 for x in win if self.is_foreign(x))
            flag = f * 2 > len(win)
            if flag and w in self.german:
                near = words[max(0, i - 1) : i] + words[i + 1 : i + 2]
                flag = len(w) < 6 and any(self.is_foreign(x) for x in near)
            flags.append(flag)
        for i, w in enumerate(words):
            if flags[i]:
                continue
            before, after = words[max(0, i - 2) : i], words[i + 1 : i + 3]
            if w in self.ambiguous:
                flags[i] = bool(
                    before[-1:]
                    and before[-1] in ORDINAL
                    or any(
                        len(side) == 2 and all(self.is_foreign(x) for x in side)
                        for side in (before, after)
                    )
                    or w == 'that'
                    and any(self.is_foreign(x) for x in after)
                )
            elif re.search("[’']s$", w) and self.is_foreign(w):
                flags[i] = any(self.is_foreign(x) for x in after)
        return flags
