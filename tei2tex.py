#!/usr/bin/env python3
"""Das Kapital: LaTeX (LuaLaTeX) aus demselben Zwischenstand wie das EPUB."""

from tei2book.book import Book, load_volume
from tei2book.cli import parse_args
from tei2book.latex import TeX


def main():
    args = parse_args(__doc__, '.tex')
    book = Book(load_volume(args.edition, args.band, args.variant), 'pdf')
    book.run()
    TeX(book).write(args.out, 'ngerman' if args.variant else 'german')


if __name__ == '__main__':
    main()
