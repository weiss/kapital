"""Write the composed sections as one TEI document in the DTA base format.

    tei.py OUT.xml [SECTION…]

Open places stand as <unclear reason="CLASS">, with the pilot's reading.
Each section ends before the heading of the next chapter.
"""

import re
import sys

import compose

LEAD = re.compile(r'^[„“‚‘"\'(\[«»]+')
TRAIL = re.compile(r'[.,;:!?“”‘’"\')\]»«…*]+$')
CLOSING = re.compile(r'^[.,;:!?)\]“”’]+$')
FRAC = re.compile(r'\\frac\{[^{}]*\}\{[^{}]*\}')
CHAPTER = re.compile(r'\b(Buch|Abschnitt|Kapitel)\b')
NUMBER = re.compile(r'^([0-9lI]{1,2}|[A-D]|[a-e])[.)]\s')

HEADER = '''<teiHeader>
<fileDesc>
<titleStmt>
<title type="main">Das Kapital. Kritik der politischen Oekonomie</title>
<title type="volume">Erster Band (4. Auflage 1890), Auszug</title>
<author><persName><forename>Karl</forename> <surname>Marx</surname></persName></author>
</titleStmt>
<publicationStmt>
<p>Probe aus experiments/vierte-auflage/zeugen: Vorworte, Kapitel 1 und 8.</p>
</publicationStmt>
<sourceDesc>
<biblFull>
<titleStmt><title type="volume">Erster Band. Buch I: Der Produktionsprocess des Kapitals</title></titleStmt>
<editionStmt><edition>Vierte, durchgesehene Auflage, herausgegeben von Friedrich Engels</edition></editionStmt>
<publicationStmt>
<publisher>Otto Meissner</publisher><pubPlace>Hamburg</pubPlace><date>1890</date>
<idno type="URN">https://archive.org/details/bub_gb_Tns7AAAAMAAJ</idno>
</publicationStmt>
</biblFull>
</sourceDesc>
</fileDesc>
</teiHeader>'''


TITLEPAGE = '''<titlePage type="main">
<docTitle><titlePart type="main">Das Kapital.<lb/>
Kritik der politischen Oekonomie.</titlePart></docTitle>
<byline>Von<lb/>
<docAuthor><hi rendition="#g">Karl Marx</hi>.</docAuthor></byline>
<titlePart type="volume">Erster Band.<lb/>
Buch I: Der Produktionsprocess des Kapitals.<lb/>
Vierte, durchgesehene Auflage.</titlePart>
<byline>Herausgegeben von Friedrich Engels.</byline>
<titlePart type="copyright">Das Recht der Uebersetzung wird vorbehalten.</titlePart>
<docImprint><pubPlace>Hamburg.</pubPlace><lb/>
<publisher>Verlag von Otto Meissner.</publisher><lb/>
<docDate>1890.</docDate></docImprint>
</titlePage>
'''


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def split_word(w):
    lead = LEAD.match(w)
    lead = lead.group(0) if lead else ''
    rest = w[len(lead) :]
    trail = TRAIL.search(rest)
    trail = trail.group(0) if trail else ''
    core = rest[: len(rest) - len(trail)]
    return lead, core, trail


def text_xml(s):
    """Escaped text with fractions as TeX formulas."""
    out, pos = [], 0
    for m in FRAC.finditer(s):
        out.append(esc(s[pos : m.start()]))
        out.append(f'<formula notation="TeX">{esc(m.group(0))}</formula>')
        pos = m.end()
    out.append(esc(s[pos:]))
    return ''.join(out)


def item_tokens(it, notes_xml):
    """Tokens of one item: words with their Sperrung, notes at the refs."""
    if 'table' in it:
        return [('table', it['table'])]
    rec = it.get('rec')
    toks = []
    if rec and not rec['auto']:
        toks.append(('u+', rec['cls']))
    labs = iter(it.get('labs', []))
    words = it['text'].split()
    ital = it.get('ital') or [False] * len(words)
    for k, (w, flag) in enumerate(zip(words, ital)):
        if k:
            toks.append(('sp',))
        pieces = w.split(compose.R)
        for q, piece in enumerate(pieces):
            if q:
                lab = next(labs, None)
                if lab is not None:
                    toks.append(('note', notes_xml(lab)))
            if piece:
                toks.append(('w', piece, flag))
    if rec and not rec['auto']:
        toks.append(('u-',))
    return toks


