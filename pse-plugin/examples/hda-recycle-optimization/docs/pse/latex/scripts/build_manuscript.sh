#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
latex_root="$(cd -- "$script_dir/.." && pwd)"
example_root="$(cd -- "$latex_root/../../.." && pwd)"
output_dir="$(mkdir -p -- "${1:-/tmp/hda-manuscript}" && cd -- "${1:-/tmp/hda-manuscript}" && pwd)"
figure="$example_root/analyses/hda-recycle-optimization/figures/hda-optimization-and-vle.pdf"

cp -- "$latex_root/manuscript.tex" "$latex_root/references.bib" "$figure" "$output_dir/"
cd -- "$output_dir"
latexmk -lualatex -interaction=nonstopmode -halt-on-error -file-line-error manuscript.tex

test -s manuscript.pdf
if rg -n 'Citation.*undefined|There were undefined references' manuscript.log; then
  printf '%s\n' 'Manuscript contains unresolved citations or references.' >&2
  exit 1
fi
printf 'Manuscript built: %s/manuscript.pdf\n' "$output_dir"
