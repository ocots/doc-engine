#!/bin/sh
# Compile a TikZ/pgfplots figure of content/figures/ to SVG for the site and the slides
# (pdflatex, then pdftocairo: text becomes paths, same rendering as in the PDF).
# Usage: tools/tikz2svg.sh <figure.tex> <figure.svg> <largeur> <agrandissement>
#   largeur : celle du texte à la compilation (12cm) ; agrandissement : du SVG (1.25).
# ./build les calcule (tools/build.py, figure_width) : la colonne du texte du site.
set -eu
if [ $# -ne 4 ]; then
  echo "usage: $0 <figure.tex> <figure.svg> <largeur> <agrandissement>" >&2
  exit 2
fi
src=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
out=$2
width=$3
scale=$4
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
cat > "$tmp/fig.tex" <<TEX
\documentclass[varwidth=$width,border=2pt]{standalone}
\usepackage{lmodern}
\usepackage[T1]{fontenc}
\usepackage{amsmath,amssymb,mathtools}
\input{$root/tools/render/templates/tikz-figures.tex}
\input{$root/render/ocots-style/latex/ocots-tokens.tex}
\input{$root/content/macros.tex}
\setlength{\textwidth}{$width}
\begin{document}
\input{$src}
\end{document}
TEX
(cd "$tmp" && pdflatex -interaction=nonstopmode -halt-on-error fig.tex >/dev/null && pdftocairo -svg fig.pdf fig.svg) || { echo "failed: $1 (log: $tmp/fig.log)" >&2; exit 1; }
mkdir -p "$(dirname "$out")"
# One scale for every figure, so that the text of the figures keeps the same
# size relative to the text of the page.
python3 - "$tmp/fig.svg" "$out" "$scale" <<'PY'
import re, sys
svg = open(sys.argv[1]).read()
def scale(m):
    return f'{m.group(1)}="{float(m.group(2)) * float(sys.argv[3]):.2f}pt"'
head, rest = svg.split(">", 1)
head = re.sub(r'(width|height)="([0-9.]+)(?:pt)?"', scale, head, count=2)
open(sys.argv[2], "w").write(head + ">" + rest)
PY
rm -rf "$tmp"
