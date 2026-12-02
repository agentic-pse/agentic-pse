from __future__ import annotations

import contextlib
import csv
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugin/skills/digitize/scripts"
HAS_CV2 = importlib.util.find_spec("cv2") is not None


def load_script(name: str):
    path = SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"pse_digitize_{name}", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


common = load_script("_common")
xy_plot = load_script("digitize_xy_plot")
bar_chart = load_script("digitize_bar_chart")
ternary_plot = load_script("digitize_ternary_plot")


class DigitizeMathTests(unittest.TestCase):
    def test_point_scale_and_roi_mask_helpers(self):
        pt = common._point([12, 34.5], "axis.x1_pixel")
        np.testing.assert_allclose(pt, [12.0, 34.5])
        with self.assertRaises(ValueError):
            common._point([12], "bad")

        self.assertAlmostEqual(25.0, common._scale_value(0.25, 0.0, 100.0, "linear"))
        self.assertAlmostEqual(10.0, common._scale_value(0.5, 1.0, 100.0, "log10"))
        with self.assertRaises(ValueError):
            common._scale_value(0.5, 0.0, 100.0, "log10")
        with self.assertRaises(ValueError):
            common._scale_value(0.5, 1.0, 10.0, "symlog")

        full = common._roi_mask((20, 30), None)
        self.assertEqual((20, 30), full.shape)
        self.assertTrue(np.all(full == 255))

        cropped = common._roi_mask((20, 30), [5, 4, 25, 16])
        self.assertEqual(255, int(cropped[10, 15]))
        self.assertEqual(0, int(cropped[0, 0]))
        self.assertEqual(12 * 20, int(np.count_nonzero(cropped)))
        with self.assertRaises(ValueError):
            common._roi_mask((20, 30), [10, 10, 10, 20])

    def test_xy_bar_and_ternary_calibration_transforms(self):
        axis = xy_plot.AxisTransform(
            {
                "x1_pixel": [10, 110],
                "x2_pixel": [110, 110],
                "y1_pixel": [10, 110],
                "y2_pixel": [10, 10],
                "x1_value": 0.0,
                "x2_value": 100.0,
                "y1_value": 1.0,
                "y2_value": 1000.0,
                "x_scale": "linear",
                "y_scale": "log10",
            }
        )
        x, y = axis.pixel_to_data(60.0, 60.0)
        self.assertAlmostEqual(50.0, x)
        self.assertAlmostEqual(10.0**1.5, y)

        # Curve extraction on a synthetic binary mask recovers y(x) exactly.
        mask = np.zeros((120, 120), dtype=np.uint8)
        for px in range(20, 101, 10):
            py = 110 - (px - 10)  # linear diagonal from (20, 100) to (100, 20)
            mask[py - 1 : py + 2, px] = 255
        pixels = xy_plot._extract_curve(mask, min_pixels_per_column=2)
        self.assertEqual(9, len(pixels))
        x0, y0 = axis.pixel_to_data(*pixels[0])
        self.assertAlmostEqual(10.0, x0)
        self.assertAlmostEqual(10.0**0.3, y0)

        bar_axis = bar_chart.ValueAxisTransform(
            {"v1_pixel": [0, 100], "v2_pixel": [0, 0], "v1_value": 0.0, "v2_value": 50.0}
        )
        self.assertAlmostEqual(25.0, bar_axis.pixel_to_value(12.0, 50.0))
        self.assertEqual(
            "Run B",
            bar_chart._category_for(45.0, [{"name": "Run A", "span": [0, 30]}, {"name": "Run B", "span": [31, 60]}]),
        )

        ternary = ternary_plot.TernaryTransform(
            {"a_pixel": [50, 10], "b_pixel": [10, 90], "c_pixel": [90, 90], "total": 1.0}
        )
        a, b, c = ternary.pixel_to_components(50.0, (10.0 + 90.0 + 90.0) / 3.0)
        self.assertAlmostEqual(1.0 / 3.0, a, places=6)
        self.assertAlmostEqual(1.0 / 3.0, b, places=6)
        self.assertAlmostEqual(1.0 / 3.0, c, places=6)
        self.assertTrue(ternary.inside(50.0, 60.0))
        self.assertFalse(ternary.inside(5.0, 5.0))

    def test_write_outputs_writes_csv_and_provenance_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            out_csv = root / "out/data.csv"
            meta = root / "out/meta.json"
            rows = [{"series": "exp", "x": 10.0, "y": 2.5, "pixel_x": 20.0, "pixel_y": 80.0}]
            with contextlib.redirect_stdout(io.StringIO()):
                common.write_outputs(
                    rows,
                    ["series", "x", "y", "pixel_x", "pixel_y"],
                    out_csv,
                    image_path=root / "plot.png",
                    config={"axis": {"x_scale": "linear"}},
                    metadata_out=meta,
                )
            with out_csv.open(encoding="utf-8") as handle:
                parsed = list(csv.DictReader(handle))
            self.assertEqual(1, len(parsed))
            self.assertEqual("exp", parsed[0]["series"])
            self.assertEqual("10.0", parsed[0]["x"])
            provenance = json.loads(meta.read_text(encoding="utf-8"))
            self.assertEqual(1, provenance["row_count"])
            self.assertEqual(str(out_csv), provenance["csv"])

    @unittest.skipUnless(HAS_CV2, "OpenCV (cv2) is unavailable")
    def test_digitize_xy_plot_cli_on_synthetic_image(self):
        import cv2

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image_path = root / "synthetic.png"
            config_path = root / "config.json"
            out_csv = root / "digitized.csv"
            overlay_path = root / "qa_overlay.png"
            meta_path = root / "meta.json"

            # White canvas with 3 red square markers at known data coordinates.
            image = np.full((120, 120, 3), 255, dtype=np.uint8)
            expected = [(20.0, 20.0), (50.0, 60.0), (80.0, 90.0)]
            for x_val, y_val in expected:
                px = int(10 + x_val)
                py = int(110 - y_val)
                cv2.rectangle(image, (px - 2, py - 2), (px + 2, py + 2), (0, 0, 220), -1)
            cv2.imwrite(str(image_path), image)

            config = {
                "axis": {
                    "x1_pixel": [10, 110],
                    "x2_pixel": [110, 110],
                    "y1_pixel": [10, 110],
                    "y2_pixel": [10, 10],
                    "x1_value": 0.0,
                    "x2_value": 100.0,
                    "y1_value": 0.0,
                    "y2_value": 100.0,
                },
                "roi": [10, 10, 111, 111],
                "series": [
                    {
                        "name": "markers",
                        "mode": "points",
                        "bgr_lower": [0, 0, 180],
                        "bgr_upper": [40, 40, 255],
                        "min_area": 4,
                    }
                ],
            }
            config_path.write_text(json.dumps(config), encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "digitize_xy_plot.py"),
                    "--image",
                    str(image_path),
                    "--config",
                    str(config_path),
                    "--out",
                    str(out_csv),
                    "--overlay",
                    str(overlay_path),
                    "--metadata-out",
                    str(meta_path),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertTrue(overlay_path.is_file())
            self.assertTrue(meta_path.is_file())
            with out_csv.open(encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(expected), len(rows))
            for (exp_x, exp_y), row in zip(expected, rows):
                self.assertAlmostEqual(exp_x, float(row["x"]), delta=1.0)
                self.assertAlmostEqual(exp_y, float(row["y"]), delta=1.0)


if __name__ == "__main__":
    unittest.main()
