from __future__ import annotations

import sys

import pytest

from framepilot.server import install_windows_proactor_reset_guard


class _ResetSock:
    def __init__(self) -> None:
        self.closed = False

    def fileno(self) -> int:
        return 7

    def shutdown(self, _how: int) -> None:
        error = ConnectionResetError(10054, "An existing connection was forcibly closed by the remote host")
        error.winerror = 10054
        raise error

    def close(self) -> None:
        self.closed = True


class _Protocol:
    def __init__(self) -> None:
        self.lost = False

    def connection_lost(self, _exc) -> None:
        self.lost = True


class _Transport:
    def __init__(self) -> None:
        self._called_connection_lost = False
        self._protocol = _Protocol()
        self._sock = _ResetSock()
        self._server = None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows ProactorEventLoop only")
def test_proactor_connection_reset_finishes_cleanup():
    install_windows_proactor_reset_guard()
    from asyncio.proactor_events import _ProactorBasePipeTransport

    transport = _Transport()
    sock = transport._sock
    _ProactorBasePipeTransport._call_connection_lost(transport, None)

    assert transport._protocol.lost is True
    assert sock.closed is True
    assert transport._sock is None
    assert transport._called_connection_lost is True
