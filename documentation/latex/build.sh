#!/bin/sh
# Builds the paper and the report. See build.py. Windows: build.bat
cd "$(dirname "$0")/../.." || exit 1
python=.venv/bin/python
[ -x "$python" ] || python=python3
exec "$python" documentation/latex/build.py "$@"
