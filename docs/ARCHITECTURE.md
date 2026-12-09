# Architecture
```
PSP --DNS(udp/53)--> dns_server  (Sony zones -> PSP_SERVER_IP, rest -> upstream)
PSP --HTTP :80 / HTTPS :443 (Host: auth.np.ac..., native.np.ac..., nsx-e.np.dl..., fXX.psp.update...) --> Flask app
                                         |-- db.py (SQLite: categories, products, accounts, sessions, cart, entitlements, downloads)
                                         `-- content/ (files served via one-time /dl/<token>, Range-capable)
```
- One plain-Python process (`python -m pspstore`, started directly, via `run.sh`/`run.bat`, or the systemd unit in `contrib/`) runs the UDP DNS server, the HTTP server and, if certs exist, the HTTPS server. Paths in config (`data/`, `content/`, `certs/`, `.env`) are relative to the working directory.
- Routing is by path. Host names differ per service but the paths do not collide.
- Sessions use the `SESSIONID` cookie, or the `sid`/`session` parameter (the NSX URLs carry `sid=`).
- Purchases run in a single SQLite transaction: the wallet debit is guarded by a `wallet_cents >= price` check, the entitlement is inserted and the item is removed from the cart.
- The wallet is server-side credit for a private/homebrew catalog. No real payment processing is done.
