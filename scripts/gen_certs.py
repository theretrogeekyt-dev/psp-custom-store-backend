"""Generate a custom Root CA + server (leaf) certificate covering the exact hostnames the
PSP's native sign-in and Store connect to over HTTPS.

Hostnames are taken from the decrypted 6.61 firmware (np environment):
    auth.np.ac.playstation.net      (sign-in,  np_core/np_auth)
    commerce.np.ac.playstation.net  (DRM,      np_commerce2)
    account.np.ac.playstation.net   (ecomm)
    mds.np.ac.playstation.net       (metadata)
    native.np.ac.playstation.net    (store API, historical template)
    nsx.sec.np.dl.playstation.net   (secure NSX)
    nsx-e.sec.np.dl.playstation.net (secure NSX)

IMPORTANT (see docs/TLS.md): the firmware proves np_auth/np_commerce2 do the DEFAULT TLS
verification and never disable the hostname (CN) check, so an unmodified PSP will reject
this certificate -- its root is not in flash0:/data/cert/CA_LIST.cer. This pair is for:
  * emulators / test clients, and
  * consoles where our Root CA has been added to CA_LIST.cer with CFW
    (use scripts/make_ca_list.py to build that file)."""
import datetime, os, sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID

out = sys.argv[1] if len(sys.argv) > 1 else "certs"
os.makedirs(out, exist_ok=True)
existing = [n for n in ("ca.key", "ca.crt", "server.key", "server.crt", "ca.der") if os.path.lexists(os.path.join(out, n))]
if existing:
    raise SystemExit("Refusing to overwrite certificate material: " + ", ".join(existing))
env = os.environ.get("PSP_NP_ENV", "np")

# Explicit hostnames the firmware connects to, plus wildcards that cover each sub-zone.
# Old SSL stacks match one label per '*', so "*.np.ac.playstation.net" covers
# auth/commerce/account/mds/native.np.ac.playstation.net, and "*.sec.np.dl.playstation.net"
# covers nsx/nsx-e.sec.np.dl.playstation.net.
hosts = [f"auth.{env}.ac.playstation.net", f"commerce.{env}.ac.playstation.net",
         f"account.{env}.ac.playstation.net", f"mds.{env}.ac.playstation.net",
         f"native.{env}.ac.playstation.net",
         f"nsx.sec.{env}.dl.playstation.net", f"nsx-e.sec.{env}.dl.playstation.net",
         f"nsx-e.{env}.dl.playstation.net", f"{env}.dl.playstation.net"]
wildcards = [f"*.{env}.ac.playstation.net", f"*.sec.{env}.dl.playstation.net",
             f"*.{env}.dl.playstation.net", "*.dl.playstation.net",
             "*.psp.update.playstation.org", "*.playstation.net", "*.playstation.org"]
names = hosts + wildcards
now = datetime.datetime.now(datetime.timezone.utc)
# SHA-1 is what 2006-era PSP libssl is known to handle; SHA-256 support is unverified on OFW.
# Default to SHA-256 (modern clients/CFW); set PSP_CERT_SHA1=1 for maximum OFW-era compatibility.
digest = hashes.SHA1() if os.environ.get("PSP_CERT_SHA1") else hashes.SHA256()

def save(name, obj, key=False):
    fd = os.open(os.path.join(out, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600 if key else 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(obj.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption()) if key else obj.public_bytes(serialization.Encoding.PEM))

# ---- Root CA ----
ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ca_name = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PSP Custom Store"),
                     x509.NameAttribute(NameOID.COMMON_NAME, "PSP Custom Store Root CA")])
ca_ski = x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key())
ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
      .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
      .not_valid_before(now - datetime.timedelta(days=1))
      .not_valid_after(now + datetime.timedelta(days=3650))
      .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
      .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False,
          key_encipherment=False, data_encipherment=False, key_agreement=False,
          key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
      .add_extension(ca_ski, critical=False)
      .sign(ca_key, digest))

# ---- Server (leaf) ----
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
leaf_cn = f"*.{env}.ac.playstation.net"   # primary host family (sign-in + store API)
crt = (x509.CertificateBuilder()
       .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, leaf_cn)]))
       .issuer_name(ca_name).public_key(key.public_key()).serial_number(x509.random_serial_number())
       .not_valid_before(now - datetime.timedelta(days=1))
       .not_valid_after(now + datetime.timedelta(days=825))
       .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in names]), critical=False)
       .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
       .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False,
           key_encipherment=True, data_encipherment=False, key_agreement=False,
           key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
       .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
       .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
       .add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ca_ski), critical=False)
       .sign(ca_key, digest))

save("ca.key", ca_key, True); save("ca.crt", ca)
save("server.key", key, True); save("server.crt", crt)
with open(os.path.join(out, "ca.der"), "xb") as f:
    f.write(ca.public_bytes(serialization.Encoding.DER))
print("wrote", out, "- leaf CN", leaf_cn, "- digest", digest.name)
print("SAN:", ", ".join(names))
