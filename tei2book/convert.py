"""Convert the elements of the TEI to XHTML."""

import re
import sys

from lxml import etree

from .dom import (
    ASCII_SPACE,
    EPT,
    TEI,
    XML,
    H,
    add_text,
    el,
    local,
    remove_keep_tail,
    rstrip_end,
    text_of,
    unwrap,
)
from .formulas import render_tex, split_top
from .source import is_empty_table
from .typography import primes

TABLE_CLASS = {'l': 'al', 'r': 'ar', 'u': 'un', 't': 'tx', 'm': 'am'}
TABLE_TEXT = 7  # em that a column of running text counts for at most
# classes of kapital.css with their font size and cell padding in em; a table
# gets the first one
# with which its estimated width stays within TABLE_LINE em of the running text
TABLE_SIZES = [
    ('', 0.86, 0.8),
    ('s8', 0.78, 0.8),
    ('s7', 0.7, 0.44),
    ('s6', 0.64, 0.44),
]
TABLE_LINE = 23
BLOCK_TAGS = ('list', 'table', 'lg', 'cit')


def text_width(s):
    """Rough width of a string in em, for a text face of ordinary width."""
    return sum(
        (
            0.5
            if ch.isdigit() or ch == '\u2007'
            else (
                0.75
                if ch in '½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞—%'
                else (
                    0.6
                    if ch in '+=×−'
                    else (
                        0.64
                        if ch.isupper() or ch in 'mw'
                        else 0.46 if ch.isalpha() else 0.26
                    )
                )
            )
        )
        for ch in s
    )


def link_page(item, prefix):
    """Link the page number that opens an entry of an errata list."""
    m = re.match(r'(\s*(?:S\.|Seite|„)\s*)(\d+)', item.text or '')
    if m:
        a = etree.Element(H + 'a', href=f'@@PAGE:{prefix}{m.group(2)}@@')
        a.text, a.tail, item.text = m.group(2), item.text[m.end() :], m.group(1)
        item.insert(0, a)


def balance_hangs(cells):
    """Set the endings of a number column inline and pad the other cells to
    the same width, so that the column stays aligned."""
    ends = []
    for c in cells:
        h = next(
            (x for x in c.iter(H + 'span') if x.get('class') == 'hang'), None
        )
        if h is None:
            ends.append((0, 0))
            continue
        sups = [x for x in h if x.tag == H + 'sup']
        digits = sum(len(''.join(x.itertext())) for x in sups)
        punct = len((h.text or '').strip()) + sum(
            len((x.tail or '').strip()) for x in h
        )
        ends.append((punct, digits))
        unwrap(h)
    if not any(ends):
        return
    punct, digits = (max(x) for x in zip(*ends))
    for c, (p, d) in zip(cells, ends):
        pad = '\u2008' * (punct - p)
        last = c[-1] if len(c) else None
        if last is None:
            c.text = (c.text or '') + pad
        else:
            last.tail = (last.tail or '') + pad
        if digits > d:
            el(c, 'sup', 'fnref').text = '\u2007' * (digits - d)


def noteref_link(parent, href, label, cls, rid=None):
    sup = el(parent, 'sup', cls)
    a = el(sup, 'a', href=href, role='doc-noteref')
    if rid:
        a.set('id', rid)
    a.set(EPT, 'noteref')
    a.text = label
    return sup


