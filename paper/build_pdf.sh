#!/bin/bash
# Rebuild tables and figures from the saved scores, then the PDF. Prints anything that needs attention.
cd "$(dirname "$0")/.." && .venv/bin/python paper/build.py > /dev/null 2>&1 || echo "build.py failed"
cd paper && tectonic main.tex 2>&1 | grep -i "error\|undefined\|overfull" | sort -u
pdfinfo main.pdf | grep Pages
