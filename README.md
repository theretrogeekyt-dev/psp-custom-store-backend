# PSP Custom Store Backend

A self-hosted replacement backend for the PSP's built-in **PlayStation Store** icon. It uses **DNS redirection only**: no plugins, no CFW, no patched firmware. Plain Python 3.9+ (Flask, dnslib, SQLite).

## Components
- `pspstore/dns_server.py`: answers every Sony zone found in firmware 6.61 (`*.ac.playstation.net`, `*.dl.playstation.net`, `*.psp.update.playstation.org`, `*.playstation.net/.org`) with `PSP_SERVER_IP`. All other names are forwarded to `PSP_DNS_UPSTREAM`.
- `pspstore/web.py`: HTTP and HTTPS endpoints at the exact paths recovered from the firmware. These cover NP auth `/nav/auth`, the commerce2 `/native/<svc>/<action>.action` calls, the NSX catalog entry points `/nsx/psp` and `/nsx/sec/...`, the DRM endpoints `cdp.m`/`kdp.m`/`cap.m`/`startDownloadDRM`, the CDN path `/cdn/...`, the firmware update list `/update/psp/list2/<rg>/...` and the network test `/networktest/trial.txt`. A 480x272 HTML storefront lives at `/store/`.
- `pspstore/db.py`: SQLite catalog, accounts (PBKDF2), sessions, cart, a wallet that holds server-side credit only, entitlements and one-time download tokens. Downloads support HTTP Range so they can resume.
- `scripts/gen_certs.py`: generates a custom CA and a server certificate whose SAN covers the exact hostnames the PSP connects to. **Read [docs/TLS.md](docs/TLS.md) first.**
- `scripts/make_ca_list.py`: builds a `CA_LIST.cer` (your console's roots **+** our CA) to make native HTTPS trusted on a **CFW** console. See [docs/TLS.md](docs/TLS.md) §5.

## Run (native Python, Linux / macOS / Windows)
Requirements: Python 3.9 or newer. All settings are environment variables; optionally copy `.env.example` to `.env` (in the folder you start from) and edit it. Real environment variables override `.env`. At minimum set `PSP_SERVER_IP` to this machine's IP as the PSP sees it.

**Quick start with the launchers.** On first run they create `.venv`, install `requirements.txt` and generate certs into `certs/` if missing:
- Linux/macOS: `sudo ./run.sh` (or use setcap, below, and run `./run.sh` without sudo)
- Windows: open **Command Prompt as Administrator**, then `run.bat`

**Manual steps** (equivalent):
```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt          # Windows: .venv\Scripts\pip install -r requirements.txt
.venv/bin/python scripts/gen_certs.py certs         # optional, enables HTTPS (see docs/TLS.md)
PSP_SERVER_IP=192.168.1.50 .venv/bin/python -m pspstore
.venv/bin/python -m pspstore add-user me@example.com secret 1000   # create an account (wallet credit in cents)
```
On Windows set variables with `set PSP_SERVER_IP=192.168.1.50` (cmd) or `$env:PSP_SERVER_IP="192.168.1.50"` (PowerShell), or just use `.env`.

### Privileged ports (53/udp, 80, 443)
The PSP always uses DNS port 53 and HTTP/HTTPS 80/443, so the server must bind them:
- **Run as admin/root:** `sudo ./run.sh` (Linux/macOS) or an Administrator prompt on Windows. Allow Python through Windows Firewall / macOS firewall when asked.
- **Linux without root:** grant the bind capability to the venv's real interpreter once (`.venv/bin/python` is a symlink, so resolve it):
  `sudo setcap 'cap_net_bind_service=+ep' "$(readlink -f .venv/bin/python)"`
  This applies to every script run by that interpreter binary (often the system `/usr/bin/python3.X`); remove with `sudo setcap -r <same path>`. Alternatively use the systemd unit below, which grants the capability only to this service.
- **macOS:** since 10.14 non-root processes may bind ports below 1024 on all interfaces, so `./run.sh` often works without sudo; use sudo if you get "Permission denied".
- **Port 53 already in use:** on Ubuntu/Debian `systemd-resolved` listens on 127.0.0.53:53. Set `DNSStubListener=no` in `/etc/systemd/resolved.conf` and `sudo systemctl restart systemd-resolved`. On Windows, stop any local DNS server (e.g. the "DNS Server" role or Internet Connection Sharing).
- **Local testing only:** set `PSP_DNS_PORT=5353 PSP_HTTP_PORT=8080 PSP_HTTPS_PORT=8443` (a real PSP cannot use these).

### Public hosting (no PC needed, works from any network)
See **[docs/HOSTING.md](docs/HOSTING.md)**: put it on a small cloud server with a public IP using `scripts/server-setup.sh`, and GitHub Actions redeploys automatically on every push to `main`. GitHub by itself cannot host this, because it has no public DNS (UDP 53) and no always-on process.

### Always-on hosting on Linux (systemd)
`contrib/pspstore.service` is an example unit. It runs as a normal user with `AmbientCapabilities=CAP_NET_BIND_SERVICE`, reads `.env` and restarts on failure. Edit `User`/paths, run `./run.sh` once to create `.venv` and `certs/`, then:
`sudo cp contrib/pspstore.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now pspstore` (logs: `journalctl -u pspstore -f`).

To add content, place files in `content/` and insert rows into `products` (`data/store.db`). Place an official update `EBOOT.PBP` at `content/firmware/EBOOT.PBP` to serve updates.
Environment variables: `PSP_SERVER_IP`, `PSP_DNS_UPSTREAM`, `PSP_NP_ENV` (default `np`), `PSP_HTTP_PORT`, `PSP_HTTPS_PORT`, `PSP_DNS_PORT`, `PSP_DB_PATH`, `PSP_CONTENT_DIR`, `PSP_CERT_DIR`, `PSP_LATEST_FW`, `PSP_REDIRECT_ZONES`.
Tests: `.venv/bin/python -m pytest` (from the repo root).

## PSP setup (OFW 6.60/6.61)
Settings > Network Settings > Infrastructure Mode > [New Connection] (or edit an existing one) > SSID/security as usual > Address Settings: **Custom** > IP Address Setting: Automatic > DNS Setting: **Manual** > Primary DNS = `PSP_SERVER_IP`, Secondary DNS = `0.0.0.0` (a real secondary would bypass the redirect) > Proxy: Do Not Use > Save. Run "Test Connection": it fetches `fj00.psp.update.playstation.org/networktest/trial.txt` from this server. Then open the PlayStation Store icon on the XMB.

## Honest status
This has **not been tested on a real PSP**. What was verified: 14 automated tests (DNS redirection, auth, the commerce2 purchase flow with wallet/cart/entitlement, Range downloads, the storefront, the update list, cert generation and the `CA_LIST.cer` builder) plus a live TLS handshake (TLS 1.0 + AES-CBC-SHA, the PSP's cipher profile), all on Linux.

**TLS is the one hard constraint, and it is now fully analysed from the decrypted 6.61 firmware** (see [docs/TLS.md](docs/TLS.md)):
- The sign-in and Store modules (`np_auth`, `np_commerce2`) do the **default** certificate verification and **never disable the hostname check** — confirmed from their import tables. So an **unmodified (OFW) PSP will reject** any cert we can present for `*.playstation.net`, because no trusted-but-public CA will issue one for a domain we don't own. This is a hard wall on OFW, by design.
- The firmware trust store (`flash0:/data/cert/CA_LIST.cer`) still contains **31 valid roots** (DigiCert, GoDaddy/Starfield G2, GlobalSign, VeriSign, …).
- **On a CFW console**, add our Root CA to `CA_LIST.cer` with `scripts/make_ca_list.py` and native HTTPS becomes trusted. This is the real path to a fully working native Store.
- The plain-HTTP endpoints (NSX top, CDN, update list, network test, downloads) and the `/store/` browser storefront work on OFW without any of this.

See [docs/PROTOCOL.md](docs/PROTOCOL.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
