"""Checks on the composed text and an export for proofreading.

    proof.py check PROBE.xml       mechanical checks, one finding per line
    proof.py export PROBE.xml DIR  pages as text, plus the punctuation the
                                   rules decided, each with a crop of the line

The export is meant for a proofreading model: text.md holds the pages with
their notes, stellen.md the decided places with their images.
"""

import json
import os
import re
import sys

from lxml import etree
from PIL import Image

import compose
import paths

TEI = '{http://www.tei-c.org/ns/1.0}'
ABBR = re.compile(
    r'(?:\b(?:[a-zA-Z]|[lp]p|ch|vol|Vol|No|Nr|etc|resp|vgl|Bd|cap|sq|art'
    r'|Pfd|St|sh|Ctr|Qrtr|Ell|Dr|Mr|Mrs|Sir|Rep|Insp|Fact|Comm|Aufl|herausg'
    r'|dgl|Co|Bros|edit|2nd|3rd|\d+th)'
    r'|\d|[IVXL]+)\.$'
)

ORDINAL = re.compile(
    r'\d+(?:st|nd|rd|th|d|ste[nrs]?|te[nrs]?|er|ger|en|a|jährig\w*|stündig\w*)'
)

PROMPT = '''# Korrekturlesen: Das Kapital, Bd. 1, 4. Auflage (Hamburg 1890)

Der folgende Text ist aus einem Scan der 4. Auflage gewonnen (OCR, mit
Hilfe der MEGA² II/10 und der Erstausgabe abgeglichen). Er folgt dem Druck
in Orthographie und Zeichensetzung von 1890: „Waare“, „Werth“, „diess“,
„producirt“ und die damalige Kommasetzung sind richtig und bleiben.

Gesucht sind nur Abweichungen vom Druck: Lesefehler (verwechselte
Buchstaben, getrennte oder zusammengezogene Wörter), falsche oder fehlende
Satzzeichen, verirrte Zeichen. Nicht gesucht sind Modernisierungen,
stilistische Verbesserungen oder sachliche Korrekturen an Zitaten, Zahlen
und Namen.

Stellen in ⟦…⟧ sind noch offen und werden ohnehin von Hand geprüft. ⁽n⁾
steht für die Fußnotenmarke n; die Fußnoten folgen jeder Seite.

Antworte mit einer Liste, eine Zeile je Fund:
Seite | Wortlaut im Text | vermutlich richtig | kurze Begründung
'''

PLACES = '''# Satzzeichen an entschiedenen Stellen

Jede Stelle zeigt das Bild der Druckzeile und den Wortlaut, den die
Regeln gewählt haben. Prüfe allein die Satzzeichen, Anführungszeichen und
Fußnotenmarken (hochgestellte Zahl mit Klammer) am genannten Wort gegen
das Bild.

Antworte mit einer Zeile je abweichender Stelle:
Nummer | im Bild | Begründung
'''


def text_of(e, notes):
    """Text of an element; notes become ⁽n⁾ and are collected."""
    out = [e.text or '']
    for c in e:
        tag = etree.QName(c).localname
        if tag == 'note':
            n = c.get('n', '').rstrip(')')
            out.append(f'⁽{n}⁾')
            notes.append((n, text_of(c, [])))
        elif tag == 'lb':
            out.append(' ')
        elif tag == 'unclear':
            out.append(f'⟦{text_of(c, notes)}⟧')
        elif tag == 'table':
            out.append(' [Tabelle] ')
        elif tag == 'pb':
            out.append(f'\x00{c.get("n")}\x00')
        else:
            out.append(text_of(c, notes))
        out.append(c.tail or '')
    return re.sub(r'[ \t\n]+', ' ', ''.join(out))


def blocks(path):
    """(page, kind, text, notes) per paragraph and heading, split at page
    breaks."""
    root = etree.parse(path).getroot()
    out, page = [], None
    for e in root.iter(TEI + 'p', TEI + 'head', TEI + 'pb'):
        tag = etree.QName(e).localname
        if tag == 'pb':
            if e.getparent().tag not in (TEI + 'p', TEI + 'head'):
                page = e.get('n')
            continue
        if e.getparent().tag == TEI + 'note' or any(
            a.tag == TEI + 'note' for a in e.iterancestors()
        ):
            continue
        if (
            e.getparent().tag == TEI + 'div'
            and e.getparent().get('type') == 'contents'
        ):
            continue
        notes = []
        parts = text_of(e, notes).split('\x00')
        for k, piece in enumerate(parts):
            if k % 2:
                page = piece
                continue
            if piece.strip():
                out.append((page, tag, piece.strip(), notes if k == 0 else []))
    return out


