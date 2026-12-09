"""Authoritative-for-Sony / forwarding-for-everything-else DNS server."""
import logging, socket, socketserver, threading
from dnslib import DNSRecord, RR, QTYPE, A, RCODE
from . import config

log = logging.getLogger("pspstore.dns")

def is_redirected(name, zones=None):
    name = name.rstrip(".").lower()
    for z in zones or config.REDIRECT_ZONES:
        if name == z or name.endswith("." + z):
            return True
    return False

def resolve(data, server_ip=None, upstream=None, zones=None):
    req = DNSRecord.parse(data)
    q = req.q
    qname = str(q.qname)
    if is_redirected(qname, zones):
        reply = req.reply()
        reply.header.aa = 1
        if q.qtype in (QTYPE.A, QTYPE.ANY):
            reply.add_answer(RR(q.qname, QTYPE.A, rdata=A(server_ip or config.SERVER_IP), ttl=60))
        log.info("redirect %s -> %s", qname, server_ip or config.SERVER_IP)
        return reply.pack()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(3)
        s.sendto(data, (upstream or config.DNS_UPSTREAM, 53))
        resp, _ = s.recvfrom(4096); s.close()
        return resp
    except OSError:
        reply = req.reply(); reply.header.rcode = RCODE.SERVFAIL
        return reply.pack()

class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        sock.sendto(resolve(data), self.client_address)

def serve(port=None, block=True):
    srv = socketserver.ThreadingUDPServer(("0.0.0.0", port or config.DNS_PORT), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    log.info("DNS listening on udp/%s", port or config.DNS_PORT)
    if block: t.join()
    return srv
