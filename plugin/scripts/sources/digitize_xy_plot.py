#!/usr/bin/env python
"""Digitize calibrated 2D XY plot data from an image.

This helper intentionally stays narrow: it extracts colored/thresholded points
or curves from a cropped 2D XY plot, maps pixels to calibrated axis values, and
writes a CSV plus an optional QA overlay.
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from digitize_common import (  # noqa: E402
    _extract_points,
    _point,
    _roi_mask,
    _scale_value,
    _series_mask,
    build_parser,
    load_config,
    read_image,
    require_cv2,
    write_outputs,
)


class AxisTransform:
    def __init__(self, axis: dict[str, Any]) -> None:
        self.x1p = _point(axis["x1_pixel"], "axis.x1_pixel")
        self.x2p = _point(axis["x2_pixel"], "axis.x2_pixel")
        self.y1p = _point(axis["y1_pixel"], "axis.y1_pixel")
        self.y2p = _point(axis["y2_pixel"], "axis.y2_pixel")
        self.x1v = float(axis["x1_value"])
        self.x2v = float(axis["x2_value"])
        self.y1v = float(axis["y1_value"])
        self.y2v = float(axis["y2_value"])
        self.x_scale = axis.get("x_scale", "linear")
        self.y_scale = axis.get("y_scale", "linear")

        self.xv = self.x2p - self.x1p
        self.yv = self.y2p - self.y1p
        if float(np.dot(self.xv, self.xv)) == 0 or float(np.dot(self.yv, self.yv)) == 0:
            raise ValueError("Axis calibration points must not be identical")

    def pixel_to_data(self, px: float, py: float) -> tuple[float, float]:
        p = np.array([px, py], dtype=np.float64)
        tx = float(np.dot(p - self.x1p, self.xv) / np.dot(self.xv, self.xv))
        ty = float(np.dot(p - self.y1p, self.yv) / np.dot(self.yv, self.yv))
        return (
            _scale_value(tx, self.x1v, self.x2v, self.x_scale),
            _scale_value(ty, self.y1v, self.y2v, self.y_scale),
        )


def _extract_curve(mask: np.ndarray, min_pixels_per_column: int) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    ys_by_x = np.where(mask > 0)
    if len(ys_by_x[0]) == 0:
        return points
    ys, xs = ys_by_x
    for x in np.unique(xs):
        y_values = ys[xs == x]
        if len(y_values) < min_pixels_per_column:
            continue
        points.append((float(x), float(np.median(y_values))))
    return points


def _draw_overlay(image: np.ndarray, rows: list[dict[str, Any]], out: Path) -> None:
    cv2 = require_cv2()
    overlay = image.copy()
    for row in rows:
        px = int(round(float(row["pixel_x"])))
        py = int(round(float(row["pixel_y"])))
        cv2.circle(overlay, (px, py), 3, (0, 255, 255), 1, lineType=cv2.LINE_AA)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), overlay)


def digitize(image_path: Path, config_path: Path) -> tuple[np.ndarray, list[dict[str, Any]], dict[str, Any]]:
    image = read_image(image_path)
    config = load_config(config_path)
    transform = AxisTransform(config["axis"])
    roi = _roi_mask(image.shape[:2], config.get("roi"))

    rows: list[dict[str, Any]] = []
    for series in config.get("series", []):
        name = str(series.get("name", "series"))
        mode = str(series.get("mode", "points"))
        mask = _series_mask(image, series, roi)
        if mode == "points":
            pixels = _extract_points(mask, float(series.get("min_area", 3)))
        elif mode == "curve":
            pixels = _extract_curve(mask, int(series.get("min_pixels_per_column", 1)))
        else:
            raise ValueError(f"Unsupported series mode: {mode!r}")

        stride = max(1, int(series.get("stride", 1)))
        for px, py in pixels[::stride]:
            x, y = transform.pixel_to_data(px, py)
            rows.append(
                {
                    "series": name,
                    "x": x,
                    "y": y,
                    "pixel_x": px,
                    "pixel_y": py,
                }
            )
    return image, rows, config


def main() -> int:
    args = build_parser("Digitize calibrated XY plot data from an image.").parse_args()
    image, rows, config = digitize(args.image, args.config)
    write_outputs(
        rows,
        ["series", "x", "y", "pixel_x", "pixel_y"],
        args.out,
        image_path=args.image,
        config=config,
        overlay_path=args.overlay,
        metadata_out=args.metadata_out,
        draw_overlay=lambda out: _draw_overlay(image, rows, out),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
