#!/usr/bin/env python3
"""Build, time, verify, and render the Typst + Touying 0.8.0 pilot deck.

Standard library only. Reuses the process-symbols Typst + Latin Modern discovery
pattern (`kpsewhich`) and writes all rendered artifacts outside git by default
(`/tmp/typst-touying-pilot-preview/`).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time


PINNED_VERSION = "0.15.1"
MINIMUM_VERSION = (0, 15)
FONTS = (
    "lmroman10-regular.otf",
    "lmsans10-regular.otf",
    "lmmono10-regular.otf",
    "latinmodern-math.otf",
)
PILOT_DIR = Path(__file__).resolve().parent
REPO_ROOT = PILOT_DIR.parents[2]
DEFAULT_OUT_DIR = Path("/tmp/typst-touying-pilot-preview")


def pinned_path() -> Path:
    suffix = ".exe" if sys.platform == "win32" else ""
    return Path.home() / ".local/bin" / f"typst-{PINNED_VERSION}{suffix}"


def typst_version(executable: str) -> str | None:
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.match(r"typst (\d+\.\d+\.\d+)", result.stdout or "")
    return match.group(1) if result.returncode == 0 and match else None


def compatible(version: str | None) -> bool:
    return version is not None and tuple(map(int, version.split(".")[:2])) >= MINIMUM_VERSION


def find_typst() -> tuple[str, str]:
    candidates = [
        str(pinned_path()),
        shutil.which("typst") or "",
        "/opt/quarto/bin/tools/x86_64/typst",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            version = typst_version(candidate)
            if compatible(version):
                return candidate, version
    raise RuntimeError(
        f"No Typst >= {MINIMUM_VERSION[0]}.{MINIMUM_VERSION[1]} found on PATH or at {pinned_path()}."
    )


def font_directories() -> list[str]:
    kpsewhich = shutil.which("kpsewhich")
    if not kpsewhich:
        return []
    found: list[str] = []
    for font in FONTS:
        result = subprocess.run([kpsewhich, font], capture_output=True, text=True, check=False)
        if result.returncode != 0 or not result.stdout.strip():
            return []
        found.append(str(Path(result.stdout.strip()).parent))
    return list(dict.fromkeys(found))


def typst_common_flags(fonts: list[str]) -> list[str]:
    flags = [
        "--root",
        str(REPO_ROOT),
        "--ignore-system-fonts",
        "--ignore-embedded-fonts",
    ]
    for directory in fonts:
        flags += ["--font-path", directory]
    return flags


def run_timed(cmd: list[str]) -> tuple[subprocess.CompletedProcess[str], float]:
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace", check=False)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return proc, elapsed_ms


def check_pdffonts(pdf_path: Path) -> tuple[bool, list[str], str]:
    pdffonts = shutil.which("pdffonts")
    if not pdffonts:
        return False, [], "pdffonts not installed"
    proc = subprocess.run([pdffonts, str(pdf_path)], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return False, [], proc.stderr.strip()
    lines = proc.stdout.strip().splitlines()
    type3 = [ln for ln in lines[2:] if "Type 3" in ln]
    return len(type3) == 0, type3, proc.stdout.strip()


def render_previews(pdf_path: Path, out_dir: Path, dpi: int) -> tuple[list[Path], Path | None]:
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm:
        raise RuntimeError("pdftoppm is required to render slide PNGs.")
    for old in out_dir.glob("slide-*.png"):
        old.unlink()
    prefix = out_dir / "slide"
    subprocess.run(
        [pdftoppm, "-png", "-r", str(dpi), str(pdf_path), str(prefix)],
        check=True,
    )
    slides = sorted(out_dir.glob("slide-*.png"))
    contact_sheet: Path | None = None
    montage = shutil.which("montage")
    if montage and slides:
        contact_sheet = out_dir / "contact-sheet.png"
        subprocess.run(
            [
                montage,
                *[str(p) for p in slides],
                "-tile",
                "4x2",
                "-geometry",
                "640x360+14+14",
                "-background",
                "#E6ECF0",
                "-border",
                "2",
                "-bordercolor",
                "#B0BCC4",
                str(contact_sheet),
            ],
            check=True,
        )
    return slides, contact_sheet


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build and verify the Typst + Touying pilot deck.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"Directory for PDF, JSON telemetry, and slide PNGs (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument("--dpi", type=int, default=180, help="PNG render DPI (default: 180)")
    parser.add_argument(
        "--font-path",
        action="append",
        default=[],
        metavar="DIR",
        help="Additional font directory containing Latin Modern OTF fonts",
    )
    args = parser.parse_args(argv)

    fonts = [*args.font_path, *font_directories()]
    if not fonts:
        print("ERROR: Latin Modern fonts not found via kpsewhich; pass --font-path.", file=sys.stderr)
        return 1

    typst_bin, version = find_typst()
    common = typst_common_flags(fonts)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    deck_src = PILOT_DIR / "pilot-deck.typ"
    overflow_src = PILOT_DIR / "overflow-demo.typ"
    deck_pdf = args.out_dir / "pilot-deck.pdf"
    telemetry_json = args.out_dir / "slide-telemetry.json"
    overflow_pdf = args.out_dir / "overflow-demo.pdf"

    print(f"Typst: {typst_bin} ({version})")
    print(f"Fonts: {', '.join(fonts)}")
    print(f"Output: {args.out_dir}")

    # 1. Compile pilot-deck.typ (two runs to measure warm incremental/cached compile reliably)
    compile_cmd = [typst_bin, "compile", *common, "--format", "pdf", str(deck_src), str(deck_pdf)]
    proc1, ms1 = run_timed(compile_cmd)
    if proc1.returncode != 0:
        print("FAIL: pilot-deck.typ compilation failed:\n" + proc1.stderr, file=sys.stderr)
        return 1
    proc2, ms2 = run_timed(compile_cmd)
    if proc2.returncode != 0:
        print("FAIL: second compile failed:\n" + proc2.stderr, file=sys.stderr)
        return 1
    print(f"[PASS] pilot-deck.pdf compiled: run1={ms1:.1f} ms, run2={ms2:.1f} ms")

    # 2. Query structured slide metadata via `typst query`
    query_cmd = [
        typst_bin,
        "query",
        *common,
        "--field",
        "value",
        str(deck_src),
        "<pse-slide-meta>",
    ]
    qproc, qms = run_timed(query_cmd)
    if qproc.returncode != 0:
        print("FAIL: typst query failed:\n" + qproc.stderr, file=sys.stderr)
        return 1
    meta = json.loads(qproc.stdout)
    telemetry_json.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    if len(meta) != 8:
        print(f"FAIL: expected 8 slides in telemetry, got {len(meta)}", file=sys.stderr)
        return 1
    print(f"[PASS] typst query telemetry ({qms:.1f} ms): {len(meta)} slides -> {telemetry_json}")
    for entry in meta:
        flag = "ok" if entry.get("within_budget") else "OVER-BUDGET"
        print(
            f"  Slide {entry['slide']}: {entry['words']:2d}/{entry['word_budget']} words "
            f"[{flag}] visual={entry['has_visual']} | {entry['title']}"
        )

    # 3. Negative test: overflow-demo.typ MUST fail with our compile-time overflow assertion
    if overflow_pdf.exists():
        overflow_pdf.unlink()
    ov_cmd = [typst_bin, "compile", *common, "--format", "pdf", str(overflow_src), str(overflow_pdf)]
    ov_proc, ov_ms = run_timed(ov_cmd)
    if ov_proc.returncode == 0:
        print("FAIL: overflow-demo.typ compiled instead of failing overflow guard!", file=sys.stderr)
        return 1
    if "Slide overflow on" not in ov_proc.stderr or "pt" not in ov_proc.stderr:
        print("FAIL: overflow-demo.typ failed without expected overflow diagnostic:\n" + ov_proc.stderr, file=sys.stderr)
        return 1
    err_line = next((ln.strip() for ln in ov_proc.stderr.splitlines() if "Slide overflow on" in ln), ov_proc.stderr.strip())
    print(f"[PASS] overflow-demo.typ aborted as expected ({ov_ms:.1f} ms):")
    print(f"  {err_line}")

    # 4. Verify zero Type 3 fonts via pdffonts
    fonts_ok, type3_lines, pdffonts_out = check_pdffonts(deck_pdf)
    if not fonts_ok:
        print(f"FAIL: Type 3 fonts detected or pdffonts error: {type3_lines or pdffonts_out}", file=sys.stderr)
        return 1
    font_count = max(0, len(pdffonts_out.splitlines()) - 2)
    print(f"[PASS] pdffonts: {font_count} embedded font subsets, 0 Type 3 fonts")

    # 5. Render slide PNGs + 4x2 contact sheet
    slides, contact_sheet = render_previews(deck_pdf, args.out_dir, args.dpi)
    print(f"[PASS] Rendered {len(slides)} slide PNGs at {args.dpi} DPI")
    for p in slides:
        print(f"  {p}")
    if contact_sheet:
        print(f"[PASS] Contact sheet: {contact_sheet}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
