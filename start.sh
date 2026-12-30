#!/bin/sh
# Starts the simulated warehouse and the dashboard, for example ./start.sh --robots 8. Windows: start.bat
cd "$(dirname "$0")" || exit 1
python=.venv/bin/python
[ -x "$python" ] || python=python3
exec "$python" -m backend.main dashboard "$@"