class Converter:
    def __init__(self, fmt='epub'):
        self.fmt = fmt
        self.pending_pb = []
        self.pages = []
        self.file = None
        self.notes = []
        self.note_seq = 0
        self.toc = []
        self.toc_front = []
        self.table_widths = []
        self.part = None

    def start_part(self, part):
        self.part = part
        part['text_tables'] = []
        part['formula_pages'] = []
        part['formula_index'] = 0
        part['figure_page'] = None

    # -- pages ------------------------------------------------------------

    def page_label(self, n):
        return self.part['prefix'] + n.strip('[]')

    def page_anchor(self, parent, n):
        label = self.page_label(n)
        pid = 'p' + self.part['idp'] + n.strip('[]')
        sp = el(parent, 'span', 'pb', id=pid, role='doc-pagebreak')
        sp.set('aria-label', label)
        sp.set(EPT, 'pagebreak')
        self.pages.append((label, self.file, pid))

    def new_block(self, parent, tag, cls=None, **attrs):
        b = el(parent, tag, cls, **attrs)
        for n in self.pending_pb:
            self.page_anchor(b, n)
        self.pending_pb = []
        return b

    # -- inline -----------------------------------------------------------

    def inline(self, node, out, br=False):
        add_text(out, node.text)
        for c in node:
            self.inline_el(c, out, br)
            add_text(out, c.tail)

    def inline_el(self, c, out, br):
        tag = local(c)
        if tag is None or tag in ('milestone', 'cb'):
            return
        if tag == 'lb':
            if br:
                rstrip_end(out)
                last = out[-1] if len(out) else None
                if (
                    last is None
                    or last.get('class') not in ('line', 'blockish')
                    or (last.tail or '').strip()
                ):
                    el(out, 'br')
            else:
                add_text(out, ' ')
        elif tag == 'pb':
            if c.get('n'):
                self.page_anchor(out, c.get('n'))
        elif tag == 'hi':
            self.hi(c, out, br)
        elif tag == 'note':
            self.noteref(c, out)
        elif tag == 'formula':
            self.formula(c, out)
        elif tag == 'foreign':
            e = el(out, 'span', lang=c.get(XML + 'lang'))
            e.set(XML + 'lang', e.get('lang'))
            self.inline(c, e, br)
        elif tag == 'choice':
            corr = c.find(TEI + 'corr')
            self.inline(corr if corr is not None else c, out, br)
        elif tag == 'seg':
            spec = re.findall(r'(\D+?)(\d+)', c.text or '')
            self.line_figure(out, [(lab.strip(), int(n)) for lab, n in spec])
        elif tag == 'figure':
            self.figure(c, out)
        elif tag in (
            'supplied',
            'quote',
            'ref',
            'bibl',
            'docAuthor',
            'pubPlace',
            'publisher',
            'docDate',
        ):
            self.inline(c, out, br)
        elif tag == 'table' and is_empty_table(c):
            self.table(c, out)
        elif tag in BLOCK_TAGS:
            span = el(out, 'span', 'blockish')
            self.inline(c, span, True)
        elif tag in ('item', 'row', 'l', 'head'):
            span = el(out, 'span', 'line')
            self.inline(c, span, False)
        elif tag == 'cell':
            self.inline(c, el(out, 'span', 'cell'), False)
            add_text(out, ' ')
        else:
            sys.exit(f'unhandled inline <{tag}>')

    def hi(self, c, out, br):
        rend = c.get('rendition', '')
        txt = ''.join(c.itertext())
        if rend == '#g':
            e = el(out, 'em')
        elif rend == '#i':
            if (
                re.search('[\u0370-\u03ff\u1f00-\u1fff]', txt)
                and len(txt.strip()) > 1
            ):
                e = el(out, 'span', 'grc', lang='grc')
                e.set(XML + 'lang', 'grc')
            elif txt.strip() in ('£', '℔', 'Δ', ':', '£.'):
                self.inline(c, out, br)
                return
            else:
                e = el(out, 'i')
        elif rend == '#b':
            e = el(out, 'strong')
        elif rend == '#sup':
            e = el(out, 'sup')
        elif rend == '#sub':
            e = el(out, 'sub')
        elif rend == '#u':
            e = el(out, 'span', 'u')
        elif rend == '#hang':
            e = el(out, 'span', 'hang')
        elif rend == '#vf':
            e = el(out, 'span', 'vf')
            num, den = txt.split('/')
            el(e, 'sup').text = num
            e[0].tail = '/'
            el(e, 'sub').text = den
            return
        elif rend == '#fr':
            self.inline(c, out, br)
            return
        elif rend in ('#c', '#et', '#right'):
            e = el(out, 'span', rend[1:])
            self.inline(c, e, True)
            return
        else:
            sys.exit(f'unhandled rendition {rend}')
        self.inline(c, e, br)

    def formula(self, c, out):
        if c.get('notation') == 'TeX':
            render_tex(c.text or '', out)
            return
        part = self.part
        idx = int(c.get('_idx'))
        part['formula_index'] += 1
        part['formula_pages'].append(c.get('_page'))
        formulas = part.get('formulas') or []
        if idx >= len(formulas):
            sys.exit(f'formula on p. {c.get("_page")} not supplied')
        src = formulas[idx]
        display = c.get('rend') == 'display' or src.startswith('!')
        src = src.lstrip('!')
        box = el(out, 'span', 'rek disp' if display else 'rek')
        if c.get('n'):
            el(box, 'span', 'dl').text = c.get('n')
            add_text(box, ' ')
        for i, seg in enumerate(split_top(src, ' = ')):
            if i:
                add_text(box, ' ')
                seg = '= ' + seg
            render_tex(seg, el(box, 'span', 'seg'))
        add_text(box, c.get('suffix'))
        if display:
            m = re.match(r'\s*([,;.:])', c.tail or '') or re.match(
                r'\s*…\s*etc\.()', c.tail or ''
            )
            if m:
                add_text(box, m.group(1))
                c.tail = c.tail[m.end() :].lstrip()
            elif c.tail:
                c.tail = c.tail.lstrip()

    def line_figure(self, out, segs):
        wrap = el(out, 'span', 'linefig')
        for label, length in segs:
            el(wrap, 'span', 'lf-l').text = label
            if length:
                el(wrap, 'span', f'lf-s w{length}').text = '\u00a0'

    def figure(self, c, out):
        self.part['figure_page'] = c.get('_page')
        box = el(out, 'span', 'arbeitstage')
        for roman, extra in (('I', 1), ('II', 3), ('III', 6)):
            row = el(box, 'span', 'at-row')
            el(row, 'span', 'at-lab').text = f'Arbeitstag {roman}.'
            self.line_figure(row, [('a', 6), ('b', extra), ('c', 0)])

    def noteref(self, note, out):
        label = (note.get('n') or '').rstrip(')').strip()
        self.note_seq += 1
        fid, rid = f'fn{self.note_seq}', f'fr{self.note_seq}'
        rstrip_end(out)
        noteref_link(out, '@@NOTES@@#' + fid, label, 'fnref', rid)
        self.notes.append((fid, rid, label, note))

    # -- blocks -----------------------------------------------------------

    def flow(self, nodes, parent):
        for c in nodes:
            tag = local(c)
            if tag is None or tag in ('head', 'lb', 'milestone', 'cb'):
                continue
            if tag == 'p':
                self.paragraph(c, parent)
            elif tag == 'pb':
                if c.get('n'):
                    self.pending_pb.append(c.get('n'))
            elif tag == 'div':
                self.div(c, parent)
            elif tag in BLOCK_TAGS:
                self.block(c, parent)
            else:
                sys.exit(f'unhandled block <{tag}>')

    def mixed(self, node, parent, first):
        cur = first
        add_text(cur, node.text)
        for c in node:
            tail = c.tail
            if local(c) == 'list' and c.get('rendition') == '#rightBraced':
                right_text, _, rest = (tail or '').partition('\n')
                self.braced_list(c, parent, right_text)
                cur = self.new_block(parent, 'p', 'cont')
                tail = rest
            elif local(c) in BLOCK_TAGS:
                self.block(c, parent)
                cur = self.new_block(parent, 'p', 'cont')
            else:
                self.inline_el(c, cur, False)
                tail = c.tail
            add_text(cur, tail)

    def paragraph(self, p, parent, cls=None):
        self.mixed(p, parent, self.new_block(parent, 'p', cls))

    def block(self, c, parent):
        tag = local(c)
        if tag == 'list':
            if c.get('rendition') == '#rightBraced':
                self.braced_list(c, parent, '')
            else:
                self.list_(c, parent)
        elif tag == 'table':
            self.table(c, parent)
        elif tag == 'lg':
            d = self.new_block(parent, 'div', 'poem')
            for line in c.iter(TEI + 'l'):
                self.inline(line, el(d, 'div', 'l'))
        elif tag == 'cit':
            bq = self.new_block(parent, 'blockquote')
            q = c.find(TEI + 'quote')
            src = q
            if (
                len(q) == 1
                and q[0].get('rendition') == '#et'
                and not (q.text or '').strip()
            ):
                src = q[0]
            self.inline(src, el(bq, 'p', 'verse'), True)

    def list_(self, lst, parent):
        items = lst.findall(TEI + 'item')
        if any(
            it.find(TEI + 'list') is not None
            and it.find(TEI + 'list').get('rendition') == '#rightBraced'
            for it in items
        ):
            for it in items:
                inner = it.find(TEI + 'list')
                right = el(etree.Element('x'), 'td')
                add_text(right, inner.tail)
                nxt = inner.getnext()
                while nxt is not None:
                    self.inline_el(nxt, right, False)
                    add_text(right, nxt.tail)
                    nxt = nxt.getnext()
                self.braced_list(inner, parent, right)
            return
        corr = lst.get('type') == 'corrigenda'
        d = self.new_block(parent, 'div', 'list corr' if corr else 'list')
        for c in lst:
            tag = local(c)
            if tag == 'item':
                item = el(d, 'div', 'item')
                self.inline(c, item)
                if corr:
                    link_page(item, lst.get('n', self.part['prefix']))
            elif tag == 'pb' and c.get('n'):
                self.page_anchor(d, c.get('n'))

    def braced_list(self, inner, parent, right):
        t = self.new_block(parent, 'table', 'brace')
        tr = el(t, 'tr')
        left = el(tr, 'td', 'bl')
        for i, it in enumerate(inner.findall(TEI + 'item')):
            if i:
                el(left, 'br')
            self.inline(it, left)
            rstrip_end(left)
        el(tr, 'td', 'bm').text = '\u00a0'
        if isinstance(right, str):
            el(tr, 'td', 'br').text = right.strip()
        else:
            right.set('class', 'br')
            tr.append(right)

    def table(self, tab, parent):
        if is_empty_table(tab):
            sys.exit(f'table on p. {tab.get("_page")} not supplied')
        if tab.get('_cols'):
            self.text_table(tab, parent)
            return
        t = self.new_block(parent, 'table', 'data')
        for row in tab.findall(TEI + 'row'):
            tr = el(t, 'tr')
            for cell in row.findall(TEI + 'cell'):
                td = el(tr, 'td')
                self.inline(cell, td)
                rstrip_end(td)

    def text_table(self, tab, parent):
        self.part['text_tables'].append(
            (tab.get('_page'), tab.get('_facs'), int(tab.get('_count', '0')))
        )
        types = tab.get('_cols').split()
        t = self.new_block(parent, 'table', 'tab')
        t.set('data-cols', tab.get('_cols'))
        breaks = list(t)
        for pb in breaks:
            t.remove(pb)
        rows = tab.findall(TEI + 'row')
        width, wide, cols = [0] * len(types), [], {}
        for i, row in enumerate(rows):
            head = row.get('role') == 'label'
            cls = (
                ['h']
                if head
                else (
                    ['rule']
                    if row.get('_rule')
                    or (i and rows[i - 1].get('role') == 'label')
                    else []
                )
            )
            tr = el(t, 'tr', ' '.join(cls) or None)
            for cell in row.findall(TEI + 'cell'):
                j, span, down = (
                    int(cell.get('_col')),
                    int(cell.get('cols', 1)),
                    int(cell.get('rows', 1)),
                )
                if head:
                    c = el(
                        tr,
                        'th',
                        (
                            TABLE_CLASS[types[j]]
                            if span == 1 and types[j] in 'lr'
                            else None
                        ),
                    )
                    if (
                        span > 1
                        and i + down < len(rows)
                        and rows[i + down].get('role') == 'label'
                    ):
                        c = el(c, 'span', 'grp')
                else:
                    kind = (
                        [TABLE_CLASS[types[j]]]
                        if span == 1 and types[j] in TABLE_CLASS
                        else []
                    )
                    if types[j + span : j + span + 1] == ['u']:
                        kind.append('pu')
                    c = el(tr, 'td', ' '.join(kind) or None)
                    if span == 1:
                        cols.setdefault(j, []).append(c)
                self.inline(cell, c, br=True)
                rstrip_end(c, ASCII_SPACE)
                if c.tag == H + 'th' and not ''.join(c.itertext()).strip():
                    c.tag = H + 'td'
                lines = re.split(
                    r'<[^<>]*br\s*/>',
                    etree.tostring(c, encoding='unicode', with_tail=False),
                )
                w = max(text_width(re.sub(r'<[^>]*>', '', ln)) for ln in lines)
                if types[j] == 't' and not head:
                    words = re.split(
                        r'[\s-]+', re.sub(r'<[^>]*>', '', lines[0])
                    )
                    w = max(
                        min(w, TABLE_TEXT),
                        max(text_width(x) for x in words) + 0.4,
                    )
                if span == 1:
                    width[j] = max(width[j], w)
                elif head or span < len(types):
                    wide.append((j, span, w))
                c = c if c.tag != H + 'span' else c.getparent()
                if span > 1:
                    c.set('colspan', str(span))
                if down > 1:
                    c.set('rowspan', str(down))
        for j, span, w in wide:
            width[j] += max(0, w + 0.65 * (1 - span) - sum(width[j : j + span]))
        for cells in cols.values() if self.fmt == 'epub' else ():
            balance_hangs(cells)
        for pb in reversed(breaks):
            first = t[0][0]
            pb.tail, first.text = first.text, None
            first.insert(0, pb)
        gaps = sum(0.5 if k == 'u' else 1 for k in types)
        fit = [
            (cls, (sum(width) + gaps * pad) * size)
            for cls, size, pad in TABLE_SIZES
        ]
        cls, em = next((x for x in fit if x[1] <= TABLE_LINE), fit[-1])
        t.set('class', f'tab {cls}'.strip())
        t.set('data-em', str(round(sum(width) + gaps * 0.8)))
        self.table_widths.append(
            (self.page_label(tab.get('_page')), round(em, 1))
        )

    def heading(self, head, parent, level, hid, toc=True, cls=None):
        h = self.new_block(parent, f'h{min(level, 6)}', cls, id=hid)
        self.inline(head, h, br=level <= self.part['br_levels'])
        etree.strip_tags(h, H + 'em', H + 'strong')
        for extra in h.findall(H + 'br')[1:]:
            add_text_before = extra.getprevious()
            if add_text_before is not None:
                add_text_before.tail = (
                    (add_text_before.tail or '') + ' ' + (extra.tail or '')
                )
            else:
                h.text = (h.text or '') + ' ' + (extra.tail or '')
            h.remove(extra)
        rstrip_end(h)
        if toc:
            self.toc_add(level, head, hid)
        return h

    def div(self, d, parent):
        level = int(d.get('n', '2'))
        head = d.find(TEI + 'head')
        if head is not None:
            skip = any(
                text_of(head).startswith(s)
                for s in self.part.get('toc_skip', ())
            )
            self.heading(
                head,
                parent,
                level,
                f'h{len(self.toc) + len(self.toc_front) + 1}_{self.note_seq}',
                toc=not skip,
            )
        self.flow(d, parent)

    def toc_add(self, level, head, hid):
        h = etree.fromstring(etree.tostring(head))
        for n in list(h.iter(TEI + 'note')) + list(h.iter(TEI + 'sic')):
            remove_keep_tail(n)
        txt = text_of(h).rstrip('.')
        for old, new in self.part.get('toc_fixes', ()):
            txt = txt.replace(old, new)
        self.toc.append((level, primes(txt), self.file, hid))
