import socket
import urllib.request

import pytest

from tests.conftest import NetworkBlocked

# Only the guard's own error counts: a real attempt would time out with an OSError, which must NOT pass these tests
# (the planted-bug proof removes the guard and requires them to fail).


def test_socket_connect_is_refused() -> None:
    s = socket.socket()
    s.settimeout(2)
    try:
        with pytest.raises(NetworkBlocked):
            s.connect(("192.0.2.1", 80))
    finally:
        s.close()


def test_urlopen_is_refused() -> None:
    with pytest.raises(NetworkBlocked):
        urllib.request.urlopen("http://192.0.2.1/", timeout=2)
