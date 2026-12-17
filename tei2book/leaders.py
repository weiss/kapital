"""Lists whose lines lead with dots to an amount, set in columns as in the
print: label, number, note mark and unit ("Dienende Klasse . . . 1,208,648²²⁵
„"). A line without leaders whose content is set off to the right is a total
("Summa 29280636"). Where an amount is not a plain number ("3⅝ p. c."), the
values stand left-aligned in one column."""

import copy
import re

from lxml import etree

from .dom import TEI

LEAD = re.compile(r'[ \n]+(?:\.(?:\u202f\.)+|[‥…]|\.)[ \n]+')
DOTS = re.compile(r'\.(?:\u202f\.){2,}')
NUM = re.compile(r'\d[\d,.\u202f]*')


def slots(item):
    """The text slots of an item in order: (element, 'text'|'tail')."""
    yield item, 'text'
    for c in item:
        yield c, 'tail'


def last_leader(item):
    found = None
    for e, a in slots(item):
        for m in LEAD.finditer(getattr(e, a) or ''):
            found = e, a, m
    return found


def total(item):
    """The parts of a total, or None."""
    if (item.text or '').strip() or len(item) != 1:
        return None
    hi = item[0]
    if hi.get('rendition') != '#et' or len(hi) or (hi.tail or '').strip():
        return None
    m = re.fullmatch(r'\s*(\D+?) +(\d[\d\u202f]*)\s*', hi.text or '')
    return m and (m[1], m[2])


def cell(kind, text=None, nodes=()):
    # a cell counts as a block, so that language marks stay within it
    c = etree.Element(TEI + 'cell', type=kind)
    c.text = text
    for n in nodes:
        c.append(n)
    return c


def split(item):
    """Label nodes, value text and the nodes after it."""
    e, a, m = last_leader(item)
    s = getattr(e, a)
    setattr(e, a, s[: m.start()])
    kids = list(item)
    rest = kids[kids.index(e) + 1 :] if e is not item else kids
    for n in rest:
        item.remove(n)
    label = cell('term', item.text, list(item))
    item.text = None
    return label, s[m.end() :], rest


def number(value, rest):
    """Number cell, note nodes and unit cell, or None if the value is not a
    number followed by a unit."""
    m = NUM.match(value)
    if m:
        num, after = cell('amount', m[0]), value[m.end() :]
    elif not value.strip() and rest and rest[0].get('rendition') == '#u':
        if not NUM.fullmatch(''.join(rest[0].itertext())):
            return None
        after = rest[0].tail or ''
        rest[0].tail = None
        num, rest = cell('amount', nodes=[rest[0]]), rest[1:]
    else:
        return None
    notes = []
    while rest and rest[0].tag == TEI + 'note' and not after.strip():
        after = rest[0].tail or ''
        rest[0].tail = None
        notes.append(rest[0])
        rest = rest[1:]
    if after and not after[0].isspace() and after.strip():
        return None
    unit = cell('unit', after.strip() or None, rest)
    if re.search(r'\d', ''.join(unit.itertext())):
        return None
    return num, notes, unit


def mark(root):
    for lst in root.iter(TEI + 'list'):
        items = lst.findall(TEI + 'item')
        lines = [it for it in items if total(it) is None]
        if len(lines) < 2 or not all(last_leader(it) for it in lines):
            continue
        # two dots or an ellipsis lead only beside runs of dots, not in
        # formulas like "G – W … P"
        dotted = [it for it in lines if DOTS.search(''.join(it.itertext()))]
        if len(dotted) < 2:
            continue
        rows = []
        for it in items:
            if it in lines:
                lab, value, rest = split(it)
                rows.append((it, lab, value, rest))
        parsed = [
            number(v, [copy.deepcopy(n) for n in r]) for _, _, v, r in rows
        ]
        lst.set('type', 'leaders')
        if not all(parsed):
            lst.set('rend', 'text')
        for (it, lab, value, rest), p in zip(rows, parsed):
            it.append(lab)
            if p and lst.get('rend') != 'text':
                num, notes, unit = p
                it.append(num)
                it.append(cell('marks', nodes=notes))
                it.append(unit)
            else:
                it.append(cell('amount', value.strip(), rest))
        for it in items:
            t = total(it)
            if t:
                it.remove(it[0])
                it.set('type', 'total')
                it.append(cell('term', t[0]))
                it.append(cell('amount', t[1]))
