import os, pytest
from dnslib import DNSRecord
from pspstore import db, dns_server, config
from pspstore.web import create_app

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONTENT_DIR", os.path.join(os.path.dirname(__file__), "..", "content"))
    conn = db.connect(":memory:"); db.create_account(conn, "user@x", "pw", "tester", wallet_cents=600)
    return create_app(conn).test_client()

def test_dns_redirect_and_zones():
    for h in ["auth.np.ac.playstation.net", "nsx-e.np.dl.playstation.net", "native.np.ac.playstation.net",
              "fus01.psp.update.playstation.org", "fj00.psp.update.playstation.org"]:
        r = DNSRecord.parse(dns_server.resolve(DNSRecord.question(h).pack(), server_ip="10.0.0.5"))
        assert str(r.rr[0].rdata) == "10.0.0.5" and r.header.aa
    assert not dns_server.is_redirected("example.com")
    assert not dns_server.is_redirected("evilplaystation.net")

def test_nav_auth(client):
    assert client.post("/nav/auth", data={"loginid": "user@x", "password": "bad"}).headers["X-I-5-Status"].startswith("NG")
    r = client.post("/nav/auth", data={"loginid": "user@x", "password": "pw", "serviceid": "IV0001"})
    assert r.status_code == 200 and r.mimetype == "application/x-i-5-ticket"

def test_native_purchase_flow(client):
    r = client.post("/native/store/crSess.action", data={"username": "user@x", "password": "pw"})
    assert b"session id" in r.data
    assert b"HOMEBREW" in client.get("/native/store/getCat.action").data
    assert b"HB0002" in client.get("/native/store/getCat.action?categoryId=HOMEBREW").data
    assert b'balance="600"' in client.get("/native/store/getWal.action").data
    client.post("/native/store/addCart.action", data={"skuId": "HB0002-SKU"})
    assert b'total="500"' in client.get("/native/store/getCart.action").data
    assert b'ok="1"' in client.post("/native/store/purPrev.action").data
    assert b'balance="100"' in client.get("/native/store/getWal.action").data
    r = client.get("/native/store/getDrm.action?productId=HB0002")
    url = r.data.decode().split('url="')[1].split('"')[0]
    d = client.get(url.split("localhost")[1]); assert d.data == b"paid sample\n"
    d = client.get(url.split("localhost")[1], headers={"Range": "bytes=0-3"}); assert d.status_code == 206 and d.data == b"paid"

def test_insufficient_funds_and_auth_required(client):
    assert client.get("/native/store/getWal.action").status_code == 401
    conn = client.application.config["DB"]; aid = db.create_account(conn, "poor@x", "pw")
    assert db.purchase(conn, aid, "HB0002") == (False, "insufficient funds")

def test_storefront_html(client):
    assert b"Homebrew" in client.get("/store/").data
    assert client.post("/store/buy/HB0001").status_code == 302
    client.post("/store/login", data={"login": "user@x", "password": "pw"})
    r = client.post("/store/buy/HB0001"); assert "/store/download/HB0001" in r.headers["Location"]
    assert b"Sample Homebrew" in client.get("/store/downloads").data

def test_update_list_and_nettest(client):
    r = client.get("/update/psp/list2/us/psp-updatelist.txt")
    assert b'system_version="06.61"' in r.data
    assert client.get("/networktest/trial.txt").status_code == 200
    assert b"<nsx" in client.get("/nsx/psp?sid=1&t=0&c=us&l=1").data
