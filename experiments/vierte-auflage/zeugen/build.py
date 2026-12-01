"""Build an EPUB of the composed sample with the repository's converter.

    build.py PROBE.xml OUT.epub

Open places are underlined; the editorial notice describes the sample
instead of a DTA source.
"""

import re
import sys
import types
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import paths

sys.path.insert(0, paths.REPO)
import tei2epub  # noqa: E402

HERE = Path(__file__).parent
SCAN = 'https://archive.org/details/bub_gb_Tns7AAAAMAAJ'

NOTICE = [
    (
        'Textgrundlage',
        [
            'Karl Marx: Das Kapital. Kritik der politischen Oekonomie. Erster'
            ' Band. Vierte, durchgesehene Auflage, hrsg. von Friedrich Engels.'
            ' Hamburg: Otto Meissner 1890. Exemplar der University of Michigan,'
            ' Scan: ',
            ('archive.org', SCAN),
            '. Enthalten sind die Vorworte, das erste und das achte Kapitel.',
        ],
    ),
    (
        'Verfahren',
        [
            'Der Text ist eine Probe, kein geprüfter Text. Er entsteht aus zwei'
            ' OCRs des Scans (Tesseract, ABBYY), die mit der MEGA² II/10, einer'
            ' eigenen OCR ihrer Seiten, der Erstausgabe und MEW 23 abgeglichen'
            ' sind; wo diese Zeugen voneinander abweichen, entscheiden Regeln'
            ' und für Satzzeichen das Seitenbild. Fußnoten, Seitenwechsel und'
            ' Sperrung kommen aus der MEGA, Absätze und Überschriften aus dem'
            ' Satzbild des Scans.',
        ],
    ),
    (
        'Unterstrichen',
        [
            'Unterstrichen sind die Stellen, die keine Regel sicher entscheidet,'
            ' in der Lesart der OCR: Formeln, Brüche, Griechisch, Zahlen, bei'
            ' denen die Zeugen auseinandergehen, und mögliche Druckfehler.'
            ' Die beiden Tabellen sind nach dem Scan abgeschrieben.',
        ],
    ),
]


def raw_hook(s):
    s = re.sub(r'<unclear reason="[^"]*">', '<hi rendition="#u">', s)
    return s.replace('</unclear>', '</hi>')


def notice(self):
    C = self.C
    name = self.name('notiz')
    html, body = self.start(name, 'Editorische Notiz')
    sec = tei2epub.el(body, 'section', 'chapter notice')
    tei2epub.el(sec, 'h1', id='notiz').text = 'Editorische Notiz'
    C.toc.append((1, 'Editorische Notiz', name, 'notiz'))
    for head, parts in NOTICE:
        tei2epub.el(sec, 'h2').text = head
        p = tei2epub.el(sec, 'p')
        for x in parts:
            if isinstance(x, tuple):
                tei2epub.el(p, 'a', href=x[1]).text = x[0]
            else:
                tei2epub.add_text(p, x)
    self.finish(name, html, body)


_contents = tei2epub.Book.contents


def contents(self, part, div):
    _contents(self, part, div)
    html = self.files[-1][1]
    html.find(f'.//{tei2epub.H}title').text = 'Inhalt'


def cover(path):
    im = Image.new('RGB', (1200, 1800), (236, 230, 216))
    d = ImageDraw.Draw(im)
    try:
        big = ImageFont.truetype('DejaVuSerif.ttf', 90)
        small = ImageFont.truetype('DejaVuSerif.ttf', 50)
    except OSError:
        big = small = ImageFont.load_default()
    for y, text, font in (
        (500, 'Karl Marx', small),
        (650, 'Das Kapital', big),
        (800, 'Erster Band', small),
        (900, '4. Auflage 1890', small),
        (1200, 'Probe', small),
    ):
        w = d.textlength(text, font=font)
        d.text(((1200 - w) / 2, y), text, fill=(60, 40, 30), font=font)
    im.save(path)


def volume(tei, cover_png):
    part = {
        'tei': tei,
        'key': 'k1',
        'dir': 'bub_gb_Tns7AAAAMAAJ',
        'prefix': '',
        'idp': '',
        'br_levels': 3,
        'table_dir': HERE / 'tables',
        'tables': ['208', '271'],
        'toc_contents': 'Inhalt',
        'marks_after_stop': True,
        'raw_hook': raw_hook,
    }
    return {
        'index': 1,
        'year': '1890',
        'cover': cover_png,
        'uid_key': 'probe:marx_kapital01_1890:epub',
        'title': 'Das Kapital. Erster Band (4. Auflage 1890), Probe',
        'description': (
            'Vorworte, Kapitel 1 und 8 der vierten Auflage nach einem Scan,'
            ' mit mehreren Zeugen abgeglichen; offene Stellen unterstrichen.'
        ),
        'parts': [part],
    }


def main(tei, out):
    out = Path(out)
    cover_png = out.with_suffix('.png')
    cover(cover_png)
    sys.modules['editions.probe'] = types.SimpleNamespace(
        VOLUMES={'1': volume(tei, cover_png)}
    )
    tei2epub.Book.notice = notice
    tei2epub.Book.contents = contents
    sys.argv = ['tei2epub.py', '-e', 'probe', '1', str(out)]
    tei2epub.main()
    cover_png.unlink()


if __name__ == '__main__':
    main(*sys.argv[1:3])
