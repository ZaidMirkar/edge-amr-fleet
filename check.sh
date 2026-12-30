#!/bin/sh
# Runs all tests, style and type checks. See tools/check.py. Windows: check.bat
cd "$(dirname "$0")" || exit 1
python=.venv/bin/python
[ -x "$python" ] || python=python3
exec "$python" tools/check.py "$@"