def close_up(toks):
    """No space before a mark that closes up to the word before it: the
    OCR splits such marks off."""
    out = []
    for k, t in enumerate(toks):
        nxt = toks[k + 1] if k + 1 < len(toks) else None
        if (
            t[0] == 'sp'
            and nxt
            and nxt[0] == 'w'
            and CLOSING.match(nxt[1])
            and out
            and out[-1][0] in ('w', 'note', 'u-')
        ):
            continue
        out.append(t)
    return out


def serialize(toks):
    toks = close_up(toks)
    out, i, n = [], 0, len(toks)
    while i < n:
        t = toks[i]
        kind = t[0]
        if kind == 'w' and t[2] and split_word(t[1])[1]:
            last, j = i, i
            while j + 1 < n and toks[j + 1][0] in ('sp', 'lb', 'w'):
                if toks[j + 1][0] == 'w':
                    if not toks[j + 1][2]:
                        break
                    last = j + 1
                j += 1
            run = toks[i : last + 1]
            lead, core, trail = split_word(run[0][1])
            if len(run) == 1:
                out.append(
                    f'{text_xml(lead)}<hi rendition="#g">{text_xml(core)}</hi>'
                    f'{text_xml(trail)}'
                )
            else:
                out.append(f'{text_xml(lead)}<hi rendition="#g">')
                out.append(text_xml(core + trail))
                for r in run[1:-1]:
                    out.append(
                        text_xml(r[1]) if r[0] == 'w' else serialize([r])
                    )
                lead2, core2, trail2 = split_word(run[-1][1])
                out.append(f'{text_xml(lead2 + core2)}</hi>{text_xml(trail2)}')
            i = last + 1
            continue
        if kind == 'w':
            out.append(text_xml(t[1]))
        elif kind == 'sp':
            out.append(' ')
        elif kind == 'lb':
            out.append('<lb/>\n')
        elif kind == 'pb':
            out.append(f'<pb n="{t[1]}" facs="#f{t[2]:04d}"/>')
        elif kind == 'note':
            out.append(t[1])
        elif kind == 'table':
            out.append('<table><row><cell/></row></table>')
        elif kind == 'u+':
            out.append(f'<unclear reason="{t[1]}">')
        elif kind == 'u-':
            out.append('</unclear>')
        elif kind == 'c+':
            out.append(f'<hi rendition="#{t[1]}">')
        elif kind == 'c-':
            out.append('</hi>')
        i += 1
    return ''.join(out)


def strip_note_number(toks):
    while toks and toks[0][0] == 'w' and compose.NNUM.match(toks[0][1]):
        toks = toks[2:] if len(toks) > 1 and toks[1][0] == 'sp' else toks[1:]
    return toks


class Levels:
    """Levels of numbered headings below a chapter: a number that continues
    an open level is its sibling, any other opens a level below."""

    def __init__(self):
        self.stack = []  # (kind, value, level)

    @staticmethod
    def parse(text):
        m = NUMBER.match(text)
        if not m:
            return None
        v = m.group(1)
        if v in 'lI':
            v = '1'
        if v.isdigit():
            return 'arabic', int(v)
        return ('upper' if v.isupper() else 'lower'), ord(v.lower()) - 96

    def level(self, text, base):
        p = self.parse(text)
        if p is None:
            return base + 1 + len(self.stack)
        kind, v = p
        for k in range(len(self.stack) - 1, -1, -1):
            if self.stack[k][0] == kind and v == self.stack[k][1] + 1:
                lvl = self.stack[k][2]
                del self.stack[k:]
                self.stack.append((kind, v, lvl))
                return lvl
        lvl = self.stack[-1][2] + 1 if self.stack else base + 1
        self.stack.append((kind, v, lvl))
        return lvl


