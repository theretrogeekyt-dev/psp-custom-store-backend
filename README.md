# PSP Custom Store Backend

A self-hosted replacement backend for the PSP's built-in **PlayStation Store** icon. It uses **DNS redirection only**: no plugins, no CFW, no patched firmware. Python 3.11, Flask, dnslib and SQLite.

## Components
- `pspstore/dns_server.py`: answers every Sony zone found in firmware 6.61 (`*.ac.playstation.net`, `*.dl.playstation.net`, `*.psp.update.playstation.org`, `*.playstation.net/.org`) with `PSP_SERVER_IP`. All other names are forwarded to `PSP_DNS_UPSTREAM`.
- `pspstore/web.py`: HTTP and HTTPS endpoints at the exact paths recovered from the firmware. These cover NP auth `/nav/auth`, the commerce2 `/native/<svc>/<action>.action` calls, the NSX catalog entry points `/nsx/psp` and `/nsx/sec/...`, the DRM endpoints `cdp.m`/`kdp.m`/`cap.m`/`startDownloadDRM`, the CDN path `/cdn/...`, the firmware update list `/update/psp/list2/<rg>/...` and the network test `/networktest/trial.txt`. A 480x272 HTML storefront lives at `/store/`.
- `pspstore/db.py`: SQLite catalog, accounts (PBKDF2), sessions, cart, a wallet that holds server-side credit only, entitlements and one-time download tokens. Downloads support HTTP Range so they can resume.
- `scripts/gen_certs.py`: generates a custom CA and a wildcard server certificate. **Read [docs/TLS.md](docs/TLS.md) first.**

## Run
```sh
PSP_SERVER_IP=192.168.1.50 docker compose up -d --build
docker compose exec pspstore python -m pspstore add-user me@example.com secret 1000
```
To add content, place files in `content/` and insert rows into `products` (`data/store.db`). Place an official update `EBOOT.PBP` at `content/firmware/EBOOT.PBP` to serve updates.
Environment variables: `PSP_SERVER_IP`, `PSP_DNS_UPSTREAM`, `PSP_NP_ENV` (default `np`), `PSP_HTTP_PORT`, `PSP_HTTPS_PORT`, `PSP_DNS_PORT`, `PSP_DB_PATH`, `PSP_CONTENT_DIR`, `PSP_CERT_DIR`, `PSP_LATEST_FW`, `PSP_REDIRECT_ZONES`.
Tests: `pip install -r requirements.txt && python -m pytest`.

## PSP setup (OFW 6.60/6.61)
Settings > Network Settings > Infrastructure Mode > [New Connection] (or edit an existing one) > SSID/security as usual > Address Settings: **Custom** > IP Address Setting: Automatic > DNS Setting: **Manual** > Primary DNS = `PSP_SERVER_IP`, Secondary DNS = `0.0.0.0` (a real secondary would bypass the redirect) > Proxy: Do Not Use > Save. Run "Test Connection": it fetches `fj00.psp.update.playstation.org/networktest/trial.txt` from this server. Then open the PlayStation Store icon on the XMB.

## Honest status
This has **not been tested on a real PSP**. Here is what was verified: 6 automated tests (DNS redirection, auth, the commerce2 purchase flow with wallet/cart/entitlement, Range downloads, the storefront and the update list) and a cert generation run, all on Linux. **The PSP's native store talks to its sign-in, commerce and NSX-secure endpoints over HTTPS and checks certificates against its built-in root list.** Because of that, an unmodified PSP may refuse those connections no matter what DNS says; see docs/TLS.md. The plain-HTTP endpoints (NSX top, CDN, update list, network test, downloads) do not have this problem. See [docs/PROTOCOL.md](docs/PROTOCOL.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
