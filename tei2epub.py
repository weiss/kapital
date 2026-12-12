#!/usr/bin/env python3
"""DTA TEI-P5 (Marx, Das Kapital) -> EPUB 3."""

from collections import Counter
from pathlib import Path

from tei2book.book import load_volume
from tei2book.cli import parse_args
from tei2book.convert import TABLE_LINE
from tei2book.epub import EpubBook, package


def write_changes(path, changes):
    """The changes of a variant, the most frequent first."""
    with open(path, 'w', encoding='utf-8') as f:
        for (old, new), n in sorted(
            changes.items(), key=lambda kv: (-kv[1], kv[0])
        ):
            f.write(f'{n}\t{old}\t{new}\n')


def main():
    args = parse_args(__doc__, '.epub')
    book = EpubBook(load_volume(args.edition, args.band, args.variant))
    book.run()
    package(book, args.out)
    for part in book.parts:
        for variant, changes in part.changes.items():
            if changes:
                log = f'{variant}-changes-{part.config["key"]}.tsv'
                write_changes(Path(args.out).with_name(log), changes)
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
