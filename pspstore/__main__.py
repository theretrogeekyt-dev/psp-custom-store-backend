"""Run DNS + HTTP + HTTPS servers:  python -m pspstore [serve|add-user LOGIN PASSWORD [WALLET_CENTS]]"""
import logging, os, ssl, sys, threading
from werkzeug.serving import make_server
from . import config, db, dns_server
from .web import create_app

def _resolve_cert_paths():
    """Explicit PSP_TLS_* overrides win; otherwise fall back to CERT_DIR/server.{crt,key}."""
    if config.TLS_CERT and config.TLS_KEY:
        return config.TLS_CERT, config.TLS_KEY, (config.TLS_CHAIN or None)
    return (os.path.join(config.CERT_DIR, "server.crt"),
            os.path.join(config.CERT_DIR, "server.key"), None)

def _log_cert_identity(crt_path):
    """Print the SANs/expiry of the loaded cert so a mismatch with the PSP hostnames is obvious."""
    try:
        from cryptography import x509
        c = x509.load_pem_x509_certificate(open(crt_path, "rb").read())
        try:
            sans = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
        except x509.ExtensionNotFound:
            sans = []
        logging.info("TLS cert %s  not_after=%s  SAN=%s", crt_path,
                     c.not_valid_after_utc.date() if hasattr(c, "not_valid_after_utc") else c.not_valid_after.date(),
                     ",".join(sans) or "(none)")
    except Exception as e:  # cryptography missing or unparseable cert is non-fatal
        logging.info("TLS cert %s loaded (identity not inspected: %s)", crt_path, e)

def tls_context():
    crt, key, chain = _resolve_cert_paths()
    if not (os.path.exists(crt) and os.path.exists(key)):
        logging.warning("no certs at %s / %s; HTTPS disabled (run scripts/gen_certs.py "
                        "or set PSP_TLS_CERT/PSP_TLS_KEY)", crt, key); return None
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    try:  # PSP firmware libssl predates TLS 1.2: allow legacy protocol/ciphers if local OpenSSL permits
        ctx.minimum_version = ssl.TLSVersion.TLSv1
        ctx.set_ciphers("ALL:@SECLEVEL=0")
    except (ValueError, ssl.SSLError) as e:
        logging.warning("could not enable legacy TLS: %s", e)
    # When a leaf + separate intermediate chain are supplied, concatenate so the PSP
    # receives the full path up to a CA_LIST.cer root. load_cert_chain reads leaf-first.
    if chain and os.path.exists(chain):
        import tempfile
        fd, bundle = tempfile.mkstemp(suffix=".pem", dir=os.environ.get("TMPDIR") or None)
        with os.fdopen(fd, "wb") as out:
            out.write(open(crt, "rb").read()); out.write(b"\n"); out.write(open(chain, "rb").read())
        ctx.load_cert_chain(bundle, key); os.unlink(bundle)
    else:
        ctx.load_cert_chain(crt, key)
    _log_cert_identity(crt); return ctx

def main(argv):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if argv[:1] == ["add-user"]:
        conn = db.connect(); db.create_account(conn, argv[1], argv[2], wallet_cents=int(argv[3]) if len(argv) > 3 else 0)
        print("created", argv[1]); return
    app = create_app()
    servers = [make_server("0.0.0.0", config.HTTP_PORT, app, threaded=True)]
    ctx = tls_context()
    if ctx: servers.append(make_server("0.0.0.0", config.HTTPS_PORT, app, threaded=True, ssl_context=ctx))
    for s in servers: threading.Thread(target=s.serve_forever, daemon=True).start()
    logging.info("HTTP :%s HTTPS :%s redirect-IP %s", config.HTTP_PORT, config.HTTPS_PORT if ctx else "off", config.SERVER_IP)
    dns_server.serve(block=True)

if __name__ == "__main__":
    main(sys.argv[1:])
