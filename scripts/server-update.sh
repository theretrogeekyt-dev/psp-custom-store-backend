#!/usr/bin/env bash
# Called by the GitHub Actions deploy workflow (or manually): update code and restart.
# Usage: sudo /opt/pspstore/scripts/server-update.sh [commit-sha]
set -euo pipefail
APP_DIR=/opt/pspstore
cd "$APP_DIR"
sudo -u pspstore git fetch --quiet origin main
sudo -u pspstore git reset --quiet --hard "${1:-origin/main}"
sudo -u pspstore .venv/bin/pip install --quiet -r requirements.txt
systemctl restart pspstore
sleep 2
systemctl is-active --quiet pspstore && echo "pspstore updated to $(git rev-parse --short HEAD) and running"
