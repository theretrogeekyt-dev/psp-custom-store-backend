"""Generate a custom CA and a server cert covering every redirected Sony hostname pattern.

NOTE: an unmodified PSP only trusts the roots in flash0:/data/cert/CA_LIST.cer. This CA
cannot be added to the PSP by DNS means; see docs/TLS.md."""
import datetime, os, sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

out = sys.argv[1] if len(sys.argv) > 1 else "certs"; os.makedirs(out, exist_ok=True)
env = os.environ.get("PSP_NP_ENV", "np")
names = [f"*.{env}.ac.playstation.net", f"*.{env}.dl.playstation.net", f"*.sec.{env}.dl.playstation.net",
         "*.dl.playstation.net", "*.psp.update.playstation.org", "*.playstation.net", "*.playstation.org"]
now = datetime.datetime.now(datetime.timezone.utc)
def save(name, obj, key=False):
    with open(os.path.join(out, name), "wb") as f:
        f.write(obj.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption()) if key else obj.public_bytes(serialization.Encoding.PEM))
# 1024/2048-bit RSA + SHA-1 is what 2006-era PSP libssl is expected to handle; SHA-256 support is unverified.
ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "PSP Custom Store Root CA")])
ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
      .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
      .not_valid_after(now + datetime.timedelta(days=3650))
      .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True).sign(ca_key, hashes.SHA256()))
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
crt = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])]))
       .issuer_name(ca_name).public_key(key.public_key()).serial_number(x509.random_serial_number())
       .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=825))
       .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in names]), critical=False)
       .sign(ca_key, hashes.SHA1() if os.environ.get("PSP_CERT_SHA1") else hashes.SHA256()))
save("ca.key", ca_key, True); save("ca.crt", ca); save("server.key", key, True); save("server.crt", crt)
with open(os.path.join(out, "ca.der"), "wb") as f: f.write(ca.public_bytes(serialization.Encoding.DER))
print("wrote", out)
