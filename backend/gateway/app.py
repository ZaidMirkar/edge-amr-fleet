"""Web server for the dashboard: ``python -m backend.gateway.app``.

Listens to the robots' broadcasts and pushes a snapshot to browsers over a WebSocket. Requests from
the operator go to the simulated warehouse (jobs, faults) or, for the emergency stop and restricted
zones, directly to the robots. Killing this program does not affect the fleet.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import logging
import mimetypes
import socket
import time
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import msgpack
import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from backend.agents.site_rules import SiteRules, zone_map
from backend.communication.codec import MsgType
from backend.communication.udp import UdpTransport, parse_address
from backend.core.config import DEFAULT_CONFIG, load_config
from backend.core.methods import LABELS
from backend.core.types import Cell
from backend.gateway.observer import FleetView
from backend.simulation.session import CONTROL_PORT

log = logging.getLogger(__name__)
WEB_ROOT = Path(__file__).resolve().parents[2] / "frontend" / "dist"
PUSH_HZ = 10
mimetypes.add_type("text/javascript", ".js")  # some Windows computers say text/plain


class Gateway:
    def __init__(
        self, config_path: Path, control: tuple[str, int],
        robots: Mapping[str, tuple[str, int]] | None = None,
    ) -> None:
        """``robots`` lists addresses of robots outside the simulator. Then there is no simulated
        warehouse, and no true positions or collision counts either."""
        self.cfg = load_config(config_path)
        self.view = FleetView(self.cfg)
        self.external = bool(robots)
        self.transport = UdpTransport(("0.0.0.0" if robots else "127.0.0.1", 0), robots)
        self.truth: dict[str, Any] = {}
        self.rules = SiteRules()
        self.browsers: set[WebSocket] = set()
        self._control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._control.connect(control)
        self._control.setblocking(False)
        self._pending: dict[int, asyncio.Future[tuple[bool, str]]] = {}
        self._number = 0
        self._heard = 0.0
        if self.external:
            run = time.time_ns() // 1_000_000
            self.view.restart(run)
            self.truth = {"paused": False, "setup": {
                "id": run, "robots": len(robots or {}), "tasks": 0, "method": "P", "seed": 0,
                "label": "Robots outside the simulator"}}

    @property
    def online(self) -> bool:
        return time.monotonic() - self._heard < 2.0

    # -- operator requests ---------------------------------------------------------------------

    async def request(self, command: str, args: dict[str, Any]) -> str:
        """Carry out a request. Raises ValueError with a readable reason if refused."""
        if command == "estop":
            self._set_rules(bool(args.get("on", True)), self.rules.zones)
            return "Emergency stop sent" if self.rules.stop else "Emergency stop released"
        if command == "zone":
            zones = {name: cells for name, cells in self.rules.zones}
            name, cells = str(args["name"])[:30], args.get("cells")
            if cells:
                zones[name] = frozenset(Cell(int(x), int(y)) for x, y in cells)
                total = sum(len(z) for z in zones.values())
                if total > 200:
                    raise ValueError("Restricted zones may cover at most 200 cells")
            else:
                zones.pop(name, None)
            self._set_rules(self.rules.stop, zone_map(zones))
            return f"Zone {name} {'restricted' if cells else 'opened'}"
        if self.external:
            raise ValueError("Only possible in the simulated warehouse")
        self._number += 1
        number = self._number
        future = self._pending[number] = asyncio.get_running_loop().create_future()
        try:
            self._control.send(msgpack.packb([number, command, args]))
            ok, message = await asyncio.wait_for(future, 30.0 if command == "reset" else 5.0)
        except (TimeoutError, OSError) as exc:
            raise ValueError("The simulated warehouse does not answer") from exc
        finally:
            self._pending.pop(number, None)
        if not ok:
            raise ValueError(message)
        return message

    def _set_rules(self, stop: bool, zones: tuple[tuple[str, frozenset[Cell]], ...]) -> None:
        version = max(self.rules.version + 1, time.time_ns() // 1_000_000)
        self.rules = SiteRules(version, stop, zones)
        self._send_rules()

    def _send_rules(self) -> None:
        """Directly to every robot. Repeated, and it also tells robots where we listen."""
        radio, now = self.view.radio, float(self.truth.get("time", 0.0))
        radio.send(MsgType.RULES, self.rules.body(), now)
        for data in radio.drain():
            self.transport.send(data)

    # -- background work -----------------------------------------------------------------------

    def _read_control(self) -> None:
        while True:
            try:
                data = self._control.recv(65535)
            except BlockingIOError:
                return
            except OSError:
                return  # the warehouse process is not running
            kind, content = msgpack.unpackb(data, strict_map_key=False)
            if kind == "truth":
                self._heard = time.monotonic()
                self.truth = content
                if content["setup"]["id"] != self.view.run:
                    self.view.restart(content["setup"]["id"])
                    self.rules = SiteRules()
                self.transport.peers = {
                    r: ("127.0.0.1", row[10]) for r, row in content["robots"].items()
                }
            elif content[0] in self._pending and not self._pending[content[0]].done():
                self._pending[content[0]].set_result((bool(content[1]), str(content[2])))

    async def work(self) -> None:
        self._begin = time.monotonic()
        last_hello = last_rules = last_push = 0.0
        while True:
            await asyncio.sleep(0.02)
            wall = time.monotonic()
            if wall - last_hello > 1.0:
                last_hello = wall
                with contextlib.suppress(OSError):
                    self._control.send(msgpack.packb([0, "subscribe", {}]))
            self._read_control()
            if self.external:
                self._heard, self.truth["time"] = wall, wall - self._begin
            now = float(self.truth.get("time", 0.0))
            ports = set(self.transport.peers.values())
            heard = [data for data, sender in self.transport.receive() if sender in ports]
            if self.view.run is not None:
                self.view.hear(heard, now)
                self.view.advance(now, self.truth)
            if wall - last_rules > 1.0:
                last_rules = wall
                self._send_rules()
            if wall - last_push > 1.0 / PUSH_HZ:
                last_push = wall
                await self._push(now)

    async def _push(self, now: float) -> None:
        if not self.browsers:
            return
        content = self.view.snapshot(now, self.truth, self.rules)
        content["online"] = self.online
        content["simulated"] = not self.external
        text = json.dumps(content, separators=(",", ":"))
        for browser in list(self.browsers):
            try:
                await asyncio.wait_for(browser.send_text(text), 1.0)
            except (TimeoutError, RuntimeError, WebSocketDisconnect):
                self.browsers.discard(browser)

    def close(self) -> None:
        self.transport.close()
        self._control.close()


def same_origin(origin: str | None, host: str | None) -> bool:
    """Browsers always state the origin of such requests. Refuse other websites, which could
    otherwise operate the robots through the browser of somebody who has this page open."""
    return origin is None or urlsplit(origin).netloc == host


def create_app(gateway: Gateway) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        worker = asyncio.create_task(gateway.work())
        yield
        worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker
        gateway.close()

    app = FastAPI(title="AMR fleet dashboard", lifespan=lifespan)

    @app.get("/api/layout")
    async def layout() -> dict[str, Any]:
        plan = gateway.view.layout
        return {
            "width": plan.width, "height": plan.height, "cell": plan.cell_size,
            "racks": [[int(x), int(y)] for x, y in zip(*plan.blocked.nonzero(), strict=True)],
            "stations": [{"id": s.id, "kind": s.kind.name, "x": s.cell.x, "y": s.cell.y}
                         for s in plan.stations.values()],
            "zones": [{"id": z.id, "kind": z.kind.name, "cells": [list(c) for c in z.cells]}
                      for z in plan.zones.values()],
            "methods": {k: v for k, v in LABELS.items() if k != "B1"},
            "radius": gateway.cfg.robot.radius,
            "max_payload": gateway.cfg.robot.max_payload,
        }

    @app.get("/api/log")
    async def decisions(after: int = 0) -> list[dict[str, Any]]:
        return [d for d in gateway.view.decisions if d["id"] > after]

    @app.get("/api/history")
    async def history() -> list[dict[str, Any]]:
        return list(gateway.view.history)

    @app.post("/api/command/{command}")
    async def command(command: str, request: Request) -> dict[str, str]:
        if not same_origin(request.headers.get("origin"), request.headers.get("host")):
            raise HTTPException(403, "Requests from other websites are refused")
        try:
            args = await request.json()
            if not isinstance(args, dict):
                raise ValueError("Expected an object")
            return {"message": await gateway.request(command, args)}
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.websocket("/ws")
    async def live(browser: WebSocket) -> None:
        if not same_origin(browser.headers.get("origin"), browser.headers.get("host")):
            await browser.close(1008)
            return
        await browser.accept()
        gateway.browsers.add(browser)
        try:
            while True:
                await browser.receive_text()
        except WebSocketDisconnect:
            gateway.browsers.discard(browser)

    if WEB_ROOT.is_dir():
        app.mount("/", StaticFiles(directory=WEB_ROOT, html=True))
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1",
                        help="there is no login, so only listen beyond this machine on a trusted "
                             "network")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--control", type=int, default=CONTROL_PORT)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--robot", action="append", default=[], metavar="NAME=HOST:PORT",
                        help="observe this robot instead of the simulated warehouse; repeatable")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    robots = {name: parse_address(addr) for name, addr in (r.split("=", 1) for r in args.robot)}
    gateway = Gateway(args.config, ("127.0.0.1", args.control), robots)
    uvicorn.run(create_app(gateway), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
