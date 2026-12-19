import re
import select
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from http.server import BaseHTTPRequestHandler, HTTPServer
from secrets import token_urlsafe
from socket import SHUT_RDWR
from threading import Thread

from ser_cli import diagnostics as diag
from ser_cli import transport_ui

client = ContextVar("client", default=None)


class Abandoned(ConnectionError):
    pass


def disconnected():
    sock = client.get()
    if sock is None:
        return False
    poll = select.poll()
    poll.register(sock, select.POLLHUP | select.POLLERR | select.POLLRDHUP)
    return bool(poll.poll(0))


def bounds(header, size):
    if header is None:
        return 0, size - 1
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
    if not m or not (m[1] or m[2]):
        raise ValueError("invalid range")
    start = int(m[1]) if m[1] else max(0, size - int(m[2]))
    end = min(size - 1, int(m[2])) if m[1] and m[2] else size - 1
    if not 0 <= start <= end:
        raise ValueError("unsatisfiable range")
    return start, end


@contextmanager
def serve(size, stream, stop):
    # The bridge has one writer; terminal input and rendering stay on the main thread.
    progress = transport_ui.current.get()
    route = "/" + token_urlsafe(24)
    failure = None
    active = None

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def handle(self):
            nonlocal active
            # Register before checking stop so shutdown cannot miss a new reader.
            active = self.connection
            try:
                if not stop.is_set():
                    with suppress(BrokenPipeError, ConnectionResetError):
                        super().handle()
            finally:
                active = None

        def log_message(self, format, *args):
            pass

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            nonlocal failure
            if self.path != route:
                return self.send_error(404)
            if stop.is_set():
                return self.send_error(503)
            header = self.headers.get("Range")
            try:
                if len(self.headers.get_all("Range", [])) > 1:
                    raise ValueError("multiple ranges")
                a, b = bounds(header, size)
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(206 if header is not None else 200)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(b - a + 1))
            if header is not None:
                self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            diag.event("bridge.range", first=a, last=b)
            client.set(self.connection)
            remaining = b - a + 1
            try:
                for data in stream(a, b):
                    if stop.is_set():
                        return
                    remaining -= len(data)
                    if remaining < 0:
                        raise OSError("oversized stream")
                    try:
                        self.wfile.write(data)
                        if progress and not progress.playing:
                            progress.sent += len(data)
                    except (BrokenPipeError, ConnectionResetError, TimeoutError):
                        return  # A paused or seeking player can retry this range.
                if remaining and not stop.is_set():
                    raise OSError("short stream")
            except Abandoned:
                return
            except (OSError, RuntimeError, ValueError) as exc:
                if stop.is_set() and isinstance(exc, (InterruptedError, TimeoutError)):
                    return
                diag.event("bridge.failure", error=exc, remaining=remaining)
                failure = exc
                stop.set()

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{route}"
        except RuntimeError as player_error:
            # A failed piece read truncates HTTP and makes mpv fail as well.
            if failure is not None:
                raise failure from player_error
            raise
        finally:
            stop.set()
            connection = active
            if connection is not None:
                with suppress(OSError):  # The handler may already have closed it.
                    connection.shutdown(SHUT_RDWR)
            server.shutdown()
            thread.join()
        if failure is not None:
            raise failure
