"""What differs between operating systems, and what Windows does that others do not."""

import os
import sys
import time
from pathlib import Path

from backend.communication.udp import UdpTransport
from backend.core.system import peak_memory_mb, start_program, stop_program

ROOT = Path(__file__).resolve().parents[1]
POLITE = """
import pathlib, sys, time
from backend.core.system import stop_requests_as_interrupt
folder = pathlib.Path(sys.argv[1])
stop_requests_as_interrupt()
(folder / "ready").touch()
try:
    while True:
        time.sleep(0.1)
except KeyboardInterrupt:
    (folder / "cleaned").touch()
"""
DEAF = """
import pathlib, sys, time
from backend.core.system import ignore_stop_requests
ignore_stop_requests()
(pathlib.Path(sys.argv[1]) / "ready").touch()
time.sleep(60)
"""


def start(code, folder):
    program = start_program([sys.executable, "-c", code, str(folder)], cwd=ROOT)
    end = time.monotonic() + 30
    while not (folder / "ready").exists():
        assert time.monotonic() < end and program.poll() is None
        time.sleep(0.05)
    return program


def test_a_stopped_program_can_clean_up(tmp_path):
    program = start(POLITE, tmp_path)
    stop_program(program)
    assert program.poll() == 0 and (tmp_path / "cleaned").exists()


def test_a_program_that_does_not_listen_is_ended_by_force(tmp_path):
    program = start(DEAF, tmp_path)
    stop_program(program, patience=0.5)
    assert program.poll() not in (None, 0)


def test_peak_memory_is_plausible():
    assert 10 < peak_memory_mb() < 4000


def test_receiving_goes_on_after_a_peer_has_ended():
    """Windows raises ConnectionResetError on the receiving socket if a peer's port is closed."""
    class Socket:
        events = [ConnectionResetError(), (b"one", ("127.0.0.1", 1)), ConnectionResetError(),
                  (b"two", ("127.0.0.1", 1)), BlockingIOError()]

        def recvfrom(self, size):
            event = self.events.pop(0)
            if isinstance(event, Exception):
                raise event
            return event

    link = UdpTransport(("127.0.0.1", 0))
    link.close()
    link._sock = Socket()
    assert [data for data, _ in link.receive()] == [b"one", b"two"]


def test_every_script_exists_for_every_system():
    for name in ("setup", "check", "start", "documentation/latex/build"):
        shell, batch = ROOT / f"{name}.sh", ROOT / f"{name}.bat"
        assert b"\r" not in shell.read_bytes(), "a carriage return breaks shell scripts"
        lines = batch.read_bytes().split(b"\n")[:-1]
        assert lines and all(line.endswith(b"\r") for line in lines), "batch files need CRLF"


def test_file_names_work_on_windows():
    reserved = {"con", "prn", "aux", "nul", *(f"{p}{i}" for p in ("com", "lpt") for i in range(10))}
    skipped = {".venv", "node_modules", "output", ".git", "dist"}
    seen = {}
    for folder, folders, files in os.walk(ROOT):
        folders[:] = [f for f in folders if f not in skipped]
        for name in folders + files:
            path = os.path.relpath(os.path.join(folder, name), ROOT)
            assert not set('<>:"|?*\\') & set(name) and name[-1] not in ". ", path
            assert name.split(".")[0].lower() not in reserved, path
            assert seen.setdefault(path.lower(), path) == path, "differs only in upper case"
