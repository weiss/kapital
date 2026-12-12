"""The files of a book as XHTML trees, which EPUB and PDF are made from."""

import difflib
import importlib
import re
import sys
from collections import Counter

from lxml import etree

from .convert import Converter, link_page
from .dom import EPT, TEI, H, add_text, el, local, text_of, xhtml_doc
from .notice import Notice
from .source import read_part
from .typography import Typography


class Book:
    pdf = False  # the notice differs in places

    def __init__(self, vol):
        self.vol = vol
        self.typography = Typography(**vol['typography'])
        self.C = Converter(vol, self.typography.primes)
        self.files = []
        self.file_seq = 0
        self.first_body = None
        self.stats = Counter()
        self.merged = 0
        self.note_groups = []
        self.notes_files = []
        self.note_file = {}
        for part in vol['parts']:
            root, merged, hyphens = read_part(part, vol.get('variants', ()))
            self.merged += merged
            self.stats.update(hyphens)
            part['root'] = root
            part['header'] = root.find(TEI + 'teiHeader')

    def name(self, stem=None):
        self.file_seq += 1
        return (
            f'{self.file_seq:02d}-{stem}.xhtml'
            if stem
            else f'{self.file_seq:02d}.xhtml'
        )

    def start(self, name, title, body_cls=None):
        self.C.file = name
        self.C.notes = []
        return xhtml_doc(title, body_cls)

    def finish(self, name, html, body):
        C = self.C
        saved, C.pending_pb = C.pending_pb, []
        if C.notes:
            sec = etree.Element(H + 'section', {'class': 'notes'})
            self.note_groups.append(
                (name, html.find(f'{H}head/{H}title').text, sec)
            )
            for fid, rid, label, note in C.notes:
                aside = el(sec, 'aside', 'fn', id=fid, role='doc-footnote')
                aside.set(EPT, 'footnote')
                first = el(aside, 'p')
                back = el(
                    first,
                    'a',
                    'fnlabel',
                    href=f'{name}#{rid}',
                    role='doc-backlink',
                )
                back.text = label
                back.tail = ' '
                C.mixed(note, aside, first)
        C.pending_pb = saved
        self.adapt(html)
        self.typography.tidy(html)
        self.files.append((name, html))

    def adapt(self, html):
        """Changes for the output format that tidy has to see."""

    # -- front ------------------------------------------------------------

    def run(self):
        for part in self.vol['parts']:
            self.C.start_part(part)
            self.front(part)
            self.body(part)
            self.back(part)
        self.endnotes()
        self.notice()
        link_contents(self)

    def endnotes(self):
        toc = self.C.toc
        is_book = re.compile(self.vol['patterns']['book']).search
        book = min((t[0] for t in toc if is_book(t[1])), default=0)
        firsts = Counter(
            next(t[0] for t in toc if t[2] == f) for f in {t[2] for t in toc}
        )
        unit = firsts.most_common(1)[0][0]
        shown = set()
        for n, (src, title, notes) in enumerate(self.note_groups):
            name = self.name('anmerkungen')
            self.notes_files.append(name)
            html, body = self.start(name, 'Anmerkungen')
            sec = el(body, 'section', 'chapter endnotes', role='doc-endnotes')
            sec.set(EPT, 'endnotes')
            if not n:
                el(sec, 'h1', id='anmerkungen').text = 'Anmerkungen'
                toc.append((1, 'Anmerkungen', name, 'anmerkungen'))
            k = next((i for i, t in enumerate(toc) if t[2] == src), None)
            if k is None:
                el(el(sec, 'h2'), 'a', href=src).text = title
            else:
                chain, level = [toc[k]], toc[k][0]
                for t in reversed(toc[:k]):
                    if t[0] < level:
                        chain.insert(0, t)
                        level = t[0]
                j = k + 1
                while (
                    j < len(toc)
                    and toc[j][2] == src
                    and unit >= toc[j][0] > toc[j - 1][0]
                ):
                    chain.append(toc[j])
                    j += 1
                for t in chain:
                    if t[0] <= book and is_book(t[1]) or id(t) in shown:
                        continue
                    shown.add(id(t))
                    tag = f'h{min(4, 2 + max(t[0], book + 1) - book - 1)}'
                    el(el(sec, tag), 'a', href=f'{t[2]}#{t[3]}').text = t[1]
            sec.append(notes)
            for aside in notes.iter(H + 'aside'):
                self.note_file[aside.get('id')] = name
            self.finish(name, html, body)

    def front(self, part):
        C = self.C
        fr = part['root'].find(f'.//{TEI}front')
        for c in fr:
            tag = local(c)
            if tag == 'pb' and c.get('n'):
                C.pending_pb.append(c.get('n'))
            elif tag == 'titlePage':
                self.titlepage(part, c)
            elif tag == 'div' and c.get('type') == 'dedication':
                self.dedication(c)
            elif tag == 'div' and c.get('type') == 'contents':
                self.contents(part, c)
            elif tag == 'div':
                name = self.name('vorwort')
                html, body = self.start(
                    name, text_of(c.find(TEI + 'head')).rstrip('.')
                )
                sec = el(body, 'section', 'chapter')
                sec.set(EPT, 'preface')
                sec.set('role', 'doc-preface')
                C.div(c, sec)
                self.finish(name, html, body)

    def titlepage(self, part, tp):
        C = self.C
        name = self.name('titel')
        if part is self.vol['parts'][0]:
            self.title_file = name
        html, body = self.start(name, 'Titel', 'titlepage')
        sec = el(body, 'section', 'titlepage')
        sec.set(EPT, 'titlepage')
        first = C.new_block(sec, 'div', 'tp-anchor')
        n_imprint = 0
        for c in tp.iter():
            tag = local(c)
            if tag == 'titlePart' and c.get('type') == 'main':
                e = el(sec, 'h1', 't-main', id='titel')
                C.inline(c, e, True)
            elif tag == 'byline':
                author = c.find(TEI + 'docAuthor')
                if author is not None:
                    el(sec, 'p', 't-von').text = (c.text or '').strip()
                    C.inline(author, el(sec, 'p', 't-author'))
                else:
                    C.inline(c, el(sec, 'p', 't-ed'), True)
            elif tag == 'titlePart' and c.get('type') == 'volume':
                C.inline(c, el(sec, 'p', 't-vol'), True)
            elif tag == 'titlePart' and c.get('type') == 'copyright':
                C.inline(c, el(sec, 'p', 't-copy'))
            elif tag == 'docImprint':
                p = el(sec, 'p', 't-imprint' if n_imprint == 0 else 't-ny')
                n_imprint += 1
                C.inline(c, p, n_imprint == 1)
        etree.strip_tags(sec, H + 'em', H + 'strong')
        if part.get('toc_title'):
            C.toc_front.append((1, part['toc_title'], name, 'titel'))
        self.finish(name, html, body)

    def dedication(self, div):
        C = self.C
        name = self.name('widmung')
        html, body = self.start(name, 'Widmung', 'dedication')
        sec = el(body, 'section', 'dedication')
        sec.set(EPT, 'dedication')
        sec.set('role', 'doc-dedication')
        for p in div.findall(TEI + 'p'):
            e = C.new_block(sec, 'p', 'd-text')
            C.inline(p, e, True)
        for b in sec.iter(H + 'strong'):
            b.tag = H + 'span'
            b.set('class', 'd-name')
        self.finish(name, html, body)

    def contents(self, part, div):
        C = self.C
        name = self.name('inhalt')
        if part is self.vol['parts'][0]:
            self.contents_file = name
        html, body = self.start(
            name,
            f'Inhaltsverzeichnis der {self.vol["original"]}',
            'contents',
        )
        sec = el(body, 'section', 'orig-toc')
        n = self.vol['parts'].index(part)
        hid = f'inhalt-{n + 1}' if n else 'inhalt'
        h = C.new_block(sec, 'h1', id=hid)
        C.inline(div.find(TEI + 'head'), h)
        etree.strip_tags(h, H + 'em', H + 'strong')
        C.toc_front.append((1, part['toc_contents'], name, hid))
        t = el(sec, 'table', 'toc')
        stack, pending = [], []
        for c in div.find(TEI + 'list'):
            if local(c) == 'pb':
                pending.append(c.get('n'))
                continue
            if local(c) != 'item':
                continue
            if (
                c.find(TEI + 'hi') is not None
                and c.find(TEI + 'hi').get('rendition') == '#right'
                and not text_of(c).replace('Seite', '').strip()
            ):
                continue
            headers, txt, ref = [], c.text or '', c.find(TEI + 'ref')
            for ch in c:
                if local(ch) == 'hi' and ch.get('rendition') == '#c':
                    hx = etree.Element('x')
                    C.inline(ch, el(hx, 'td'), True)
                    headers.append(hx[0])
                elif local(ch) == 'lb':
                    txt += ' '
                elif local(ch) != 'ref':
                    txt += ''.join(ch.itertext())
                if local(ch) != 'ref':
                    txt += ch.tail or ''
            label = ' '.join(txt.split())
            for hd in headers:
                tr = el(t, 'tr', 'lv-book')
                hd.set('colspan', '2')
                etree.strip_tags(hd, H + 'em', H + 'strong')
                tr.append(hd)
                for n in pending:
                    C.page_anchor(hd, n)
                pending = []
            if not label:
                continue
            if re.match(self.vol['patterns']['contents_top'], label):
                lv, stack = 0, []
            else:
                m = re.match(r'([IVX]+\.|\d+\)|[A-D][.)]|[a-c]\))\s', label)
                kind = None
                if m:
                    tok = m.group(1)
                    kind = (
                        'roman'
                        if tok[0] in 'IVX'
                        else (
                            'digit'
                            if tok[0].isdigit()
                            else 'upper' if tok[0].isupper() else 'lower'
                        )
                    )
                if kind is None:
                    lv = 1
                elif kind in stack:
                    lv = stack.index(kind) + 1
                    stack = stack[:lv]
                else:
                    stack.append(kind)
                    lv = len(stack)
            tr = el(t, 'tr', f'lv{lv}')
            td = el(tr, 'td', 'ti')
            for n in pending:
                C.page_anchor(td, n)
            pending = []
            tdp = el(tr, 'td', 'pg')
            if ref is not None:
                pg = re.split(r'[—–-]', ref.text.strip())[0].strip()
                href = f'@@PAGE:{part["prefix"]}{pg}@@'
                el(td, 'a', href=href).text = label
                el(tdp, 'a', href=href).text = ref.text.strip()
            else:
                add_text(td, label)
        self.finish(name, html, body)

    # -- body ---------------------------------------------------------------

    def body(self, part):
        C = self.C
        patterns = self.vol['patterns']
        body_el = part['root'].find(f'.//{TEI}body')
        buch = body_el.find(TEI + 'div')
        for c in body_el:
            if c is buch:
                break
            if local(c) == 'pb' and c.get('n'):
                C.pending_pb.append(c.get('n'))
        buch_head = buch.find(TEI + 'head')
        first = True
        for grp in buch:
            tag = local(grp)
            if tag == 'pb' and grp.get('n'):
                C.pending_pb.append(grp.get('n'))
            if tag != 'div':
                continue
            head = grp.find(TEI + 'head')
            htxt = text_of(head)
            subdivs = grp.findall(TEI + 'div')
            if not subdivs or re.match(patterns['undivided'], htxt):
                name = self.name()
                html, body = self.start(name, htxt.rstrip('.'))
                sec = el(body, 'section', 'chapter')
                if re.match(patterns['appendix'], htxt):
                    sec.set(EPT, 'appendix')
                    sec.set('role', 'doc-appendix')
                if first:
                    self.book_heading(part, buch_head, sec)
                    first = False
                C.div(grp, sec)
                self.finish(name, html, body)
                continue
            sec_no, pre = 0, []
            for node in grp:
                t = local(node)
                if t == 'div':
                    sec_no += 1
                    name = self.name()
                    html, body = self.start(
                        name, text_of(node.find(TEI + 'head')).rstrip('.')
                    )
                    sec = el(body, 'section', 'chapter')
                    if self.first_body is None:
                        self.first_body = name
                    if sec_no == 1:
                        if first:
                            self.book_heading(part, buch_head, sec)
                            first = False
                        hid = f'g{self.file_seq}'
                        skip = any(
                            htxt.startswith(s) for s in part.get('toc_skip', ())
                        )
                        C.heading(head, sec, 2, hid, toc=not skip)
                        C.flow(pre, sec)
                    C.div(node, sec)
                    self.finish(name, html, body)
                elif t == 'pb':
                    if sec_no == 0:
                        pre.append(node)
                    elif node.get('n'):
                        C.pending_pb.append(node.get('n'))
                elif t in ('head', 'lb', 'milestone', 'cb', None):
                    continue
                elif sec_no == 0:
                    pre.append(node)
                else:
                    sys.exit(f'content between sections: {t}')

    def book_heading(self, part, buch_head, sec):
        skip = any(
            text_of(buch_head).startswith(s) for s in part.get('toc_skip', ())
        )
        self.C.heading(
            buch_head, sec, 1, f'buch{self.file_seq}', toc=not skip, cls='book'
        )

    def back(self, part):
        C = self.C
        bk = part['root'].find(f'.//{TEI}back')
        divs = [c for c in bk if local(c) == 'div']
        if not divs:
            return
        corr = [d for d in divs if d.get('type') == 'corrigenda']
        if corr:
            name = self.name('druckfehler')
            html, body = self.start(name, 'Druckfehler')
            sec = el(body, 'section', 'chapter')
        else:
            name, html, body = self.files[-1][0], None, None
            sec = None
        for c in bk:
            if local(c) == 'pb' and c.get('n'):
                C.pending_pb.append(c.get('n'))
            elif local(c) == 'div' and c.get('type') == 'corrigenda':
                C.heading(
                    c.find(TEI + 'head'), sec, 1, 'druckfehler', toc=False
                )
                C.toc.append(
                    (
                        1,
                        text_of(c.find(TEI + 'head')).rstrip('.'),
                        name,
                        'druckfehler',
                    )
                )
                d = C.new_block(sec, 'div', 'list corr')
                for it in c.iter(TEI + 'item'):
                    item = el(d, 'div', 'item')
                    C.inline(it, item)
                    link_page(item, part['prefix'])
            elif local(c) == 'div' and c.get('type') == 'imprint':
                if sec is None:
                    last_html = self.files[-1][1]
                    target = last_html.find(f'.//{H}section[@class="chapter"]')
                    C.file = name
                    for p in c.findall(TEI + 'p'):
                        e = C.new_block(etree.Element('x'), 'p', 'imprint')
                        C.inline(p, e)
                        etree.strip_tags(e, H + 'strong')
                        target.getparent().append(e)
                    self.typography.tidy(last_html)
                else:
                    for p in c.findall(TEI + 'p'):
                        C.paragraph(p, sec, 'imprint')
        if corr:
            self.finish(name, html, body)

    # -- editorial notice ---------------------------------------------------

    def notice(self):
        name = self.name('notiz')
        html, body = self.start(name, 'Editorische Notiz')
        sec = el(body, 'section', 'chapter notice')
        el(sec, 'h1', id='notiz').text = 'Editorische Notiz'
        self.C.toc.append((1, 'Editorische Notiz', name, 'notiz'))
        Notice(sec, self.vol, self.pdf).write()
        self.finish(name, html, body)


