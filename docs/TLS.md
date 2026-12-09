# TLS / certificates: what the PSP firmware actually requires

This is the single hardest constraint in the whole project. The analysis below is taken
directly from the **decrypted 6.61 firmware** (from the uploaded `661.PBP`, extracted to the
flash0 image), not from guesswork. Where something could not be confirmed on real hardware it
is marked **UNVERIFIED**.

## 1. How the PSP verifies HTTPS

- The firmware loads its root store from **`flash0:/data/cert/CA_LIST.cer`**, via
  `kd/cert_loader.prx` (`sceCertLoader`), and TLS is done by `kd/libssl.prx` (`sceSsl`, a
  2000s-era OpenSSL derivative — strings show `TLSv1`, `TLSv1/SSLv3`, `ssl/ssl_cert.c`,
  `Eric Young`). It predates TLS 1.2.
- `CA_LIST.cer` is PEM text (CRLF), each certificate preceded by a `#<label>` line.
- **The native apps do full default verification.** Import-table analysis of the decrypted
  modules shows:
  - `np_auth.prx` (sign-in) and `np_commerce2.prx` (Store API / DRM) call the base
    `sceHttp` functions (`sceHttpCreateConnection`, `sceHttpCreateRequest`,
    `sceHttpSendRequest`) with full `https://` URLs.
  - **Neither module references any of the verification-control functions**
    (`sceHttpsDisableOption`, `sceHttpsEnableOption`, `sceHttpsSetSslCallback`,
    `sceHttpsDisableOptionPrivate`). Those NIDs appear **only** as *exports* of
    `libhttp.prx`, never as imports of the Store/sign-in modules.
  - Consequence: the apps do **not** turn off server verification or the **hostname (CN)
    check**. The default `sceHttps` behaviour — chain to a `CA_LIST.cer` root **and** match
    the requested hostname, plus validity dates — is in force.

## 2. The hostnames the PSP connects to (np environment)

From the firmware URL templates (`%s` = `np`):

| Purpose            | Host                                  | Scheme |
|--------------------|---------------------------------------|--------|
| Sign-in           | `auth.np.ac.playstation.net/nav/auth` | HTTPS  |
| Store API / DRM   | `commerce.np.ac.playstation.net`      | HTTPS  |
| E-commerce account| `account.np.ac.playstation.net`       | HTTPS  |
| Metadata          | `mds.np.ac.playstation.net`           | HTTPS  |
| Store API (alt)   | `native.np.ac.playstation.net`        | HTTPS  |
| Secure NSX        | `nsx.sec.np.dl.playstation.net`, `nsx-e.sec.np.dl.playstation.net` | HTTPS |
| NSX / list / CDN  | `nsx-e.np.dl.playstation.net`, `%s.dl.playstation.net` | HTTP |

`scripts/gen_certs.py` issues a leaf whose CN is `*.np.ac.playstation.net` and whose SAN
covers every host above, so the certificate itself is correct for the hostname check.

## 3. What is in CA_LIST.cer (from this firmware)

48 roots. **31 are still valid today**, including CAs that still issue certificates:

- **DigiCert Global Root CA**, DigiCert Assured ID, DigiCert High Assurance EV (to 2031)
- **GoDaddy Root G2**, **Starfield Root G2**, **Starfield Services Root G2** (to 2037)
- **GlobalSign Root CA** (2028) and **GlobalSign Root CA - R3** (2029)
- Multiple **VeriSign** Class 1-4 primaries and the Universal Root (2028-2037)
- **Comodo AAA**, **Entrust G2**, **SECOM RootCA2**, **StartCom** G1/G2
- 5 Sony **SCEI DNAS Root** certs (to 2037)

17 roots have already expired (GeoTrust Global, Equifax, old Thawte, Baltimore CyberTrust,
AddTrust External, RSA Secure Server, etc.).

## 4. Can native HTTPS work on an UNMODIFIED PSP (OFW)?

**No — not for the Sony hostnames, and this is a hard wall:**

- A public CA that is still in the trust list (DigiCert, GoDaddy, GlobalSign, …) **will not
  issue a certificate for `*.playstation.net`**, because you cannot pass domain-control
  validation for a domain you do not own. So you cannot obtain a *publicly trusted* cert that
  also passes the PSP's **hostname check** for `auth.np.ac.playstation.net`.
