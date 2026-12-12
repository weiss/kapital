#!/usr/bin/env python3
"""Copy a PDF, making the advance widths in its embedded TrueType fonts match
the widths of the font dictionaries.

luaotfload instantiates the outlines of variable fonts but leaves their hmtx
table at the default instance, which PDF/A (6.2.11.5) does not allow."""

import io
import sys

import pikepdf
from fontTools.ttLib import TTFont


def widths(array):
    result, i = {}, 0
    while i < len(array):
        first, rest = int(array[i]), array[i + 1]
        if isinstance(rest, pikepdf.Array):
            for k, w in enumerate(rest):
                result[first + k] = float(w)
            i += 2
        else:
            for cid in range(first, int(rest) + 1):
                result[cid] = float(array[i + 2])
            i += 3
    return result


def fix(font_dict):
    stream = font_dict.FontDescriptor.get('/FontFile2')
    if stream is None or '/W' not in font_dict:
        return 0
    font = TTFont(io.BytesIO(stream.read_bytes()))
    upm = font['head'].unitsPerEm
    order = font.getGlyphOrder()
    hmtx = font['hmtx']
    changed = 0
    for cid, w in widths(font_dict.W).items():
        if cid < len(order):
            name = order[cid]
            advance = round(w * upm / 1000)
            if hmtx[name][0] != advance:
                hmtx[name] = (advance, hmtx[name][1])
                changed += 1
    if changed:
        out = io.BytesIO()
        font.save(out)
        stream.write(out.getvalue())
    return changed


def main():
    src, dst = sys.argv[1:]
    with pikepdf.open(src) as pdf:
        for obj in pdf.objects:
            if (
                isinstance(obj, pikepdf.Dictionary)
                and obj.get('/Subtype') == '/CIDFontType2'
            ):
                fix(obj)
        pdf.save(dst, deterministic_id=True)


if __name__ == '__main__':
    main()
