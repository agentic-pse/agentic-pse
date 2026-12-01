"""Render the purity comparison from the retained decision table."""

import csv
from pathlib import Path
import sys


def present(analysis):
    with (analysis / "results/decision.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))

    def y(wt_pct):
        return 236 - (float(wt_pct) - 48) * 16

    limit = y(rows[0]["minimum_benzene_wt_pct"])
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="310" viewBox="0 0 600 310" role="img" aria-labelledby="title desc">',
        '<title id="title">Benzene purity in the flash vapor</title>',
        '<desc id="desc">Vapor benzene mass percentages at the two candidate pressures, with the minimum specification shown as a dashed line.</desc>',
        '<rect width="600" height="310" fill="white"/>',
        '<g font-family="sans-serif" font-size="16" fill="#222">',
    ]
    for tick in (48, 52, 56, 60):
        level = y(tick)
        svg.extend([
            f'<path d="M82 {level} H570" stroke="#ddd"/>',
            f'<text x="70" y="{level + 5}" text-anchor="end">{tick}</text>',
        ])
    svg.extend([
        '<path d="M82 44 V236 H570" fill="none" stroke="#222"/>',
        f'<path d="M82 {limit} H570" stroke="#555" stroke-width="1.5" stroke-dasharray="6 4"/>',
        f'<text x="560" y="{limit - 8}" text-anchor="end">{rows[0]["minimum_benzene_wt_pct"]} wt% minimum</text>',
    ])
    for column, row in enumerate(rows):
        x = 218 + column * 218
        purity = float(row["vapor_benzene_wt_pct"])
        level = y(purity)
        svg.extend([
            f'<circle cx="{x}" cy="{level:.2f}" r="6" fill="#0072B2"/>',
            f'<text x="{x}" y="{level - 13:.2f}" text-anchor="middle">{purity:.1f}</text>',
            f'<text x="{x}" y="261" text-anchor="middle">{row["pressure_bar"]}</text>',
        ])
    svg.extend([
        '<text x="326" y="291" text-anchor="middle">Flash pressure (bar)</text>',
        '<text transform="translate(24 140) rotate(-90)" text-anchor="middle">Vapor benzene (wt%)</text>',
        '</g></svg>\n',
    ])
    figures = analysis / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    (figures / "vapor-purity.svg").write_text("\n".join(svg), encoding="utf-8")


if __name__ == "__main__":
    present(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1])
