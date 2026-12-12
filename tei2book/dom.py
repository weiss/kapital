"""Namespaces and small helpers for TEI and XHTML trees."""

from lxml import etree

TEI_NS = 'http://www.tei-c.org/ns/1.0'
XHTML_NS = 'http://www.w3.org/1999/xhtml'
OPS_NS = 'http://www.idpf.org/2007/ops'
TEI = '{%s}' % TEI_NS
H = '{%s}' % XHTML_NS
XML = '{http://www.w3.org/XML/1998/namespace}'
EPT = '{%s}type' % OPS_NS
ASCII_SPACE = ' \t\n\r'


def local(e):
    return etree.QName(e).localname if isinstance(e.tag, str) else None


def text_of(e):
    """Text without notes and misprints (sic), spaces collapsed."""
    e = etree.fromstring(etree.tostring(e))
    for n in list(e.iter(TEI + 'note')) + list(e.iter(TEI + 'sic')):
        remove_keep_tail(n)
    return ' '.join(''.join(e.itertext()).split())


def map_text(root, change):
    """Pass every piece of text in a tree through a function."""
    for e in root.iter():
        if isinstance(e.tag, str):
            if e.text:
                e.text = change(e.text)
            if e.tail:
                e.tail = change(e.tail)


def remove_keep_tail(e):
    """Remove an element, but not the text after it."""
    parent, prev, tail = e.getparent(), e.getprevious(), e.tail or ''
    if prev is not None:
        prev.tail = (prev.tail or '') + tail
    else:
        parent.text = (parent.text or '') + tail
    parent.remove(e)


def xhtml_doc(title, body_cls=None, css='../css/kapital.css'):
    html = etree.Element(H + 'html', nsmap={None: XHTML_NS, 'epub': OPS_NS})
    html.set('lang', 'de')
    html.set(XML + 'lang', 'de')
    head = el(html, 'head')
    el(head, 'meta', charset='utf-8')
    el(head, 'title').text = title
    el(head, 'link', rel='stylesheet', type='text/css', href=css)
    body = el(html, 'body')
    if body_cls:
        body.set('class', body_cls)
    return html, body


def classes(e):
    return (e.get('class') or '').split()


def table_rows(table):
    """The rows of an XHTML table as lists of (column, colspan, rowspan,
    cell)."""
    rows, taken = [], set()
    for i, tr in enumerate(table):
        j, cells = 0, []
        for c in tr:
            while (i, j) in taken:
                j += 1
            span, down = int(c.get('colspan', 1)), int(c.get('rowspan', 1))
            for di in range(1, down):
                taken |= {(i + di, j + dj) for dj in range(span)}
            cells.append((j, span, down, c))
            j += span
        rows.append(cells)
    return rows


def el(parent, tag, cls=None, **attrs):
    e = etree.SubElement(parent, H + tag)
    if cls:
        e.set('class', cls)
    for k, v in attrs.items():
        e.set(k.rstrip('_'), v)
    return e


def add_text(parent, s):
    if not s:
        return
    if len(parent):
        parent[-1].tail = (parent[-1].tail or '') + s
    else:
        parent.text = (parent.text or '') + s


def rstrip_end(e, chars=None):
    if len(e):
        if e[-1].tail:
            e[-1].tail = e[-1].tail.rstrip(chars)
    elif e.text:
        e.text = e.text.rstrip(chars)


def unwrap(e):
    """Replace an element by its content."""
    parent, i = e.getparent(), e.getparent().index(e)
    prev = e.getprevious()
    if prev is None:
        parent.text = (parent.text or '') + (e.text or '')
    else:
        prev.tail = (prev.tail or '') + (e.text or '')
    kids = list(e)
    for k, x in enumerate(kids):
        parent.insert(i + k, x)
    last = kids[-1] if kids else (parent[i - 1] if i else None)
    if last is None:
        parent.text = (parent.text or '') + (e.tail or '')
    else:
        last.tail = (last.tail or '') + (e.tail or '')
    parent.remove(e)