- A self-signed `*.np.ac.playstation.net` cert (what `gen_certs.py` makes) passes the hostname
  check but **fails the chain check**, because our Root CA is not in `CA_LIST.cer`.
- A real cert for a domain you *do* own (e.g. from GoDaddy) passes the chain check but **fails
  the hostname check** (CN/SAN ≠ `auth.np.ac.playstation.net`). Since the apps don't disable
  the CN check, this is rejected too.

There is no combination that satisfies both chain **and** hostname on OFW. (Not hardware-
confirmed, but this follows directly from the firmware evidence above.)

### What DOES work on OFW
The plain-HTTP paths, which skip TLS entirely:
`http://nsx-e.np.dl.playstation.net/nsx/psp`, the update list, `/cdn/`, the network test,
downloads, and the `/store/` HTML storefront (open it in the PSP Internet Browser, which lets
you accept a certificate warning or use HTTP).

## 5. Making native HTTPS work WITH CFW (the real path)

If the console runs Custom Firmware (or any flash0-writing plugin) you can add our Root CA to
the trust store. Then the self-signed `*.np.ac.playstation.net` leaf satisfies **both** checks.

```bash
# 1. Generate our CA + matching server cert (SAN already covers the PSP hostnames)
python scripts/gen_certs.py certs

# 2. Dump your console's own flash0:/data/cert/CA_LIST.cer, then append our Root CA to it
python scripts/make_ca_list.py --base /path/to/your/CA_LIST.cer --ca certs/ca.crt --out CA_LIST.cer

# 3. Back up the original, then write CA_LIST.cer back to flash0:/data/cert/ with your CFW tools
```

Notes / warnings:
- **Always start from your own dumped `CA_LIST.cer`** (`--base`). Building a list with only our
  CA removes the ~40 real roots other network features depend on and will break them.
- Keep a backup of the original file. A bad `CA_LIST.cer` can disable the console's networking
  features. Flashing is at your own risk — `make_ca_list.py` only produces the file.
- `make_ca_list.py` preserves the base file byte-for-byte and is idempotent (re-running won't
  add our CA twice). Verified against this firmware's file (48 → 49 certs, base unchanged).

## 6. Using a real / custom certificate on the server

The server loads its cert from `certs/server.{crt,key}` by default, or from explicit paths:

```bash
PSP_TLS_CERT=/path/leaf.crt PSP_TLS_KEY=/path/leaf.key PSP_TLS_CHAIN=/path/intermediates.crt \
  python -m pspstore
```

On startup it logs the loaded cert's SAN list and expiry, so a hostname mismatch is obvious.
`PSP_TLS_CHAIN` is concatenated after the leaf so the PSP receives the full path to a root.

## 7. Legacy TLS tuning

`libssl` predates TLS 1.2, so the HTTPS server enables TLS 1.0 and `@SECLEVEL=0` ciphers when
the local OpenSSL permits.

**Verified locally** against the generated cert (server booted, handshakes driven with
`openssl s_client`):

| Client profile | Result |
|----------------|--------|
| TLS 1.0, `AES128-SHA` (RSA key exchange) | **handshake OK** |
| TLS 1.0, `AES256-SHA` (RSA key exchange) | **handshake OK** |
| TLS 1.0, `DES-CBC3-SHA` / `RC4-SHA`      | refused by modern server OpenSSL |
| TLS 1.3 default (ECDHE)                   | OK (cert served, chain untrusted as expected) |

The PSP speaks TLS 1.0 with RSA-key-exchange AES-CBC-SHA suites, so the working rows are the
ones that matter: the legacy transport itself is fine. (The only thing an OFW PSP still rejects
is the untrusted chain / hostname — section 4 — not the transport.) RC4/3DES are gone from
modern OpenSSL but the PSP also supports AES-CBC-SHA, so this is not a blocker.

Certificates are signed SHA-256 by default; set `PSP_CERT_SHA1=1` for a SHA-1 leaf if a device
rejects SHA-256 (**UNVERIFIED on hardware** — SHA-256 roots are present in `CA_LIST.cer`, so the
engine supports SHA-256, but the Store app's acceptance was not tested on a real PSP).
