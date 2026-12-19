import unittest as u
from unittest.mock import Mock, patch


class Ranges(u.TestCase):
    def test_bounds(self):
        from ser_cli.playback.bridge import bounds

        for request, expected in [
            (None, (0, 9)),
            ("bytes=2-4", (2, 4)),
            ("bytes=8-", (8, 9)),
            ("bytes=-3", (7, 9)),
            ("bytes=2-99", (2, 9)),
        ]:
            self.assertEqual(bounds(request, 10), expected)
        for request in ("bytes=10-", "bytes=3-2", "bytes=-0", "bytes=1-2,4-5", "x"):
            with self.assertRaises(ValueError):
                bounds(request, 10)


class HTTP(u.TestCase):
    def test_write_timeout_allows_retry(self):
        from http.client import IncompleteRead
        from socket import socket
        from threading import Event
        from urllib.request import ProxyHandler, build_opener

        from ser_cli.playback.bridge import serve

        get = build_opener(ProxyHandler({})).open
        stop = Event()
        send = socket.sendall

        def stalled(sock, data, *args):
            if data == b"abc":
                raise TimeoutError("client paused")
            return send(sock, data, *args)

        with serve(3, lambda a, b: [b"abc"], stop) as url:
            with (
                patch.object(socket, "sendall", stalled),
                get(url, timeout=2) as response,
                self.assertRaises(IncompleteRead),
            ):
                response.read()
            self.assertFalse(stop.is_set())
            with get(url, timeout=2) as response:
                self.assertEqual(response.read(), b"abc")

    def test_cancel_partial_headers(self):
        from http.server import BaseHTTPRequestHandler
        from socket import create_connection
        from threading import Event, Timer
        from time import monotonic
        from urllib.parse import urlsplit

        from ser_cli.playback.bridge import serve

        started = Event()
        parse = BaseHTTPRequestHandler.parse_request

        def parsing(handler):
            started.set()
            return parse(handler)

        with patch.object(BaseHTTPRequestHandler, "parse_request", parsing):
            with serve(3, lambda a, b: [b"abc"], Event()) as url:
                parts = urlsplit(url)
                client = create_connection((parts.hostname, parts.port), timeout=2)
                self.addCleanup(client.close)
                client.sendall(f"GET {parts.path} HTTP/1.0\r\nX-Partial: ".encode())
                self.assertTrue(started.wait(1))
                guard = Timer(2, client.close)
                guard.start()
                self.addCleanup(guard.cancel)
                start = monotonic()
            self.assertLess(monotonic() - start, 1)

    def test_local(self):
        from threading import Event
        from urllib.error import HTTPError
        from urllib.request import ProxyHandler, Request, build_opener

        from ser_cli.playback.bridge import serve

        get = build_opener(ProxyHandler({})).open
        stop = Event()
        with serve(6, lambda a, b: [b"abcdef"[a : b + 1]], stop) as url:
            with get(Request(url, method="HEAD"), timeout=2) as r:
                self.assertEqual(r.headers["Content-Length"], "6")
            with get(Request(url, headers={"Range": "bytes=1-3"}), timeout=2) as r:
                self.assertEqual(
                    (r.status, r.read(), r.headers["Content-Range"]),
                    (206, b"bcd", "bytes 1-3/6"),
                )
            for req, code in [
                (Request(url, headers={"Range": "bytes=6-"}), 416),
                (url + "wrong", 404),
            ]:
                with self.assertRaises(HTTPError) as err:
                    get(req, timeout=2)
                self.assertEqual(err.exception.code, code)
                err.exception.close()
        self.assertTrue(stop.is_set())
        with self.assertRaises(OSError):
            get(url, timeout=2)

    def test_failure(self):
        from http.client import IncompleteRead
        from threading import Event
        from urllib.request import ProxyHandler, build_opener

        from ser_cli.playback.bridge import serve

        get = build_opener(ProxyHandler({})).open
        for failure in (
            TimeoutError("stalled"),
            ValueError("bad data"),
            BrokenPipeError("source"),
        ):
            stop = Event()
            with (
                self.subTest(failure=failure),
                self.assertRaises(type(failure)) as err,
                serve(6, Mock(side_effect=failure), stop) as url,
            ):
                with get(url, timeout=2) as r, self.assertRaises(IncompleteRead):
                    r.read()
                self.assertTrue(stop.is_set())
            self.assertIs(err.exception, failure)
        with (
            self.assertRaisesRegex(OSError, "short"),
            serve(6, lambda a, b: [b"ab"], Event()) as url,
            get(url, timeout=2) as r,
            self.assertRaises(IncompleteRead),
        ):
            r.read()

    def test_cancel_during_read(self):
        from threading import Event
        from urllib.request import ProxyHandler, build_opener

        from ser_cli.playback.bridge import serve

        stop, started = Event(), Event()

        def waiting(a, b):
            started.set()
            if not stop.wait(2):
                raise RuntimeError("cancel not received")
            raise InterruptedError("playback stopped")

        with (
            serve(6, waiting, stop) as url,
            build_opener(ProxyHandler({})).open(url, timeout=2),
        ):
            self.assertTrue(started.wait(1))
        self.assertTrue(stop.is_set())


class Replacement(u.TestCase):
    def test_seek_after_abandoned_read(self):
        from http.client import HTTPConnection
        from threading import Event
        from urllib.parse import urlsplit

        from ser_cli.playback import bridge, swarm

        stop = Event()
        session = Mock()
        session.pop_alerts.return_value = []
        handle = Mock()

        def stream(first, last):
            if first == 0:
                swarm.piece(session, handle, 0, stop, timeout=3)
            yield b"x"

        with bridge.serve(2, stream, stop) as url:
            target = urlsplit(url)
            old = HTTPConnection(target.netloc, timeout=2)
            old.request("GET", target.path)
            response = old.getresponse()
            response.close()
            old.close()
            new = HTTPConnection(target.netloc, timeout=2)
            new.request("GET", target.path, headers={"Range": "bytes=1-"})
            self.assertEqual(new.getresponse().read(), b"x")
            new.close()
            self.assertFalse(stop.is_set())
            handle.clear_piece_deadlines.assert_called_once()
