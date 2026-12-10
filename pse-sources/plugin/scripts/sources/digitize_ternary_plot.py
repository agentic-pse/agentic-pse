#!/usr/bin/env python
"""Digitize calibrated ternary plot data from an image.

The script maps extracted pixels to ternary composition values using a
three-vertex barycentric calibration. It is intentionally conservative:
calibration and QA overlay review are still required before trusting output.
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
    _series_mask,
    build_parser,
    load_config,
    read_image,
    require_cv2,
    write_outputs,
)


class TernaryTransform:
    def __init__(self, config: dict[str, Any]) -> None:
        self.a_name = str(config.get("a_name", "A"))
        self.b_name = str(config.get("b_name", "B"))
        self.c_name = str(config.get("c_name", "C"))
        self.total = float(config.get("total", 100.0))
        self.a = _point(config["a_pixel"], "ternary.a_pixel")
        self.b = _point(config["b_pixel"], "ternary.b_pixel")
        self.c = _point(config["c_pixel"], "ternary.c_pixel")

        matrix = np.array(
            [
                [self.a[0], self.b[0], self.c[0]],
                [self.a[1], self.b[1], self.c[1]],
                [1.0, 1.0, 1.0],
            ],
            dtype=np.float64,
        )
        det = float(np.linalg.det(matrix))
        if abs(det) < 1e-9:
            raise ValueError("Ternary calibration vertices must form a non-degenerate triangle")
        self._inverse = np.linalg.inv(matrix)

    def pixel_to_components(self, px: float, py: float) -> tuple[float, float, float]:
        weights = self._inverse @ np.array([float(px), float(py), 1.0], dtype=np.float64)
        return tuple(float(v * self.total) for v in weights)

    def inside(self, px: float, py: float, tolerance: float = 0.02) -> bool:
        comps = np.array(self.pixel_to_components(px, py), dtype=np.float64) / self.total
        return bool(np.all(comps >= -tolerance) and np.all(comps <= 1.0 + tolerance))

    def triangle_mask(self, shape: tuple[int, int]) -> np.ndarray:
        cv2 = require_cv2()
        mask = np.zeros(shape, dtype=np.uint8)
        points = np.array([[self.a, self.b, self.c]], dtype=np.int32)
        cv2.fillPoly(mask, points, 255)
        return mask


def _extract_pixels(mask: np.ndarray, stride: int) -> list[tuple[float, float]]:
    ys, xs = np.where(mask > 0)
    pixels = list(zip(xs.astype(float), ys.astype(float)))
    pixels.sort(key=lambda p: (p[0], p[1]))
    return pixels[:: max(1, stride)]


def _draw_overlay(image: np.ndarray, rows: list[dict[str, Any]], transform: TernaryTransform, out: Path) -> None:
    cv2 = require_cv2()
    overlay = image.copy()
    triangle = np.array([[transform.a, transform.b, transform.c]], dtype=np.int32)
    cv2.polylines(overlay, triangle, isClosed=True, color=(255, 0, 0), thickness=2, lineType=cv2.LINE_AA)
    for row in rows:
        px = int(round(float(row["pixel_x"])))
        py = int(round(float(row["pixel_y"])))
        cv2.circle(overlay, (px, py), 3, (0, 255, 255), 1, lineType=cv2.LINE_AA)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), overlay)


def digitize(image_path: Path, config_path: Path) -> tuple[np.ndarray, list[dict[str, Any]], dict[str, Any], TernaryTransform]:
    cv2 = require_cv2()
    image = read_image(image_path)
    config = load_config(config_path)
    transform = TernaryTransform(config["ternary"])
    allowed = cv2.bitwise_and(transform.triangle_mask(image.shape[:2]), _roi_mask(image.shape[:2], config.get("roi")))
    tolerance = float(config.get("triangle_tolerance", 0.02))

    rows: list[dict[str, Any]] = []
    for series in config.get("series", []):
        name = str(series.get("name", "series"))
        mode = str(series.get("mode", "points"))
        mask = _series_mask(image, series, allowed)
        if mode == "points":
            pixels = _extract_points(mask, float(series.get("min_area", 3)))
        elif mode == "pixels":
            pixels = _extract_pixels(mask, int(series.get("stride", 10)))
        else:
            raise ValueError(f"Unsupported series mode: {mode!r}")

        for px, py in pixels:
            if not transform.inside(px, py, tolerance=tolerance):
                continue
            a, b, c = transform.pixel_to_components(px, py)
            rows.append(
                {
                    "series": name,
                    transform.a_name: a,
                    transform.b_name: b,
                    transform.c_name: c,
                    "pixel_x": px,
                    "pixel_y": py,
                }
            )
    return image, rows, config, transform


def main() -> int:
    args = build_parser("Digitize calibrated ternary plot data from an image.").parse_args()
    image, rows, config, transform = digitize(args.image, args.config)
    fieldnames = ["series", transform.a_name, transform.b_name, transform.c_name, "pixel_x", "pixel_y"]
    write_outputs(
        rows,
        fieldnames,
        args.out,
        image_path=args.image,
        config=config,
        overlay_path=args.overlay,
        metadata_out=args.metadata_out,
        draw_overlay=lambda out: _draw_overlay(image, rows, transform, out),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
