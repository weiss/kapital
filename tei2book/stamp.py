"""Version and date of the build."""

import datetime
import os


def build_time():
    epoch = os.environ.get('SOURCE_DATE_EPOCH')
    if epoch:
        return datetime.datetime.fromtimestamp(
            int(epoch), datetime.timezone.utc
        )
    return datetime.datetime.now(datetime.timezone.utc)


def build_version():
    return os.environ.get('KAPITAL_VERSION', '')


def german_date(t):
    month = (
        'Januar Februar März April Mai Juni Juli August September Oktober'
        ' November Dezember'
    ).split()[t.month - 1]
    return f'{t.day}. {month} {t.year}'