def section_blocks(c):
    """Blocks of a section: ('head', text, page, tokens) and ('p', tokens)."""
    items, X = c['items'], c['X']
    notes_cache = {}

    def notes_xml(lab):
        if lab not in notes_cache:
            toks = []
            for it in c['notes'].get(lab, []):
                if toks:
                    toks.append(('sp',))
                toks.extend(item_tokens(it, lambda _: ''))
            body = serialize(strip_note_number(toks)).strip()
            n, suf = c['labels'][lab]
            if lab not in c['notes']:
                # no note text found; a doubled figure is printed as such
                suf = ''
                body = '<unclear reason="note_missing">…</unclear>'
            notes_cache[lab] = f'<note place="foot" n="{n}{suf})">{body}</note>'
        return notes_cache[lab]

    blocks, cur, cur_head = [], None, None
    prev_line, prev_leaf, open_c = None, None, False
    line_items = {}
    for n, it in enumerate(items):
        k = c['line_of'][it['i0']]
        line_items.setdefault(k, []).append(n)
    for n, it in enumerate(items):
        k = c['line_of'][it['i0']]
        leaf = X[it['i0']]['leaf']
        if k != prev_line:
            if open_c:
                cur[-1].append(('c-',))
                open_c = False
            role = c['role'][k]
            if role == 'head':
                if cur_head != c['head_id'][k]:
                    cur = ['head', None, compose.page_of(c['sec'], leaf), []]
                    blocks.append(cur)
                    cur_head = c['head_id'][k]
                elif cur[-1]:
                    cur[-1].append(('lb',))
            else:
                if cur is None or cur[0] == 'head' or c['para'][k]:
                    cur = ['p', []]
                    blocks.append(cur)
                    cur_head = None
                elif cur[-1]:
                    cur[-1].append(('lb',))
                last = items[line_items[k][-1]]
                inside = c['line_of'][last['i1'] - 1] == k and (
                    n == 0 or c['line_of'][items[n - 1]['i1'] - 1] != k
                )
                if role in ('c', 'right') and inside:
                    cur[-1].append(('c+', role))
                    open_c = True
            prev_line = k
        elif cur[-1] and cur[-1][-1][0] not in ('c+',):
            cur[-1].append(('sp',))
        if leaf != prev_leaf:
            if prev_leaf is not None:
                cur[-1].append(('pb', compose.page_of(c['sec'], leaf), leaf))
            prev_leaf = leaf
        cur[-1].extend(item_tokens(it, notes_xml))
    if open_c:
        cur[-1].append(('c-',))
    for b in blocks:
        if b[0] == 'head':
            b[1] = ' '.join(t[1] for t in b[3] if t[0] == 'w')
            b[1] = re.sub(r'\s+([.,;:])', r'\1', b[1])
    return blocks


def write(secs, out):
    front, body, contents = [], [], []
    levels = None
    depth = []  # open div levels in the body
    first_page = {}
    for sec in secs:
        c = compose.compose(sec)
        for line in c['report']:
            print(f'{sec}: {line}', file=sys.stderr)
        first_page[sec] = c['X'][0]['leaf']
        blocks = section_blocks(c)
        pb = (
            f'<pb n="{compose.page_of(sec, first_page[sec])}"'
            f' facs="#f{first_page[sec]:04d}"/>\n'
        )
        if sec == 'front':
            front.append(TITLEPAGE)
            front.append(pb)
            open_div = False
            for b in blocks:
                if b[0] == 'head':
                    if open_div:
                        front.append('</div>\n')
                    front.append(
                        f'<div type="preface"><head>{serialize(b[3])}</head>\n'
                    )
                    contents.append((b[1], b[2]))
                    open_div = True
                else:
                    front.append(f'<p>{serialize(b[1])}</p>\n')
            if open_div:
                front.append('</div>\n')
            continue
        chapters = 0
        # a later section is not in the Abschnitt of the one before
        while len(depth) > 1:
            body.append('</div>\n')
            depth.pop()
        body.append(pb)
        for b in blocks:
            if b[0] == 'p':
                body.append(f'<p>{serialize(b[1])}</p>\n')
                continue
            m = CHAPTER.search(b[1])
            if m and m.group(1) == 'Kapitel':
                chapters += 1
                if chapters > 1:
                    break
            if m:
                lvl = {'Buch': 1, 'Abschnitt': 2, 'Kapitel': 3}[m.group(1)]
                levels = Levels()
            else:
                lvl = levels.level(b[1], 3)
            while depth and depth[-1] >= lvl:
                body.append('</div>\n')
                depth.pop()
            depth.append(lvl)
            body.append(f'<div n="{lvl}"><head>{serialize(b[3])}</head>\n')
            contents.append((b[1], b[2]))
    body.extend('</div>\n' for _ in depth)
    toc = ''.join(
        f'<item>{esc(t.rstrip("."))} <ref>{p}</ref></item>\n'
        for t, p in contents
    )
    front.insert(
        1,
        f'<div type="contents"><head>Inhalt.</head>\n<list>\n{toc}</list></div>\n',
    )
    doc = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<TEI xmlns="http://www.tei-c.org/ns/1.0">\n'
        f'{HEADER}\n<text>\n<front>\n{"".join(front)}</front>\n'
        f'<body>\n{"".join(body)}</body>\n<back/>\n</text>\n</TEI>\n'
    )
    with open(out, 'w', encoding='utf-8') as f:
        f.write(doc)


if __name__ == '__main__':
    write(sys.argv[2:] or ['front', 'k1', 'k8'], sys.argv[1])
