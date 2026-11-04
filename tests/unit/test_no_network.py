import socket

import pytest


def test_test_suite_blocks_outbound_connections():
    with socket.socket() as sock, pytest.raises(RuntimeError, match="must not use the network"):
        sock.connect(("203.0.113.1", 443))  # TEST-NET-3 documentation address
