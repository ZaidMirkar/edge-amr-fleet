"""Real robot-to-robot UDP. Every packet goes straight to each peer; there is no relay or broker."""

from __future__ import annotations

import logging
import socket
from collections.abc import Container, Mapping

from backend.communication.codec import MAX_PACKET

log = logging.getLogger(__name__)
Address = tuple[str, int]


def parse_address(text: str) -> Address:
    host, _, port = text.rpartition(":")
    if not 0 <= int(port) <= 65535:
        raise ValueError(f"{text}: a port is a number from 0 to 65535")
    return host, int(port)


class UdpTransport:
    """Non-blocking unicast to a table of peers. ``peers`` may be changed while running."""

    def __init__(self, bind: Address, peers: Mapping[str, Address] | None = None) -> None:
        self.peers: dict[str, Address] = dict(peers or {})
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
        self._sock.bind(bind)
        self._sock.setblocking(False)
        self.address: Address = self._sock.getsockname()
        self.sent_bytes = 0

    def send(
        self, data: bytes, only: Container[str] | None = None, skip: Container[str] = ()
    ) -> None:
        """Send to all peers, or to those in ``only``, except those in ``skip``."""
        for name, address in list(self.peers.items()):
            if name in skip or (only is not None and name not in only):
                continue
            try:
                self._sock.sendto(data, address)
                self.sent_bytes += len(data)
            except OSError as exc:  # an unreachable peer must never stop the others
                log.debug("send to %s failed: %s", name, exc)

    def receive(self) -> list[tuple[bytes, Address]]:
        """Everything that has arrived since the last call."""
        out: list[tuple[bytes, Address]] = []
        for _ in range(5000):
            try:
                data, address = self._sock.recvfrom(MAX_PACKET + 1)
            except BlockingIOError:
                break
            except OSError as exc:  # a peer has stopped; Windows reports it here
                log.debug("receive failed: %s", exc)
                continue
            out.append((data, address))
        return out

    def close(self) -> None:
        self._sock.close()