def unmatched(s, op, cl):
    """Position of the first mark without its partner, or None."""
    stack = []
    for k, ch in enumerate(s):
        if ch == op:
            stack.append(k)
        elif ch in cl:
            if not stack:
                return k
            stack.pop()
    return stack[0] if stack else None


def check(path):
    found = []
    for page, kind, text, notes in blocks(path):
        for where, t in [('Text', text)] + [(f'Note {n}', s) for n, s in notes]:
            plain = re.sub(r'⟦[^⟧]*⟧', '', t)
            # a heading's or list's number is no paren
            plain = re.sub(r'^[0-9a-zA-Z]{1,2}\)\s', '', plain)
            for what, op, cl in (
                ('Anführungszeichen', '„', '“”'),
                ('Klammern', '(', ')'),
            ):
                pos = unmatched(plain, op, cl)
                if pos is not None:
                    found.append(
                        (page, where, what, plain[max(0, pos - 30) : pos + 30])
                    )
            for m in re.finditer(r'(\S+)\s+(?=([a-zäöü]\w*))', plain):
                w = m.group(1)
                core = w.rstrip('“"')
                if (
                    re.search(r'[.!?]$', core)
                    and not ABBR.search(core)
                    and not core.endswith('..')
                ):
                    found.append(
                        (
                            page,
                            where,
                            'klein nach Satzende',
                            f'{w} {m.group(2)}',
                        )
                    )
            # dots of an ellipsis stand alone, also spaced (". . .")
            unell = re.sub(r'(?:\s?\.){3,}', ' … ', plain)
            for m in re.finditer(r'\s[,;:.!?]|[,;:]{2}|\.\.', unell):
                ctx = unell[max(0, m.start() - 20) : m.end() + 20]
                found.append((page, where, 'Satzzeichen', ctx))
            for m in re.finditer(
                r'\S*[®©|_¬•■]\S*|\b\w*\d[a-zäöü]+\w*\b', plain
            ):
                if not ORDINAL.fullmatch(m.group(0)):
                    found.append((page, where, 'Zeichen', m.group(0)))
    return found


def crop(leaf, box, path):
    im = Image.open(os.path.join(paths.WORK, 'img', f'leaf_{leaf:04d}.jpg'))
    x0, y0, x1, y1 = box
    h = y1 - y0
    im.crop(
        (
            max(0, x0 - 400),
            max(0, y0 - h // 2),
            min(im.width, x1 + 400),
            y1 + h // 2,
        )
    ).save(path)


def export(path, out):
    os.makedirs(os.path.join(out, 'img'), exist_ok=True)
    lines, page = [PROMPT], None
    for p, kind, text, notes in blocks(path):
        if p != page:
            if page is not None:
                lines.append('')
            lines.append(f'## Seite {p}\n')
            page = p
        lines.append(('### ' if kind == 'head' else '') + text + '\n')
        for n, s in notes:
            lines.append(f'> Fußnote {n}) {s}\n')
    with open(os.path.join(out, 'text.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    places = [PLACES]
    k = 0
    for sec in ('front', 'k1', 'k8'):
        res = json.load(open(paths.result_json(sec), encoding='utf-8'))
        for part in ('body', 'notes'):
            for r in res[part]['recs']:
                if not r['auto'] or not r.get('take'):
                    continue
                puncts = {
                    re.sub(r'[\w\s]', '', r.get(f, '') or '')
                    for f in ('t', 'a', 'm')
                }
                if len(puncts) < 2:
                    continue
                k += 1
                name = f'{k:04d}.png'
                crop(r['leaf'], r['ubox'], os.path.join(out, 'img', name))
                take = r['take'].replace('⁽R⁾', '⁽n⁾')
                pg = compose.page_of(sec, r['leaf'])
                places.append(
                    f'## {k}\n\n![{k}](img/{name})\n\nSeite {pg}: {take}\n'
                )
    with open(os.path.join(out, 'stellen.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(places))
    return k


if __name__ == '__main__':
    if sys.argv[1] == 'check':
        for row in check(sys.argv[2]):
            print('\t'.join(row))
    else:
        print(export(sys.argv[2], sys.argv[3]), 'places')
