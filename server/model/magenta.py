"""Magenta RealTime 2 on Apple Silicon.

Follows the text and .mlxfn inference steps of Google's magenta-rt library
(Apache 2.0, github.com/magenta/magenta-realtime) without its other dependencies.
"""

import re
from collections.abc import Callable
from pathlib import Path

import mlx.core as mx
import numpy as np
import sentencepiece
from ai_edge_litert.interpreter import Interpreter

FRAME_RATE = 25
STYLE_TOKENS, NOTE_TOKENS, CODEBOOKS = 12, 128, 12
TOKEN_OFFSET = 7  # six reserved tokens plus the "not specified" token
UNSPECIFIED = -1
MAX_TEXT = 128
TOP_K = 40


class Magenta:
    sample_rate = 48_000

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.step = mx.import_function(str(folder / "mrt2_small.mlxfn"))
        state = mx.load(str(folder / "mrt2_small_state.safetensors"))
        self.state = [state[f"state_{i}"] for i in range(len(state))]
        # The random key is the only two-number unsigned state array.
        self.key_index = next(
            i for i, s in enumerate(self.state) if s.shape == (1, 2) and s.dtype == mx.uint32
        )

    def close(self) -> None:
        self.step = self.state = None
        mx.clear_cache()

    def generate(
        self,
        prompt: str,
        seconds: float = 10,
        seed: int = 0,
        guidance: float = 3.0,
        temperature: float = 1.0,
        progress: Callable[[float], None] | None = None,
    ) -> np.ndarray:
        """Return stereo float32 audio, shaped (samples, 2)."""
        tokens = self._style(prompt, seed) + [UNSPECIFIED] * NOTE_TOKENS + [drums_wanted(prompt)]
        inputs = [
            mx.array(np.array(tokens, dtype=np.int32).reshape(1, 1, -1) + TOKEN_OFFSET),
            # Google recommends 1.3, so the app's normal setting of 1.0 maps to that.
            mx.array([temperature * 1.3], dtype=mx.float32),
            mx.array([TOP_K], dtype=mx.int32),
            mx.array([min(guidance, 7.0)], dtype=mx.float32),  # how closely to follow the style
            mx.array([1.0], dtype=mx.float32),  # notes
            mx.array([1.0], dtype=mx.float32),  # drums
            mx.full((1, CODEBOOKS), -1, dtype=mx.int32),  # no forced audio tokens
        ]
        state = list(self.state)
        state[self.key_index] = mx.random.key(seed).reshape(1, 2)
        frames = round(seconds * FRAME_RATE)
        audio = []
        for frame in range(frames):
            samples, *state = self.step(inputs + state)
            mx.eval(samples, state)
            audio.append(np.array(samples)[0])  # (2, samples) as 16-bit values
            if progress:
                progress((frame + 1) / frames)
        return np.concatenate(audio, axis=-1).T.astype(np.float32) / 32768

    def _style(self, prompt: str, seed: int) -> list[int]:
        """Turn the prompt into style tokens. These models are loaded only while needed."""
        words = sentencepiece.SentencePieceProcessor(model_file=str(self.folder / "spm.model"))
        ids = [1, *words.EncodeAsIds(prompt.lower())[: MAX_TEXT - 1]]
        padding = np.ones(MAX_TEXT, dtype=np.float32)
        padding[: len(ids)] = 0
        ids = np.array(ids + [0] * (MAX_TEXT - len(ids)), dtype=np.int32)

        encoder = self._interpreter("text_encoder.tflite")
        by_type = {d["dtype"]: d["index"] for d in encoder.get_input_details()}
        text = _run(encoder, {by_type[np.int32]: ids, by_type[np.float32]: padding})

        mapper = self._interpreter("mapper.tflite")
        noise = np.random.RandomState(seed).randn(*text.shape).astype(np.float32)
        first, second = (d["index"] for d in mapper.get_input_details())
        style = _run(mapper, {first: text, second: noise})
        style /= max(float(np.linalg.norm(style)), 1e-12)

        quantizer = self._interpreter("pretrained_vector_quantizer.tflite")
        tokens = _run(quantizer, {quantizer.get_input_details()[0]["index"]: style})
        return [int(t) for t in tokens[:STYLE_TOKENS]]

    def _interpreter(self, name: str) -> Interpreter:
        interpreter = Interpreter(model_path=str(self.folder / name))
        interpreter.allocate_tensors()
        return interpreter


def _run(interpreter: Interpreter, inputs: dict[int, np.ndarray]) -> np.ndarray:
    shapes = {d["index"]: d["shape"] for d in interpreter.get_input_details()}
    for index, value in inputs.items():
        interpreter.set_tensor(index, value.reshape(shapes[index]))
    interpreter.invoke()
    return interpreter.get_tensor(interpreter.get_output_details()[0]["index"]).flatten()


def drums_wanted(prompt: str) -> int:
    """1 to play drums, 0 for none, or -1 to let the model decide."""
    text = prompt.lower()
    if re.search(r"\b(no|without|zero)\s+(any\s+)?(drums?|beats?|percussion)\b|\bdrumless\b", text):
        return 0
    if re.search(
        r"\b(drums?|drumming|beats?|percussion|breakbeat|808|909|kick|snare|hi-?hats?)\b", text
    ):
        return 1
    return UNSPECIFIED
