"""Read the TEI of a part: apply its corrections, undo the line breaks, fill in
what the transcription left out and adapt signs of the print."""

import re
import sys
from collections import Counter

from lxml import etree

from . import languages, tables
from .dom import TEI, TEI_NS, XML, local, remove_keep_tail, text_of
from .words import LETTER

GREEK_VARIANTS = str.maketrans(
    {'ϰ': 'κ', 'ϱ': 'ρ', 'ϑ': 'θ', 'ϐ': 'β', 'ϕ': 'φ'}
)
CONJ = {'und', 'oder', 'bis', 'resp', 'u', 'sowie', 'zum', 'zur'}


def apply_raw_fixes(s, fixes):
    """(old, new) must match exactly once; (old, new, n) exactly n times. The
    ditto mark 〃 of the transcription becomes „ as in the print, and the s
    of a possessive joins the highlighted name before it."""
    for old, new, *n in fixes:
        n = n[0] if n else 1
        if s.count(old) != n:
            sys.exit(
                f'raw fix: {old!r} found {s.count(old)} times, expected {n}'
            )
        s = s.replace(old, new)
    s = s.replace('&#x3003;', '&#x201E;')
    s = re.sub(r'(&#x2019;|’)</hi>s(?![A-Za-zäöüß])', r'\1s</hi>', s)
    return re.sub(r'<fw\b[^>]*>.*?</fw>', '', s, flags=re.S)


SPACED_HYPHEN = re.compile(
    rf'(?<=[{LETTER}])((?:</hi>)?) - ((?:<hi[^>]*>)?)(?=[{LETTER}])'
)


def spaced_hyphens(s):
    """A hyphen between spaces: suspended before a conjunction (Gold- resp.
    Silber), otherwise joining a compound (New-York)."""

    def sub(m):
        if re.match(
            r'(und|oder|bis|als|wie|noch)\b|resp\.', m.string[m.end() :]
        ):
            return m.group(1) + '- ' + m.group(2)
        return m.group(1) + '-' + m.group(2)

    parts = re.split(r'(<formula\b.*?</formula>)', s, flags=re.S)
    return ''.join(
        p if p.startswith('<formula') else SPACED_HYPHEN.sub(sub, p)
        for p in parts
    )


def merge_note_chains(root):
    by_id = {
        n.get(XML + 'id'): n
        for n in root.iter(TEI + 'note')
        if n.get(XML + 'id')
    }
    merged = 0
    for cont in [n for n in root.iter(TEI + 'note') if n.get('prev')]:
        head = by_id[cont.get('prev').lstrip('#')]
        while head.get('prev'):
            head = by_id[head.get('prev').lstrip('#')]
        lb = etree.SubElement(head, TEI + 'lb')
        lb.tail = cont.text
        for child in list(cont):
            head.append(child)
        remove_keep_tail(cont)
        merged += 1
    return merged


def normalize_greek(root):
    for t in root.iter():
        if isinstance(t.tag, str):
            if t.text:
                t.text = t.text.translate(GREEK_VARIANTS)
            if t.tail:
                t.tail = t.tail.translate(GREEK_VARIANTS)


def is_empty_table(e):
    return local(e) == 'table' and all(
        not (len(c) or (c.text or '').strip()) for c in e.iter(TEI + 'cell')
    )


def en_dashes(root):
    """Em dashes of the print as en dashes, as in present-day German typesetting
    (ranges, Gedankenstrich)."""
    for e in root.find(TEI + 'text').iter():
        if not isinstance(e.tag, str):
            continue
        for attr in ('text', 'tail'):
            v = getattr(e, attr)
            if v and '—' in v:
                setattr(e, attr, v.replace('—', '–'))


DOTS = re.compile(r'(^|[^\s.])(\s?)\.((?:\s?\.){2,})(?=\s*(.?))')


