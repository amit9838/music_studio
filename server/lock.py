"""A lock on a file that other processes respect, on macOS, Linux and Windows."""

import sys
from pathlib import Path
from typing import IO, Self

if sys.platform == "win32":
    import msvcrt

    def _take(file: IO) -> None:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)

    def _release(file: IO) -> None:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _take(file: IO) -> None:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _release(file: IO) -> None:
        fcntl.flock(file, fcntl.LOCK_UN)


class FileLock:
    """Use it in a with block, which gives the lock back at the end."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._held = False

    def __enter__(self) -> Self:
        self._file = open(self._path, "a")
        return self

    def acquire(self) -> bool:
        """Try once, without waiting. False means that another process has it."""
        try:
            _take(self._file)
        except (BlockingIOError, PermissionError):  # macOS and Linux, then Windows
            return False
        self._held = True
        return True

    def __exit__(self, *_: object) -> None:
        if self._held:
            _release(self._file)
            self._held = False
        self._file.close()