def heading_order(book):
    """Page marks and headings of the main text in reading order:
    (kind, id, text, file)."""
    order = []
    for name, doc in book.files:
        if name in book.notes_files:
            continue
        for e in doc.iter(H + 'span', *(H + f'h{i}' for i in range(1, 7))):
            c = (e.get('class') or '').split()
            if e.tag == H + 'span':
                if 'pb' in c:
                    order.append(('pb', e.get('id'), None, name))
            elif e.get('id') and 't-main' not in c:
                text = ' '.join(''.join(e.itertext()).split())
                order.append(('h', e.get('id'), text, name))
    return order


def toc_target(order, pid, title):
    """The heading an entry of the original contents points to, with its
    file: the closest match among the headings on its page, including those
    before the page mark when the page begins with a heading; a matching first
    word (the number of a chapter or section) counts extra. Without a match
    the page mark itself."""
    idx = next(i for i, o in enumerate(order) if o[0] == 'pb' and o[1] == pid)
    start = idx
    while start > 0 and order[start - 1][0] == 'h':
        start -= 1
    cands = [o for o in order[start:idx] if o[0] == 'h']
    cands += [o for o in order[idx : idx + 40] if o[0] == 'h'][:6]
    norm = lambda s: re.sub(r'\W+', ' ', s.lower()).strip()

    def score(cand):
        a, b = norm(title), norm(cand[2])
        r = difflib.SequenceMatcher(None, a, b).ratio()
        return r + (0.3 if a.split()[:1] == b.split()[:1] else 0)

    best = max(cands, key=score, default=None)
    if best and score(best) > 0.6:
        return best[1], best[3]
    return pid, order[idx][3]


def link_contents(book):
    """Point the entries of the original contents to their headings."""
    order = heading_order(book)
    pages = {label: pid for label, _, pid in book.C.pages}
    for name, doc in book.files:
        for tr in doc.iter(H + 'tr'):
            links = [a for a in tr.iter(H + 'a') if '@@PAGE:' in a.get('href')]
            if not links:
                continue
            label = links[0].get('href')[len('@@PAGE:') : -2]
            hid, f = toc_target(order, pages[label], links[0].xpath('string()'))
            for a in links:
                a.set('href', f'{f}#{hid}')


def load_volume(edition, band, variants):
    vol = importlib.import_module(f'editions.{edition}').VOLUMES[band]
    mods = [importlib.import_module(f'variants.{v}') for v in variants]
    if mods:
        vol['variants'] = mods
        vol['uid_key'] += ''.join(f':{m.NAME}' for m in mods)
        vol['spelling'] = ' '.join(m.NOTICE for m in mods)
        for m in mods:
            if hasattr(m, 'adjust'):
                m.adjust(vol)
        cover = vol['cover']
        cover = cover.with_stem(
            cover.stem + ''.join(f'-{m.NAME}' for m in mods)
        )
        if cover.exists():
            vol['cover'] = cover
    return vol
