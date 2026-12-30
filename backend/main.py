"""Command line entry point: ``python -m backend.main <command>``."""

from __future__ import annotations

import argparse
import logging
import socket
import sys
import time
from pathlib import Path

from backend.core.config import DEFAULT_CONFIG, Config, ConfigError, load_config
from backend.core.methods import METHODS
from backend.core.system import (
    ignore_stop_requests,
    start_program,
    stop_program,
    stop_requests_as_interrupt,
)
from backend.core.types import Cell, SensorFrame, VelocityCommand
from backend.environment.layout import StationKind
from backend.simulation.demo import ScriptedDriver
from backend.simulation.faults import Fault, FaultSchedule
from backend.simulation.lockstep import LockstepRunner
from backend.simulation.trace import Trace
from backend.simulation.world import World

CONTROL_PORT = 9700  # as in simulation/session.py, which is only loaded when it is needed


def cmd_layout(cfg: Config, args: argparse.Namespace) -> None:
    world = World(cfg)
    print(world.layout.ascii())
    counts = {k.value: len(world.layout.stations_of(k)) for k in StationKind}
    print(f"{world.layout.width} x {world.layout.height} cells, stations: {counts}")


def cmd_demo(cfg: Config, args: argparse.Namespace) -> None:
    """Three scripted robots on separate routes, with one aisle blocked during the run."""
    from backend.simulation.render import render

    world = World(cfg)
    stations = world.layout.stations
    columns = world.layout.aisle_columns
    plans = {
        "R01": [stations["PK1"].cell, Cell(columns[1], 16), stations["DR1"].cell],
        "R02": [stations["LD2"].cell, Cell(columns[5], 6), stations["DR3"].cell],
        "R03": [stations["LD4"].cell, Cell(columns[9], 15), stations["DR6"].cell],
    }
    drivers = {}
    for robot_id, stops in plans.items():
        world.add_robot(robot_id, stops[0])
        drivers[robot_id] = ScriptedDriver(world, robot_id, stops)
    block = {"cells": [Cell(columns[7], 6), Cell(columns[7], 7)]}
    trace = Trace()
    faults = FaultSchedule([Fault(5.0, "block_cells", block)])
    runner = LockstepRunner(world, drivers, faults, trace)
    runner.run(args.seconds)
    out = Path(args.out)
    trace.write_csv(out / "phase02_demo.csv")
    render(world, out / "phase02_demo.png", trace, "Phase 2: scripted routes in the simulator")
    for robot in world.robots.values():
        state = "arrived" if drivers[robot.id].done else "still driving"
        print(f"{robot.id}: {state}, {robot.distance:.1f} m, {robot.energy_wh:.2f} Wh, "
              f"battery {robot.soc:.1%}")
    print("events:", [(e.time, e.kind) for e in world.events])
    print(f"trace digest: {trace.digest}\nfiles: {out}/phase02_demo.csv, {out}/phase02_demo.png")


def cmd_distributed(cfg: Config, args: argparse.Namespace) -> None:
    """One operating-system process per robot, in real time."""
    from backend.simulation.server import WorldServer

    parking = World(cfg).layout.stations_of(StationKind.PARKING)
    if not 1 <= args.robots <= len(parking):
        raise SystemExit(f"This hall has parking for 1 to {len(parking)} robots")
    stop_requests_as_interrupt()  # also stop the robots' processes
    server = WorldServer(cfg, args.config)
    try:
        for i, station in enumerate(parking[:args.robots], start=1):
            server.add_robot(f"R{i:02d}", station.cell)
        server.wait_until_connected()
        for robot_id, body in server.bodies.items():
            pid = body.process.pid if body.process else None
            print(f"{robot_id}: process {pid}, UDP port {body.port}")
        server.run(args.seconds)
        ticks = round(args.seconds * cfg.simulation.control_hz)
        print(f"{args.seconds:.0f} s in real time, {server.late_ticks} of {ticks} ticks late")
    except KeyboardInterrupt:
        pass
    finally:
        ignore_stop_requests()
        server.close()


def cmd_warehouse(cfg: Config, args: argparse.Namespace) -> None:
    """The simulated warehouse with one process per robot, controlled from the dashboard."""
    from backend.simulation.session import RequestError, Session

    stop_requests_as_interrupt()  # before the first robot process starts, so that none is left over
    session = None
    try:
        session = Session(args.port, args.config, args.robots, args.tasks, args.method,
                          cfg.seed, args.paused)
        print(f"warehouse running, control port {session.address[1]}; stop with Ctrl+C", flush=True)
        session.run()
    except RequestError as exc:
        raise SystemExit(str(exc)) from None
    except KeyboardInterrupt:
        pass
    finally:
        # Ctrl+C reaches us from the terminal and again from the ``dashboard`` command.
        ignore_stop_requests()
        if session is not None:
            session.close()


