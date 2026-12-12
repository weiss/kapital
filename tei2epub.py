#!/usr/bin/env python3
"""DTA TEI-P5 (Marx, Das Kapital) -> EPUB 3."""

from tei2book.book import load_volume
from tei2book.cli import parse_args
from tei2book.convert import TABLE_LINE
from tei2book.epub import EpubBook, package


def main():
    args = parse_args(__doc__, '.epub')
    vol = load_volume(args.edition, args.band, args.variant)
    book = EpubBook(vol)
    book.run()
    package(book, args.out)
    C = book.C
    for part in vol['parts']:
        print(
            part['tei'].name,
            'formulas',
            part['formula_index'],
            'of',
            len(part.get('formulas') or []),
            '| tables as text',
            len(part['text_tables']),
        )
    wide = [
        f'{page} ({w} em)' for page, w in C.table_widths if w > TABLE_LINE + 1.5
    ]
    if wide:
        print(
            f'tables wider than {TABLE_LINE + 1.5} em at the smallest size:',
            ', '.join(wide),
        )
    print(
        'files',
        len(book.files),
        'toc',
        len(C.toc) + len(C.toc_front),
        'pages',
        len(C.pages),
        'notes',
        C.note_seq,
        'merged',
        book.merged,
    )
    print('hyphenation', dict(book.stats))


if __name__ == '__main__':
    main()
