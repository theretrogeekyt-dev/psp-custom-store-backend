from dnslib import DNSRecord, RCODE
from pspstore import dns_server, config

def test_any_refused():
    r = DNSRecord.parse(dns_server.resolve(DNSRecord.question("auth.np.ac.playstation.net", "ANY").pack()))
    assert r.header.rcode == RCODE.REFUSED

def test_rate_limit():
    rl = dns_server.RateLimiter(qps=1, burst=3)
    assert [rl.allow("1.2.3.4", now=0) for _ in range(4)] == [True, True, True, False]
    assert rl.allow("5.6.7.8", now=0)          # other clients unaffected
    assert rl.allow("1.2.3.4", now=1.5)        # refilled

def test_sony_only_mode(monkeypatch):
    monkeypatch.setattr(config, "DNS_FORWARD_MODE", "sony-only")
    r = DNSRecord.parse(dns_server.resolve(DNSRecord.question("example.com").pack()))
    assert r.header.rcode == RCODE.REFUSED
    r = DNSRecord.parse(dns_server.resolve(DNSRecord.question("fj00.psp.update.playstation.org").pack(), server_ip="9.9.9.9"))
    assert str(r.rr[0].rdata) == "9.9.9.9"

def test_allow_list(monkeypatch):
    monkeypatch.setattr(config, "DNS_ALLOWED_CLIENTS", ["10.0.0.0/8"])
    r = DNSRecord.parse(dns_server.resolve(DNSRecord.question("example.com").pack(), client_ip="8.8.8.8"))
    assert r.header.rcode == RCODE.REFUSED
