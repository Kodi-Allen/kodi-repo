# -*- coding: utf-8 -*-
import base64
import http.client
import os
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from resources.lib import config, environment, source, upstream   # noqa: E402
from resources.lib.activity import Activity                       # noqa: E402
from resources.lib.router import Router                           # noqa: E402

LOGIN = b'Basic ' + base64.b64encode(b'us:p@:w')


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

    def __init__(self, handler):
        super().__init__(('127.0.0.1', 0), handler)
        self.seen = []
        threading.Thread(target=self.serve_forever, kwargs={'poll_interval': .05}, daemon=True).start()

    @property
    def port(self):
        return self.server_address[1]


class Web(socketserver.BaseRequestHandler):
    def handle(self):
        head, rest = upstream.read_head(self.request)
        self.server.seen.append(head)
        size = [int(l.split(b':')[1]) for l in head.split(b'\r\n') if l.lower().startswith(b'content-length')]
        while size and len(rest) < size[0]:
            rest += self.request.recv(65536)
        body = b'web:' + (rest or b'x' * 300000)
        self.request.sendall(b'HTTP/1.1 200 OK\r\nConnection: keep-alive\r\nContent-Length: %d\r\n\r\n' % len(body) + body)


def relay(a, b):
    def one(x, y):
        try:
            while True:
                data = x.recv(65536)
                if not data:
                    break
                y.sendall(data)
            y.shutdown(socket.SHUT_WR)
        except OSError:
            pass
    thread = threading.Thread(target=one, args=(a, b), daemon=True)
    thread.start()
    one(b, a)
    thread.join(5)


class HttpProxy(socketserver.BaseRequestHandler):
    def handle(self):
        head, rest = upstream.read_head(self.request)
        self.server.seen.append(head)
        if b'Proxy-Authorization: ' + LOGIN not in head:
            self.request.sendall(b'HTTP/1.1 407 Auth\r\nContent-Length: 0\r\n\r\n')
            return
        # every name leads to the test web server
        remote = socket.create_connection(('127.0.0.1', self.server.web))
        if head.startswith(b'CONNECT'):
            self.request.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
        else:
            remote.sendall(head + rest)
        relay(self.request, remote)


class Socks(socketserver.BaseRequestHandler):
    def handle(self):
        s = self.request
        s.recv(2 + 2)
        s.sendall(b'\x05\x02')
        s.recv(100)
        s.sendall(b'\x01\x00')
        self.server.seen.append(s.recv(300))
        s.sendall(b'\x05\x00\x00\x01\0\0\0\0\0\0')
        relay(s, socket.create_connection(('127.0.0.1', self.server.web)))


class RouterTest(unittest.TestCase):
    def setUp(self):
        self.web = Server(Web)
        self.http, self.socks = Server(HttpProxy), Server(Socks)
        self.http.web = self.socks.web = self.web.port
        self.profile = None
        self.calls, self.reports = [], []
        self.router = Router(self.choose, lambda *a: self.reports.append(a))
        self.router.start()

    def tearDown(self):
        self.router.stop()
        for server in (self.web, self.http, self.socks):
            server.shutdown()
            server.server_close()

    def choose(self, host, tunnel, native):
        self.calls.append((host, tunnel, native, source.waiting_addons(tunnel)))
        return 'plugin.video.x', self.profile

    def use(self, kind, **change):
        port = {'http': self.http, 'socks5': self.socks}[kind].port
        self.profile = dict({'name': 'T', 'type': kind, 'host': '127.0.0.1', 'port': port,
                             'user': 'us', 'password': 'p@:w'}, **change)

    def get(self, url, data=None):
        proxies = {'http': 'http://127.0.0.1:%d' % self.router.port}
        opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
        return opener.open(url, data=data, timeout=5).read()

    def tunnel(self, host='geo.example', port=80):
        connection = http.client.HTTPConnection('127.0.0.1', self.router.port, timeout=5)
        connection.set_tunnel(host, port)
        connection.request('GET', '/t')
        return connection.getresponse().read()

    def test_plain_direct(self):
        self.assertEqual(len(self.get('http://127.0.0.1:%d/a?b=c' % self.web.port)), 300004)
        self.assertTrue(self.web.seen[0].startswith(b'GET /a?b=c HTTP/1.1\r\n'))
        self.assertNotIn(b'roxy', self.web.seen[0])

    def test_plain_http_proxy(self):
        self.use('http')
        self.assertEqual(self.get('http://geo.example/a'), b'web:' + b'x' * 300000)
        self.assertTrue(self.http.seen[0].startswith(b'GET http://geo.example/a HTTP/1.1\r\n'))

    def test_survives_a_foreign_timeout_class(self):
        # Kodi with Python 3.9: another add-on's interpreter replaces the class
        # that sockets raise, so "except socket.timeout" no longer matches.
        self.router.stop()
        with mock.patch.object(socket, 'timeout', type('Other', (OSError,), {})):
            self.router = Router(self.choose, lambda *a: self.reports.append(a))
            self.router.start()
            time.sleep(1.2)
            self.assertTrue(self.router._thread.is_alive())
            self.assertEqual(len(self.tunnel('127.0.0.1', self.web.port)) > 0, True)

    def test_post(self):
        self.use('http')
        self.assertEqual(self.get('http://geo.example/a', b'z' * 200000), b'web:' + b'z' * 200000)

    def test_tunnel_http_proxy(self):
        self.use('http')
        self.assertEqual(len(self.tunnel()), 300004)
        self.assertTrue(self.http.seen[0].startswith(b'CONNECT geo.example:80 '))

    def test_socks_sends_the_name(self):
        self.use('socks5')
        self.assertEqual(len(self.tunnel()), 300004)
        self.assertEqual(len(self.get('http://geo.example/a')), 300004)
        self.assertEqual(self.socks.seen[0], b'\x05\x01\x00\x03\x0bgeo.example\x00\x50')

    def test_never_falls_back(self):
        for change in ({'port': 1}, {'password': 'no'}, {'host': ''}):
            self.use('http', **change)
            with self.assertRaises(OSError):
                self.tunnel()
            with self.assertRaises(OSError):
                self.get('http://127.0.0.1:%d/' % self.web.port)
        self.assertEqual(self.web.seen, [])
        self.assertIsInstance(self.reports[0][3], upstream.ProxyError)

    def test_curl_is_native_and_python_is_not(self):
        self.use('http')
        self.tunnel()
        for url in ('https://geo.example/', 'http://geo.example/'):
            subprocess.run(['curl', '-s', '-m', '3', '-o', os.devnull, url],
                           env={'https_proxy': 'http://127.0.0.1:%d' % self.router.port,
                                'http_proxy': 'http://127.0.0.1:%d' % self.router.port,
                                'PATH': os.environ['PATH']})
        self.assertEqual([c[2] for c in self.calls], [False, True, True])


