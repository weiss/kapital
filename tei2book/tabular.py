"""The columns, heads and rows of a transcribed table as a LaTeX tabular."""

import re
from typing import NamedTuple

TOP_TYPES = 'lt'  # columns whose entries stand at the first line of a row


class Cell(NamedTuple):
    col: int
    span: int
    down: int
    lines: list
    grouped: bool  # a head over several columns, set off by a rule


def multicolumn(span, side, text):
    return rf'\multicolumn{{{span}}}{{{side}}}{{{text}}}'


class Tabular:
    """Head and body are lists of (cells, rule before the row)."""

    def __init__(self, types, head, body):
        self.types = types
        self.head = head
        self.body = body
        # With numbers alone before the only column of running text, the text
        # is aligned at its last line, otherwise at the first; the entries
        # after it are moved up or down to the line they belong to.
        self.text = types.index('t') if 't' in types else -1
        self.low = (
            self.text > 0
            and types.count('t') == 1
            and not set(types[: self.text]) & set(TOP_TYPES)
        )

    def spec(self):
        return ''.join(map(self.column, range(len(self.types))))

    def column(self, j):
        kind = self.types[j]
        if kind == 'u':
            return r'@{\hskip.3em}l'
        if self.types[j + 1 : j + 2] == ['u']:
            return 'r'
        if kind != 't':
            return {'n': 'c', 'm': 'l'}.get(kind, kind)
        longest = max(
            (
                len(re.sub(r'\\[a-zA-Z]+|[{}]', '', ' '.join(c.lines)))
                for row, _ in self.body
                for c in row
                if c.col == j and c.span == 1
            ),
            default=0,
        )
        return (
            '>{'
            + r'\global\tablines=1\relax' * (j == self.text)
            + r'\raggedright\hangindent=1em\arraybackslash}'
            + ('b' if self.low else 'p')
            + f'{{{min(longest * .46, 10):.1f}em}}'
            + r'<{\tabendtext}'
        )

    def rows(self):
        out = self.head_rows()
        if out:
            out.append(r'\midrule')
        return out + self.body_rows()

    def head_rows(self):
        """Each line of a head is a row of the tabular; heads stand at the
        foot of the rows they span."""
        head = [row for row, _ in self.head]
        height = [
            max([1] + [len(c.lines) for c in row if c.down == 1])
            for row in head
        ]
        for r, row in enumerate(head):
            for c in row:
                missing = len(c.lines) - sum(height[r : r + c.down])
                height[r] += max(0, missing)
        out = []
        for r, row in enumerate(head):
            for line in range(height[r]):
                cells, j = [], 0
                while j < len(self.types):
                    top, c = next(
                        (q, c)
                        for q in range(r, -1, -1)
                        for c in head[q]
                        if c.col <= j < c.col + c.span and q + c.down > r
                    )
                    above = sum(height[top : top + c.down]) - len(c.lines)
                    at = sum(height[top:r]) + line - above
                    kind = self.types[j]
                    cells.append(
                        multicolumn(
                            c.span,
                            kind if c.span == 1 and kind in 'lr' else 'c',
                            c.lines[at].strip() if at >= 0 else '',
                        )
                    )
                    j += c.span
                out.append(' & '.join(cells) + r' \\')
            out += [
                rf'\cmidrule(lr){{{c.col + 1}-{c.col + c.span}}}'
                for c in row
                if c.grouped
            ]
        return out

    def body_rows(self):
        out = []
        for i, (row, rule) in enumerate(self.body):
            if rule and i:
                out.append(r'\midrule')
            shift = self.text >= 0 and any(
                (c.col, c.span) == (self.text, 1) for c in row
            )
            cells, at = [], 0
            for c in row:
                cells += [''] * (c.col - at)
                at = c.col + c.span
                text = ' '.join(x.strip() for x in c.lines)
                if c.span > 1:
                    cells.append(multicolumn(c.span, 'c', text))
                    continue
                if shift and c.col > self.text and text:
                    top = self.types[c.col] in TOP_TYPES
                    if self.low and top:
                        text = rf'\tabraise{{{text}}}'
                    elif not self.low and not top:
                        text = rf'\tablow{{{text}}}'
                cells.append(text)
            out.append(' & '.join(cells) + r' \\')
        return out
