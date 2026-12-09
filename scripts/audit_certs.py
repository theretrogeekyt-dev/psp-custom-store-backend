"""Read-only certificate audit. Never modifies firmware or certificate files."""
import argparse
import datetime
import pathlib
import re
import ssl
from cryptography import x509
from cryptography.hazmat.primitives import serialization, hashes

def certificates(path):
    data = pathlib.Path(path).read_bytes()
    blocks = re.findall(rb"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", data, re.S)
    return [x509.load_pem_x509_certificate(b) for b in blocks] if blocks else [x509.load_der_x509_certificate(data)]

def audit(args):
    now = datetime.datetime.now(datetime.timezone.utc)
    failed = False
    for path in (args.cert, args.roots, args.chain):
        if not path:
            continue
        try:
            certs = certificates(path)
            print(f"{path}: {len(certs)} certificate(s)")
            for c in certs:
                start = getattr(c, "not_valid_before_utc", None) or c.not_valid_before.replace(tzinfo=datetime.timezone.utc)
                end = getattr(c, "not_valid_after_utc", None) or c.not_valid_after.replace(tzinfo=datetime.timezone.utc)
                valid = start <= now <= end
                print(f"  {'VALID DATE' if valid else 'INVALID DATE'} {c.subject.rfc4514_string()} expires={end.isoformat()}")
                print("  SHA256:", c.fingerprint(hashes.SHA256()).hex())
                if not valid and path != args.roots:
                    failed = True
        except (OSError, ValueError) as exc:
            print(f"ERROR {path}: {exc}")
            failed = True
    try:
        leaf = certificates(args.cert)[0]
        key = serialization.load_pem_private_key(pathlib.Path(args.key).read_bytes(), password=None)
        def public(obj):
            return obj.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        match = public(leaf.public_key()) == public(key.public_key())
        print("Certificate/key match:", match)
        failed |= not match
    except (OSError, ValueError, TypeError) as exc:
        print("Key check failed:", exc)
        failed = True
    print("OpenSSL:", ssl.OPENSSL_VERSION)
    print("Date validity and key matching do not establish OFW trust.")
    return int(failed)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cert", default="certs/server.crt")
    parser.add_argument("--key", default="certs/server.key")
    parser.add_argument("--roots", help="Read-only copy of firmware CA_LIST.cer")
    parser.add_argument("--chain", help="Optional intermediate certificate bundle")
    raise SystemExit(audit(parser.parse_args()))
