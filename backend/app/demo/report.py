"""The demo's PDF report: one small chart per factor, showing its weight after each cook.

Page 1: the charts and tomorrow's top 5 with default vs learned weights. Page 2: every cook in a
table (a PDF has no hover, so the table carries the per-cook details) and how to read it.

Small multiples rather than one chart with six lines, which would overlap. Every panel has the
same 0-to-max scale, so panels can be compared with each other. Drawn with matplotlib, a dev-only
dependency (requirements-dev.txt): the app itself never imports this module.
"""

import textwrap
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to files only; no window, works without a display

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from app.models import Feature  # noqa: E402

# Same wording as the Settings panel (client/src/locales/en/translation.json, settings.learned.feature).
FEATURE_NAMES = {
    Feature.PANTRY: "Using what you have",
    Feature.EXPIRING: "Using up food that expires soon",
    Feature.LIKES: "Matching your tastes",
    Feature.RATING: "Good ratings",
    Feature.MISSING: "Few things to buy",
    Feature.COST: "Low shopping cost",
}

# Shorter names for the table's narrow columns (the full ones head the charts on page 1).
TABLE_NAMES = {
    Feature.PANTRY: "What you\nhave",
    Feature.EXPIRING: "Expiring\nfood",
    Feature.LIKES: "Your\ntastes",
    Feature.RATING: "Good\nratings",
    Feature.MISSING: "Few things\nto buy",
    Feature.COST: "Low\ncost",
}

# Light chart palette: one series hue (each panel has a single line), text and chrome inks.
SERIES = "#257de0"
INK = "#191919"
INK_2 = "#666666"  # secondary: ticks, subtitles, the default line
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SURFACE = "#ffffff"

A4_LANDSCAPE = (11.69, 8.27)  # inches
# The table of cooks: row height (fraction of the page), and how many rows fit on the first table
# page (which also has the notes) and on each page after it.
ROW = 0.027
ROWS_FIRST, ROWS_MORE = 16, 26


@dataclass
class Round:
    cook: int  # 0 is the start, before any cook
    recipe: str | None
    expiring: list[str]  # what was about to expire that day
    weights: dict[str, float]


@dataclass
class Report:
    persona: str
    description: str
    email: str
    password: str
    defaults: dict[str, float]
    max_weight: float
    rounds: list[Round]
    tomorrow_expiring: list[str]
    top_default: list[str]
    top_learned: list[str]


def _pretty(slug: str) -> str:
    return slug.replace("_", " ")


def _change_word(diff: float) -> str:
    return "up" if diff >= 0.05 else "down" if diff <= -0.05 else "about the same"


def write_pdf(path: Path, report: Report) -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "text.color": INK,
        "axes.labelcolor": INK_2,
        "xtick.color": INK_2,
        "ytick.color": INK_2,
        "pdf.fonttype": 42,  # embed real fonts, so text stays selectable and searchable
    })
    metadata = {"Title": "PantryPal: learning from what you cook", "Author": "PantryPal demo"}
    rows = [
        ["start" if r.cook == 0 else str(r.cook), _pretty(r.recipe) if r.recipe else "–",
         ", ".join(map(_pretty, r.expiring)) or "–"] + [f"{r.weights[f]:.2f}" for f in report.defaults]
        for r in report.rounds
    ]
    chunks = [rows[:ROWS_FIRST]] + [rows[i:i + ROWS_MORE] for i in range(ROWS_FIRST, len(rows), ROWS_MORE)]
    pages = 1 + len(chunks)
    with PdfPages(path, metadata=metadata) as pdf:
        pdf.savefig(_charts_page(report, pages))
        for i, chunk in enumerate(chunks):
            pdf.savefig(_table_page(report, chunk, first=i == 0, page=i + 2, pages=pages))
    plt.close("all")


def _header(fig, title: str, subtitle: str) -> None:
    fig.text(0.04, 0.95, title, fontsize=18, fontweight="bold", va="top")
    fig.text(0.04, 0.905, textwrap.fill(subtitle, 150), fontsize=10, color=INK_2, va="top", linespacing=1.4)


