"""References to pages of the same volume. They are marked as <ref>, like the
page numbers of the transcribed contents, and link to the page; a range links
to its first page. Each passage of the XML text has the reference in braces
and must match exactly once.

References to another volume are not linked: each volume is a book of its own,
and Buch I is cited after later editions ("Kap. XXI, S. 588", "S. 216/206").
On p. I/429 of Bd. 3 Engels refers to an excerpt from Tooke "auf S. 581", a
page that the part does not have.
"""

import re


def _refs(*passages):
    return [
        (re.sub('[{}]', '', p), re.sub(r'\{(.*?)\}', r'<ref>\1</ref>', p))
        for p in passages
    ]


K1 = _refs(
    '<hi rendition="#g">Abschnitt von {p. 15}</hi>',
    '<hi rendition="#g">bis Ende {p. 34}<lb/>',
    'fahren mit {p. <hi rendition="#g">35</hi>}.</p>',
    '<hi rendition="#g">Fortzufahren {p. 35} im Text des Buchs</hi>',
)

K2 = _refs(
    '<p>{S. 1}. aus Ms. II. &#x2014; {S. 2&#x2014;13} Ms. VII. &#x2014;'
    ' {S. 13&#x2014;17}, Ms. VI. &#x2014;<lb/>\n'
    '{S. 17&#x2014;93}, Ms. V. &#x2014; {S. 94&#x2014;97} Note,',
    'funden. &#x2014; {S. 97} bis Schluss, Ms. IV;',
    '{S. 105&#x2014;107}, Stelle aus Ms. VIII; {S. 110} u. {117}, Noten',
    'Anfang, {S. 130&#x2014;140} ist Schluss',
    'Schluss des Abschnitts {S. 340} alles',
    'Kap. 18: ({S. 341&#x2014;349})',
    'I u. II ({S. 350&#x2014;383}) aus Ms. VIII. &#x2014;'
    ' III ({S. 383&#x2014;385})<lb/>',
    'Kap. 20: I ({S. 386&#x2014;389})',
    'II ({S. 389&#x2014;92})',
    'III, IV, V ({S. 393&#x2014;418})',
    'VI, VII, VIII, IX ({S. 418&#x2014;434})',
    'X, XI, XII ({S. 435&#x2014;480})',
    'XIII ({S. 480&#x2014;489})',
    'Kap. 21: ({S. 489&#x2014;526})',
    'explicite Formel {S. 50})',
    'von der oben ({S. 394}) ge-',
    'wie z. B. oben ({S. 400})<lb/>',
    'Theil 2. ({S. 463}). Sonst',
)

K31 = _refs(
    'Liverpooler Bankdirektors, {S. 398}.</p>',
    '{S. 436} angeführten Stelle',
)

K32 = _refs(
    'oben Kap. 30, {S. 31}.]',
    'die Tabelle III, {S. 226}.</p>',
    'Tabelle {S. 265} statt',
)
