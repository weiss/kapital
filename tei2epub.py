#!/usr/bin/env python3
"""DTA TEI-P5 (Marx, Das Kapital) -> EPUB 3."""

from collections import Counter

from tei2book.book import load_volume
from tei2book.cli import parse_args
from tei2book.convert import TABLE_LINE
from tei2book.epub import EpubBook, package


def main():
    args = parse_args(__doc__, '.epub')
    book = EpubBook(load_volume(args.edition, args.band, args.variant))
    book.run()
    package(book, args.out)
    C = book.C
    for part in book.parts:
        print(
            part.config['tei'].name,
            'formulas',
            len(part.formula_pages),
            'of',
            len(part.config.get('formulas') or []),
            '| tables as text',
            len(part.text_tables),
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
        sum(part.merged_notes for part in book.parts),
    )
    hyphens = sum((part.hyphens for part in book.parts), Counter())
    print('hyphenation', dict(hyphens))


if __name__ == '__main__':
    main()
