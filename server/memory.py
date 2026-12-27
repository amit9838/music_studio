"""How much memory a process uses, as Activity Monitor shows it."""

import ctypes
import sys

import psutil


class _Usage(ctypes.Structure):
    """rusage_info_v0 from macOS <sys/resource.h>."""

    _fields_ = [
        ("uuid", ctypes.c_uint8 * 16),
        ("user_time", ctypes.c_uint64),
        ("system_time", ctypes.c_uint64),
        ("idle_wakeups", ctypes.c_uint64),
        ("interrupt_wakeups", ctypes.c_uint64),
        ("pageins", ctypes.c_uint64),
        ("wired_size", ctypes.c_uint64),
        ("resident_size", ctypes.c_uint64),
        ("footprint", ctypes.c_uint64),
        ("start_time", ctypes.c_uint64),
        ("exit_time", ctypes.c_uint64),
    ]


def process_memory(pid: int) -> int:
    """Bytes in use, including graphics and compressed memory, which the usual figure omits."""
    if sys.platform == "darwin":
        usage = _Usage()
        library = ctypes.CDLL("/usr/lib/libproc.dylib")
        if library.proc_pid_rusage(pid, 0, ctypes.byref(usage)) == 0:
            return usage.footprint
    return psutil.Process(pid).memory_info().rss
