#!/usr/bin/env bash
# One-time bootstrap for a fresh Ubuntu/Debian VPS with a public IP. Safe to re-run.
# Usage (as root):  bash server-setup.sh [PUBLIC_IP] [REPO_URL]
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run as root (sudo)."; exit 1; }

REPO_URL="${2:-https://github.com/theretrogeekyt-dev/psp-custom-store-backend.git}"
APP_DIR=/opt/pspstore
PUBLIC_IP="${1:-$(curl -4 -fsS https://api.ipify.org || curl -4 -fsS https://ifconfig.me)}"
[ -n "$PUBLIC_IP" ] || { echo "Could not detect public IP; pass it as the first argument."; exit 1; }
echo "==> Public IP: $PUBLIC_IP"

echo "==> Installing packages"
export DEBIAN_FRONTEND=noninteractive
# Tolerate broken third-party repos (e.g. Hostinger's Monarx repo on new Ubuntu releases).
apt-get update -qq || echo "WARN: apt-get update reported errors (third-party repo?); continuing"
apt-get install -y -qq git python3 python3-venv python3-pip curl >/dev/null

id pspstore >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin pspstore

echo "==> Fetching code into $APP_DIR"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch --quiet origin main && git -C "$APP_DIR" reset --quiet --hard origin/main
else
  git clone --quiet "$REPO_URL" "$APP_DIR"
fi
git config --system --add safe.directory "$APP_DIR" || true
chown -R pspstore:pspstore "$APP_DIR"
chmod +x "$APP_DIR"/scripts/*.sh

echo "==> Python venv"
cd "$APP_DIR"
sudo -u pspstore python3 -m venv .venv
sudo -u pspstore .venv/bin/pip install --quiet -r requirements.txt

echo "==> .env"
if [ ! -f .env ]; then
  cp .env.example .env
fi
sed -i "s/^#\?\s*PSP_SERVER_IP=.*/PSP_SERVER_IP=$PUBLIC_IP/" .env
grep -q '^PSP_SERVER_IP=' .env || echo "PSP_SERVER_IP=$PUBLIC_IP" >> .env
chown pspstore:pspstore .env && chmod 640 .env

echo "==> Certificates"
[ -f certs/server.crt ] || sudo -u pspstore .venv/bin/python scripts/gen_certs.py

echo "==> Freeing port 53 (systemd-resolved stub listener)"
if systemctl is-active --quiet systemd-resolved; then
  mkdir -p /etc/systemd/resolved.conf.d
  printf '[Resolve]\nDNSStubListener=no\nDNS=1.1.1.1 8.8.8.8\n' > /etc/systemd/resolved.conf.d/pspstore.conf
  ln -sf /run/systemd/resolve/resolv.conf /etc/resolv.conf
  systemctl restart systemd-resolved
fi

echo "==> Firewall"
if command -v ufw >/dev/null && ufw status | grep -q active; then
  ufw allow 53/udp; ufw allow 53/tcp; ufw allow 80/tcp; ufw allow 443/tcp
fi

echo "==> systemd service"
sed -e "s#/opt/psp-custom-store-backend#$APP_DIR#g" contrib/pspstore.service > /etc/systemd/system/pspstore.service
systemctl daemon-reload
systemctl enable --now pspstore
systemctl restart pspstore
sleep 2
systemctl is-active --quiet pspstore || { journalctl -u pspstore -n 30 --no-pager; exit 1; }

cat <<EOF

Done. pspstore is running.
  PSP Primary DNS   : $PUBLIC_IP
  PSP Secondary DNS : 0.0.0.0   (a real secondary would bypass the redirect)
  Check from any network:  nslookup fj00.psp.update.playstation.org $PUBLIC_IP
  Logs:  journalctl -u pspstore -f
Remember: also open UDP 53 + TCP 80/443 in your cloud provider's firewall / security list.
For GitHub auto-deploy, see docs/HOSTING.md (the deploy user needs passwordless sudo for
$APP_DIR/scripts/server-update.sh).
EOF
