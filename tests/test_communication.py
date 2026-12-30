import math
import os
import time

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from backend.communication.codec import MsgType, Packet, PacketError, decode, encode
from backend.communication.peers import Link, PeerTable
from backend.communication.radio import Radio
from backend.communication.udp import UdpTransport, parse_address
from backend.core.config import NetworkConfig, load_config
from backend.simulation.network import SimNetwork


def packet(seq=0, boot=1, sent=0.0, sender="R02", kind=MsgType.STATE, body=None):
    return Packet(kind, sender, boot, seq, sent, body)


body = st.recursive(
    st.none() | st.booleans() | st.integers(-2**31, 2**31) | st.floats(allow_nan=False)
    | st.text(max_size=8),
    lambda inner: st.lists(inner, max_size=4).map(tuple)
    | st.dictionaries(st.text(max_size=4), inner, max_size=4),
    max_leaves=12,
)


@given(body, st.integers(0, 2**40), st.floats(0, 1e6))
def test_round_trip(content, seq, sent):
    original = packet(seq=seq, sent=sent, body=content)
    assert decode(encode(original)) == original
    assert decode(encode(original, b"k"), b"k") == original


@given(st.binary(max_size=200))
def test_garbage_never_crashes(data):
    try:
        decode(data)
    except PacketError:
        pass


def test_tampering_wrong_key_and_oversize_are_rejected():
    data = bytearray(encode(packet(body="hello"), b"key"))
    with pytest.raises(PacketError):
        decode(bytes(data), b"other")
    data[8] ^= 1
    with pytest.raises(PacketError):
        decode(bytes(data), b"key")
    with pytest.raises(PacketError):
        encode(packet(body="x" * 2000))


def test_old_duplicate_and_pre_restart_packets_are_rejected(cfg):
    table = PeerTable("R01", cfg.communication)
    assert table.accept(packet(seq=5), 0.0)
    assert not table.accept(packet(seq=5), 0.1)
    assert not table.accept(packet(seq=4), 0.1)
    assert table.accept(packet(seq=0, boot=2, sent=0.2), 0.2)   # restarted
    assert not table.accept(packet(seq=99, boot=1, sent=0.3), 0.3)
    assert not table.accept(packet(sender="R01"), 0.3)
    assert table.stats.old == 3


@pytest.mark.parametrize("offset", [0.0, 5000.0, -5000.0])
def test_late_packets_are_found_without_synchronized_clocks(cfg, offset):
    table = PeerTable("R01", cfg.communication)
    for i in range(10):
        assert table.accept(packet(seq=i, sent=i * 0.1 + offset), i * 0.1 + 0.01)
    assert not table.accept(packet(seq=10, sent=1.0 + offset), 1.0 + 0.9)
    assert table.stats.late == 1


def test_link_states_follow_silence_and_recover(cfg):
    table = PeerTable("R01", cfg.communication)
    table.accept(packet(), 0.0)
    assert table.refresh(0.0) == [("R02", Link.LOST, Link.ALIVE)]
    assert table.refresh(0.9) == []
    assert table.refresh(1.1) == [("R02", Link.ALIVE, Link.SUSPECT)]
    assert table.refresh(3.1) == [("R02", Link.SUSPECT, Link.LOST)]
    table.accept(packet(seq=1, sent=4.0), 4.0)
    assert table.refresh(4.0) == [("R02", Link.LOST, Link.ALIVE)]


def test_radio_numbers_packets_and_survives_garbage(cfg):
    a, b = Radio("R01", cfg.communication, 1), Radio("R02", cfg.communication, 1)
    a.send(MsgType.STATE, {"x": 1.5}, 0.0)
    a.send(MsgType.STATE, {"x": 1.6}, 0.1)
    got = b.receive([b"junk", *a.drain()], 0.1)
    assert [p.seq for p in got] == [0, 1] and b.peers.latest("R01", MsgType.STATE) == {"x": 1.6}
    assert b.peers.stats.malformed == 1
    assert a.due(MsgType.INTENT, 2, 0.0) and not a.due(MsgType.INTENT, 2, 0.4)
    assert a.due(MsgType.INTENT, 2, 0.4, force=True) and not a.due(MsgType.INTENT, 2, 0.5)


# -- simulated network -------------------------------------------------------------------------

