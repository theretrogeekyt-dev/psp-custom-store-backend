"""Tests for the TLS cert generation (gen_certs.py) and the CA_LIST.cer builder (make_ca_list.py)."""
import os, subprocess, sys, datetime
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pytest.importorskip("cryptography")
from cryptography import x509

# The exact hostnames the firmware connects to over HTTPS (np environment).
PSP_HTTPS_HOSTS = [
    "auth.np.ac.playstation.net", "commerce.np.ac.playstation.net",
    "account.np.ac.playstation.net", "mds.np.ac.playstation.net",
    "nsx.sec.np.dl.playstation.net", "nsx-e.sec.np.dl.playstation.net",
]

def _run(*args, **kw):
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, **kw)

def _san(cert):
    return cert.extensions.get_extension_for_class(
        x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)

def _matches(san, host):
    """Replicate one-label wildcard matching for a DNS SAN entry."""
    for pat in san:
        if pat == host:
            return True
        if pat.startswith("*."):
            tail = pat[1:]  # ".np.ac.playstation.net"
            head = host[:-len(tail)]
            if host.endswith(tail) and head and "." not in head:
                return True
    return False

def test_gen_certs_covers_every_psp_host(tmp_path):
    out = tmp_path / "certs"
    r = _run("scripts/gen_certs.py", str(out))
    assert r.returncode == 0, r.stderr
    leaf = x509.load_pem_x509_certificate((out / "server.crt").read_bytes())
    san = _san(leaf)
    for host in PSP_HTTPS_HOSTS:
        assert _matches(san, host), f"{host} not covered by SAN {san}"
    # Leaf is an end-entity server cert, not a CA.
    bc = leaf.extensions.get_extension_for_class(x509.BasicConstraints).value
    assert bc.ca is False

def test_gen_certs_chain_and_ca(tmp_path):
    out = tmp_path / "certs"
    assert _run("scripts/gen_certs.py", str(out)).returncode == 0
    ca = x509.load_pem_x509_certificate((out / "ca.crt").read_bytes())
    assert ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is True
    # Leaf is issued by our CA.
    leaf = x509.load_pem_x509_certificate((out / "server.crt").read_bytes())
    assert leaf.issuer == ca.subject
    # openssl confirms the chain verifies.
    v = subprocess.run(["openssl", "verify", "-CAfile", str(out / "ca.crt"), str(out / "server.crt")],
                       capture_output=True, text=True)
    assert v.returncode == 0, v.stdout + v.stderr

def _make_base(path):
    """A tiny valid CA_LIST-style file with one real-looking root (self-signed), firmware format."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Existing Test Root")])
    now = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key())
         .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=3650))
         .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True).sign(k, hashes.SHA256()))
    pem = c.public_bytes(serialization.Encoding.PEM).decode()
    body = "\r\n".join(pem.strip().splitlines())
    path.write_bytes(("#Existing Test Root\r\n" + body + "\r\n").encode())

def test_make_ca_list_appends_and_preserves_base(tmp_path):
    out = tmp_path / "certs"
    assert _run("scripts/gen_certs.py", str(out)).returncode == 0
    base = tmp_path / "CA_LIST.cer"
    _make_base(base)
    base_bytes = base.read_bytes()
    result = tmp_path / "CA_LIST.out.cer"
    r = _run("scripts/make_ca_list.py", "--base", str(base), "--ca", str(out / "ca.crt"), "--out", str(result))
    assert r.returncode == 0, r.stderr
    data = result.read_bytes()
    # Base preserved byte-for-byte as a prefix; our CA appended → 2 certs total.
    assert data.startswith(base_bytes)
    assert data.count(b"BEGIN CERTIFICATE") == 2
    assert b"PSP Custom Store Root CA" in data

def test_make_ca_list_idempotent(tmp_path):
    out = tmp_path / "certs"
    assert _run("scripts/gen_certs.py", str(out)).returncode == 0
    base = tmp_path / "CA_LIST.cer"; _make_base(base)
    first = tmp_path / "f.cer"; second = tmp_path / "s.cer"
    assert _run("scripts/make_ca_list.py", "--base", str(base), "--ca", str(out / "ca.crt"), "--out", str(first)).returncode == 0
    assert _run("scripts/make_ca_list.py", "--base", str(first), "--ca", str(out / "ca.crt"), "--out", str(second)).returncode == 0
    assert second.read_bytes().count(b"BEGIN CERTIFICATE") == 2  # not added twice
