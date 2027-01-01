#!/usr/bin/env python3
import ipaddress
import os
import socket
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse


FORBIDDEN_PREVIEW_PORT = 8765
NO_PROXY = "localhost,127.0.0.1,::1"
BLOCKED_NETS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("fc00::/7"),
)


def pick_preview_port():
    for _ in range(64):
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        if port != FORBIDDEN_PREVIEW_PORT:
            return port
    raise RuntimeError("could not allocate a preview port")


def host_addresses():
    found = {"127.0.0.1", "::1", "0.0.0.0", "::"}
    try:
        hostname = socket.gethostname()
        for item in socket.getaddrinfo(hostname, None):
            found.add(item[4][0])
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("1.1.1.1", 80))
        found.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return found


def blocked_host(host):
    name = (host or "").strip().strip("[]").lower()
    if not name or name in ("localhost", "localhost.localdomain"):
        return True
    addresses = []
    try:
        addresses.append(ipaddress.ip_address(name))
    except ValueError:
        try:
            for item in socket.getaddrinfo(name, None):
                addresses.append(ipaddress.ip_address(item[4][0]))
        except OSError:
            return True
    owned = host_addresses()
    for ip in addresses:
        candidates = [ip]
        mapped = getattr(ip, "ipv4_mapped", None)
        if mapped is not None:
            candidates.append(mapped)
        for item in candidates:
            if (
                item.is_loopback
                or item.is_link_local
                or item.is_multicast
                or item.is_unspecified
                or str(item) in owned
                or any(item in net for net in BLOCKED_NETS if item.version == net.version)
            ):
                return True
    return False


def _splice(left, right):
    def pump(src, dst):
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except OSError:
            pass
        finally:
            try:
                src.shutdown(socket.SHUT_RD)
            except OSError:
                pass
            try:
                dst.shutdown(socket.SHUT_WR)
            except OSError:
                pass

    threading.Thread(target=pump, args=(left, right), daemon=True).start()
    pump(right, left)


def _read_headers(conn):
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            break
        buf += chunk
        if len(buf) > 65536:
            break
    return buf


def _upstream_proxy():
    raw = (
        os.environ.get("HTTPS_PROXY")
        or os.environ.get("https_proxy")
        or os.environ.get("HTTP_PROXY")
        or os.environ.get("http_proxy")
        or ""
    ).strip()
    if not raw:
        return None
    parsed = urlparse(raw if "://" in raw else "http://" + raw)
    if not parsed.hostname:
        return None
    return parsed.hostname, parsed.port or 80


def _connect_target(host, port):
    upstream = _upstream_proxy()
    if upstream:
        sock = socket.create_connection(upstream, 10)
        req = "CONNECT %s:%s HTTP/1.1\r\nHost: %s:%s\r\n\r\n" % (host, port, host, port)
        sock.sendall(req.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk
        status = buf.split(b"\r\n", 1)[0]
        if b" 200 " not in status:
            sock.close()
            raise OSError("upstream proxy refused CONNECT")
        return sock
    return socket.create_connection((host, int(port)), 10)


def _handle_proxy(conn):
    try:
        raw = _read_headers(conn)
        if not raw:
            return
        head, _, rest = raw.partition(b"\r\n\r\n")
        lines = head.decode("iso-8859-1", "replace").split("\r\n")
        parts = lines[0].split()
        if len(parts) < 2:
            conn.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
            return
        method, target = parts[0].upper(), parts[1]
        if method == "CONNECT":
            host, _, port = target.partition(":")
            port = port or "443"
        else:
            parsed = urlparse(target)
            host = parsed.hostname or ""
            port = str(parsed.port or (443 if parsed.scheme == "https" else 80))
        if blocked_host(host):
            conn.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
            return
        remote = _connect_target(host, port)
        if method == "CONNECT":
            conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            if rest:
                remote.sendall(rest)
        else:
            remote.sendall(raw)
        _splice(conn, remote)
        remote.close()
    except OSError:
        try:
            conn.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
        except OSError:
            pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


class EgressProxy:
    def __init__(self, unix_path):
        self.unix_path = unix_path
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        if os.path.exists(unix_path):
            os.unlink(unix_path)
        self._sock.bind(unix_path)
        self._sock.listen(16)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        self._sock.settimeout(0.5)
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=_handle_proxy, args=(conn,), daemon=True).start()

    def close(self):
        self._stop.set()
        try:
            self._sock.close()
        except OSError:
            pass
        try:
            os.unlink(self.unix_path)
        except OSError:
            pass


