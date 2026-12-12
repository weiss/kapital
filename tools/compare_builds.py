#!/usr/bin/env python3
"""Compare two build directories: the files in the EPUBs, the .tex files and
the change logs of the variants, apart from version and build date. Exits with
1 if anything differs or is missing on one side.

    python3 tools/compare_builds.py work/baseline build
"""

import argparse
import re
import sys
import zipfile
from pathlib import Path

STAMP = r'(?:Version [^,<]+, )?\d{1,2}\. \w+ \d{4}'
VOLATILE = {
    '.opf': [
        r'(<meta property="dcterms:modified">)[^<]*',
        r'()\n *<meta property="schema:version">[^<]*</meta>',
    ],
    '.xhtml': [rf'(<p class="sign">[^<]*?){STAMP}(?=</p>)'],
    '.tex': [
        rf'(?m)^(){STAMP}(?=\.\\par\}}$)',
        rf'(\\raggedleft\\itshape [^\n]*?){STAMP}(?=\\par\}})',
    ],
    # functions as replacements in the log of a variant
    '.tsv': [r'(<function \S+ at )0x[0-9a-f]+'],
}


def normalize(name, data):
    suffix = Path(name).suffix
    if suffix not in VOLATILE:
        return data
    text = data.decode('utf-8')
    for pattern in VOLATILE[suffix]:
        text = re.sub(pattern, r'\1@', text)
    return text


def load(root):
    """Normalized content by path; the files of an EPUB as 'x.epub/name'."""
    out = {}
    for path in sorted(root.glob('*/*.epub')):
        rel = str(path.relative_to(root))
        with zipfile.ZipFile(path) as z:
            out[rel] = '\n'.join(z.namelist())
            for name in z.namelist():
                out[f'{rel}/{name}'] = normalize(name, z.read(name))
    for pattern in ('*/tex/kapital-*.tex', '*-changes-*.tsv'):
        for path in sorted(root.glob(pattern)):
            rel = str(path.relative_to(root))
            out[rel] = normalize(rel, path.read_bytes())
    return out


def first_difference(a, b, context=70):
    if not isinstance(a, str):
        return f'    {len(a)} and {len(b)} bytes'
    at = next(
        (i for i, (x, y) in enumerate(zip(a, b)) if x != y),
        min(len(a), len(b)),
    )
    line = a.count('\n', 0, at) + 1
    cut = slice(max(0, at - context), at + context)
    return f'    line {line}\n    - {a[cut]!r}\n    + {b[cut]!r}'


def summary(files):
    """Numbers of EPUBs and .tex files for each build."""
    count = {}
    for name in files:
        build, _, rest = name.partition('/')
        for suffix in ('.epub', '.tex'):
            if rest.endswith(suffix):
                count.setdefault(build, {'.epub': 0, '.tex': 0})[suffix] += 1
    return ', '.join(
        f'{build}: {n[".epub"]} EPUBs, {n[".tex"]} .tex'
        for build, n in sorted(count.items())
    )


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument('old', type=Path)
    ap.add_argument('new', type=Path)
    args = ap.parse_args()
    old, new = load(args.old), load(args.new)
    for root, files in ((args.old, old), (args.new, new)):
        if not files:
            sys.exit(f'{root}: no builds found')
        print(f'{root}: {len(files)} files ({summary(files)})')
    differing = 0
    for name in sorted(old.keys() | new.keys()):
        if name not in new or name not in old:
            print(f'{name}: only in {args.old if name in old else args.new}')
        elif old[name] != new[name]:
            print(f'{name}: differs\n{first_difference(old[name], new[name])}')
        else:
            continue
        differing += 1
    if differing:
        sys.exit(f'{differing} files differ')
    print('identical')


if __name__ == '__main__':
    main()
