"""Write a book as EPUB 3."""

import re
import uuid
import zipfile
from pathlib import Path

from lxml import etree

from .book import Book
from .dom import (
    EPT,
    TEI,
    XML,
    H,
    classes,
    el,
    table_rows,
    text_of,
    unwrap,
    xhtml_doc,
)
from .setoff import BLOCK_LINES, is_calc, sec_title, setoff
from .stamp import build_time, build_version

CSS = Path(__file__).resolve().parent.parent / 'kapital.css'
A11Y_SUMMARY = (
    'Fließtext mit gegliederten Überschriften, Inhaltsverzeichnis, verlinkten'
    ' Fußnoten und den Seitenzahlen der Erstausgabe; Tabellen und Formeln sind'
    ' als Text gesetzt.'
)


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


class EpubBook(Book):
    def adapt(self, html):
        for table in list(html.iter(H + 'table')):
            if 'tab' not in classes(table):
                continue
            columns = {}
            for tr, cells in zip(table, table_rows(table)):
                for j, span, _, c in cells:
                    if span == 1 and 'h' not in classes(tr):
                        columns.setdefault(j, []).append(c)
            for cells in columns.values():
                balance_hangs(cells)


def mark_intros(html):
    # wie INTRO im PDF: ein Absatz, der mit Doppelpunkt abgesetzte Zeilen
    # einleitet, bleibt bei ihnen, ebenso ein Paragraphentitel beim Text
    for p in html.iter(H + 'p'):
        nxt = p.getnext()
        if sec_title(p) or (
            nxt is not None
            and setoff(nxt)
            and ''.join(p.itertext()).rstrip().endswith(':')
        ):
            p.set('class', ((p.get('class') or '') + ' intro').strip())


def mark_calcs(html):
    # wie lining_runs im PDF: eine Rechnung über mehrere abgesetzte Zeilen
    # erhält durchgehend Versalziffern
    for parent in list(html.iter()):
        run = []
        for e in list(parent) + [None]:
            if e is not None and setoff(e):
                run.append(e)
                continue
            if any(is_calc(x) for x in run):
                for x in run:
                    if any(ch.isdigit() for ch in ''.join(x.itertext())):
                        x.set('class', x.get('class') + ' calc')
            run = []


def split_blocks(html):
    """Lift centered and indented lines out of their paragraph: some reading
    systems (KOReader) mis-indent a paragraph that holds a block-level span."""
    html = etree.fromstring(etree.tostring(html))
    for p in list(html.iter(H + 'p')):
        if not any(
            c.tag == H + 'span' and c.get('class') in BLOCK_LINES for c in p
        ):
            continue
        cur = etree.Element(H + 'p', dict(p.attrib))
        cur.text = p.text
        out = [cur]
        for c in list(p):
            if c.tag == H + 'span' and c.get('class') in BLOCK_LINES:
                blk = etree.Element(H + 'p', {'class': c.get('class')})
                blk.text = c.text
                blk.extend(list(c))
                cur = etree.Element(H + 'p', {'class': 'cont'})
                cur.text = c.tail
                out += [blk, cur]
            else:
                cur.append(c)
        parent, i = p.getparent(), p.getparent().index(p)
        parent.remove(p)
        for n in out:
            if len(n) or (n.text or '').strip():
                parent.insert(i, n)
                i += 1
            elif n.text and i:
                prev = parent[i - 1]
                prev.tail = (prev.tail or '') + n.text
        last = parent[i - 1] if i else None
        nxt = last.getnext() if i else None
        if (
            i
            and last.get('class') in BLOCK_LINES
            and nxt is not None
            and nxt.tag == H + 'table'
        ):
            last.set('class', last.get('class') + ' keep')
    mark_calcs(html)
    mark_intros(html)
    return html


def serialize(html):
    return (
        b'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
        + etree.tostring(split_blocks(html), encoding='utf-8')
    )


def build_nav_tree(toc):
    root = []
    stack = [(0, root)]
    for level, label, f, hid in toc:
        node = {'label': label, 'href': f'text/{f}#{hid}', 'children': []}
        while level <= stack[-1][0]:
            stack.pop()
        stack[-1][1].append(node)
        stack.append((level, node['children']))
    return root


