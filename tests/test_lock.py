import subprocess
import sys

from server.config import ROOT
from server.lock import FileLock

HOLD = """
import sys
from pathlib import Path
from server.lock import FileLock
with FileLock(Path(sys.argv[1])) as lock:
    print(lock.acquire(), flush=True)
    sys.stdin.read()
"""


def test_only_one_process_gets_the_lock(tmp_path):
    path = tmp_path / "lock"
    command = [sys.executable, "-c", HOLD, str(path)]
    other = subprocess.Popen(
        command, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    try:
        assert other.stdout.readline().strip() == "True"
        with FileLock(path) as lock:
            assert not lock.acquire()
            other.communicate(timeout=10)  # it ends, which frees the lock
            assert lock.acquire()
    finally:
        other.kill()
    with FileLock(path) as lock:
        assert lock.acquire()  # leaving a with block frees it too
