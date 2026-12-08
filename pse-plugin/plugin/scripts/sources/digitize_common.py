"""Shared calibration, masking, contour-centroid, and CLI output helpers for digitize scripts."""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any, Callable

import numpy as np

try:
    import cv2  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - optional dependency
    cv2 = None


def require_cv2() -> Any:
    if cv2 is None:
        raise ImportError("OpenCV (cv2) is required for image reading, masking, and overlay rendering")
    return cv2


def _point(value: Any, name: str) -> np.ndarray:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{name} must be [x, y]")
    return np.array([float(value[0]), float(value[1])], dtype=np.float64)


def _scale_value(t: float, v1: float, v2: float, scale: str) -> float:
    if scale == "linear":
        return v1 + t * (v2 - v1)
    if scale == "log10":
        if v1 <= 0 or v2 <= 0:
            raise ValueError("log10 calibration values must be positive")
        return 10 ** (math.log10(v1) + t * (math.log10(v2) - math.log10(v1)))
    raise ValueError(f"Unsupported scale: {scale!r}")


def _roi_mask(shape: tuple[int, int], roi: list[int] | None) -> np.ndarray:
    mask = np.zeros(shape, dtype=np.uint8)
    if roi is None:
        mask[:, :] = 255
        return mask
    if len(roi) != 4:
        raise ValueError("roi must be [left, top, right, bottom]")
    left, top, right, bottom = [int(v) for v in roi]
    h, w = shape
    left = max(0, min(w, left))
    right = max(0, min(w, right))
    top = max(0, min(h, top))
    bottom = max(0, min(h, bottom))
    if right <= left or bottom <= top:
        raise ValueError("roi has no positive area")
    mask[top:bottom, left:right] = 255
    return mask


def read_image(image_path: Path) -> np.ndarray:
    opencv = require_cv2()
    image = opencv.imread(str(image_path), opencv.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(f"Could not read image: {image_path}")
    return image


def load_config(config_path: Path) -> dict[str, Any]:
    return json.loads(config_path.read_text(encoding="utf-8"))


def _series_mask(image_bgr: np.ndarray, config: dict[str, Any], allowed_mask: np.ndarray) -> np.ndarray:
    opencv = require_cv2()
    if "hsv_lower" in config and "hsv_upper" in config:
        hsv = opencv.cvtColor(image_bgr, opencv.COLOR_BGR2HSV)
        lower = np.array(config["hsv_lower"], dtype=np.uint8)
        upper = np.array(config["hsv_upper"], dtype=np.uint8)
        mask = opencv.inRange(hsv, lower, upper)
    elif "bgr_lower" in config and "bgr_upper" in config:
        lower = np.array(config["bgr_lower"], dtype=np.uint8)
        upper = np.array(config["bgr_upper"], dtype=np.uint8)
        mask = opencv.inRange(image_bgr, lower, upper)
    else:
        gray = opencv.cvtColor(image_bgr, opencv.COLOR_BGR2GRAY)
        threshold = int(config.get("gray_threshold", 160))
        mode = opencv.THRESH_BINARY_INV if config.get("dark_on_light", True) else opencv.THRESH_BINARY
        _, mask = opencv.threshold(gray, threshold, 255, mode)

    mask = opencv.bitwise_and(mask, allowed_mask)
    kernel_size = int(config.get("morph_kernel", 1))
    if kernel_size > 1:
        kernel = np.ones((kernel_size, kernel_size), np.uint8)
        mask = opencv.morphologyEx(mask, opencv.MORPH_OPEN, kernel)
    return mask


def _extract_points(mask: np.ndarray, min_area: float) -> list[tuple[float, float]]:
    opencv = require_cv2()
    contours, _ = opencv.findContours(mask, opencv.RETR_EXTERNAL, opencv.CHAIN_APPROX_SIMPLE)
    points: list[tuple[float, float]] = []
    for contour in contours:
        area = opencv.contourArea(contour)
        if area < min_area:
            continue
        moments = opencv.moments(contour)
        if moments["m00"] == 0:
            continue
        points.append((moments["m10"] / moments["m00"], moments["m01"] / moments["m00"]))
    return sorted(points, key=lambda p: (p[0], p[1]))


def build_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--overlay", type=Path)
    parser.add_argument("--metadata-out", type=Path)
    return parser


def write_outputs(
    rows: list[dict[str, Any]],
    fieldnames: list[str],
    out_path: Path,
    *,
    image_path: Path,
    config: dict[str, Any],
    overlay_path: Path | None = None,
    metadata_out: Path | None = None,
    draw_overlay: Callable[[Path], None] | None = None,
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    if overlay_path and draw_overlay is not None:
        draw_overlay(overlay_path)

    if metadata_out:
        metadata = {
            "source_image": str(image_path),
            "config": config,
            "row_count": len(rows),
            "csv": str(out_path),
            "overlay": str(overlay_path) if overlay_path else None,
        }
        metadata_out.parent.mkdir(parents=True, exist_ok=True)
        metadata_out.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(f"Wrote {len(rows)} rows to {out_path}")
    if overlay_path:
        print(f"Wrote QA overlay to {overlay_path}")
