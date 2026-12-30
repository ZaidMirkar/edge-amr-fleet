"""Round-trip time of a STATE-sized packet between two processes on this computer."""

from __future__ import annotations

import multiprocessing as mp
import select
import time

import numpy as np

from backend.communication.udp import UdpTransport


def echo(port_pipe, reply_port: int) -> None:  # type: ignore[no-untyped-def]
    link = UdpTransport(("127.0.0.1", 0), {"main": ("127.0.0.1", reply_port)})
    port_pipe.send(link.address[1])
    while True:
        select.select([link._sock], [], [], 5)
        for data, _ in link.receive():
            if data == b"stop":
                return
            link.send(data)


if __name__ == "__main__":
    ours, theirs = mp.Pipe()
    link = UdpTransport(("127.0.0.1", 0))
    child = mp.Process(target=echo, args=(theirs, link.address[1]))
    child.start()
    link.peers = {"echo": ("127.0.0.1", ours.recv())}
    times, lost = [], 0
    for _ in range(3000):
        start = time.perf_counter()
        link.send(b"x" * 150)
        ready = select.select([link._sock], [], [], 0.5)[0]
        if ready:
            link.receive()
            times.append((time.perf_counter() - start) * 1e6)
        else:
            lost += 1
    link.send(b"stop")
    child.join()
    print(f"round trips {len(times)}, lost {lost}, median {np.median(times):.0f} us, "
          f"99th percentile {np.percentile(times, 99):.0f} us")
