"""DTA transcription errors in letter-spaced text (Sperrsatz), spot-checked
against the facsimile.

Word spaces are hard to see in spaced type: words run together or fall apart,
and the emphasis often starts one letter early ("Wert<hi>hgrösse" for
"Werth<hi>grösse"). Entries are raw_fixes.

Digits and the signs = and + are mostly not spaced; digits() extends the
emphasis over them where they stand between spaced words, give the quantity of
a spaced commodity ("20 Ellen Leinwand", "x Waare A") or close a spaced title
within quotation marks ("Lond. 1821"). roman() extends it over Roman numerals
after a spaced word ("Tabelle II", "Jakob I."), which are mostly not spaced
either. initials() does the same for initials before a spaced name, where
spacing cannot be seen ("F. Engels").
"""

import re

H = '<hi rendition="#g">'
_SP = r'(?:\s|<lb/>)*'
_TOK = r'(?:[=+]|\d+[½¼¾⅓⅔]?\.?(?: ?%)?)'
_GAP = re.compile(rf'</hi>(\.?{_SP}(?:{_TOK}{_SP})+){re.escape(H)}')
_LEAD = re.compile(
    rf'(?<![\w.,;])(\d+) {re.escape(H)}(?=Ellen|Rock|Röcke|Pfd\.|Unzen)'
)
_SYM = re.compile(rf'(?<![\w.])([a-z]) {re.escape(H)}(\w+)</hi> ([A-Z])(?!\w)')
_TAIL = re.compile(rf'</hi>(\.?{_SP}\d+[½¼¾⅓⅔]?\.?)(?=&#x201C;)')
_TAILS = ('lbs. Garn, werth</hi> 30 sh.', 'Vertheurung von</hi> 20 %')


def _spaced(t, i):
    # the element closed at i is a spaced one without nested markup
    j = max(t.rfind('<hi ', 0, i), t.rfind('</hi>', 0, i))
    return t.startswith(H, j)


def digits(s):
    for t in _TAILS:
        s = s.replace(t, t.replace('</hi>', '') + '</hi>')
    s = _LEAD.sub(lambda m: H + m.group(1) + ' ', s)
    s = _SYM.sub(lambda m: f'{H}{m[1]} {m[2]} {m[3]}</hi>', s)
    for rx, end in ((_GAP, ''), (_TAIL, '</hi>')):
        s = rx.sub(
            lambda m: m[1] + end if _spaced(m.string, m.start()) else m[0], s
        )
    return s


_INITIALS = re.compile(
    r'(?<![\w.;])(?<!z\. )(?![IVX]\. ?(?![A-Z]\.))((?:[A-Z]\. ?){1,3})'
    rf'(<lb/>\n)?{re.escape(H)}(?=[A-Z](?!ep|ond))'
)
_NOT_NAME = re.compile(r'(?:<head>|&#x2014;|\b(?:des|der|die|das))\s*$')


def initials(s):
    return _INITIALS.sub(
        lambda m: (
            m[0]
            if _NOT_NAME.search(m.string[max(0, m.start() - 12) : m.start()])
            else H + m[1] + (m[2] or '')
        ),
        s,
    )


_ROMAN = re.compile(rf'</hi>({_SP}(?:I{{1,3}}|IV|VI{{0,3}}|IX|X)\b)')


def roman(s):
    return _ROMAN.sub(
        lambda m: m[1] + '</hi>' if _spaced(m.string, m.start()) else m[0], s
    )


def extend(s):
    return initials(roman(digits(s)))


def shift(pairs):
    """Move the start (a|b) or end (a/b) of an emphasis one letter right."""
    fixes = []
    for p, n in pairs:
        if '|' in p:
            a, b = p.split('|')
            fixes.append((a + H + b, a + b + H, n))
        else:
            a, b = p.split('/')
            fixes.append((a + '</hi>' + b, a + b + '</hi>', n))
    return fixes


