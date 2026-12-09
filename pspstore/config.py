import os

def _load_dotenv(path):
    """Minimal KEY=VALUE loader (no dependency). Real environment variables take precedence."""
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            if key.startswith("export "):
                key = key[7:].strip()
            os.environ.setdefault(key, val.strip().strip('"').strip("'"))

_load_dotenv(os.environ.get("PSP_ENV_FILE", ".env"))

def _env(name, default):
    return os.environ.get(name, default)

SERVER_IP = _env("PSP_SERVER_IP", "127.0.0.1")
NP_ENV = _env("PSP_NP_ENV", "np")  # value substituted for %s in firmware URL templates
DNS_PORT = int(_env("PSP_DNS_PORT", "53"))
DNS_UPSTREAM = _env("PSP_DNS_UPSTREAM", "1.1.1.1")
HTTP_PORT = int(_env("PSP_HTTP_PORT", "80"))
HTTPS_PORT = int(_env("PSP_HTTPS_PORT", "443"))
DB_PATH = _env("PSP_DB_PATH", "data/store.db")
CONTENT_DIR = _env("PSP_CONTENT_DIR", "content")
CERT_DIR = _env("PSP_CERT_DIR", "certs")
LATEST_FW = _env("PSP_LATEST_FW", "6.61")

# Public-resolver hardening (see docs/HOSTING.md).
DNS_FORWARD_MODE = _env("DNS_FORWARD_MODE", "all").lower()  # "all" or "sony-only"
DNS_ALLOWED_CLIENTS = [c.strip() for c in _env("DNS_ALLOWED_CLIENTS", "").split(",") if c.strip()]
DNS_RATE_QPS = float(_env("DNS_RATE_QPS", "20"))      # sustained queries/second per client IP
DNS_RATE_BURST = float(_env("DNS_RATE_BURST", "60"))  # burst size per client IP

# Sony zones whose names were found in the decrypted 6.61 firmware (see docs/PROTOCOL.md).
REDIRECT_ZONES = [z.strip().lower() for z in _env(
    "PSP_REDIRECT_ZONES",
    "ac.playstation.net,dl.playstation.net,psp.update.playstation.org,"
    "playstation.net,playstation.org,dnas.playstation.org").split(",") if z.strip()]
