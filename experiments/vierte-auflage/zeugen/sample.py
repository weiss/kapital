"""Draw a random sample of automatic decisions for checking against the scan:
prints the readings and the decision, and writes sheets of scan crops in
the same order (sample-SEED-1.png, …) to the working directory.

    sample.py SEED [N]
"""

import json
import os
import random
import sys

from PIL import Image

import paths


def main(seed, n=60):
    pool = []
    for sec in paths.SECTIONS:
        if not os.path.exists(paths.result_json(sec)):
            continue
        with open(paths.result_json(sec), encoding='utf-8') as f:
            res = json.load(f)
        pool += [
            x
            for p in res
            for x in res[p]['recs']
            if x['auto']
            and x.get('take')
            and x['cls'] not in ('agree', 'heading_case')
            and max(len(x['x']), len(x['m'])) <= 60
        ]
    random.seed(seed)
    sel = random.sample(pool, min(n, len(pool)))
    crops = []
    for i, x in enumerate(sel):
        print(
            i,
            x['cls'],
            repr(x['t']),
            '| MEGA',
            repr(x['m']),
            '->',
            repr(x['take']),
        )
        x0, y0, x1, y1 = x['ubox']
        im = Image.open(
            os.path.join(paths.WORK, 'img', f"leaf_{x['leaf']:04d}.jpg")
        )
        im = im.convert('L')
        crops.append(
            im.crop(
                (max(0, x0 - 60), y0 - 22, min(im.size[0], x1 + 70), y1 + 14)
            )
        )
    for k in range(0, len(crops), 20):
        cs = crops[k : k + 20]
        sheet = Image.new(
            'L', (max(c.size[0] for c in cs), sum(c.size[1] for c in cs)), 255
        )
        y = 0
        for c in cs:
            sheet.paste(c, (0, y))
            y += c.size[1]
        sheet.save(os.path.join(paths.WORK, f'sample-{seed}-{k // 20 + 1}.png'))


if __name__ == '__main__':
    main(int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 60)