K1 = [
    ('y Roc<hi rendition="#g">kwerth', 'y Rock <hi rendition="#g">werth'),
    ('Principes del&#x2019;Econ', 'Principes de l&#x2019;Econ'),
    ('fondamentaux del&#x2019;', 'fondamentaux de l&#x2019;'),
    ('quin&#x2019;a', 'qui n&#x2019;a'),
    ('Discours dela M', 'Discours de la M'),
    ('Sis<lb/>\nmondi', 'Sis-<lb/>\nmondi'),
    ('ganzent-<lb/>\ngegengesetzten', 'ganz ent-<lb/>\ngegengesetzten'),
    ('desrelativen', 'des relativen'),
    ('Gleichesbezieht', 'Gleiches bezieht'),
    ('bevorsie', 'bevor sie'),
    ('Geldist', 'Geld ist'),
    ('nurideelle', 'nur ideelle'),
    ('zweipolarisch', 'zwei polarisch'),
    ('forrais-<lb/>\ning', 'for rais-<lb/>\ning'),
    ('eachother', 'each other'),
    ('realisirtihren', 'realisirt ihren'),
    ('Werthpro-<lb/>\nduktseiner', 'Werthpro-<lb/>\ndukt seiner'),
    ('Verlänge-<lb/>\nrungdes', 'Verlänge-<lb/>\nrung des'),
    ('nurgrau-<lb/>\nsam', 'nur grau-<lb/>\nsam'),
    ('Wochearbeitet', 'Woche arbeitet'),
    ('Worksedit', 'Works edit'),
    ('therich', 'the rich'),
    ('Ab-<lb/>\nnahmein', 'Ab-<lb/>\nnahme in'),
    ('deMandeville', 'de Mandeville'),
    ('Arbeitselbst', 'Arbeit selbst'),
    ('Arbeitist', 'Arbeit ist'),
    ('dasabsolute', 'das absolute'),
    ('beschränktist', 'beschränkt ist'),
    ('drücktsich', 'drückt sich'),
    ('relativeSurpluspopulation', 'relative Surpluspopulation'),
    ('Erist', 'Er ist'),
    ('Anzahlarbei-<lb/>\ntender', 'Anzahl arbei-<lb/>\ntender'),
    ('Ueber-<lb/>\ngangaus', 'Ueber-<lb/>\ngang aus'),
    ('derur-<lb/>\nsprünglichen', 'der ur-<lb/>\nsprünglichen'),
    ('aufeigne', 'auf eigne'),
    ('dasser', 'dass er'),
    ('surleurs', 'sur leurs'),
    ('queleurs', 'que leurs'),
    ('welcheihren', 'welche ihren'),
    ('ihrverschiedenartigen', 'ihr verschiedenartigen'),
    ('aufsie', 'auf sie'),
    ('nichtihre', 'nicht ihre'),
    ('Naturalhautzum', 'Naturalhaut zum'),
    ('nichtschwer', 'nicht schwer'),
    ('zuihm', 'zu ihm'),
    ('ohnesolche', 'ohne solche'),
    ('Prozessesist', 'Prozesses ist'),
    ('woes', 'wo es'),
    ('talitself', 'tal itself'),
    ('all gemeines', 'allgemeines'),
    ('Formverschieden heit', 'Formverschiedenheit'),
    ('Beschäftigungs mittel', 'Beschäftigungsmittel'),
    ('Arbeiterbevöl kerung', 'Arbeiterbevölkerung'),
    ('abso lut', 'absolut'),
    ('Protektions system', 'Protektionssystem'),
    ('Arbeitsbeding ungen', 'Arbeitsbedingungen'),
    ('Unzertrennlich keit', 'Unzertrennlichkeit'),
    ('Arbeits ' + H + 'quantum', 'Arbeits' + H + 'quantum'),
    (H + 'Form</hi> entwicklung', H + 'Form</hi>entwicklung'),
    (H + 'Werth</hi> bestimmun-', H + 'Werth</hi>bestimmun-'),
    ('Kapital ' + H + 'besitzer', 'Kapital' + H + 'besitzer'),
    ('Arbeiterg ' + H + 'ruppe', 'Arbeiter' + H + 'gruppe'),
    ('die Be ' + H + 'wegung', 'die ' + H + 'Bewegung'),
    ('den Waaren ' + H + 'körper', 'den Waaren' + H + 'körper'),
    ('den Waaren ' + H + 'werthen', 'den Waaren' + H + 'werthen'),
    ('Baumwoll ' + H + 'preis', 'Baumwoll' + H + 'preis'),
    (H + 'Mehrwerths masse', H + 'Mehrwerthsmasse'),
    ('wicklungs ' + H + 'epoche', 'wicklungs' + H + 'epoche'),
    ('Arbeits nach frage', 'Arbeitsnachfrage'),
    ('Waaren besitzern', 'Waarenbesitzern'),
    ('der Waaren welt', 'der Waarenwelt'),
    ('Zucker ' + H + 'preis', 'Zucker' + H + 'preis'),
] + shift(
    [
        ('Wert|h', 8),
        ('Leinwan|d', 5),
        ('Waare|n', 17),
        ('Arbeit|s', 1),
        ('Gel|d', 5),
        ('Zei|t', 1),
        ('Wohnung|s', 1),
        ('Roc|k', 2),
        ('Waare/n', 1),
        ('Wert/h', 1),
        ('Pächte/r', 1),
    ]
)

K2 = [
    ('fun giren', 'fungiren'),
] + shift(
    [('Arbeit|s', 1), ('Umschlag|s', 5), ('Produktion|s', 1), ('Wert/h', 1)]
)

K31 = [] + shift(
    [
        ('Wert|h', 1),
        ('Gel|d', 1),
        ('Produktion|s', 1),
        ('Mehrwerth|s', 1),
        ('Profi|t', 4),
        ('Kapita|l', 1),
    ]
)

K32 = [
    ('erzeu</hi>gt', 'erzeugt</hi>'),
] + shift([('Fruchtbarkeit|s', 1)])
