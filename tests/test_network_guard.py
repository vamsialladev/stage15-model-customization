import socket
import urllib.request

import pytest

from tests.conftest import NetworkBlocked


def test_socket_connect_is_refused() -> None:
    s = socket.socket()
    try:
        with pytest.raises(NetworkBlocked):
            s.connect(("192.0.2.1", 80))
    finally:
        s.close()


def test_urlopen_is_refused() -> None:
    with pytest.raises((NetworkBlocked, OSError)):
        urllib.request.urlopen("http://192.0.2.1/", timeout=1)