def ellipses(root):
    """Spaced dots of the print as an ellipsis; a dot set close to the word
    stays as a full stop. Long runs and runs before a number are leaders and
    only kept from breaking. The two dots ‥ of the transcription likewise."""

    def sub(m):
        if m.group(3).count('.') >= 6 or m.group(4).isdigit():
            return (
                m.group(1)
                + m.group(2)
                + re.sub(
                    r'\s', '\u202f', m.group(0)[len(m.group(1) + m.group(2)) :]
                )
            )
        if not m.group(1):
            return m.group(2) + '…'
        return m.group(1) + ('\u00a0…' if m.group(2) else '.\u00a0…')

    for e in root.find(TEI + 'text').iter():
        if not isinstance(e.tag, str):
            continue
        for attr in ('text', 'tail'):
            v = getattr(e, attr)
            if v and '‥' in v:
                v = re.sub(r'‥(?!\s*\d)', '…', v)
                setattr(e, attr, v)
            if v and ('. .' in v or '...' in v):
                setattr(e, attr, DOTS.sub(sub, v))


STOP = re.compile(r'“?[.!?]“?|“')


def marks_after_stop(root):
    """Footnote marks after the full stop and closing quote that the print sets
    them before; after an abbreviation the stop is not doubled."""
    for note in root.iter(TEI + 'note'):
        if note.get('place') != 'foot' or local(note.getparent()) == 'cell':
            continue
        host = note
        if (
            not note.tail
            and note.getnext() is not None
            and local(note.getnext()) == 'lb'
        ):
            host = note.getnext()
        m = STOP.match(host.tail or '')
        if not m:
            continue
        host.tail = host.tail[m.end() :]
        stop = m.group()
        prev = note.getprevious()
        if prev is not None:
            before = prev.tail or ''.join(prev.itertext())
        else:
            before = note.getparent().text or ''
        if stop.startswith('.') and before.rstrip().endswith('.'):
            stop = stop[1:]
        if prev is not None:
            prev.tail = (prev.tail or '').rstrip() + stop
        else:
            parent = note.getparent()
            parent.text = (parent.text or '').rstrip() + stop


def merge_empty_tables(root):
    for tab in list(root.iter(TEI + 'table')):
        if tab.getparent() is None or not is_empty_table(tab):
            continue
        nxt = tab.getnext()
        while (
            nxt is not None
            and is_empty_table(nxt)
            and not (tab.tail or '').strip()
        ):
            tab.set('_count', str(int(tab.get('_count', '1')) + 1))
            tab.tail = nxt.tail
            nxt.getparent().remove(nxt)
            nxt = tab.getnext()


def lift_table(tab):
    """Move a table out of the inline element that wraps it together with its
    caption."""
    hi = tab.getparent()
    rest = etree.Element(hi.tag, hi.attrib)
    rest.text, tab.tail = tab.tail, None
    for sib in list(tab.itersiblings()):
        rest.append(sib)
    rest.tail, hi.tail = hi.tail, None
    if len(hi) and hi[-1].tag == TEI + 'lb' and not (hi[-1].tail or '').strip():
        hi.remove(hi[-1])
    hi.addnext(tab)
    if len(rest) or (rest.text or '').strip():
        tab.addnext(rest)
    else:
        tab.tail = rest.tail


def fill_tables(root, config):
    """Name the tables the DTA left empty after the table list of the part;
    those transcribed in tab-<name>.txt take the place of the empty ones."""
    empty = [t for t in root.iter(TEI + 'table') if is_empty_table(t)]
    for tab, tid in zip(empty, config.get('tables') or ()):
        tab.set('_tid', tid)
        src = config['table_dir'] / f'tab-{tid}.txt'
        if not src.exists():
            continue
        if tab.getparent().tag == TEI + 'hi':
            lift_table(tab)
        new = tables.parse(src.read_text(encoding='utf-8'))
        for t in new:
            for note in [
                x for x in t.iter(TEI + 'note') if not len(x) and not x.text
            ]:
                n, inner = config['table_notes'][tid][:2]
                filled = etree.fromstring(
                    f'<note xmlns="{TEI_NS}" place="foot"'
                    f' n="{n}">{inner}</note>'
                )
                filled.tail = note.tail
                note.getparent().replace(note, filled)
        new[-1].tail = tab.tail
        parent, at = tab.getparent(), tab.getparent().index(tab)
        parent.remove(tab)
        new[0].set('_count', tab.get('_count', '1'))
        for i, t in enumerate(new):
            parent.insert(at + i, t)


