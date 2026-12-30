#!/bin/sh
# Prepares the project on a new computer (macOS, Linux). See tools/install.py. Windows: setup.bat
cd "$(dirname "$0")" || exit 1
for python in python3.14 python3.13 python3.12 python3; do
  if "$python" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2> /dev/null; then
    exec "$python" tools/install.py "$@"
  fi
done
echo "Python 3.12 or newer was not found. Help: documentation/00-getting-started.md" >&2
exit 1
