#!/usr/bin/env python3
"""Copy a PDF written by LuaLaTeX as PDF/A-2b.

Besides the metadata and the output intent, this omits the CIDSet entries,
which LuaTeX writes incompletely, and makes the advance widths of embedded
TrueType fonts match the font dictionaries: luaotfload instantiates the
outlines of variable fonts but keeps the hmtx table of the default instance."""

import io
import subprocess
import sys
import warnings

import pikepdf
from fontTools.ttLib import TTFont

PRINT = 4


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


def fix_font(font_dict):
    descriptor = font_dict.FontDescriptor
    if '/CIDSet' in descriptor:
        del descriptor.CIDSet
    stream = descriptor.get('/FontFile2')
    if stream is None or '/W' not in font_dict:
        return
    font = TTFont(io.BytesIO(stream.read_bytes()), recalcTimestamp=False)
    upm = font['head'].unitsPerEm
    order = font.getGlyphOrder()
    hmtx = font['hmtx']
    changed = False
    for cid, w in widths(font_dict.W).items():
        if cid < len(order):
            name = order[cid]
            advance = round(w * upm / 1000)
            if hmtx[name][0] != advance:
                hmtx[name] = (advance, hmtx[name][1])
                changed = True
    if changed:
        out = io.BytesIO()
        font.save(out)
        stream.write(out.getvalue())


def add_output_intent(pdf):
    path = subprocess.run(
        ['kpsewhich', 'sRGB.icc'], capture_output=True, text=True, check=True
    ).stdout.strip()
    with open(path, 'rb') as f:
        profile = pdf.make_stream(f.read(), N=3)
    pdf.Root.OutputIntents = pikepdf.Array(
        [
            pikepdf.Dictionary(
                Type=pikepdf.Name.OutputIntent,
                S=pikepdf.Name.GTS_PDFA1,
                OutputConditionIdentifier='sRGB IEC61966-2.1',
                Info='sRGB IEC61966-2.1',
                DestOutputProfile=profile,
            )
        ]
    )


def main():
    src, dst = sys.argv[1:]
    with pikepdf.open(src) as pdf:
        for obj in pdf.objects:
            if not isinstance(obj, pikepdf.Dictionary):
                continue
            if obj.get('/Subtype') == '/CIDFontType2':
                fix_font(obj)
        for page in pdf.pages:
            for annot in page.get('/Annots', []):
                annot.F = PRINT
        add_output_intent(pdf)
        with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                meta.load_from_docinfo(pdf.docinfo)
            meta['pdfaid:part'] = '2'
            meta['pdfaid:conformance'] = 'B'
        pdf.save(dst, deterministic_id=True)


if __name__ == '__main__':
    main()
