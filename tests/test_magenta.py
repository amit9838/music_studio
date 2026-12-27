import pytest

pytest.importorskip("mlx.core")
pytest.importorskip("ai_edge_litert")
pytest.importorskip("sentencepiece")

from server.model.magenta import UNSPECIFIED, drums_wanted


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        ("lo-fi hip hop beats", 1),
        ("trap with crisp hi-hats", 1),
        ("jazz, no drums", 0),
        ("drumless pads", 0),
        ("ambient pads", UNSPECIFIED),
    ],
)
def test_drums_wanted(prompt, expected):
    assert drums_wanted(prompt) == expected