def full_toc(book):
    """Merge front-matter entries (title/contents pages) into the body TOC in
    spine order. A front entry takes the level of the body entry it precedes, so
    a title page of the second Theil sits among the chapters of the section that
    spans the split."""

    def seq(f):
        return int(f.split('/')[-1][:2])

    out = list(book.C.toc)
    for entry in book.C.toc_front:
        lv, txt, f, hid = entry
        pos = next(
            (i for i, e in enumerate(out) if seq(e[2]) > seq(f)), len(out)
        )
        if pos < len(out):
            lv = (
                max(1, out[pos][0])
                if pos and out[pos][0] > 1 and seq(out[pos - 1][2]) < seq(f)
                else lv
            )
        out.insert(pos, (lv, txt, f, hid))
    return out


def nav_doc(book):
    nav, body = xhtml_doc('Inhalt', css='css/kapital.css')
    navel = el(body, 'nav', id='toc', role='doc-toc')
    navel.set(EPT, 'toc')
    el(navel, 'h1').text = 'Inhalt'

    def emit(parent, nodes):
        ol = el(parent, 'ol')
        for n in nodes:
            li = el(ol, 'li')
            el(li, 'a', href=n['href']).text = n['label']
            if n['children']:
                emit(li, n['children'])

    emit(navel, build_nav_tree(full_toc(book)))
    pl = el(body, 'nav', id='page-list', hidden='hidden', role='doc-pagelist')
    pl.set(EPT, 'page-list')
    el(pl, 'h1').text = 'Seiten der Erstausgabe'
    ol = el(pl, 'ol')
    for label, f, pid in book.C.pages:
        el(el(ol, 'li'), 'a', href=f'text/{f}#{pid}').text = label
    lm = el(body, 'nav', id='landmarks', hidden='hidden')
    lm.set(EPT, 'landmarks')
    el(lm, 'h1').text = 'Orientierung'
    ol = el(lm, 'ol')
    for typ, href, label in (
        ('cover', 'text/cover.xhtml', 'Umschlag'),
        ('titlepage', f'text/{book.title_file}', 'Titel'),
        ('toc', f'text/{book.contents_file}', 'Inhalt'),
        ('bodymatter', f'text/{book.first_body}', 'Text'),
    ):
        a = el(el(ol, 'li'), 'a', href=href)
        a.set(EPT, typ)
        a.text = label
    return nav


def ncx_doc(book, uid):
    toc, pages = full_toc(book), book.C.pages
    NS = 'http://www.daisy.org/z3986/2005/ncx/'
    N = '{%s}' % NS
    ncx = etree.Element(N + 'ncx', nsmap={None: NS}, version='2005-1')
    ncx.set(XML + 'lang', 'de')
    head = etree.SubElement(ncx, N + 'head')
    for n, c in (
        ('dtb:uid', uid),
        ('dtb:depth', str(max(l for l, *_ in toc))),
        ('dtb:totalPageCount', '0'),
        ('dtb:maxPageNumber', '0'),
    ):
        etree.SubElement(head, N + 'meta', name=n, content=c)
    etree.SubElement(etree.SubElement(ncx, N + 'docTitle'), N + 'text').text = (
        book.vol['title']
    )
    navmap = etree.SubElement(ncx, N + 'navMap')
    targets = []

    def emit(parent, nodes):
        for n in nodes:
            np_ = etree.SubElement(
                parent, N + 'navPoint', id=f'np{len(targets) + 1}'
            )
            etree.SubElement(
                etree.SubElement(np_, N + 'navLabel'), N + 'text'
            ).text = n['label']
            etree.SubElement(np_, N + 'content', src=n['href'])
            targets.append((n['href'], np_))
            emit(np_, n['children'])

    emit(navmap, build_nav_tree(toc))
    plist = etree.SubElement(ncx, N + 'pageList')
    etree.SubElement(
        etree.SubElement(plist, N + 'navLabel'), N + 'text'
    ).text = 'Seiten der Erstausgabe'
    kinds = [
        ('normal', int(n)) if n.isdigit() else ('front', roman(n))
        for n in (label.split('/')[-1] for label, _, _ in pages)
    ]
    unique = len(set(kinds)) == len(kinds)
    for i, ((label, f, pid), (kind, num)) in enumerate(zip(pages, kinds), 1):
        pt = etree.SubElement(
            plist,
            N + 'pageTarget',
            id=f'pt{i}',
            type=kind,
            value=str(num if unique else i),
        )
        etree.SubElement(
            etree.SubElement(pt, N + 'navLabel'), N + 'text'
        ).text = label
        etree.SubElement(pt, N + 'content', src=f'text/{f}#{pid}')
        targets.append((f'text/{f}#{pid}', pt))
    pos = {}
    for k, (name, doc) in enumerate(book.files):
        pos[f'text/{name}'] = (k, -1)
        for j, e in enumerate(doc.iter()):
            if e.get('id'):
                pos[f'text/{name}#{e.get("id")}'] = (k, j)
    order = {
        p: i for i, p in enumerate(sorted({pos[t] for t, _ in targets}), 1)
    }
    for t, e in targets:
        e.set('playOrder', str(order[pos[t]]))
    return ncx


