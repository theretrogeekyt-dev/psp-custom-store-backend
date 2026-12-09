"""Authoritative-for-Sony / forwarding-for-everything-else DNS server.

Hardened for running on a public IP: per-client rate limiting, ANY refused,
UDP answers capped at 512 bytes (TC bit) unless the client sent EDNS, optional
sony-only mode and an optional client allow-list for forwarding.
"""
import ipaddress, logging, socket, socketserver, threading, time
from dnslib import DNSRecord, RR, QTYPE, A, RCODE
from . import config

log = logging.getLogger("pspstore.dns")

def is_redirected(name, zones=None):
    name = name.rstrip(".").lower()
    for z in zones or config.REDIRECT_ZONES:
        if name == z or name.endswith("." + z):
            return True
    return False

class RateLimiter:
    """Token bucket per client IP."""
    def __init__(self, qps=None, burst=None):
        self.qps = config.DNS_RATE_QPS if qps is None else qps
        self.burst = config.DNS_RATE_BURST if burst is None else burst
        self._b, self._lock = {}, threading.Lock()

    def allow(self, ip, now=None):
        now = time.monotonic() if now is None else now
        with self._lock:
            tokens, last = self._b.get(ip, (self.burst, now))
            tokens = min(self.burst, tokens + (now - last) * self.qps)
            ok = tokens >= 1
            self._b[ip] = (tokens - 1 if ok else tokens, now)
            if len(self._b) > 100000:  # bound memory
                self._b = {k: v for k, v in self._b.items() if now - v[1] < 60}
            return ok

def _client_allowed(ip):
    if not config.DNS_ALLOWED_CLIENTS or ip is None:
        return True
    addr = ipaddress.ip_address(ip)
    return any(addr in ipaddress.ip_network(c, strict=False) for c in config.DNS_ALLOWED_CLIENTS)

def _error(req, rcode):
    reply = req.reply(); reply.header.rcode = rcode
    return reply.pack()

def resolve(data, server_ip=None, upstream=None, zones=None, client_ip=None):
    req = DNSRecord.parse(data)
    q = req.q
    qname = str(q.qname)
    if q.qtype == QTYPE.ANY:
        return _error(req, RCODE.REFUSED)
    if is_redirected(qname, zones):
        reply = req.reply()
        reply.header.aa = 1
        if q.qtype == QTYPE.A:
            reply.add_answer(RR(q.qname, QTYPE.A, rdata=A(server_ip or config.SERVER_IP), ttl=60))
        log.info("redirect %s -> %s", qname, server_ip or config.SERVER_IP)
        return reply.pack()
    if config.DNS_FORWARD_MODE == "sony-only" or not _client_allowed(client_ip):
        return _error(req, RCODE.REFUSED)
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(3)
        s.sendto(data, (upstream or config.DNS_UPSTREAM, 53))
        resp, _ = s.recvfrom(4096); s.close()
    except OSError:
        return _error(req, RCODE.SERVFAIL)
    has_edns = any(rr.rtype == QTYPE.OPT for rr in req.ar)
    if len(resp) > 512 and not has_edns:
        reply = req.reply(); reply.header.tc = 1  # client retries over TCP / elsewhere
        return reply.pack()
    return resp

_limiter = None

class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        ip = self.client_address[0]
        if not _limiter.allow(ip):
            return  # silently drop: no amplification, no reflection
        try:
            sock.sendto(resolve(data, client_ip=ip), self.client_address)
        except Exception:  # malformed packet
            log.debug("bad packet from %s", ip)

def serve(port=None, block=True):
    global _limiter
    _limiter = RateLimiter()
    srv = socketserver.ThreadingUDPServer(("0.0.0.0", port or config.DNS_PORT), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    log.info("DNS listening on udp/%s (forward mode: %s)", port or config.DNS_PORT, config.DNS_FORWARD_MODE)
    if block: t.join()
    return srv
