import os

from server.memory import process_memory


def test_counts_new_memory():
    before = process_memory(os.getpid())
    block = bytearray(os.urandom(1000)) * 50_000  # 50 MB
    assert 40_000_000 < process_memory(os.getpid()) - before < 80_000_000
    assert len(block) == 50_000_000
