#!/bin/sh
# Linux/macOS launcher: creates .venv on first run, generates certs if missing, starts the server.
# Ports 53/80/443 need root (sudo ./run.sh) or, on Linux, setcap on the venv's python (see README).
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi
[ -f certs/server.crt ] || .venv/bin/python scripts/gen_certs.py certs
exec .venv/bin/python -m pspstore "$@"
