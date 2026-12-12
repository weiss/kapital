"""Spaces, line breaks and primes of the finished XHTML."""

import re

from lxml import etree

from .dom import ASCII_SPACE, H, rstrip_end
from .words import LETTER

FRACTIONS = '½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞'
NARROW = re.compile(r'(?:\S|\u202f)*\u202f(?:\S|\u202f)*')
PRIME_MARKS = {1: '′', 2: '″', 3: '″′'}


def join_centered(root):
    """Centered and right-aligned blocks keep the print's line breaks only where
    a line is short (lists, formulas)."""
    for sp in list(root.iter(H + 'span')):
        if (
            sp.get('class') not in ('c', 'et')
            or sp.find('.//' + H + 'br') is None
        ):
            continue
        tail, sp.tail = sp.tail, None
        segs = etree.tostring(sp, encoding='unicode').split('<br/>')
        out = segs[0]
        for seg in segs[1:]:
            prev = re.sub(r'<[^>]+>', '', out.split('<br/>')[-1]).strip()
            nxt = re.sub(r'<[^>]+>', '', seg).strip()
            if (
                len(prev) >= 40
                and re.search(rf'[{LETTER},]$', prev)
                and re.match(rf'[{LETTER}\d\u00bd]', nxt)
            ):
                out += ' ' + seg
            else:
                out += '<br/>' + seg
        new = etree.fromstring(out)
        new.tail = tail
        sp.getparent().replace(sp, new)


def wrap_narrow(root):
    """Thin spaces don't stretch in justified text, but allow a break; keep the
    group together."""
    for e in list(root.iter()):
        if not isinstance(e.tag, str):
            continue
        for attr in ('text', 'tail'):
            v = getattr(e, attr)
            if not v or '\u202f' not in v:
                continue
            if e.tag == H + 'title':
                setattr(e, attr, v.replace('\u202f', '\u00a0'))
                continue
            parts = NARROW.split(v)
            groups = NARROW.findall(v)
            setattr(e, attr, parts[0])
            if attr == 'text':
                parent, pos = e, 0
            else:
                parent, pos = e.getparent(), e.getparent().index(e) + 1
            for k, (g, rest) in enumerate(zip(groups, parts[1:])):
                sp = etree.Element(H + 'span', {'class': 'nobr'})
                sp.text, sp.tail = g.replace('\u202f', '\u2009'), rest
                parent.insert(pos + k, sp)


def split_displays(root):
    for p in list(root.iter(H + 'p')):
        disp = next(
            (d for d in p if 'disp' in (d.get('class') or '').split()), None
        )
        if disp is None:
            continue
        before = list(p)[: p.index(disp)]
        if not (p.text or '').strip() and all(
            b.get('class') == 'pb' and not (b.tail or '').strip()
            for b in before
        ):
            continue
        head = etree.Element(H + 'p', dict(p.attrib))
        p.addprevious(head)
        head.text, p.text = p.text, None
        for b in before:
            head.append(b)
        p.attrib.pop('id', None)
        p.set('class', ' '.join(filter(None, [p.get('class'), 'cont'])))


def nbsp_rules(signs, units, fraction_units, compounds, symbol):
    """Rules for non-breaking spaces. U+202F marks a narrow space;
    wrap_narrow() turns it into a thin space inside span.nobr."""
    rules = [
        (r'\bu\. ?s\. ?([wf])\.', 'u.\u202fs.\u202f\\1.'),
        (r'\bu\. d\. g\.', 'u.\u202fd.\u202fg.'),
        (
            r'\b(z|Z|d|D|u|U|s|l|v|i|o|resp|vgl)\.'
            r' (B|h|s|a|c|o|u|e|g|i|w|T|dgl|dergl)\.'
            r'(?!\u202f)',
            '\\1.\u202f\\2.',
        ),
        (rf'\b({compounds})\b', lambda m: m[0].replace(' ', '\u202f')),
        (rf'(\d)([{signs}])', '\\1\u202f\\2'),
        (rf'([\d{FRACTIONS}]) ([%{signs}])', '\\1\u202f\\2'),
        (rf'([\d{FRACTIONS}]) ({units})', '\\1\u00a0\\2'),
        (rf'(?<![\d{FRACTIONS}]\u202f)([{signs}]) (\d)', '\\1\u202f\\2'),
        (rf'([{FRACTIONS}])({fraction_units})', '\\1\u00a0\\2'),
        (r'\b(S|p|pp|Z|Nr|No|n|t|ch|Bd|Vol)\. (\d)', '\\1.\u00a0\\2'),
        # p. 2, 3: the last page of a list stays with the one before
        (
            r'(\b(?:S|p|pp)\.\u00a0\d+(?:, \d+)*), (?=\d+(?![\d–]|, \d))',
            '\\1,\u00a0',
        ),
        (r'§\. (\d)', '§.\u00a0\\1'),
        # 2 Röcke, 20 Ellen, but not 29 246 Personen
        (
            r'(?<![\d.,/\u202f])(\d{1,3}) (?=[A-ZÄÖÜ][a-zäöüß])',
            '\\1\u00a0',
        ),
        # a Ware, x Gold; Ware A, Kapital I
        (r'(?<![\w.′])([a-z][′″]?) (?=[A-ZÄÖÜ][a-zäöüß])', '\\1\u00a0'),
        (r'(?<=[a-zäöüß]) ([A-Z][′″]?)(?=[\s.,;:!?)]|$)', '\u00a0\\1'),
        # G – W, W′ – G′, w – g, but not inside W – G – W
        (
            rf'(?<![\w′.])(?<!– )({symbol}) – (?={symbol}(?!\w)(?! –))',
            '\\1\u00a0–\u00a0',
        ),
    ]
    return [(re.compile(rx), rep) for rx, rep in rules]