def roman(s):
    vals = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
    n = [vals[c] for c in s.upper()]
    return sum(-v if v < w else v for v, w in zip(n, n[1:] + [0]))


def cover_doc(vol):
    html, body = xhtml_doc('Umschlag', 'cover')
    sec = el(body, 'section', 'cover')
    sec.set(EPT, 'cover')
    el(sec, 'img', src='../images/cover.png', alt=f'Karl Marx: {vol["title"]}')
    return html


def opf_doc(vol, uid, now, items, spine):
    urn = f'.//{TEI}idno[@type="URN"]'
    sources = '\n'.join(
        f'    <dc:source id="src{i}">'
        f'{text_of(p["header"].find(urn))}</dc:source>\n'
        f'    <meta refines="#src{i}"'
        ' property="source-of">pagination</meta>'
        for i, p in enumerate(vol['parts'], 1)
    )
    version = build_version()
    version_meta = (
        f'\n    <meta property="schema:version">{version}</meta>'
        if version
        else ''
    )
    contrib = (
        '\n    <dc:contributor id="ed">Friedrich Engels</dc:contributor>\n '
        '   <meta refines="#ed" property="role"'
        ' scheme="marc:relators">edt</meta>\n    <meta refines="#ed"'
        ' property="file-as">Engels, Friedrich</meta>'
        if vol['index'] > 1
        else ''
    )
    if vol.get('editor'):
        contrib += (
            '\n    <dc:contributor'
            f' id="bearb">{vol["editor"][0]}</dc:contributor>\n    <meta'
            ' refines="#bearb" property="role"'
            ' scheme="marc:relators">edt</meta>\n    <meta'
            ' refines="#bearb"'
            f' property="file-as">{vol["editor"][1]}</meta>'
        )
    return f'''<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="de"
         prefix="calibre: https://calibre-ebook.com">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="uid">{uid}</dc:identifier>
    <dc:title id="t1">{vol['title']}</dc:title>
    <meta refines="#t1" property="title-type">main</meta>
    <meta refines="#t1" property="file-as">Kapital {vol['index']}, Das ({vol['year']})</meta>
    <dc:creator id="au">Karl Marx</dc:creator>
    <meta refines="#au" property="role" scheme="marc:relators">aut</meta>
    <meta refines="#au" property="file-as">Marx, Karl</meta>{contrib}
    <dc:language>de</dc:language>
    <dc:date>{vol['year']}</dc:date>
    <dc:publisher>Deutsches Textarchiv (Textgrundlage)</dc:publisher>
{sources}
    <dc:rights>CC BY-SA 4.0 – Textgrundlage: Deutsches Textarchiv, BBAW</dc:rights>
    <dc:subject>Politische Ökonomie</dc:subject>
    <dc:description>{vol['description']}</dc:description>
    <meta property="dcterms:modified">{now}</meta>{version_meta}
    <meta property="schema:accessMode">textual</meta>
    <meta property="schema:accessModeSufficient">textual</meta>
    <meta property="schema:accessibilityFeature">structuralNavigation</meta>
    <meta property="schema:accessibilityFeature">tableOfContents</meta>
    <meta property="schema:accessibilityFeature">pageNavigation</meta>
    <meta property="schema:accessibilityFeature">printPageNumbers</meta>
    <meta property="schema:accessibilityFeature">readingOrder</meta>
    <meta property="schema:accessibilityFeature">alternativeText</meta>
    <meta property="schema:accessibilityFeature">displayTransformability</meta>
    <meta property="schema:accessibilityHazard">none</meta>
    <meta property="schema:accessibilitySummary">{A11Y_SUMMARY}</meta>
    <meta property="belongs-to-collection" id="coll">Das Kapital</meta>
    <meta refines="#coll" property="collection-type">series</meta>
    <meta refines="#coll" property="group-position">{vol['index']}</meta>
    <meta name="calibre:series" content="Das Kapital"/>
    <meta name="calibre:series_index" content="{vol['index']}"/>
    <meta name="cover" content="cover-img"/>
  </metadata>
  <manifest>
    {chr(10).join('    ' + i for i in items).strip()}
  </manifest>
  <spine toc="ncx">
    {chr(10).join('    ' + s for s in spine).strip()}
  </spine>
</package>
'''


