import hashlib, os, secrets, sqlite3, time
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories(id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'game');
CREATE TABLE IF NOT EXISTS products(id TEXT PRIMARY KEY, category_id TEXT REFERENCES categories(id),
  sku_id TEXT UNIQUE NOT NULL, title_id TEXT, name TEXT NOT NULL, publisher TEXT, description TEXT,
  price_cents INTEGER NOT NULL DEFAULT 0, file_name TEXT NOT NULL, content_type TEXT NOT NULL DEFAULT 'application/octet-stream');
CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY, login TEXT UNIQUE NOT NULL, pw_hash TEXT NOT NULL, salt TEXT NOT NULL,
  online_id TEXT NOT NULL, wallet_cents INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, account_id INTEGER, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cart(account_id INTEGER, sku_id TEXT, PRIMARY KEY(account_id, sku_id));
CREATE TABLE IF NOT EXISTS entitlements(account_id INTEGER, product_id TEXT, purchased REAL, PRIMARY KEY(account_id, product_id));
CREATE TABLE IF NOT EXISTS downloads(token TEXT PRIMARY KEY, account_id INTEGER, product_id TEXT, created REAL);
"""

def connect(path=None):
    path = path or config.DB_PATH
    if path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    c = sqlite3.connect(path, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c

def hash_pw(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000).hex()

def create_account(c, login, pw, online_id=None, wallet_cents=0):
    salt = secrets.token_hex(8)
    cur = c.execute("INSERT INTO accounts(login,pw_hash,salt,online_id,wallet_cents) VALUES(?,?,?,?,?)",
                    (login, hash_pw(pw, salt), salt, online_id or login.split("@")[0][:16], wallet_cents))
    c.commit(); return cur.lastrowid

def check_login(c, login, pw):
    r = c.execute("SELECT * FROM accounts WHERE login=?", (login,)).fetchone()
    if r and secrets.compare_digest(r["pw_hash"], hash_pw(pw, r["salt"])):
        return r
    return None

def new_session(c, account_id=None):
    t = secrets.token_hex(16)
    c.execute("INSERT INTO sessions VALUES(?,?,?)", (t, account_id, time.time())); c.commit(); return t

def session(c, token):
    if not token: return None
    return c.execute("SELECT s.token, a.* FROM sessions s LEFT JOIN accounts a ON a.id=s.account_id WHERE s.token=?",
                     (token,)).fetchone()

def bind_session(c, token, account_id):
    c.execute("UPDATE sessions SET account_id=? WHERE token=?", (account_id, token)); c.commit()

def purchase(c, account_id, product_id):
    """Atomically debit wallet and grant entitlement. Returns (ok, message)."""
    p = c.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not p: return False, "unknown product"
    if c.execute("SELECT 1 FROM entitlements WHERE account_id=? AND product_id=?", (account_id, product_id)).fetchone():
        return True, "already owned"
    with c:
        cur = c.execute("UPDATE accounts SET wallet_cents=wallet_cents-? WHERE id=? AND wallet_cents>=?",
                        (p["price_cents"], account_id, p["price_cents"]))
        if cur.rowcount != 1: return False, "insufficient funds"
        c.execute("INSERT INTO entitlements VALUES(?,?,?)", (account_id, product_id, time.time()))
        c.execute("DELETE FROM cart WHERE account_id=? AND sku_id=?", (account_id, p["sku_id"]))
    return True, "purchased"

def download_token(c, account_id, product_id):
    t = secrets.token_urlsafe(18)
    c.execute("INSERT INTO downloads VALUES(?,?,?,?)", (t, account_id, product_id, time.time())); c.commit(); return t

def seed_demo(c):
    if c.execute("SELECT COUNT(*) FROM categories").fetchone()[0]: return
    c.executemany("INSERT INTO categories VALUES(?,?,?)", [("HOMEBREW", "Homebrew", "game"), ("DEMOS", "Demos", "game")])
    c.executemany("INSERT INTO products VALUES(?,?,?,?,?,?,?,?,?,?)", [
        ("HB0001", "HOMEBREW", "HB0001-SKU", "HBRW00001", "Sample Homebrew", "Community",
         "Freely redistributable sample content.", 0, "sample_free.bin", "application/octet-stream"),
        ("HB0002", "HOMEBREW", "HB0002-SKU", "HBRW00002", "Sample Paid Item", "Community",
         "Purchased with server-side wallet credit (no real money).", 500, "sample_paid.bin", "application/octet-stream")])
    c.commit()