def annotate_pages(root):
    """Page of each table, formula and figure, and the document-order index of
    the empty formulas, which the formula list of a part refers to."""
    page, facs = '', 0
    seq = Counter()
    for e in root.iter():
        tag = local(e)
        if tag == 'pb':
            page = (e.get('n') or page).strip('[]')
            facs = int((e.get('facs') or '#f0')[2:])
        elif tag in ('table', 'formula', 'figure'):
            if not e.get('_page'):
                e.set('_page', page)
                e.set('_facs', str(facs))
            if tag == 'formula' and e.get('notation') != 'TeX':
                e.set('_idx', str(seq[tag]))
                seq[tag] += 1


def dehyphenate(s):
    marker = re.sub(r'-((?:</hi>)*)\s*<lb/>', '\x00', s)
    plain = re.sub(r'<[^>]+>', ' ', marker)
    vocab = Counter(
        t.lower()
        for t in re.findall(
            rf"(?<![\x00{LETTER}])[{LETTER}]+"
            rf"(?:-[{LETTER}]+)*(?![\x00{LETTER}])",
            plain,
        )
    )
    stats = Counter()
    pat = re.compile(
        rf"(?P<w1>[{LETTER}'’]+)(?P<c0>(?:</hi>)*)-"
        rf"(?P<close>(?:</hi>)*)"
        rf"(?P<mid>(?:\s*<lb/>)+\s*(?:(?:<pb [^>]*/>|<milestone"
        rf" [^>]*/>|<cb/>)\s*(?:<lb/>\s*)*)*)"
        rf"(?P<open>(?:<hi rendition=\"[^\"]*\">)*)(?P<w2>[{LETTER}]+)"
    )

    def repl(m):
        w1, w2, tags = m['w1'], m['w2'], m['close'] + m['open']
        pbs = ''.join(re.findall(r'<pb [^>]*/>|<milestone [^>]*/>', m['mid']))
        joined = (w1 + w2).lower()
        sep = ''
        if w2.lower() in CONJ:
            kind, a, hy, b, sep = 'keep', w1, '-', w2, ' '
        elif w2[0].isupper() or vocab[(w1 + '-' + w2).lower()] > vocab[joined]:
            kind, a, hy, b = 'keep', w1, '-', w2
        elif (
            w1.endswith('k')
            and w2.startswith('k')
            and vocab[(w1[:-1] + 'ck' + w2[1:]).lower()] > vocab[joined]
        ):
            kind, a, hy, b = 'ck', w1[:-1] + 'c', '', w2
        elif (
            len(w1) > 1
            and w1[-1] == w1[-2] == w2[0]
            and vocab[(w1 + w2[1:]).lower()] > vocab[joined]
        ):
            kind, a, hy, b = 'triple', w1, '', w2[1:]
        else:
            kind, a, hy, b = 'join', w1, '', w2
        stats[kind] += 1
        if sep:
            return a + m['c0'] + hy + tags + pbs + sep + b
        return a + m['c0'] + hy + tags + b + pbs

    return pat.sub(repl, s), stats


class Part:
    """A part with its configuration, its TEI tree, ready for conversion, and
    what the converter notes for the editorial notice."""

    def __init__(self, config, variants=()):
        self.config = config
        raw = config['tei'].read_text(encoding='utf-8')
        self.empty_formulas = raw.count('<formula/>')
        raw = apply_raw_fixes(raw, config.get('raw_fixes', ()))
        if config.get('raw_hook'):
            raw = config['raw_hook'](raw)
        root = etree.fromstring(raw.encode('utf-8'))
        self.merged_notes = merge_note_chains(root)
        if config.get('struct_hook'):
            config['struct_hook'](root)
        normalize_greek(root)
        s, self.hyphens = dehyphenate(etree.tostring(root, encoding='unicode'))
        root = etree.fromstring(spaced_hyphens(s).encode('utf-8'))
        merge_empty_tables(root)
        fill_tables(root, config)
        en_dashes(root)
        ellipses(root)
        if config.get('marks_after_stop'):
            marks_after_stop(root)
        for variant in variants:
            variant.transform(root, config)
        languages.mark(root)
        annotate_pages(root)
        self.root = root
        self.header = root.find(TEI + 'teiHeader')

        self.text_tables = []  # page, facsimile page, number in the print
        self.formula_pages = []
        self.figure_page = None

    def in_contents(self, head):
        """Whether the table of contents lists a heading."""
        skip = self.config.get('toc_skip', ())
        return not text_of(head).startswith(tuple(skip))
