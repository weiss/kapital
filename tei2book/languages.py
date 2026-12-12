"""English, French and Italian passages, recognized by their function words
and marked as <foreign xml:lang="…"> for hyphenation and screen readers."""

import re

from lxml import etree

from .dom import TEI, XML
from .words import BLOCKS, WORD, blocks, segments

FUNCTION = {
    'en': set(
        'the of and to is in that which it by as be are was for with not this'
        ' from or have has had their they his but been an at on its were would'
        ' will may all who than no so if these such those any upon into more'
        ' must our we he she them what when where there being can could should'
        ' do does very only other same one two between'.split()
    ),
    'fr': set(
        'le la les de des et est que qui une un du dans par pour sur au aux ne'
        ' pas il ils sont ces son sa ses leur leurs se plus ont été cette être'
        ' même tout tous on nous vous fait ou mais comme sans avec'.split()
    ),
    'it': set(
        'il lo gli di della delle dello degli dei del e è che non per una uno'
        ' sono come le alla alle al nel nella nelle si ma più essere hanno'
        ' anche cose loro questo questa sopra quale tutti'.split()
    ),
    'de': set(
        'der die das und ist zu den von nicht sich des dem mit auf ein eine als'
        ' auch es im wird sie dass daß er sind war für bei wie aus nur so oder'
        ' durch nach um sein seine ihre wenn ins zum zur beim vom am hat'
        ' haben werden diese dieser einer einem einen kann'.split()
    ),
}
SKIP = {TEI + t for t in ('formula', 'seg', 'figure')}
# numbers and signs after a run of foreign words, as in "p. 90, 91"
TRAIL = re.compile(r'\S*(?:\s+(?:(?![^\W\d_])\S)+)*')
QUOTE = re.compile(r'„[^“„]*(?:“|$)|^[^„“]*“')


def scores(text):
    words = [w.lower() for w in re.findall(r'[^\W\d_]+', text)]
    return {k: sum(w in s for w in words) for k, s in FUNCTION.items()}


def language(text, share):
    """Language of a passage, or None for German or unclear ones; 'share' is
    the part of its words the word list deems foreign."""
    if re.search('[äöüßÄÖÜ]', text):
        return None
    score = scores(text)
    if re.search(r'\b[ldnsc]’[aeiouéèh]', text, re.I) or re.search(
        '[éèêàçûôœ]', text
    ):
        score['fr'] += 1
    best = max(score, key=score.get)
    others = sum(v for k, v in score.items() if k != best)
    if best == 'de' or not score[best]:
        return None
    if share > 0.5 and score[best] > others:
        return best
    if score[best] >= 2 and score[best] > 2 * others:
        return best
    return None


def quotations(text, words, flags):
    """(start, end, language) of the quotations, and the words in quotation
    marks; an aside in parentheses or brackets counts on its own."""
    out, quoted = [], set()

    def judge(a, b, gaps=()):
        idx = [
            i
            for i, (x, y) in enumerate(words)
            if x >= a and y <= b and not any(g <= x < h for g, h in gaps)
        ]
        if not idx:
            return None
        share = sum(flags[i] for i in idx) / len(idx)
        rest = ''.join(
            ' ' if any(g <= k < h for g, h in gaps) else text[k]
            for k in range(a, b)
        )
        return language(rest, share)

    for m in QUOTE.finditer(text):
        asides = [
            (m.start() + p.start(), m.start() + p.end())
            for p in re.finditer(r'\([^()]*\)|\[[^][]*\]', m.group(0))
        ]
        lang = judge(m.start(), m.end(), asides)
        quoted |= {
            i
            for i, (x, y) in enumerate(words)
            if m.start() <= x and y <= m.end()
        }
        start = m.start() + m.group(0).startswith('„')
        for g, h in asides:
            own = judge(g, h)
            if lang and own != lang:
                out.append((start, g, lang))
                start = h
            if own and own != lang:
                out.append((g, h, own))
        if lang:
            out.append((start, m.end() - m.group(0).endswith('“'), lang))
    return out, quoted


