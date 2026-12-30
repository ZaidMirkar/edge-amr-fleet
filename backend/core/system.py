"""Everything that differs between Windows, macOS and Linux. No other module asks for the system."""

from __future__ import annotations

import signal
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _MemoryCounters(ctypes.Structure):
        """PROCESS_MEMORY_COUNTERS of the Windows API."""

        _fields_ = [("size", wintypes.DWORD), ("page_faults", wintypes.DWORD),
                    ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                    ("others", ctypes.c_size_t * 6)]

    def peak_memory_mb() -> float:
        """Most memory this process has used so far."""
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        read = kernel.K32GetProcessMemoryInfo
        read.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MemoryCounters), wintypes.DWORD]
        counters = _MemoryCounters(size=ctypes.sizeof(_MemoryCounters))
        ok = read(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.size)
        return float(counters.peak_working_set) / 2**20 if ok else 0.0

    # Windows has no polite request to end another program, except Ctrl+Break, which goes to a whole
    # process group. So each program gets a group of its own. Ctrl+C does not reach it there.
    _NEW_GROUP = subprocess.CREATE_NEW_PROCESS_GROUP
    _STOP_SIGNALS = (signal.SIGTERM, signal.SIGBREAK)

    def ask_to_stop(program: subprocess.Popen[bytes]) -> None:
        """Let the program clean up and end."""
        try:
            program.send_signal(signal.CTRL_BREAK_EVENT)
        except OSError:  # there is no console window to pass it on
            program.terminate()
else:
    import resource

    def peak_memory_mb() -> float:
        """Most memory this process has used so far."""
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak / 2**20 if sys.platform == "darwin" else peak / 2**10  # bytes or kilobytes

    _NEW_GROUP = 0
    _STOP_SIGNALS = (signal.SIGTERM,)

    def ask_to_stop(program: subprocess.Popen[bytes]) -> None:
        """Let the program clean up and end."""
        program.terminate()


def start_program(
    command: Sequence[str], cwd: Path | None = None, env: Mapping[str, str] | None = None
) -> subprocess.Popen[bytes]:
    """Start a program that ``ask_to_stop`` can end."""
    return subprocess.Popen(command, cwd=cwd, env=env, creationflags=_NEW_GROUP)


def stop_program(program: subprocess.Popen[bytes], patience: float = 10.0) -> None:
    """End a program: first politely, then by force."""
    if program.poll() is None:
        ask_to_stop(program)
    try:
        program.wait(patience)
    except subprocess.TimeoutExpired:
        program.kill()
        program.wait()


def stop_requests_as_interrupt() -> None:
    """From now on a request to stop raises KeyboardInterrupt, as Ctrl+C does.

    On Windows it does not wake a sleeping program, so never sleep for long in one go.
    """
    for number in _STOP_SIGNALS:
        signal.signal(number, signal.default_int_handler)


def ignore_stop_requests() -> None:
    """While cleaning up, so that a second Ctrl+C cannot interrupt it."""
    for number in (signal.SIGINT, *_STOP_SIGNALS):
        signal.signal(number, signal.SIG_IGN)
