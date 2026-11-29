"""Text and notes of the first edition (1867) from our own EPUB build
(make BANDS=1), i.e. with all corrections applied."""

import zipfile

from lxml import etree

import paths

NS = {
    'x': 'http://www.w3.org/1999/xhtml',
    'epub': 'http://www.idpf.org/2007/ops',
}
TEXT = 'OEBPS/text/'
# chapters of 1867 that correspond to the sample sections; Kap. 1 of 1890
# grew out of the first chapter and the appendix on the form of value
FILES = {
    'k1': ['05.xhtml', '28.xhtml'],
    'k8': ['14.xhtml'],
    'front': ['04-vorwort.xhtml'],
}


def _text(el):
    """Text of an element without note refs and note labels."""
    for bad in el.xpath(
        './/x:a[@role="doc-noteref"]|.//x:a[@class="fnlabel"]'
        '|.//x:sup[@class="fnref"]',
        namespaces=NS,
    ):
        par = bad.getparent()
        if bad.tail:
            prev = bad.getprevious()
            if prev is not None:
                prev.tail = (prev.tail or '') + bad.tail
            else:
                par.text = (par.text or '') + bad.tail
        par.remove(bad)
    return ' '.join(''.join(el.itertext()).split())


def texts(sec):
    files = FILES[sec]
    body, notes = [], []
    with zipfile.ZipFile(paths.EPUB_1867) as z:
        for f in files:
            root = etree.fromstring(z.read(TEXT + f))
            for el in root.xpath(
                '//x:body//x:section[contains(@class,"chapter")]',
                namespaces=NS,
            ):
                body.append(_text(el))
        for name in sorted(z.namelist()):
            if not name.endswith('-anmerkungen.xhtml'):
                continue
            root = etree.fromstring(z.read(name))
            for el in root.xpath(
                '//x:aside[@epub:type="footnote"]', namespaces=NS
            ):
                href = el.xpath('.//x:a[@class="fnlabel"]/@href', namespaces=NS)
                if href and href[0].split('#')[0] in files:
                    notes.append(_text(el))
    return ' '.join(body), ' '.join(notes)
