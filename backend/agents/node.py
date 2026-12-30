"""Runs one robot agent as its own process, on this machine or on a robot's computer.

    python -m backend.agents.node --id R01 --listen 0.0.0.0:9101 \
        --peer R02=192.168.1.12:9102 --driver 127.0.0.1:9000
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np

from backend.agents.agent import RobotAgent
from backend.communication.codec import MsgType, PacketError, decode
from backend.communication.peers import Link
from backend.communication.udp import UdpTransport, parse_address
from backend.core.config import DEFAULT_CONFIG, Config, load_config
from backend.core.system import peak_memory_mb
from backend.core.types import Cell, SensorFrame
from backend.hal.driver import RobotDriver
from backend.hal.remote import RemoteDriver

log = logging.getLogger(__name__)
OBSERVER = "OPERATOR"  # the dashboard's name on the network


class AgentNode:
    def __init__(
        self, robot_id: str, cfg: Config, transport: UdpTransport, driver: RobotDriver,
        key: bytes | None = None, home: Cell | None = None,
    ) -> None:
        self.id, self.cfg, self.key = robot_id, cfg, key
        self.transport, self.driver = transport, driver
        self.agent: RobotAgent | None = None
        self._rng = np.random.default_rng()
        self._home = home
        self._last_report = 0.0
        self._slowest = 0.0                  # longest agent step since the last report, in ms
        self._cpu = (time.monotonic(), time.process_time())

    def _inbox(self) -> list[bytes]:
        """Received packets, minus those the simulated radio conditions would have lost.

        Any robot that contacts us with a valid packet becomes a peer, so newcomers need only know
        one address each way.
        """
        loss, cut = self.driver.conditions
        kept = []
        for data, address in self.transport.receive():
            if loss and self._rng.random() < loss:
                continue
            try:
                sender = decode(data, self.key).sender
            except PacketError:
                kept.append(data)  # let the agent count it
                continue
            if sender in cut:
                continue
            if sender != self.id:
                self.transport.peers[sender] = address
            kept.append(data)
        return kept

    def spin_once(self, timeout: float = 0.5) -> bool:
        """Wait for one sensor frame and react to it. Returns False if none came."""
        if not self.driver.wait(timeout):
            return False
        frame = self.driver.read()
        if frame is None:
            return self.driver.start is not None
        if self.agent is None:
            assert self.driver.start is not None
            self.agent = RobotAgent(
                self.id, self.cfg, self.driver.start, boot=time.time_ns() // 1_000_000, key=self.key
            )
            if self._home is not None:
                self.agent.mission.home = self._home
        # While catching up after a delay, our clock is in the past and fresh packets would seem to
        # come from the future. Leave them in the socket until we are up to date.
        inbox = [] if self.driver.behind else self._inbox()
        begin = time.perf_counter()
        out = self.agent.step(frame, inbox)
        self._slowest = max(self._slowest, 1000 * (time.perf_counter() - begin))
        self.driver.write(out.command)
        _, cut = self.driver.conditions
        for data in out.packets:
            self.transport.send(data, skip=cut)
        self._report(self.agent, frame, cut)
        return True

    def _report(self, agent: RobotAgent, frame: SensorFrame, cut: frozenset[str]) -> None:
        """Tell observers what we are doing and why, twice a second. Robots never get this."""
        now = frame.time
        if OBSERVER not in self.transport.peers or now - self._last_report < 0.5:
            return
        self._last_report = now
        wall, cpu = time.monotonic(), time.process_time()
        load = (cpu - self._cpu[1]) / max(1e-6, wall - self._cpu[0])
        self._cpu = (wall, cpu)
        mission, nav = agent.mission, agent.nav
        body = {
            "ph": mission.phase.value, "t": mission.current, "f": mission.following,
            "ch": mission.charger, "g": nav.goal, "it": frame.item,
            "n": [mission.completed, nav.reroutes, nav.deadlocks, nav.retreats,
                  round(nav.deadlock_time, 2)],
            "c": [(p.peer, round(p.x, 2), round(p.y, 2), round(p.time, 1), round(p.risk, 3))
                  for p in agent.predictions[:4]],
            "l": sorted(v.id for v in agent.views.values() if v.link is Link.LOST),
            "cpu": round(100 * load, 1), "mem": round(peak_memory_mb(), 1),
            "ms": round(self._slowest, 2),
        }
        self._slowest = 0.0
        agent.radio.send(MsgType.REPORT, body, now)
        for decision in agent.log.drain()[-12:]:
            agent.radio.send(
                MsgType.REPORT, {"d": (round(decision.time, 2), decision.rule, decision.text)}, now
            )
        for data in agent.radio.drain():
            self.transport.send(data, only=(OBSERVER,), skip=cut)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True)
    parser.add_argument("--listen", required=True, help="host:port for robot-to-robot packets")
    parser.add_argument("--peer", action="append", default=[], help="NAME=host:port, repeatable")
    parser.add_argument("--driver", required=True, help="host:port of the robot body")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--set", type=json.loads, default={}, metavar="JSON",
                        help='settings that replace those in the config, e.g. {"seed": 2}')
    parser.add_argument("--home", help="x,y of this robot's parking bay (default: where it starts)")
    parser.add_argument("--key-file", type=Path, help="shared secret; all robots need the same")
    parser.add_argument("--give-up", type=float, default=0.0,
                        help="exit after this many seconds without a sensor frame (0 = never)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format=f"%(asctime)s {args.id} %(message)s")
    peers = {name: parse_address(addr) for name, addr in (p.split("=", 1) for p in args.peer)}
    transport = UdpTransport(parse_address(args.listen), peers)
    driver = RemoteDriver(args.id, parse_address(args.driver))
    key = args.key_file.read_bytes().strip() if args.key_file else None
    if key == b"":
        parser.error(f"{args.key_file} is empty, so it would protect nothing")
    home = Cell(*(int(v) for v in args.home.split(","))) if args.home else None
    node = AgentNode(args.id, load_config(args.config, args.set), transport, driver, key, home)
    last = time.monotonic()
    try:
        while True:
            if node.spin_once():
                last = time.monotonic()
            else:
                driver.write_hello()
                if args.give_up and time.monotonic() - last > args.give_up:
                    log.warning("no sensor data for %.0f s, exiting", args.give_up)
                    return
    except KeyboardInterrupt:
        pass
    finally:
        driver.emergency_stop()
        transport.close()


if __name__ == "__main__":
    main()