def _footer(fig, page: int, pages: int) -> None:
    fig.text(0.04, 0.025, f"PantryPal · feature-weight learning demo · {date.today():%d %b %Y}",
             fontsize=8, color=INK_2)
    fig.text(0.96, 0.025, f"{page} / {pages}", fontsize=8, color=INK_2, ha="right")


def _panel(ax, name: str, weights: list[float], default: float, max_weight: float) -> None:
    """One factor: its weight after each cook, and a dashed line at its default."""
    n = len(weights) - 1
    end = weights[-1]
    xticks = sorted({0, round(n / 2), n})

    ax.set_ylim(0, max_weight)
    ax.set_xlim(0, max(n, 1))
    ax.set_yticks(range(0, int(max_weight) + 1))
    ax.set_xticks(xticks, ["start" if t == 0 else f"cook {t}" for t in xticks])
    ax.tick_params(length=0, labelsize=8)
    ax.grid(axis="y", color=GRID, linewidth=0.75)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)

    ax.axhline(default, color=INK_2, linewidth=1.1, linestyle=(0, (6, 4)), zorder=2)
    ax.plot(range(n + 1), weights, color=SERIES, linewidth=1.6, solid_joinstyle="round",
            solid_capstyle="round", zorder=3)
    ax.scatter([n], [end], s=34, color=SERIES, edgecolors=SURFACE, linewidths=1.5, zorder=4, clip_on=False)

    # The end value, and where the default is: under the value if they coincide (the dashed line
    # is hidden under the weight line), at the dashed line's end if there's room, else not at all
    # (the subtitle above the panel gives it).
    def note(text, y, dy, **style):
        ax.annotate(text, (n, y), xytext=(7, dy), textcoords="offset points", va="center",
                    annotation_clip=False, **style)

    note(f"{end:.2f}", end, 0, fontsize=9, fontweight="bold", color=INK)
    if abs(end - default) < 0.005:
        note("default", end, -11, fontsize=7.5, color=INK_2)
    elif abs(end - default) >= 0.3:
        note("default", default, 0, fontsize=7.5, color=INK_2)

    ax.set_title(name, loc="left", fontsize=10.5, fontweight="bold", pad=20)
    ax.text(0, 1.08, f"{default:.2f} → {end:.2f} ({_change_word(end - default)})",
            transform=ax.transAxes, fontsize=8.5, color=INK_2)


