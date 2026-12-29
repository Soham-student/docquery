"""Draws the README's charts. Run it after changing a number: python docs/charts/make.py

The numbers come from `python -m eval.run_retrieval` and the experiments listed in the README.
"""

import math
from pathlib import Path

HERE = Path(__file__).parent
INK, MUTED, GRID = "#17302f", "#4a625f", "#dde5e3"
USED, OTHER, WORSE = "#008672", "#a9bab7", "#c2571a"
FONT = "font-family=\"system-ui,-apple-system,'Segoe UI',sans-serif\""


def text(x, y, words, size=14, fill=INK, weight=400, anchor="start"):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
        f'font-weight="{weight}" text-anchor="{anchor}" stroke="#fff" stroke-width="4" '
        f'paint-order="stroke">{words}</text>'
    )


def line(x1, y1, x2, y2, colour=GRID):
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{colour}"/>'


def bar(x, y, width, colour, height=20):
    """Rounded at the data end, square on the baseline. A negative width grows to the left."""
    r, side = min(4, abs(width)), 1 if width >= 0 else -1
    flat, sweep = width - side * r, 1 if width >= 0 else 0
    return (
        f'<path fill="{colour}" d="M{x:.1f} {y}h{flat:.1f}a{r} {r} 0 0 {sweep} {side * r} {r}'
        f'v{height - 2 * r}a{r} {r} 0 0 {sweep} {-side * r} {r}h{-flat:.1f}z"/>'
    )


def save(name, height, title, subtitle, description, marks):
    head = [text(28, 40, title, 20, weight=700), text(28, 64, subtitle, 14, MUTED)]
    (HERE / name).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 {height}" role="img" {FONT}>'
        f"<title>{title}</title><desc>{description}</desc>"
        f'<rect width="860" height="{height}" rx="8" fill="#ffffff"/>'
        + "\n".join(head + marks)
        + "</svg>\n",
        "utf-8",
        newline="\n",
    )


# name, found of 62, seconds, exact found of 21, reworded found of 41
METHODS = [
    ("Meaning only", 43, 0.04, 19, 24),
    ("Meaning + keywords", 40, 0.08, 21, 19),
    ("+ MiniLM reranking", 50, 1.55, 21, 29),
    ("+ ColBERT reranking (used)", 48, 0.25, 21, 27),
]


def tradeoff():
    left, right, top, bottom = 70, 820, 96, 370
    x = lambda s: left + (math.log10(s) - math.log10(0.02)) / 2.2 * (right - left)
    y = lambda n: bottom - (n - 35) / 20 * (bottom - top)
    marks = []
    for n in (35, 40, 45, 50, 55):
        marks += [
            line(left, y(n), right, y(n)),
            text(left - 12, y(n) + 5, n, 13, MUTED, anchor="end"),
        ]
    for s in (0.03, 0.1, 0.3, 1, 3):
        marks.append(text(x(s), bottom + 24, f"{s} s", 13, MUTED, anchor="middle"))
    marks.append(
        text(
            right,
            bottom + 48,
            "Time per search (each step is about 3 times longer)",
            13,
            MUTED,
            anchor="end",
        )
    )
    for name, found, seconds, *_ in METHODS:
        used = "used" in name
        marks += [
            (
                f'<circle cx="{x(seconds):.1f}" cy="{y(found):.1f}" r="{9 if used else 7}" '
                f'fill="{USED if used else OTHER}" stroke="#fff" stroke-width="2"/>'
            ),
            text(
                x(seconds),
                y(found) - 34,
                name,
                14,
                weight=700 if used else 400,
                anchor="middle",
            ),
            text(
                x(seconds),
                y(found) - 17,
                f"{found} found, {seconds} s",
                13,
                MUTED,
                anchor="middle",
            ),
        ]
    save(
        "tradeoff.svg", 440, "ColBERT keeps nearly all the accuracy, about six times faster",
        "Questions whose supporting passage was found, out of 62. The scale starts at 35.",
        "; ".join(f"{m[0]}: {m[1]} of 62 in {m[2]} seconds" for m in METHODS), marks,
    )  # fmt: skip


def question_types():
    marks = []
    for panel, (title, total, column) in enumerate(
        [("Exact codes and names, of 21", 21, 3), ("Reworded questions, of 41", 41, 4)]
    ):
        left = 238 + panel * 312
        marks.append(text(left, 104, title, 14, weight=700))
        for row, method in enumerate(METHODS):
            y, used = 122 + row * 40, "used" in method[0]
            width = method[column] / total * 250
            marks.append(bar(left, y, width, USED if used else OTHER))
            marks.append(
                text(
                    left + width + 8,
                    y + 15,
                    method[column],
                    14,
                    weight=700 if used else 400,
                )
            )
            if panel == 0:
                marks.append(
                    text(
                        left - 14,
                        y + 15,
                        method[0],
                        14,
                        weight=700 if used else 400,
                        anchor="end",
                    )
                )
        marks.append(line(left, 114, left, 270, MUTED))
    save(
        "question-types.svg", 296, "Keywords find exact codes. Reranking helps with reworded questions.",
        "Questions whose supporting passage was found. A full-length bar would be every question.",
        "; ".join(f"{m[0]}: {m[3]} of 21 exact, {m[4]} of 41 reworded" for m in METHODS), marks,
    )  # fmt: skip


# Change against the 47 of 62 found by the MiniLM setup, counting the top 5 passages
IDEAS = [
    ("Add titles and rerank 40", 2),
    ("Rerank 40 candidates, not 20", -1),
    ("Another search model (arctic-embed-s)", -1),
    ("Add the document title to passages", -4),
    ("Blend reranker and search order", -6),
    ("Another reranker (jina-turbo)", -8),
]


def ideas():
    zero, step = 690, 38
    marks = []
    for row, (name, change) in enumerate(IDEAS):
        y = 92 + row * 36
        marks.append(text(28, y + 15, name, 14))
        marks.append(bar(zero, y, change * step, USED if change > 0 else WORSE))
        marks.append(
            text(zero + change * step + (8 if change > 0 else -8), y + 15,
                 f"{'+' if change > 0 else '−'}{abs(change)}", 14, anchor="start" if change > 0 else "end")
        )  # fmt: skip
    marks.append(line(zero, 84, zero, 306, MUTED))
    marks.append(
        text(
            28,
            336,
            "The +2 gained nothing on the new questions and doubled the reranking time, so it was left out.",
            13,
            MUTED,
        )
    )
    save(
        "ideas.svg", 360, "Six ideas I tested and left out",
        "Change in questions whose passage was in the top 5, out of 62. Baseline: 47 with MiniLM.",
        "; ".join(f"{name}: {change:+d}" for name, change in IDEAS), marks,
    )  # fmt: skip


tradeoff()
question_types()
ideas()
