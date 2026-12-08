#!/usr/bin/env python
"""Digitize calibrated bar-chart values from an image."""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from digitize_common import (  # noqa: E402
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


class ValueAxisTransform:
    def __init__(self, axis: dict[str, Any]) -> None:
        self.v1p = _point(axis["v1_pixel"], "value_axis.v1_pixel")
        self.v2p = _point(axis["v2_pixel"], "value_axis.v2_pixel")
        self.v1 = float(axis["v1_value"])
        self.v2 = float(axis["v2_value"])
        self.scale = str(axis.get("scale", "linear"))
        self.vector = self.v2p - self.v1p
        if float(np.dot(self.vector, self.vector)) == 0:
            raise ValueError("value_axis calibration points must not be identical")

    def pixel_to_value(self, px: float, py: float) -> float:
        p = np.array([float(px), float(py)], dtype=np.float64)
        t = float(np.dot(p - self.v1p, self.vector) / np.dot(self.vector, self.vector))
        return _scale_value(t, self.v1, self.v2, self.scale)


def _category_for(center: float, categories: list[dict[str, Any]]) -> str:
    for category in categories:
        span = category.get("span")
        if isinstance(span, list) and len(span) == 2 and float(span[0]) <= center <= float(span[1]):
            return str(category.get("name", ""))
    return ""


def _extract_components(mask: np.ndarray, min_area: float) -> list[tuple[int, int, int, int, float]]:
    cv2 = require_cv2()
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: list[tuple[int, int, int, int, float]] = []
    for contour in contours:
        area = float(cv2.contourArea(contour))
        if area < min_area:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        boxes.append((x, y, x + w, y + h, area))
    return sorted(boxes, key=lambda b: (b[0], b[1]))


def digitize(image_path: Path, config_path: Path) -> tuple[np.ndarray, list[dict[str, Any]], dict[str, Any]]:
    image = read_image(image_path)
    config = load_config(config_path)
    bar_config = config["bar"]
    orientation = str(bar_config.get("orientation", "vertical"))
    if orientation not in {"vertical", "horizontal"}:
        raise ValueError("bar.orientation must be 'vertical' or 'horizontal'")
    transform = ValueAxisTransform(bar_config["value_axis"])
    baseline_value = float(bar_config.get("baseline_value", 0.0))
    categories = config.get("categories", [])
    roi = _roi_mask(image.shape[:2], config.get("roi"))

    rows: list[dict[str, Any]] = []
    for series in config.get("series", []):
        name = str(series.get("name", "series"))
        mask = _series_mask(image, series, roi)
        boxes = _extract_components(mask, float(series.get("min_area", 10)))
        for left, top, right, bottom, _area in boxes:
            center_x = (left + right) / 2.0
            center_y = (top + bottom) / 2.0
            if orientation == "vertical":
                endpoint_candidates = [(center_x, top), (center_x, bottom)]
                category = _category_for(center_x, categories)
            else:
                endpoint_candidates = [(left, center_y), (right, center_y)]
                category = _category_for(center_y, categories)

            endpoint = max(
                endpoint_candidates,
                key=lambda p: abs(transform.pixel_to_value(p[0], p[1]) - baseline_value),
            )
            value = transform.pixel_to_value(endpoint[0], endpoint[1])
            rows.append(
                {
                    "series": name,
                    "category": category,
                    "value": value,
                    "baseline_value": baseline_value,
                    "pixel_center_x": center_x,
                    "pixel_center_y": center_y,
                    "pixel_endpoint_x": endpoint[0],
                    "pixel_endpoint_y": endpoint[1],
                    "pixel_left": left,
                    "pixel_top": top,
                    "pixel_right": right,
                    "pixel_bottom": bottom,
                }
            )
    return image, rows, config


def _draw_overlay(image: np.ndarray, rows: list[dict[str, Any]], out: Path) -> None:
    cv2 = require_cv2()
    overlay = image.copy()
    for row in rows:
        left = int(row["pixel_left"])
        top = int(row["pixel_top"])
        right = int(row["pixel_right"])
        bottom = int(row["pixel_bottom"])
        endpoint = (int(round(row["pixel_endpoint_x"])), int(round(row["pixel_endpoint_y"])))
        cv2.rectangle(overlay, (left, top), (right, bottom), (0, 255, 255), 2, lineType=cv2.LINE_AA)
        cv2.circle(overlay, endpoint, 4, (0, 0, 255), -1, lineType=cv2.LINE_AA)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), overlay)


def main() -> int:
    args = build_parser("Digitize calibrated bar-chart data from an image.").parse_args()
    image, rows, config = digitize(args.image, args.config)
    fieldnames = [
        "series",
        "category",
        "value",
        "baseline_value",
        "pixel_center_x",
        "pixel_center_y",
        "pixel_endpoint_x",
        "pixel_endpoint_y",
        "pixel_left",
        "pixel_top",
        "pixel_right",
        "pixel_bottom",
    ]
    write_outputs(
        rows,
        fieldnames,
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