class RulesTest(unittest.TestCase):
    def test_local(self):
        for host in ('192.168.1.10', '10.0.0.1', '127.0.0.1', '::1', '[fe80::1]', 'nas', 'nas.local'):
            self.assertTrue(upstream.is_local(host), host)
        for host in ('mdr.de', '8.8.8.8', '2a00:1450::1'):
            self.assertFalse(upstream.is_local(host), host)

    def test_stack_owner(self):
        base = '/home/osmc/.kodi/addons/'
        self.assertEqual(source.addon_of(['/usr/lib/python3.9/threading.py',
                                          base + 'plugin.video.a/x.py', base + 'script.module.requests/y.py']),
                         'plugin.video.a')
        self.assertIsNone(source.addon_of([base + 'script.module.requests/y.py']))

    def test_helper_thread_belongs_to_its_interpreter(self):
        def stack(builtins, *names):
            frame = None
            for name in names:
                path, _, function = name.partition('#')
                frame = SimpleNamespace(f_back=frame, f_builtins=builtins, f_code=SimpleNamespace(
                    co_filename=path, co_name=function))
            return frame
        base = '/x/.kodi/addons/'
        client = base + 'script.module.urllib3/lib/urllib3/connection.py#_tunnel'
        one, two = {}, {}
        frames = [stack(one, base + 'plugin.video.orf/default.py#main'),
                  stack(two, base + 'plugin.video.tmdb/default.py#main', '/usr/lib/python3.9/threading.py#join'),
                  stack(two, '/usr/lib/python3.9/threading.py#run', base + 'script.module.requests/a.py#get', client)]
        self.assertEqual(source.waiting_addons(True, '', frames), {'plugin.video.tmdb'})
        self.assertEqual(source.waiting_addons(True, 'plugin.video.tmdb', frames), set())

    def test_activity(self):
        now = [100]
        a = Activity(lambda: now[0])
        a.used('ard')
        self.assertEqual(a.current(), 'ard')
        a.playing('https://cdn/x.mpd')
        now[0] += 9999
        self.assertEqual(a.current(), 'ard')          # as long as it plays
        a.used('other')
        self.assertEqual(a.current(), 'ard')          # browsing does not move the player
        a.playing(None)
        self.assertEqual(a.current(), 'other')
        a.playing('pvr://channels/1')
        self.assertIsNone(a.current())
        a.playing('plugin://zdf/play')
        self.assertEqual(a.current(), 'zdf')
        a.playing(None)
        now[0] += 31
        self.assertIsNone(a.current())

    def test_config(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'new', 'config.json')
            data = config.load(path)
            profile = config.new_profile()
            data['profiles'].append(profile)
            data['routes'] = {'a': profile['id'], 'b': 'else'}
            config.save(path, data)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual(config.load(path), data)
            config.delete_profile(data, profile['id'])
            self.assertEqual((data['profiles'], data['routes']), ([], {'b': 'else'}))

    def test_environment(self):
        show = [sys.executable, '-c', 'import urllib.request as u; print(sorted(set(u.getproxies()) - {"no"}))']
        run = lambda: subprocess.run(show, capture_output=True, text=True).stdout.strip()
        saved = dict(os.environ)
        try:
            for name in list(os.environ):
                if name.lower().endswith('_proxy'):
                    del os.environ[name]
            self.assertFalse(environment.foreign_proxy())
            environment.set_python('http://127.0.0.1:1')
            environment.set_native('http://127.0.0.1:1')
            environment.set_native(None)
            self.assertEqual(run(), "['http', 'https']")
            self.assertNotIn('http_proxy', os.environ)
            environment.set_python(None)
            self.assertEqual(run(), '[]')
            self.assertFalse(environment.foreign_proxy())
            os.environ['HTTPS_PROXY'] = 'http://x'
            self.assertTrue(environment.foreign_proxy())
        finally:
            os.environ.clear()
            os.environ.update(saved)


if __name__ == '__main__':
    unittest.main()
