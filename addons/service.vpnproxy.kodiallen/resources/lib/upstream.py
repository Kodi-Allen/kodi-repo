# -*- coding: utf-8 -*-
"""Open connections directly, through an HTTP proxy or through SOCKS5."""

import base64
import http.client
import ipaddress
import json
import socket
import ssl
import struct

CONNECT_TIMEOUT = 15
LOCAL_SUFFIXES = ('.local', '.lan', '.home', '.internal', '.home.arpa', '.fritz.box')


class ProxyError(Exception):
    """The proxy itself failed: unreachable, wrong password, no protocol match."""


class TargetError(Exception):
    """The proxy works, but it could not reach the requested server."""


def is_local(host):
    host = host.strip('[]').lower()
    try:
        address = ipaddress.ip_address(host)
        return address.is_private or address.is_loopback or address.is_link_local
    except ValueError:
        return '.' not in host or host.endswith(LOCAL_SUFFIXES)


def split_hostport(value, default):
    if value.startswith('['):
        host, _, rest = value[1:].partition(']')
        return host, int(rest[1:]) if rest.startswith(':') else default
    host, sep, port = value.rpartition(':')
    return (host, int(port)) if sep else (value, default)


def join_hostport(host, port):
    return '%s:%d' % ('[%s]' % host if ':' in host else host, port)


def read_head(sock, limit=65536):
    """Read up to the empty line. Returns (head with the empty line, rest)."""
    data = b''
    while b'\r\n\r\n' not in data:
        chunk = sock.recv(8192)
        if not chunk:
            raise ConnectionError('connection closed before the end of the header')
        data += chunk
        if len(data) > limit:
            raise ConnectionError('header too large')
    head, _, rest = data.partition(b'\r\n\r\n')
    return head + b'\r\n\r\n', rest


def _exactly(sock, count):
    data = b''
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ProxyError('proxy closed the connection')
        data += chunk
    return data


def auth_header(profile):
    if not profile.get('user'):
        return b''
    pair = '%s:%s' % (profile['user'], profile.get('password', ''))
    return b'Proxy-Authorization: Basic ' + base64.b64encode(pair.encode('utf-8')) + b'\r\n'


def dial_proxy(profile):
    if not profile.get('host'):
        raise ProxyError('no proxy address entered')
    try:
        sock = socket.create_connection((profile['host'], int(profile['port'])), CONNECT_TIMEOUT)
    except (OSError, ValueError) as error:
        raise ProxyError('proxy not reachable: %s' % error)
    return sock


def _http_connect(sock, profile, host, port):
    target = join_hostport(host, port).encode('idna' if not host.isascii() else 'ascii')
    sock.sendall(b'CONNECT ' + target + b' HTTP/1.1\r\nHost: ' + target + b'\r\n'
                 + auth_header(profile) + b'\r\n')
    head, rest = read_head(sock)
    parts = head.split(b'\r\n', 1)[0].split(None, 2)
    if len(parts) < 2 or not parts[0].startswith(b'HTTP/') or not parts[1].isdigit():
        raise ProxyError('not an HTTP proxy')
    status = int(parts[1])
    if status in (401, 403, 407):
        raise ProxyError('proxy refused the login (%d)' % status)
    if status != 200:
        raise TargetError('proxy answered %d for %s' % (status, host))
    if rest:
        raise ProxyError('unexpected data from the proxy')


def _socks5_connect(sock, profile, host, port):
    user = profile.get('user', '').encode('utf-8')
    sock.sendall(b'\x05\x02\x00\x02' if user else b'\x05\x01\x00')
    version, method = _exactly(sock, 2)
    if version != 5:
        raise ProxyError('not a SOCKS5 proxy')
    if method == 2:
        password = profile.get('password', '').encode('utf-8')
        sock.sendall(b'\x01' + bytes([len(user)]) + user + bytes([len(password)]) + password)
        if _exactly(sock, 2)[1] != 0:
            raise ProxyError('proxy refused the login')
    elif method != 0:
        raise ProxyError('proxy refused the login')
    # The name goes to the proxy, so DNS runs through the VPN as well.
    name = host.encode('idna' if not host.isascii() else 'ascii')
    sock.sendall(b'\x05\x01\x00\x03' + bytes([len(name)]) + name + struct.pack('>H', port))
    _, reply, _, kind = _exactly(sock, 4)
    if reply != 0:
        raise TargetError('proxy answered SOCKS error %d for %s' % (reply, host))
    size = {1: 4, 4: 16}.get(kind)
    _exactly(sock, (size if size else _exactly(sock, 1)[0]) + 2)


def connect(profile, host, port):
    """A socket to host:port, through the profile or directly if it is None."""
    if profile is None:
        try:
            return socket.create_connection((host, port), CONNECT_TIMEOUT)
        except OSError as error:
            raise TargetError('%s: %s' % (host, error))
    sock = dial_proxy(profile)
    try:
        step = _socks5_connect if profile.get('type') == 'socks5' else _http_connect
        step(sock, profile, host, port)
        return sock
    except (ProxyError, TargetError):
        sock.close()
        raise
    except (OSError, ValueError) as error:
        sock.close()
        raise ProxyError(str(error))


def exit_info(profile):
    """Exit address as seen from the internet: {'ip', 'country', 'city', 'organization'}."""
    host = 'am.i.mullvad.net'
    sock = connect(profile, host, 443)
    try:
        web = http.client.HTTPConnection(host)
        web.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        try:
            web.request('GET', '/json', headers={'User-Agent': 'Mozilla/5.0'})
            answer = web.getresponse()
            body = answer.read()
        finally:
            web.close()
        if answer.status != 200:
            raise ValueError('HTTP %d' % answer.status)
        return json.loads(body.decode('utf-8'))
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise TargetError('%s: %s' % (host, error))
    finally:
        sock.close()
