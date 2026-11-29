"""A reading of the MEGA pages of its own: Tesseract without dictionary on
the page images, independent of the dictionary OCR of the PDF's text layer.

    mega_ocr.py SECTION…
"""

import csv
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pymupdf

import paths


def tsv_path(p):
    return os.path.join(paths.MEGA_DIR, 'tess', f'p{p:04d}.tsv')


def ocr_pages(pages):
    for d in ('img', 'tess'):
        os.makedirs(os.path.join(paths.MEGA_DIR, d), exist_ok=True)
    doc = pymupdf.open(paths.MEGA_PDF)

    def one(p):
        if os.path.exists(tsv_path(p)):
            return
        img = os.path.join(paths.MEGA_DIR, 'img', f'p{p:04d}.png')
        doc[p - 1].get_pixmap(dpi=300, colorspace=pymupdf.csGRAY).save(img)
        subprocess.run(
            ['tesseract', img, tsv_path(p)[:-4], '-l', 'deu', '--oem', '1']
            + ['--psm', '4', '-c', 'load_system_dawg=0']
            + ['-c', 'load_freq_dawg=0', 'tsv'],
            capture_output=True,
        )

    with ThreadPoolExecutor(os.cpu_count() or 2) as ex:
        list(ex.map(one, pages))


def text(pages):
    """The words in reading order, without running heads, page numbers,
    margin line numbers and the page breaks of 1890."""
    out = []
    for p in pages:
        if not os.path.exists(tsv_path(p)):
            continue
        with open(tsv_path(p), encoding='utf-8') as f:
            rows = [
                r
                for r in csv.DictReader(
                    f, delimiter='\t', quoting=csv.QUOTE_NONE
                )
                if r['level'] == '5' and (r['text'] or '').strip()
            ]
        for r in rows:
            x, y = int(r['left']), int(r['top'])
            t = r['text'].strip()
            if y < 290 or y > 2650 and re.fullmatch(r'\d+', t):
                continue
            if re.fullmatch(r'\d{1,2}', t) and (x < 270 or x > 1690):
                continue
            out.append(t)
    s = ' '.join(out)
    s = re.sub(r'(\w)- (?=[a-zäöüß])', r'\1', s)
    return re.sub(r'[|\\]*[|\\]([0-9]{1,3}|[IVXL]{1,7})[|\\]', ' ', s)


if __name__ == '__main__':
    for sec in sys.argv[1:]:
        a, b = paths.SECTIONS[sec]['mega']
        ocr_pages(range(a, b + 1))
