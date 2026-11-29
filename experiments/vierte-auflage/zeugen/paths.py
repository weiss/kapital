"""Locations of inputs and the sample sections."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(PILOT))
WORK = os.environ.setdefault('K4WORK', os.path.join(PILOT, 'work'))
MEGA_PDF = os.environ.get(
    'K4MEGA', os.path.join(WORK, 'mega', 'kapital-1-4.pdf')
)
MEGA_DIR = os.path.join(WORK, 'mega')
EPUB_1867 = os.path.join(REPO, 'build', 'erstausgaben', 'kapital-1.epub')
TABLES_1867 = os.path.join(REPO, 'editions', 'erstausgaben', 'tables', 'k1')

sys.path.insert(0, PILOT)

# leaves of the 1890 scan, pages of the MEGA PDF, the original page breaks
# that start and end the section in the MEGA text, and the tables of the
# first edition that recur in it (with the leaves and MEGA pages they stand
# on)
SECTIONS = {
    'front': {
        'leaves': (9, 31),
        'mega': (47, 69),
        'start': 'V',
        'stop': 'XXVIII',
        'tables': [],
    },
    'k1': {
        'leaves': (37, 86),
        'mega': (77, 122),
        'start': None,
        'stop': '51',
        'tables': [],
    },
    'k8': {
        'leaves': (228, 302),
        'mega': (247, 313),
        'start': '192',
        'stop': '267',
        'tables': [('208', {238, 239}, (256, 257)), ('271', {293}, (305, 306))],
    },
}


def pages_pickle(sec):
    return os.path.join(WORK, f'pages-{sec}.pkl')


def result_json(sec):
    return os.path.join(WORK, f'result-{sec}.json')
