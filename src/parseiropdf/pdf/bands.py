"""The separator lines of a page: the horizontal rules that set a header and a footer off from the page's body."""
from __future__ import annotations

from dataclasses import dataclass

from .document import Box, Page, Rule

# How far (mm) a separator line may lie from where the page layout puts it and still be that line (find_separator
# looks within twice this).
SEARCH_Y = 3.0
# Horizontal rules whose tops lie this close (mm), and whose spans overlap or
# leave a gap of at most this between them (mm), are one drawn line: a line a
# generator draws in pieces.
SAME_HEIGHT = 0.2
TOUCH = 0.2

@dataclass(frozen=True)
class PageLayout:
    """Where a page's header and footer separator lines are drawn, when not at the reader's defaults.

    `header_line_top`: mm from the page's top; `footer_line_bottom`: mm from the page's bottom. None keeps the
    default of that line."""
    header_line_top: float | None = None
    footer_line_bottom: float | None = None

    def expected(self, page: Page, key: str) -> float | None:
        """Where, in mm from the page's top, the layout puts the separator line `key` ("header_line" or
        "footer_line"); None if it gives no position."""
        if key == "header_line":
            return self.header_line_top
        if key == "footer_line" and self.footer_line_bottom is not None:
            return page.height - self.footer_line_bottom
        return None


def drawn_lines(rules) -> list[Rule]:
    """The horizontal lines the rules draw: rules at one height (their tops
    within SAME_HEIGHT of the first's) whose spans overlap or touch (a gap of
    at most TOUCH) are one line, its box their union and its width the
    longest piece's; a rule joined to none is itself."""
    rows: list[list[Rule]] = []
    for r in sorted(rules, key=lambda r: (r.box.top, r.box.x0)):
        if rows and abs(r.box.top - rows[-1][0].box.top) <= SAME_HEIGHT:
            rows[-1].append(r)
        else:
            rows.append([r])
    out: list[Rule] = []
    for row in rows:
        runs: list[list[Rule]] = []
        for r in sorted(row, key=lambda r: r.box.x0):
            if runs and r.box.x0 <= max(x.box.x1 for x in runs[-1]) + TOUCH:
                runs[-1].append(r)
            else:
                runs.append([r])
        for run in runs:
            if len(run) == 1:
                out.append(run[0])
                continue
            box = run[0].box
            for r in run[1:]:
                box = box.union(r.box)
            out.append(Rule(box, max(run, key=lambda r: r.box.width).width_pt))
    return out


def find_separator(page: Page, expected: float) -> Rule | None:
    """The separator line drawn near `expected` mm from the page's top: of
    the lines drawn wider than half the page (drawn_lines: a line drawn in
    pieces is one), the nearest to it within twice SEARCH_Y; None when there
    is none."""
    near = [r for r in drawn_lines(r for r in page.rules
                                   if abs(r.box.top - expected) <= SEARCH_Y * 2)
            if r.box.width > page.width / 2]
    return min(near, key=lambda r: abs(r.box.top - expected)) if near else None
