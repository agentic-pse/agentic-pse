#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
latex_root="$(cd -- "$script_dir/.." && pwd)"
example_root="$(cd -- "$latex_root/../../.." && pwd)"
output_dir="$(mkdir -p -- "$1" && cd -- "$1" && pwd)"
figure="$example_root/analyses/flash-pressure-selection/figures/vapor-purity.svg"

cp -- "$latex_root/main.tex" "$latex_root/references.bib" "$output_dir/"
rsvg-convert --format=pdf --output="$output_dir/vapor-purity.pdf" "$figure"
cd -- "$output_dir"
latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error main.tex

test -s main.pdf
if rg -n 'Citation.*undefined|There were undefined references' main.log; then
  printf '%s\n' 'Manuscript contains unresolved citations or references.' >&2
  exit 1
fi
printf 'Draft manuscript built: %s/main.pdf\n' "$output_dir"
