"""Layout reconstruction: positioned words → visual lines → cells (column groups)."""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field


@dataclass(slots=True)
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    conf: float = 1.0

    @property
    def height(self) -> float:
        return max(self.y1 - self.y0, 0.1)

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass(slots=True)
class Cell:
    words: list[Word]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words).strip()

    @property
    def x0(self) -> float:
        return min(w.x0 for w in self.words)

    @property
    def x1(self) -> float:
        return max(w.x1 for w in self.words)

    @property
    def y0(self) -> float:
        return min(w.y0 for w in self.words)

    @property
    def y1(self) -> float:
        return max(w.y1 for w in self.words)

    @property
    def conf(self) -> float:
        return min(w.conf for w in self.words) if self.words else 0.0

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass(slots=True)
class Line:
    words: list[Word]
    index: int = 0
    cells: list[Cell] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words).strip()

    @property
    def x0(self) -> float:
        return min(w.x0 for w in self.words)

    @property
    def x1(self) -> float:
        return max(w.x1 for w in self.words)

    @property
    def y0(self) -> float:
        return min(w.y0 for w in self.words)

    @property
    def y1(self) -> float:
        return max(w.y1 for w in self.words)


def group_lines(words: list[Word]) -> list[Line]:
    """Cluster words into visual lines by vertical overlap."""
    words = [w for w in words if w.text.strip()]
    if not words:
        return []
    words.sort(key=lambda w: (w.cy, w.x0))
    lines: list[list[Word]] = []
    for w in words:
        placed = False
        for line in reversed(lines[-3:]):
            ref_y0 = statistics.median(x.y0 for x in line)
            ref_y1 = statistics.median(x.y1 for x in line)
            overlap = min(ref_y1, w.y1) - max(ref_y0, w.y0)
            if overlap > 0.5 * min(ref_y1 - ref_y0, w.height):
                line.append(w)
                placed = True
                break
        if not placed:
            lines.append([w])
    out: list[Line] = []
    for i, ws in enumerate(sorted(lines, key=lambda ln: statistics.median(x.cy for x in ln))):
        ws.sort(key=lambda w: w.x0)
        out.append(Line(words=ws, index=i))
    return out


def median_char_width(words: list[Word]) -> float:
    widths = [(w.x1 - w.x0) / max(len(w.text), 1) for w in words if w.text]
    return statistics.median(widths) if widths else 5.0


def split_cells(line: Line, char_width: float, gap_factor: float = 2.0) -> list[Cell]:
    threshold = max(gap_factor * char_width, 4.0)
    cells: list[Cell] = []
    current: list[Word] = []
    for w in line.words:
        if current and (w.x0 - current[-1].x1) > threshold:
            cells.append(Cell(current))
            current = []
        current.append(w)
    if current:
        cells.append(Cell(current))
    line.cells = cells
    return cells


def build_lines(words: list[Word]) -> list[Line]:
    lines = group_lines(words)
    cw = median_char_width(words)
    for line in lines:
        split_cells(line, cw)
    return lines
