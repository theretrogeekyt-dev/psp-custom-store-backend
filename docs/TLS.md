# TLS / certificates: what is and is not possible with DNS alone

**Evidence from the decrypted firmware 6.61 (from the uploaded 661.PBP):**
- Sign-in (`https://auth.%s.ac.playstation.net/nav/auth`, np_core.prx) uses HTTPS.
- The commerce2 store API (`https://native.%s.ac.playstation.net/native/...`, port 443, np_commerce2.prx) uses HTTPS.
- DRM (`https://commerce.%s.ac.playstation.net/{cap,cdp,kdp}.m` and `https://account.%s.ac.playstation.net/ecomm/ingame/...`) uses HTTPS.
- The secure NSX URLs (`https://nsx.sec.%s.dl...`, `https://nsx-e.sec.%s.dl...`) use HTTPS.
- The firmware ships a fixed root store at `flash0:/data/cert/CA_LIST.cer`, loaded by `kd/cert_loader.prx` and used by `kd/libssl.prx`.

**Consequences:**
1. DNS sends the PSP to this server. The PSP then checks the server certificate against CA_LIST.cer. The CA made by `scripts/gen_certs.py` is not in that list. Adding it would mean writing to flash0, which needs CFW or plugins, and those were excluded by the requirements. **So with DNS alone, an unmodified PSP is expected to reject the HTTPS endpoints.** This was not confirmed on hardware (no PSP was available). We have not checked whether the PSP's libssl verifies host names, expiry or chains strictly; that would need deeper analysis of libssl.prx.
2. Certificates from public CAs cannot be issued for `playstation.net`. The roots in CA_LIST.cer are 2000s-era (VeriSign/Thawte/Cybertrust style) and mostly expired or retired.
3. The PSP's libssl predates TLS 1.2. The HTTPS server therefore enables TLS 1.0 and `@SECLEVEL=0` ciphers if the local OpenSSL allows it. Modern OpenSSL builds may still refuse some legacy suites.
4. The following work without TLS: the plain-HTTP endpoints (`http://nsx-e.%s.dl.playstation.net/nsx/psp`, `/cdn/`, update list, network test, downloads) and the `/store/` HTML storefront. The storefront can be opened through the PSP's Internet Browser, which accepts user-confirmed certificate warnings and HTTP.

The HTTPS server and cert script are still provided. They let you test with emulators and other clients, and they would work for any PSP environment where the root store is already trusted.
