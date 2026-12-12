"""The editorial notice at the end of a volume."""

import re

from lxml import etree

from .dom import TEI, XML, H, add_text, el, text_of
from .stamp import build_time, build_version, german_date

LICENSE_URL = 'https://creativecommons.org/licenses/by-sa/4.0/deed.de'
DTA_VIEW = 'https://www.deutschestextarchiv.de/book/view/{}?p={}'
GREEK = re.compile('[\u0370-\u03ff\u1f00-\u1fff]+')


def greek_spans(root):
    """Greek words in text of our own, as span.grc like those of the
    print."""
    for e in list(root.iter()):
        for attr in ('text', 'tail'):
            s = getattr(e, attr) or ''
            parts = GREEK.split(s)
            if len(parts) == 1:
                continue
            setattr(e, attr, parts[0])
            parent = e if attr == 'text' else e.getparent()
            at = 0 if attr == 'text' else parent.index(e) + 1
            for word, rest in zip(GREEK.findall(s), parts[1:]):
                g = etree.Element(H + 'span', {'class': 'grc', 'lang': 'grc'})
                g.set(XML + 'lang', 'grc')
                g.text, g.tail = word, rest
                parent.insert(at, g)
                at += 1


class Notice:
    def __init__(self, sec, vol, pdf):
        self.sec = sec
        self.vol = vol
        self.pdf = pdf

    def write(self):
        vol = self.vol
        self.para(
            vol.get(
                'principle',
                'Diese Ausgabe ist eine Leseausgabe der Erstausgabe. Sie gibt'
                ' deren Text vollständig und in seiner Orthographie und'
                ' Interpunktion wieder und berichtigt nur offensichtliche'
                ' Fehler; alle Eingriffe sind im Folgenden genannt.',
            )
        )
        self.sources()
        self.corrections()
        self.structure()
        if vol.get('spelling'):
            self.heading('Rechtschreibung')
            self.para(vol['spelling'])
        self.typesetting()
        self.gaps()
        self.signature()
        greek_spans(self.sec)

    def para(self, *parts, cls=None):
        """A paragraph of text and links, these as (text, href)."""
        p = el(self.sec, 'p', cls)
        for x in parts:
            if isinstance(x, tuple):
                el(p, 'a', href=x[1]).text = x[0]
            else:
                add_text(p, x)

    def heading(self, text):
        el(self.sec, 'h2').text = text

    def items(self, texts):
        ul = el(self.sec, 'ul')
        for text in texts:
            el(ul, 'li').text = text

    def sources(self):
        vol = self.vol
        self.heading('Textgrundlage')
        for part in vol['parts']:
            hd = part['header']
            bf = hd.find(f'.//{TEI}biblFull')
            title = text_of(bf.find(f'.//{TEI}title[@type="volume"]'))
            pub = text_of(bf.find(f'.//{TEI}publisher'))
            place = text_of(bf.find(f'.//{TEI}pubPlace'))
            date = text_of(bf.find(f'.//{TEI}date'))
            extent = text_of(bf.find(f'.//{TEI}measure[@type="pages"]'))
            shelf = text_of(hd.find(f'.//{TEI}idno[@type="shelfmark"]'))
            urn = text_of(hd.find(f'.//{TEI}idno[@type="URN"]'))
            url = text_of(hd.find(f'.//{TEI}idno[@type="URLWeb"]'))
            ed = (
                ' Hrsg. von Friedrich Engels.'
                if bf.find(f'.//{TEI}editor') is not None or vol['index'] > 1
                else ''
            )
            self.para(
                'Karl Marx: Das Kapital. Kritik der politischen Oekonomie.'
                f' {title}.{ed} {place}: {pub} {date} (Erstausgabe; {extent}).'
                ' Exemplar der Staatsbibliothek zu Berlin – Preußischer'
                f' Kulturbesitz, Signatur {shelf}. Transkription: ',
                ('Deutsches Textarchiv', url),
                f' (URN: {urn}).',
            )
        self.para(
            'Das Deutsche Textarchiv (DTA) der Berlin-Brandenburgischen'
            ' Akademie der Wissenschaften hat den Text im'
            ' Double-Keying-Verfahren erfasst und in XML/TEI-P5 kodiert;'
            ' verwendet wurde die TEI-Fassung vom 28. Februar 2025. Lizenz: ',
            (
                (
                    'Creative Commons Namensnennung – Weitergabe unter gleichen'
                    ' Bedingungen 4.0 (CC BY-SA 4.0)'
                ),
                LICENSE_URL,
            ),
            '. Diese Ausgabe ist eine Bearbeitung davon und steht unter'
            ' derselben Lizenz.',
        )

    def corrections(self):
        vol = self.vol
        self.heading('Textkorrekturen')
        self.items(
            vol.get('corrections', [])
            + [
                'Vom DTA ausgewiesene Korrekturen (sic/corr) sind übernommen.',
                'Sachliche Fehler sind nicht berichtigt: Namen, Daten,'
                ' Seitenangaben und der Wortlaut von Zitaten stehen wie im'
                ' Druck' + vol.get('factual_note', '.') + ' Setzfehler in'
                ' Zitaten sind dagegen berichtigt.',
            ]
        )

    def structure(self):
        vol = self.vol
        structure = vol.get('structure', []) + vol.get(
            'structure_' + ('pdf' if self.pdf else 'epub'), []
        )
        if structure:
            self.heading('Weitere Eingriffe')
            self.items(structure)

    def typesetting(self):
        vol, pdf = self.vol, self.pdf
        self.heading('Satz und Erschließung')
        self.items(
            [
                'Sperrsatz, im Druck die einzige Form der Hervorhebung, ist als'
                ' Kursive wiedergegeben; in Überschriften entfällt er.'
                + vol.get('emphasis_note', ''),
                (
                    'Silbentrennungen am Zeilenende sind aufgelöst.'
                    ' Geviertstriche (—) sind, wie heute im deutschen Satz'
                    ' üblich, als Halbgeviertstriche (–) gesetzt,'
                    ' Auslassungspunkte aus gesperrten Punkten („. . . .“) als'
                    ' „…“; ein Punkt dicht am Wort bleibt als Satzpunkt stehen.'
                ),
                (
                    'Fußnoten behalten ihre Zählung.'
                    if pdf
                    else (
                        'Fußnoten behalten ihre Zählung und sind verlinkt; sie'
                        ' stehen, nach Kapiteln geordnet, in den „Anmerkungen“'
                        ' am Ende des Bandes.'
                    )
                )
                + ' Über Seitengrenzen fortgesetzte Fußnoten sind'
                ' zusammengeführt.' + vol.get('footnote_note', ''),
                (
                    'Die Seitenzahlen der Erstausgabe stehen am Rand, ein'
                    ' Strich im Text markiert den Seitenwechsel.'
                    + vol.get('pages_note_pdf', '')
                    + ' Das ursprüngliche Inhaltsverzeichnis ist erhalten und'
                    ' verweist auf die Seiten dieser Ausgabe.'
                    if pdf
                    else (
                        'Die Seitenzählung der Erstausgabe ist als Seitenliste'
                        ' enthalten.'
                    )
                    + vol.get('pages_note', '')
                    + ' Das ursprüngliche Inhaltsverzeichnis ist erhalten und'
                    ' verlinkt.'
                ),
                (
                    'Bogensignaturen sind weggelassen; die griechischen'
                    ' Buchstabenvarianten ϰ, ϱ, ϑ sind als κ, ρ, θ'
                    ' wiedergegeben.'
                ),
            ]
        )

    def gaps(self):
        parts = self.vol['parts']
        if any(
            p['formula_pages']
            or p['figure_page']
            or p['text_tables']
            or p.get('table_notes')
            for p in parts
        ):
            self.heading('Lücken der Vorlage, nach dem Faksimile ergänzt')
        for part in parts:
            if part['formula_pages']:
                self.formulas(part)
            if part['figure_page']:
                self.figure(part)
            if part.get('table_notes'):
                self.table_notes(part)
            if part['text_tables']:
                self.tables(part)

    def formulas(self, part):
        pre = part['prefix']
        pages = sorted(set(int(x) for x in part['formula_pages']))
        self.para(
            f'{part["empty_formulas"]} Formelfelder{part.get("part_label", "")}'
            ' sind in der DTA-Transkription leer geblieben (S.'
            f' {", ".join(pre + str(x) for x in pages)}). Sie sind hier nach dem'
            ' Faksimile des DTA nachgesetzt, einschließlich der Satzweise des'
            ' Drucks.'
            + part.get('formula_note', '')
            + ('' if self.pdf else part.get('formula_note_epub', ''))
        )

    def figure(self, part):
        self.para(
            'Die Strichgrafik der drei Arbeitstage'
            f' (S. {part["figure_page"]}) fehlt in der Transkription und ist'
            ' nach dem Faksimile nachgesetzt.'
        )

    def table_notes(self, part):
        pre = part['prefix']
        tn = sorted(
            part['table_notes'].items(),
            key=lambda kv: part['tables'].index(kv[0]),
        )

        def page(tid, v):
            return v[2] if len(v) > 2 else re.match('[0-9]+', tid)[0]

        where = '; '.join(
            f'S. {pre}{page(t, v)}: {v[0].rstrip(")")}' for t, v in tn
        )
        one = len(tn) == 1
        self.para(
            f'{"Eine Fußnote" if one else f"{len(tn)} Fußnoten"}'
            f'{part.get("part_label", "")},'
            f' deren {"Marke in einer" if one else "Marken in den"}'
            f' nicht transkribierten Tabelle{"" if one else "n"}'
            f' {"steht, fehlt" if one else "stehen, fehlen"} in der'
            f' DTA-Transkription ganz ({where}). Sie'
            f' {"ist" if one else "sind"} nach dem Faksimile ergänzt.'
        )

    def page_list(self, part):
        """The pages with transcribed tables, linked to the facsimile."""
        pages = {(page, facs) for page, facs, _ in part['text_tables']}
        p = el(self.sec, 'p', 'pagelist')
        for i, (page, facs) in enumerate(
            sorted(pages, key=lambda x: int(x[1]))
        ):
            if i:
                add_text(p, ', ')
            el(p, 'a', href=DTA_VIEW.format(part['dir'], facs)).text = (
                f'S.\u00a0{part["prefix"]}{page}'
            )

    def tables(self, part):
        pre, texts = part['prefix'], part['text_tables']
        self.para(
            f'{sum(c for _, _, c in texts)}'
            f' Tabellen{part.get("part_label", "")}, die das DTA nicht'
            ' transkribiert hat, sind nach dem Faksimile abgeschrieben'
            ' und neu gesetzt: mit waagerechten Linien allein und mit'
            ' waagerechten Spaltenköpfen, wo der Druck sie stürzt.'
            + part.get('text_table_note', '')
            + ' Seiten:'
        )
        self.page_list(part)
        fixed = [
            (
                c.getparent().getparent().get('_page'),
                c.get('_corr'),
                c.get('_sic'),
            )
            for c in part['root'].iter(TEI + 'cell')
            if c.get('_sic')
        ]
        if fixed:
            self.para(
                (
                    f'In diesen Tabellen sind {len(fixed)} Angaben berichtigt,'
                    ' die'
                    if len(fixed) > 1
                    else 'In diesen Tabellen ist eine Angabe berichtigt, die'
                )
                + ' der Rechengang oder die Schreibweise der Tabelle selbst'
                ' als Druckfehler ausweist: '
                + '; '.join(
                    f'S.\u00a0{pre}{page} „{corr}“ statt „{sic}“'
                    for page, corr, sic in fixed
                )
                + '. Andere Unstimmigkeiten der Tabellen bleiben wie'
                ' gedruckt.'
            )

    def signature(self):
        vol = self.vol
        editor, _, mail = vol.get('editor', ('', '', ''))
        version = build_version()
        self.para(
            ', '.join(
                filter(
                    None,
                    (
                        editor,
                        version and f'Version {version}',
                        german_date(build_time()),
                    ),
                )
            ),
            cls='sign',
        )
        if mail and not self.pdf:
            self.para(
                'Hinweise auf Fehler bitte an ',
                (mail, f'mailto:{mail}'),
                '.',
                cls='contact',
            )