def _control_port(wanted: int | None) -> int:
    """The usual port, or any free one if another warehouse is running already."""
    for port in (CONTROL_PORT, 0) if wanted is None else (wanted,):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            free: int = sock.getsockname()[1]
            return free
    raise SystemExit(f"UDP port {wanted} is in use. Is another warehouse running?")


def cmd_dashboard(cfg: Config, args: argparse.Namespace) -> None:
    """Start the simulated warehouse and the dashboard server as two separate programs."""
    if not (Path(__file__).resolve().parents[1] / "frontend" / "dist").is_dir():
        raise SystemExit("The dashboard is not built. Run: cd frontend && npm ci && npm run build")
    python, port, control = sys.executable, str(args.port), str(_control_port(args.control_port))
    warehouse = [python, "-m", "backend.main", "--config", str(args.config),
                 "--seed", str(cfg.seed), "warehouse", "--robots", str(args.robots),
                 "--tasks", str(args.tasks), "--method", args.method, "--port", control]
    gateway = [python, "-m", "backend.gateway.app", "--config", str(args.config), "--port", port,
               "--host", args.host, "--control", control]
    stop_requests_as_interrupt()
    programs = [start_program(c) for c in (warehouse, gateway)]
    shown = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    print(f"open http://{shown}:{port} in a browser; stop with Ctrl+C", flush=True)
    if args.host not in ("127.0.0.1", "localhost"):
        print("Other devices can open it too. There is no login, so use a trusted network.",
              flush=True)
    try:
        while all(p.poll() is None for p in programs):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        ignore_stop_requests()
        for program in programs:
            stop_program(program)


class _Circler:
    """Keeps every robot moving so that the benchmark is not measuring parked robots."""

    def step(self, frame: SensorFrame) -> VelocityCommand:
        return VelocityCommand(0.05, 1.0)  # a 5 cm circle, so nobody touches a wall


def cmd_bench(cfg: Config, args: argparse.Namespace) -> None:
    """Simulator speed without agents, best of three runs."""
    print("robots  sim-seconds per real second")
    for count in (3, 5, 10, 20):
        best = 0.0
        for _ in range(3):
            world = World(cfg)
            for i, station in enumerate(world.layout.stations_of(StationKind.PARKING)[:count]):
                world.add_robot(f"R{i + 1:02d}", station.cell)
            runner = LockstepRunner(world, {r: _Circler() for r in world.robots})
            start = time.perf_counter()
            runner.run(args.seconds)
            best = max(best, args.seconds / (time.perf_counter() - start))
        print(f"{count:6d}  {best:8.0f}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="backend.main", description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--seed", type=int, help="override the seed in the config")
    parser.add_argument("--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("layout", help="print the map").set_defaults(run=cmd_layout)
    demo = commands.add_parser("demo", help="scripted run with CSV and PNG output")
    demo.add_argument("--seconds", type=float, default=60.0)
    demo.add_argument("--out", default="output")
    demo.set_defaults(run=cmd_demo)
    dist = commands.add_parser("distributed", help="one process per robot, real UDP")
    dist.add_argument("--robots", type=int, default=3)
    dist.add_argument("--seconds", type=float, default=10.0)
    dist.set_defaults(run=cmd_distributed)
    methods = [m for m in METHODS if m != "B1"]  # B1 exists only in the experiments
    house = commands.add_parser("warehouse", help="run the simulated warehouse for the dashboard")
    house.add_argument("--robots", type=int, default=3)
    house.add_argument("--tasks", type=int, default=12)
    house.add_argument("--method", choices=methods, default="P")
    house.add_argument("--port", type=int, default=CONTROL_PORT)
    house.add_argument("--paused", action="store_true", help="wait for Start in the dashboard")
    house.set_defaults(run=cmd_warehouse)
    board = commands.add_parser("dashboard", help="simulated warehouse and dashboard together")
    board.add_argument("--robots", type=int, default=5)
    board.add_argument("--tasks", type=int, default=25)
    board.add_argument("--method", choices=methods, default="P")
    board.add_argument("--port", type=int, default=8000)
    board.add_argument("--control-port", type=int, help="UDP port between the two programs "
                       f"(default: {CONTROL_PORT}, or a free one if that is in use)")
    board.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets other devices on the "
                       "network open it. There is no login")
    board.set_defaults(run=cmd_dashboard)
    bench = commands.add_parser("bench", help="measure simulator speed")
    bench.add_argument("--seconds", type=float, default=20.0)
    bench.set_defaults(run=cmd_bench)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)
    try:
        cfg = load_config(args.config, {} if args.seed is None else {"seed": args.seed})
        args.run(cfg, args)
    except ConfigError as exc:
        raise SystemExit(f"Error in the settings: {exc}") from None


if __name__ == "__main__":
    main()
