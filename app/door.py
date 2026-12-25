"""The way out for the films a web page brings: to the internet, and to nothing else.

An address may look like one of the internet and end up in this computer or in the
router: a redirect, a key named inside a list, a name that changes its address between
the check and the visit. ffmpeg and yt-dlp follow all of that on their own. So those
films are asked for through this proxy, which looks each name up itself and only
connects to the address it has just checked.

With a proxy of the person's own (a company's network) it stays out of the way: from
there, nothing in this computer or in their home can be reached."""
import ipaddress
import select
import socket
import socketserver
import threading
import urllib.request
from urllib.parse import urlsplit

_LINE = 65536
_LINES = 200
_QUIET = 60                               # seconds without a byte
_theirs = urllib.request.getproxies
_LOCK = threading.Lock()
_open: dict = {}


def outside(ip: str) -> bool:
    """Whether an IP is of the internet."""
    a = ipaddress.ip_address(ip.split("%")[0])
    return (getattr(a, "ipv4_mapped", None) or a).is_global


def _look_up(host: str, port: int) -> list[str]:
    return [a[4][0] for a in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def _connect(host: str, port: int) -> socket.socket:
    ips = list(dict.fromkeys(_look_up(host, port)))
    if not all(outside(ip) for ip in ips):
        raise PermissionError
    failure = OSError("no such name")
    for ip in ips[:4]:
        try:
            return socket.create_connection((ip, port), 15)
        except OSError as e:
            failure = e
    raise failure


class _Visit(socketserver.StreamRequestHandler):
    timeout = _QUIET
    rbufsize = 0                          # what comes after the request is not for here

    def handle(self):
        try:
            self._go()
        except (OSError, ValueError):     # someone hung up, or it wasn't a request
            pass

    def _say(self, what: str):
        self.wfile.write(f"HTTP/1.1 {what}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())

    def _go(self):
        method, target, *_ = [*self.rfile.readline(_LINE).decode("latin-1").split(), "", ""]
        lines = []
        while (line := self.rfile.readline(_LINE)) not in (b"\r\n", b"\n", b""):
            lines.append(line)
            if len(lines) > _LINES:
                return self._say("400 Bad Request")
        tunnel = method == "CONNECT"
        try:
            to = urlsplit(f"//{target}" if tunnel else target)
            host, port = to.hostname, to.port or (443 if tunnel else 80)
        except ValueError:
            host = None
        if not host or not (tunnel or to.scheme == "http"):
            return self._say("400 Bad Request")
        try:
            there = _connect(host, port)
        except PermissionError:
            return self._say("403 Forbidden")
        except (OSError, UnicodeError):
            return self._say("502 Bad Gateway")
        with there:
            if tunnel:
                self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            else:
                # one question per connection: the next one may be for another site
                kept = [x for x in lines if not x.lower().startswith((b"proxy-", b"connection:", b"keep-alive:"))]
                path = (to.path or "/") + (f"?{to.query}" if to.query else "")
                there.sendall(b"".join([f"{method} {path} HTTP/1.1\r\n".encode("latin-1"), *kept, b"Connection: close\r\n\r\n"]))
            self._carry(there)

    def _carry(self, there: socket.socket):
        """What one says, to the other, until one of the two hangs up."""
        here = self.connection
        while ready := select.select([here, there], [], [], _QUIET)[0]:
            for one in ready:
                data = one.recv(65536)
                if not data:
                    return
                (there if one is here else here).sendall(data)


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def handle_error(self, *_):
        pass


def url() -> str:
    """Its address, for whoever is going to ask for something. It opens the first time.
    "" with a proxy of the person's own."""
    if {"http", "https", "all"} & set(_theirs()):
        return ""
    with _LOCK:
        if not _open:
            server = _Server(("127.0.0.1", 0), _Visit)
            threading.Thread(target=server.serve_forever, name="door", daemon=True).start()
            _open["url"] = f"http://127.0.0.1:{server.server_address[1]}"
        return _open["url"]
