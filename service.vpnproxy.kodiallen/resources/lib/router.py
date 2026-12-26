# -*- coding: utf-8 -*-
"""Local HTTP proxy on 127.0.0.1 that picks the way for every connection."""

import selectors
import socket
import threading
import time
from urllib.parse import urlsplit

from . import upstream

IDLE = 300
MAX_CONNECTIONS = 96
BUFFER = 65536


def _headers(head):
    lines = head.decode('latin-1').split('\r\n')
    pairs = [line.partition(':') for line in lines[1:] if line]
    return lines[0], [(name.strip(), value.strip()) for name, _, value in pairs]


def _build(first, headers):
    lines = [first] + ['%s: %s' % pair for pair in headers]
    return ('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1')


def _single_use(headers):
    """One request per connection, so the next one is routed on its own."""
    drop = ('connection', 'proxy-connection', 'keep-alive', 'proxy-authorization')
    return [h for h in headers if h[0].lower() not in drop] + [('Connection', 'close')]


def _send_body(client, remote, headers, body):
    """Pass on the rest of a request body; the answer comes only after it."""
    fields = {name.lower(): value for name, value in headers}
    if 'chunked' in fields.get('transfer-encoding', '').lower():
        while not body.endswith(b'0\r\n\r\n'):
            data = client.recv(BUFFER)
            if not data:
                raise ConnectionError('request body incomplete')
            remote.sendall(data)
            body = body[-8:] + data
        return
    missing = int(fields.get('content-length') or 0) - len(body)
    while missing > 0:
        data = client.recv(min(BUFFER, missing))
        if not data:
            raise ConnectionError('request body incomplete')
        remote.sendall(data)
        missing -= len(data)


class Router(object):
    """choose(host, tunnel, native) returns (addon, profile or None).

    It may raise upstream.ProxyError if the add-on must not connect at all.
    report(addon, host, profile, error) is called once per connection.
    """

    def __init__(self, choose, report, port=0):
        self.choose = choose
        self.report = report
        self._stop = threading.Event()
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self._server = self._listen(port)
        self.port = self._server.getsockname()[1]
        self._thread = threading.Thread(target=self._accept, daemon=True)

    @staticmethod
    def _listen(port):
        for candidate in (port, 0):
            server = socket.socket()
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                server.bind(('127.0.0.1', candidate))
                server.listen(64)
                server.setblocking(False)
                return server
            except OSError:
                server.close()
        raise OSError('no free local port')

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(2)
        self._server.close()

    def _accept(self):
        # No "except socket.timeout" here: in Kodi with Python 3.9 that class can
        # belong to another add-on's interpreter and then never matches. This loop
        # must not end before stop(), or every routed request would hang.
        with selectors.DefaultSelector() as waiting:
            waiting.register(self._server, selectors.EVENT_READ)
            while not self._stop.is_set():
                try:
                    if waiting.select(0.5):
                        self._take(self._server.accept()[0])
                except (OSError, RuntimeError):   # RuntimeError: no more threads
                    self._stop.wait(0.1)

    def _take(self, client):
        if not self._slots.acquire(blocking=False):
            client.close()
            return
        threading.Thread(target=self._serve, args=(client,), daemon=True).start()

    def _serve(self, client):
        remote = None
        try:
            client.settimeout(30)
            head, rest = upstream.read_head(client)
            first, headers = _headers(head)
            method, target, _ = first.split(' ', 2)
            if method == 'CONNECT':
                remote = self._open_tunnel(client, target, headers)
            else:
                remote = self._open_plain(client, method, target, headers, rest)
                rest = b''
            if remote is None:
                return
            if rest:
                remote.sendall(rest)
            self._pump(client, remote)
        except (OSError, ValueError):
            pass
        finally:
            client.close()
            if remote is not None:
                remote.close()
            self._slots.release()

    def _connect(self, client, host, port, tunnel, native, opener):
        addon = profile = None
        try:
            addon, profile = self.choose(host, tunnel, native)
            remote = opener(profile)
        except (upstream.ProxyError, upstream.TargetError) as error:
            self.report(addon, host, profile, error)
            body = ('VPN Proxy: %s\n' % error).encode('utf-8')
            client.sendall(b'HTTP/1.1 502 Bad Gateway\r\nContent-Type: text/plain; charset=utf-8\r\n'
                           b'Connection: close\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
            return None
        self.report(addon, host, profile, None)
        return remote

    def _open_tunnel(self, client, target, headers):
        host, port = upstream.split_hostport(target, 443)
        # curl and FFmpeg send a connection header with CONNECT, Python never does.
        native = any(name.lower() in ('proxy-connection', 'connection') for name, _ in headers)
        remote = self._connect(client, host, port, True, native,
                               lambda profile: upstream.connect(profile, host, port))
        if remote is not None:
            client.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
        return remote

    def _open_plain(self, client, method, target, headers, body):
        url = urlsplit(target)
        if url.scheme != 'http' or not url.hostname:
            raise ValueError('not a proxy request')
        host, port = url.hostname, url.port or 80
        native = any(name.lower() == 'proxy-connection' for name, _ in headers)
        through_http = []

        def opener(profile):
            if profile is not None and profile.get('type') != 'socks5':
                through_http.append(profile)
                return upstream.dial_proxy(profile)
            return upstream.connect(profile, host, port)

        remote = self._connect(client, host, port, False, native, opener)
        if remote is None:
            return None
        path = (url.path or '/') + ('?' + url.query if url.query else '')
        request = _build('%s %s HTTP/1.1' % (method, target if through_http else path),
                         _single_use(headers))
        if through_http:
            request = request[:-2] + upstream.auth_header(through_http[0]) + b'\r\n'
        try:
            remote.sendall(request + body)
            _send_body(client, remote, headers, body)
            remote.settimeout(IDLE)
            while True:
                head, rest = upstream.read_head(remote)
                first, answer = _headers(head)
                if first.split(' ')[1:2] != ['100']:
                    break
                client.sendall(head)
            client.sendall(_build(first, _single_use(answer)) + rest)
        except OSError:
            remote.close()
            raise
        return remote

    def _pump(self, client, remote):
        client.settimeout(60)
        remote.settimeout(60)
        last = time.monotonic()
        with selectors.DefaultSelector() as reading:
            reading.register(client, selectors.EVENT_READ, remote)
            reading.register(remote, selectors.EVENT_READ, client)
            while not self._stop.is_set():
                ready = reading.select(1)
                if not ready and time.monotonic() - last > IDLE:
                    return
                for key, _ in ready:
                    last = time.monotonic()
                    data = key.fileobj.recv(BUFFER)
                    if data:
                        key.data.sendall(data)
                    elif key.fileobj is remote:
                        return
                    else:   # the client has sent everything, the answer may still come
                        reading.unregister(client)
                        remote.shutdown(socket.SHUT_WR)
