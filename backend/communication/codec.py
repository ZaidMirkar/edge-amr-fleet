"""Packet format: one MessagePack array per UDP datagram.

    [version, type, sender, boot, seq, sent_at, body]   optionally followed by 16 bytes of HMAC

``boot`` increases every time a robot restarts, so packets from before a restart are recognizable.
"""

from __future__ import annotations

import hashlib
import hmac
import math
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
from typing import Any

import msgpack

VERSION = 1
MAX_PACKET = 1400  # stay below a normal network MTU so that packets are never fragmented
TAG_BYTES = 16


class MsgType(IntEnum):
    STATE = 1     # pose, health and right-of-way claims; doubles as the heartbeat
    INTENT = 2    # timed path for the next seconds
    TASKS = 3     # task records and bids
    HAZARD = 4    # blocked cells
    RULES = 5     # emergency stop and restricted zones, set by the operator
    REPORT = 6    # explanations and counters, sent to observers only
    PLAN = 7      # used only by the centralized baseline


class PacketError(ValueError):
    """The bytes are not a valid packet."""


@dataclass(frozen=True, slots=True)
class Packet:
    type: MsgType
    sender: str
    boot: int
    seq: int
    sent_at: float
    body: Any


def encode(packet: Packet, key: bytes | None = None) -> bytes:
    data: bytes = msgpack.packb(
        [VERSION, int(packet.type), packet.sender, packet.boot, packet.seq, packet.sent_at,
         packet.body],
        use_single_float=False,
    )
    if key is not None:
        data += hmac.new(key, data, hashlib.sha256).digest()[:TAG_BYTES]
    if len(data) > MAX_PACKET:
        raise PacketError(f"{packet.type.name} packet is {len(data)} bytes, limit {MAX_PACKET}")
    return data


@lru_cache(maxsize=512)
def decode(data: bytes, key: bytes | None = None) -> Packet:
    """Parse and check a packet. Raises PacketError on anything malformed or unauthentic.

    Cached because in lockstep simulation up to 19 robots decode the same bytes. The result only
    depends on the arguments, and receivers must treat the body as read-only.
    """
    if key is not None:
        data, tag = data[:-TAG_BYTES], data[-TAG_BYTES:]
        if not hmac.compare_digest(hmac.new(key, data, hashlib.sha256).digest()[:TAG_BYTES], tag):
            raise PacketError("bad authentication tag")
    try:
        version, kind, sender, boot, seq, sent_at, body = msgpack.unpackb(
            data, strict_map_key=False, use_list=False
        )
        if version != VERSION:
            raise PacketError(f"unsupported version {version!r}")
        kind = MsgType(kind)
    except PacketError:
        raise
    except Exception as exc:  # msgpack raises many unrelated types on garbage input
        raise PacketError(f"malformed packet: {exc}") from exc
    if not (isinstance(sender, str) and 0 < len(sender) <= 32):
        raise PacketError("bad sender")
    if type(boot) is not int or type(seq) is not int or boot < 0 or seq < 0:
        raise PacketError("bad boot or sequence number")
    if type(sent_at) is not float or not math.isfinite(sent_at):
        raise PacketError("bad timestamp")
    return Packet(kind, sender, boot, seq, sent_at, body)