LAUNCHER = r"""
import os, socket, subprocess, sys, threading, time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

unix_path = sys.argv[1]
cmd = sys.argv[sys.argv.index("--") + 1 :]

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        return

def wait_ready(port, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    last = None
    while time.monotonic() < deadline:
        try:
            sock = socket.create_connection(("127.0.0.1", int(port)), 0.2)
            sock.close()
            return
        except OSError as exc:
            last = exc
            time.sleep(0.05)
    raise SystemExit("preview server on %s did not start: %s" % (port, last))

preview = None
preview_port = os.environ.get("PREVIEW_PORT", "").strip()
if preview_port:
    handler = lambda *args, **kwargs: QuietHandler(
        *args, directory=os.getcwd(), **kwargs
    )
    preview = ThreadingHTTPServer(("127.0.0.1", int(preview_port)), handler)
    threading.Thread(target=preview.serve_forever, daemon=True).start()
    wait_ready(preview_port)


def pump(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        try:
            src.shutdown(socket.SHUT_RD)
        except OSError:
            pass
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass

srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", 0))
srv.listen(16)
port = srv.getsockname()[1]

def serve():
    while True:
        client, _ = srv.accept()
        up = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        up.connect(unix_path)
        threading.Thread(target=pump, args=(client, up), daemon=True).start()
        threading.Thread(target=pump, args=(up, client), daemon=True).start()

threading.Thread(target=serve, daemon=True).start()
proxy = "http://127.0.0.1:%d" % port
os.environ["HTTP_PROXY"] = proxy
os.environ["HTTPS_PROXY"] = proxy
os.environ["http_proxy"] = proxy
os.environ["https_proxy"] = proxy
os.environ["NO_PROXY"] = "localhost,127.0.0.1,::1"
os.environ["no_proxy"] = os.environ["NO_PROXY"]
try:
    raise SystemExit(subprocess.call(cmd))
finally:
    if preview is not None:
        preview.shutdown()
        preview.server_close()
"""


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        return


class PreviewServer:
    def __init__(self, directory, port):
        self.directory = directory
        self.port = int(port)
        self._httpd = None
        self._thread = None

    def start(self):
        handler = lambda *args, **kwargs: _QuietHandler(
            *args, directory=self.directory, **kwargs
        )
        self._httpd = ThreadingHTTPServer(("127.0.0.1", self.port), handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        wait_preview_ready(self.port)
        return self

    def close(self):
        if self._httpd is None:
            return
        try:
            self._httpd.shutdown()
        except Exception:
            pass
        try:
            self._httpd.server_close()
        except Exception:
            pass
        self._httpd = None
        self._thread = None


def wait_preview_ready(port, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    last = None
    while time.monotonic() < deadline:
        try:
            sock = socket.create_connection(("127.0.0.1", int(port)), 0.2)
            sock.close()
            return
        except OSError as exc:
            last = exc
            time.sleep(0.05)
    raise RuntimeError("preview server on %s did not start: %s" % (port, last))


def preview_reachable(port, timeout_s=0.4):
    try:
        sock = socket.create_connection(("127.0.0.1", int(port)), timeout_s)
        sock.close()
        return True
    except OSError:
        return False


def write_launcher(directory):
    path = os.path.join(directory, "arm-launch.py")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(LAUNCHER.lstrip())
    return path
