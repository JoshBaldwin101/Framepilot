"""Backend process entry. One worker, no reloader."""

from __future__ import annotations

import argparse
import errno
import os
import sys
import threading

import uvicorn

from framepilot.api.app import create_app

_DISCONNECT_WINERRORS = {10053, 10054, 10057}
_DISCONNECT_ERRNOS = {errno.ECONNRESET, errno.ECONNABORTED, errno.ENOTCONN}


def _is_benign_disconnect(exc: BaseException) -> bool:
    if isinstance(exc, ConnectionError):
        return True
    if isinstance(exc, OSError):
        if getattr(exc, "winerror", None) in _DISCONNECT_WINERRORS:
            return True
        if exc.errno in _DISCONNECT_ERRNOS:
            return True
    return False


def _finish_proactor_transport(transport: object) -> None:
    sock = getattr(transport, "_sock", None)
    if sock is not None:
        try:
            sock.close()
        except OSError:
            pass
        transport._sock = None
    server = getattr(transport, "_server", None)
    if server is not None:
        server._detach(transport)
        transport._server = None
    transport._called_connection_lost = True


def install_windows_proactor_reset_guard() -> None:
    """Keep Windows socket resets from aborting asyncio transport cleanup.

    CPython 3.13 calls socket.shutdown() while closing a transport and lets
    ConnectionResetError escape. That prints a traceback and skips sock.close().
    Later CPython releases ignore the reset; this applies the same cleanup.
    """
    if sys.platform != "win32":
        return

    from asyncio.proactor_events import _ProactorBasePipeTransport

    original = _ProactorBasePipeTransport._call_connection_lost
    if getattr(original, "_framepilot_guarded", False):
        return

    def _call_connection_lost(self, exc):
        try:
            original(self, exc)
        except Exception as err:
            if not _is_benign_disconnect(err):
                raise
            _finish_proactor_transport(self)

    _call_connection_lost._framepilot_guarded = True
    _ProactorBasePipeTransport._call_connection_lost = _call_connection_lost


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("FRAMEPILOT_PORT", "8765")))
    parser.add_argument("--nonce", default=os.environ.get("FRAMEPILOT_NONCE", ""))
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Framepilot binds to loopback only")

    install_windows_proactor_reset_guard()
    app = create_app(nonce=args.nonce)
    config = uvicorn.Config(app, host=args.host, port=args.port, reload=False, workers=1, log_level="info")
    server = uvicorn.Server(config)

    def watch_stdin() -> None:
        try:
            for line in sys.stdin:
                if line.strip() == "shutdown":
                    server.should_exit = True
                    break
        except Exception:
            server.should_exit = True

    threading.Thread(target=watch_stdin, name="framepilot-stdin", daemon=True).start()
    server.run()
    desktop = getattr(app.state.coordinator, "desktop", None)
    if desktop is not None and hasattr(desktop, "stop"):
        desktop.stop()
    if desktop is not None and hasattr(desktop, "release_owned"):
        desktop.release_owned()
