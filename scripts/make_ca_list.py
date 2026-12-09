"""Build a CA_LIST.cer that the PSP firmware will load, with our Root CA added.

This is the ONLY way to make the PSP's *native* HTTPS endpoints (sign-in, Store API, DRM)
trust this backend on real hardware. The firmware loads its root store from
    flash0:/data/cert/CA_LIST.cer
via kd/cert_loader.prx and verifies every HTTPS server certificate against it
(hostname/CN check included -- see docs/TLS.md). Replacing that file requires write
access to flash0, i.e. Custom Firmware (CFW) or a flash-writing plugin.

File format (observed in 6.61 firmware): concatenated PEM certificates, each preceded by a
one-line '#<label>' comment, CRLF line endings.

Usage:
    python scripts/make_ca_list.py --base /path/to/original/CA_LIST.cer --ca certs/ca.crt --out CA_LIST.cer
    python scripts/make_ca_list.py --ca certs/ca.crt --out CA_LIST.cer        # our CA only (NOT recommended)

STRONGLY prefer --base: dump YOUR console's own flash0:/data/cert/CA_LIST.cer and append to
it, so the 40+ real roots that other PSN/SSL features rely on are preserved. Building a list
with only our CA will break every other HTTPS feature on the console.

WARNING: writing a bad CA_LIST.cer to flash0 can brick networking features. Keep a backup of
the original file. Flashing is done at your own risk with CFW tools; this script only produces
the file.
"""
import argparse, re, sys
from cryptography import x509

CRLF = "\r\n"

def load_pem_certs(text):
    return re.findall(r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", text, re.S)

def label_for(pem):
    """Reproduce the firmware's '#<label>' style: the certificate's CN (or O) in a fixed field."""
    c = x509.load_pem_x509_certificate(pem.encode())
    def attr(oid):
        v = c.subject.get_attributes_for_oid(oid)
        return v[0].value if v else ""
    from cryptography.x509.oid import NameOID
    name = attr(NameOID.COMMON_NAME) or attr(NameOID.ORGANIZATIONAL_UNIT_NAME) or attr(NameOID.ORGANIZATION_NAME) or "Certificate"
    return name.strip()

def emit(pem):
    # Normalise to CRLF and prepend the '#label' line, matching the firmware layout.
    body = CRLF.join(line.strip() for line in pem.strip().splitlines())
    return "#" + label_for(pem) + CRLF + body + CRLF

def main():
    ap = argparse.ArgumentParser(description="Build CA_LIST.cer with a custom Root CA added.")
    ap.add_argument("--base", help="original CA_LIST.cer dumped from your console (strongly recommended)")
    ap.add_argument("--ca", required=True, help="Root CA cert to add (PEM), e.g. certs/ca.crt")
    ap.add_argument("--out", default="CA_LIST.cer", help="output path")
    args = ap.parse_args()

    ca_pem = open(args.ca, "r").read()
    add = load_pem_certs(ca_pem)
    if not add:
        sys.exit(f"no certificate found in {args.ca}")

    def norm(p): return re.sub(r"\s+", "", p)

    if args.base:
        # Preserve the console's original file byte-for-byte; only append what is missing.
        base_text = open(args.base, "r", newline="").read()
        base_certs = load_pem_certs(base_text)
        if not base_certs:
            sys.exit(f"no PEM certificates found in {args.base}")
        existing = {norm(p) for p in base_certs}
        prefix = base_text if base_text.endswith(("\n", "\r")) else base_text + CRLF
        appended = [p for p in add if norm(p) not in existing]
        blob = prefix + "".join(emit(p) for p in appended)
        total = len(base_certs) + len(appended)
    else:
        print("WARNING: no --base given. The output will contain ONLY your CA and will break "
              "all other HTTPS features on the console. Dump and pass your real CA_LIST.cer.", file=sys.stderr)
        appended = add
        blob = "".join(emit(p) for p in add)
        total = len(add)

    with open(args.out, "w", newline="") as f:
        f.write(blob)
    print(f"wrote {args.out}: {total} certificate(s)")
    print("Added:", ", ".join(label_for(p) for p in appended) if appended else "(nothing new; already present)")
    print("Install (CFW only): back up flash0:/data/cert/CA_LIST.cer, then copy this file there.")

if __name__ == "__main__":
    main()