def foreign_runs(text, words, flags, quoted):
    """(start, end, language) of the runs of foreign words outside quotation
    marks, without German function words at their ends."""

    def word(i):
        return text[slice(*words[i])]

    def continues(j):
        return (
            j < len(words)
            and flags[j]
            and j not in quoted
            and not re.search(
                r'[„“()[\]:;]', text[words[j - 1][1] : words[j][0]]
            )
        )

    i = 0
    while i < len(words):
        if not flags[i] or i in quoted:
            i += 1
            continue
        end = i + 1
        while continues(end):
            end += 1
        first, last = i, end - 1
        while last > first and word(last).lower() in FUNCTION['de']:
            last -= 1
        while first < last and (
            len(word(first)) == 1 or word(first).lower() in FUNCTION['de']
        ):
            first += 1
        if last - first >= 2:
            a = max(text.rfind(c, 0, words[first][0]) for c in ' \n\t') + 1
            b = words[last][1]
            b += len(TRAIL.match(text[b:]).group(0))
            lang = language(text[a:b], 0)
            if lang:
                yield a, b, lang
        i = end


def passages(text, words, flags):
    """(start, end, language) of the foreign passages in a block, in order and
    without overlaps."""
    found, quoted = quotations(text, words, flags)
    found += foreign_runs(text, words, flags, quoted)
    merged = []
    for a, b, lang in sorted(found):
        if merged and merged[-1][2] == lang and joins(text[merged[-1][1] : a]):
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]), lang)
            continue
        if merged and a < merged[-1][1]:
            a = merged[-1][1]
        if a < b:
            merged.append((a, b, lang))
    return merged


def joins(gap):
    """Whether two passages in the same language belong together across the
    words between them, as in an unquoted extract."""
    if re.search(r'[„“()[\]äöüßÄÖÜ]', gap):
        return gap == '' or gap.isspace()
    words = [w.lower() for w in re.findall(r'[^\W\d_]+', gap)]
    others = set().union(*(v for k, v in FUNCTION.items() if k != 'de'))
    return len(words) <= 6 and not any(
        w in FUNCTION['de'] and w not in others for w in words
    )


def length(e):
    """Characters an element adds to its block's text, as segments() reads
    it."""
    return sum(len(getattr(x, a)) for x, a in segments(e))


def wrap(node, a, b, lang):
    """Put the content of node between offsets a and b into <foreign>
    elements, as few as possible; notes and formulas stay outside."""
    items = [node.text or '']
    for c in node:
        items += [c, c.tail or '']
        c.tail = None
    node.text = None
    out, group, pos = [], [], 0

    def flush():
        if group:
            f = etree.Element(TEI + 'foreign')
            f.set(XML + 'lang', lang)
            put(f, group)
            out.append(f)
            group.clear()

    for it in items:
        if isinstance(it, str):
            n = len(it)
        elif not isinstance(it.tag, str) or it.tag in BLOCKS:
            n = 0
        else:
            n = length(it)
        x, y = max(a - pos, 0), min(b - pos, n)
        if isinstance(it, str):
            if x < y:
                out.append(it[:x])
                group.append(it[x:y])
                if y < n:
                    flush()
                    out.append(it[y:])
            else:
                if y <= 0:
                    flush()
                out.append(it)
        elif not n and a < pos < b and it.tag not in BLOCKS | SKIP:
            group.append(it)
        elif x == 0 and y == n and n and it.tag not in SKIP:
            group.append(it)
        elif x < y and it.tag not in SKIP:
            flush()
            wrap(it, x, y, lang)
            out.append(it)
        else:
            flush()
            out.append(it)
        pos += n
    flush()
    put(node, out)


def put(node, items):
    """Set an element's content from strings and elements."""
    last = None
    for it in items:
        if isinstance(it, str):
            if last is None:
                node.text = (node.text or '') + it
            else:
                last.tail = (last.tail or '') + it
        else:
            node.append(it)
            last = it


def mark(root, word_list):
    for blk in list(blocks(root)):
        segs = segments(blk)
        text = ''.join(getattr(e, a) for e, a in segs)
        words = [m.span() for m in WORD.finditer(text)]
        flags = word_list.foreign_flags([text[a:b] for a, b in words])
        for a, b, lang in reversed(passages(text, words, flags)):
            wrap(blk, a, b, lang)
