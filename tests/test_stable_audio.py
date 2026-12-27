import pytest

pytest.importorskip("mlx.core")
pytest.importorskip("sentencepiece")

from server.model.stable_audio import STEPS, _schedule


def test_noise_goes_from_all_to_none():
    times = _schedule().tolist()
    assert len(times) == STEPS + 1
    assert (times[0], times[-1]) == (1.0, 0.0)
    assert times == sorted(times, reverse=True)