def package(book, out):
    vol = book.vol
    uid = 'urn:uuid:' + str(uuid.uuid5(uuid.NAMESPACE_URL, vol['uid_key']))
    page_map = {label: f'{f}#{pid}' for label, f, pid in book.C.pages}
    stamp = build_time()
    now = stamp.strftime('%Y-%m-%dT%H:%M:%SZ')
    texts = [('cover.xhtml', cover_doc(vol))] + book.files

    opf_items, spine = [], []
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr(
            zipfile.ZipInfo('mimetype', stamp.timetuple()[:6]),
            'application/epub+zip',
            compress_type=zipfile.ZIP_STORED,
        )

        def put(name, data):
            z.writestr(
                zipfile.ZipInfo(name, stamp.timetuple()[:6]),
                data,
                compress_type=zipfile.ZIP_DEFLATED,
            )

        put(
            'META-INF/container.xml',
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<container version="1.0"'
            ' xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf"'
            ' media-type="application/oebps-package+xml"/>'
            '</rootfiles></container>',
        )
        put('OEBPS/css/kapital.css', CSS.read_bytes())
        put('OEBPS/images/cover.png', Path(vol['cover']).read_bytes())
        opf_items.append(
            '<item id="css" href="css/kapital.css" media-type="text/css"/>'
        )
        opf_items.append(
            '<item id="cover-img" href="images/cover.png"'
            ' media-type="image/png" properties="cover-image"/>'
        )
        for name, doc in texts:
            data = serialize(doc)
            data = re.sub(
                rb'@@PAGE:([^@]+)@@',
                lambda m: page_map[m.group(1).decode()].encode(),
                data,
            )
            data = re.sub(
                rb'@@NOTES@@#(fn\d+)',
                lambda m: (
                    f'{book.note_file[m.group(1).decode()]}#'.encode()
                    + m.group(1)
                ),
                data,
            )
            put(f'OEBPS/text/{name}', data)
            iid = 'x-' + name.replace('.xhtml', '')
            opf_items.append(
                f'<item id="{iid}" href="text/{name}"'
                ' media-type="application/xhtml+xml"/>'
            )
            spine.append(f'<itemref idref="{iid}"/>')
        put('OEBPS/nav.xhtml', serialize(nav_doc(book)))
        put(
            'OEBPS/toc.ncx',
            b'<?xml version="1.0" encoding="utf-8"?>\n'
            + etree.tostring(ncx_doc(book, uid), encoding='utf-8'),
        )
        opf_items.append(
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml"'
            ' properties="nav"/>'
        )
        opf_items.append(
            '<item id="ncx" href="toc.ncx"'
            ' media-type="application/x-dtbncx+xml"/>'
        )
        put('OEBPS/content.opf', opf_doc(vol, uid, now, opf_items, spine))