def _charts_page(report: Report, pages: int):
    fig = plt.figure(figsize=A4_LANDSCAPE, facecolor=SURFACE)
    last = report.rounds[-1]
    features = list(report.defaults)

    biggest = sorted(((f, last.weights[f] - report.defaults[f]) for f in features), key=lambda m: -abs(m[1]))
    moves = [f"{FEATURE_NAMES[Feature(f)].lower()} {_change_word(d)} {abs(d):.2f}"
             for f, d in biggest[:2] if abs(d) >= 0.05]
    _header(
        fig,
        "Learning from what you cook",
        f"Persona “{report.persona}”: a made-up user who {report.description}. They pressed "
        f"“I made this recipe” {len(report.rounds) - 1} times." + (f" Biggest changes: {', '.join(moves)}." if moves else ""),
    )

    grid = fig.add_gridspec(2, 3, left=0.06, right=0.93, top=0.78, bottom=0.36, hspace=0.75, wspace=0.42)
    for i, f in enumerate(features):
        _panel(fig.add_subplot(grid[i // 3, i % 3]), FEATURE_NAMES[Feature(f)],
               [r.weights[f] for r in report.rounds], report.defaults[f], report.max_weight)

    # Tomorrow's top 5: default weights next to learned ones.
    expiring = " and ".join(map(_pretty, report.tomorrow_expiring))
    fig.text(0.04, 0.27, f"Tomorrow's top 5, with {expiring} about to expire", fontsize=12, fontweight="bold")
    columns = [(0.04, "With the default weights", report.top_default, None),
               (0.40, "With the learned weights", report.top_learned, report.top_default)]
    for x, heading, ranking, before in columns:
        fig.text(x, 0.225, heading, fontsize=10, fontweight="bold")
        for i, slug in enumerate(ranking):
            y = 0.19 - i * 0.03
            label = fig.text(x, y, f"{i + 1}. {_pretty(slug)}", fontsize=10)
            if before is None:
                continue
            was = before.index(slug) if slug in before else None
            if was != i:
                fig.canvas.draw()  # measure the label, to put the note right after it
                box = label.get_window_extent().transformed(fig.transFigure.inverted())
                fig.text(box.x1 + 0.006, y, "(new)" if was is None else f"(was {was + 1})",
                         fontsize=8.5, color=INK_2)
    if report.top_default == report.top_learned:
        fig.text(0.74, 0.225, "Same top 5: the default\nweights already suit\nthis persona.",
                 fontsize=9.5, color=INK_2, va="top", linespacing=1.4)

    _footer(fig, 1, pages)
    return fig


def _table_page(report: Report, rows: list[list[str]], first: bool, page: int, pages: int):
    """A page of the cooks table. The first one starts with how to read the report."""
    fig = plt.figure(figsize=A4_LANDSCAPE, facecolor=SURFACE)
    if not first:
        _header(fig, "Every cook (continued)", "")
        _table(fig, 0.85, report, rows)
        _footer(fig, page, pages)
        return fig

    _header(fig, "Every cook", "The weight of each factor after each cook. “About to expire” is what was "
            "close to its date that day; the persona chose the recipe.")
    y = 0.85
    fig.text(0.04, y, "How to read this", fontsize=11, fontweight="bold", va="top")
    notes = [
        "Each factor's weight is how much it counts in the recommendation score. Everyone starts at the "
        "defaults (the dashed lines on page 1).",
        "After every “I made this recipe”, the cooked recipe is compared with the other recipes the user "
        "could have made (those their pantry covers at least half of). Each weight moves a little toward "
        "what made the cooked recipe different. Rating a cooked recipe 1 or 2 stars undoes that cook.",
        f"To see the same in the app, log in as {report.email} (password {report.password}): Settings → "
        "“What we've learned from your cooking”, and the Recommended tab.",
    ]
    y -= 0.04
    for text in notes:
        wrapped = textwrap.fill(text, 150, initial_indent="•  ", subsequent_indent="    ")
        fig.text(0.04, y, wrapped, fontsize=9.5, va="top", linespacing=1.4)
        y -= 0.026 * (wrapped.count("\n") + 1) + 0.01
    _table(fig, y - 0.03, report, rows)
    _footer(fig, page, pages)
    return fig


def _table(fig, top: float, report: Report, rows: list[list[str]]) -> None:
    """Column headings as text (they need two lines), a rule, then the rows. Numbers align right."""
    left, width, heading = 0.04, 0.92, 0.05
    features = list(report.defaults)
    labels = ["Cook", "Recipe", "About to expire"] + [TABLE_NAMES[Feature(f)] for f in features]
    widths = [0.06, 0.18, 0.2] + [0.56 / len(features)] * len(features)
    pad = 0.1  # matplotlib's cell padding, as a fraction of the cell's width

    x = left
    for col, (label, w) in enumerate(zip(labels, widths)):
        cell = w * width
        number = col >= 3
        fig.text(x + cell * (1 - pad) if number else x + cell * pad, top - heading + 0.008, label,
                 ha="right" if number else "left", va="bottom", fontsize=8.5, fontweight="bold", linespacing=1.15)
        x += cell
    fig.add_artist(Line2D([left, left + width], [top - heading] * 2, color=AXIS, linewidth=0.8,
                          transform=fig.transFigure))

    body = ROW * len(rows)
    ax = fig.add_axes((left, top - heading - body, width, body))
    ax.axis("off")
    table = ax.table(cellText=rows, colWidths=widths, bbox=(0, 0, 1, 1), cellLoc="left")
    table.auto_set_font_size(False)
    table.set_fontsize(8.5)
    for (_, col), cell in table.get_celld().items():
        cell.set_edgecolor(GRID)
        cell.visible_edges = "B"  # a hairline under each row only
        cell.get_text().set_horizontalalignment("right" if col >= 3 else "left")
        cell._loc = "right" if col >= 3 else "left"