class Typography:
    """The typographic rules with the notation of an edition: 'signs' are set
    next to a number, 'units' and 'compounds' are regular expressions,
    'variables' the names of variables with more than one letter."""

    def __init__(self, signs, units, fraction_units, compounds, variables):
        self.signs = signs
        names = '|'.join(variables)
        self.rules = nbsp_rules(
            signs,
            units,
            fraction_units,
            compounds,
            rf'(?:{names}|[A-Za-z])[′″]*[₀-₉]*',
        )
        # G', W'', m'n, kp': the print's apostrophes after a variable are
        # primes (but not in l'homme)
        self.primed = re.compile(
            rf"(?<![{LETTER}])([A-Za-z]|{names})('{{1,3}})(?![{LETTER}]{{3}})"
        )

    def primes(self, s):
        return self.primed.sub(
            lambda m: m.group(1) + PRIME_MARKS[len(m.group(2))], s
        )

    def tidy(self, root):
        split_displays(root)
        for e in root.iter():
            if not isinstance(e.tag, str):
                continue
            for attr in ('text', 'tail'):
                v = getattr(e, attr)
                if v:
                    v = re.sub(r'[ \t\r\n]+', ' ', v)
                    v = self.primes(v)
                    for rx, rep in self.rules:
                        v = rx.sub(rep, v)
                    setattr(e, attr, v)
        for e in root.iter(H + 'span'):
            if e.get('class') == 'frac' and re.match(
                rf' [%{self.signs}]', e.tail or ''
            ):
                e.tail = '\u00a0' + e.tail[1:]
        for e in root.iter(H + 'span'):
            if e.get('class') != 'pb' or not (e.tail or '').startswith(' '):
                continue
            prev = e.getprevious()
            while (
                prev is not None and prev.get('class') == 'pb' and not prev.tail
            ):
                prev = prev.getprevious()
            before = prev.tail if prev is not None else e.getparent().text
            if before is None or before.endswith(' '):
                e.tail = e.tail.lstrip()
        for e in root.iter():
            if (
                isinstance(e.tag, str)
                and len(e) == 0
                and e.text
                and e.text.startswith(' ')
                and e.tag in (H + 'em', H + 'i')
            ):
                prev = e.getprevious()
                before = prev.tail if prev is not None else e.getparent().text
                if before and before.endswith(' '):
                    e.text = e.text.lstrip()
        for e in root.iter(
            H + 'p',
            H + 'h1',
            H + 'h2',
            H + 'h3',
            H + 'h4',
            H + 'h5',
            H + 'h6',
            H + 'div',
            H + 'td',
        ):
            # the figure spaces that align the numbers of a table column stay
            ws = ASCII_SPACE if e.tag == H + 'td' else None
            if e.text:
                e.text = e.text.lstrip(ws)
            k = 0
            while (
                k < len(e)
                and e[k].get('class') == 'pb'
                and not e[k].text
                and not (e.text or '').strip()
            ):
                if e[k].tail:
                    e[k].tail = e[k].tail.lstrip(ws)
                    if e[k].tail:
                        break
                k += 1
            rstrip_end(e, ws)
        for br in root.iter(H + 'br'):
            if br.tail:
                br.tail = br.tail.lstrip()
        for sp in root.iter(H + 'span'):
            if (
                (sp.get('class') or '').startswith('rek')
                and sp.tail
                and re.match(r' [+=—-] ', sp.tail)
            ):
                sp.tail = '\u00a0' + sp.tail[1:3] + '\u00a0' + sp.tail[3:]
        for sp in root.iter(H + 'span'):
            if sp.get('class') in ('c', 'et', 'right'):
                if sp.text:
                    sp.text = sp.text.lstrip()
                rstrip_end(sp)
                prev = sp.getprevious()
                if prev is not None and prev.tail:
                    prev.tail = prev.tail.rstrip()
                elif prev is None and sp.getparent().text:
                    sp.getparent().text = sp.getparent().text.rstrip()
                if sp.tail:
                    sp.tail = sp.tail.lstrip()
        for p in list(root.iter(H + 'p')):
            if not len(p) and not (p.text or '').strip():
                p.getparent().remove(p)
            elif (
                all(c.get('class') == 'pb' for c in p)
                and not (p.text or '').strip()
                and not any((c.tail or '').strip() for c in p)
            ):
                nxt = p.getnext()
                if nxt is not None and nxt.tag in (
                    H + 'p',
                    H + 'div',
                    H + 'table',
                    H + 'blockquote',
                ):
                    for c in reversed(list(p)):
                        nxt.insert(0, c)
                        c.tail = None
                    p.getparent().remove(p)
        join_centered(root)
        wrap_narrow(root)
