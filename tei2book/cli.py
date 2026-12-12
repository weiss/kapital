"""Command line of tei2epub.py and tei2tex.py."""

import argparse


def parse_args(description, suffix):
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument('band', help='Band, z. B. 1, 2 oder 3')
    ap.add_argument('out', help=f'Ausgabedatei ({suffix})')
    ap.add_argument(
        '-e',
        '--edition',
        default='erstausgaben',
        help='Textgrundlage (Modul unter editions/)',
    )
    ap.add_argument(
        '-v',
        '--variant',
        action='append',
        default=[],
        help='Textbearbeitung (Modul unter variants/)',
    )
    return ap.parse_args()