def net(places=None, **kwargs):
    values = {"loss": 0.0, "burst_length": 1.0, "delay_mean": 0.0, "delay_jitter": 0.0, **kwargs}
    network = SimNetwork(NetworkConfig(**values), 1, (places or {}).get)
    for name in ("R01", "R02", "R03"):
        network.join(name)
    return network


@pytest.mark.parametrize("loss,burst", [(0.3, 1), (0.3, 5), (0.1, 10)])
def test_loss_rate_and_burst_length(loss, burst):
    network, n = net(), 60000
    network.set_loss(loss, burst)
    dropped = []
    for i in range(n):
        network.send("R01", b"x", i)
        dropped.append(not network.receive("R02", i + 0.5))
    assert np.mean(dropped) == pytest.approx(loss, rel=0.1)
    ends = sum(a and not b for a, b in zip(dropped, dropped[1:], strict=False))
    expected = 1 / (1 - loss) if burst == 1 else burst
    assert sum(dropped) / ends == pytest.approx(expected, rel=0.1)


def test_delay_and_no_same_tick_delivery():
    network = net(delay_mean=0.02)
    network.send("R01", b"x", 1.0)
    assert network.receive("R02", 1.01) == [] and network.receive("R02", 1.02) == [b"x"]
    instant = net()
    instant.send("R01", b"x", 1.0)
    assert instant.receive("R02", 1.05) == [b"x"]


def test_partition_radio_and_dead_zone():
    places = {"R01": (1.0, 1.0), "R02": (5.0, 5.0)}
    network = net(places)

    def heard():
        network.send("R01", b"x", 0.0)
        return [r for r in ("R02", "R03") if network.receive(r, 1.0)]

    assert heard() == ["R02", "R03"]
    network.partition([["R01", "R03"]])
    assert heard() == ["R03"]
    network.heal()
    network.radio_off("R03")
    assert heard() == ["R02"]
    network.radio_on("R03")
    network.add_dead_zone("Z", 4, 4, 6, 6)
    assert heard() == ["R03"]
    places["R02"] = (9.0, 9.0)
    assert heard() == ["R02", "R03"]


# -- real sockets ------------------------------------------------------------------------------

def test_udp_loopback_and_dead_peer():
    a, b = UdpTransport(("127.0.0.1", 0)), UdpTransport(("127.0.0.1", 0))
    gone = UdpTransport(("127.0.0.1", 0))
    a.peers = {"gone": gone.address, "b": b.address}
    gone.close()
    for i in range(50):
        a.send(str(i).encode())
        a.receive()
    deadline, got = time.monotonic() + 2, []
    while len(got) < 50 and time.monotonic() < deadline:
        got += b.receive()
    assert [d for d, _ in got] == [str(i).encode() for i in range(50)]
    a.close()
    b.close()


def test_floats_survive_exactly():
    value = math.pi * float(os.getpid())
    assert decode(encode(packet(body=value))).body == value


def test_clock_drift_and_a_bad_first_impression_do_not_cut_a_peer_off(cfg):
    """The delay baseline must follow the clocks, or a peer would be rejected for ever."""
    def share_accepted(offset):
        table = PeerTable("R1", cfg.communication)
        ok = [table.accept(Packet(MsgType.STATE, "R2", 0, i, i * 0.1, {}), i * 0.1 + offset(i))
              for i in range(3000)]
        return sum(ok[-1500:]) / 1500
    assert share_accepted(lambda i: 0.02 + 2e-3 * i * 0.1) == 1.0   # the clocks drift apart
    assert share_accepted(lambda i: -5.0 if i < 3 else 0.02) == 1.0  # we were behind at the start


def test_an_impossible_port_is_refused():
    with pytest.raises(ValueError):
        parse_address("127.0.0.1:99999")


def test_a_robot_that_restarts_and_falls_silent_is_still_missed():
    """Its first packet after the restart may be of any type. It must not count as reachable."""
    table = PeerTable("R01", load_config().communication)
    table.accept(Packet(MsgType.STATE, "R02", 1, 0, 0.0, {}), 0.0)
    table.refresh(0.1)
    table.accept(Packet(MsgType.TASKS, "R02", 2, 0, 0.0, {}), 1.0)
    table.refresh(1.1)
    assert [new for _, _, new in table.refresh(60.0)] == [Link.LOST]
