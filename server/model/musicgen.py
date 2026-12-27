"""MusicGen Small (compressed ONNX) text-to-music generation on the CPU."""

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

SAMPLE_RATE = 32_000
FRAME_RATE = 50  # audio frames generated per second of music
CODEBOOKS = 4
PAD = 2048  # also the start token
LAYERS, HEADS, HEAD_DIM = 24, 16, 64


class MusicGen:
    sample_rate = SAMPLE_RATE

    def __init__(self, model_dir: Path, decoder: str, threads: int | None = None) -> None:
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads or min(4, os.cpu_count() or 4)
        opts.log_severity_level = 3

        def load(name: str) -> ort.InferenceSession:
            return ort.InferenceSession(
                str(model_dir / name), opts, providers=["CPUExecutionProvider"]
            )

        self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json")).compile()
        self.text_encoder = load("text_encoder_quantized.onnx")
        self.decoder = load(decoder)
        self.audio_decoder = load("encodec_decode_quantized.onnx")
        self.decoder_outputs = [o.name for o in self.decoder.get_outputs()]

    def close(self) -> None:
        self.text_encoder = self.decoder = self.audio_decoder = None

    def generate(
        self,
        prompt: str,
        seconds: float = 10,
        seed: int = 0,
        guidance: float = 3.0,
        temperature: float = 1.0,
        top_k: int = 250,
        progress: Callable[[float], None] | None = None,
    ) -> np.ndarray:
        """Return mono float32 audio at SAMPLE_RATE."""
        rng = np.random.default_rng(seed)
        frames = round(seconds * FRAME_RATE)

        ids = np.array([self.tokenizer.encode(prompt).ids], dtype=np.int64)
        mask = np.ones_like(ids)
        hidden = self.text_encoder.run(None, {"input_ids": ids, "attention_mask": mask})[0]

        # Row 0 follows the prompt, row 1 is unconditional (classifier-free guidance).
        value = ort.OrtValue.ortvalue_from_numpy
        feeds = {
            "encoder_hidden_states": value(np.concatenate([hidden, np.zeros_like(hidden)])),
            "encoder_attention_mask": value(np.concatenate([mask, np.zeros_like(mask)])),
            "use_cache_branch": value(np.array([False])),
        }
        empty = value(np.zeros((2, HEADS, 0, HEAD_DIM), dtype=np.float32))
        for layer in range(LAYERS):
            for side in ("decoder", "encoder"):
                for part in ("key", "value"):
                    feeds[f"past_key_values.{layer}.{side}.{part}"] = empty

        # Codebook k is delayed by k steps, so the last one needs extra steps.
        codes = np.empty((CODEBOOKS, frames), dtype=np.int64)
        tokens = np.full(CODEBOOKS, PAD, dtype=np.int64)
        steps = frames + CODEBOOKS - 1
        for step in range(steps):
            feeds["input_ids"] = value(np.tile(tokens, 2)[:, None])
            results = self.decoder.run_with_ort_values(None, feeds)
            out = dict(zip(self.decoder_outputs, results, strict=True))
            logits = out["logits"].numpy()[:, -1, :].reshape(2, CODEBOOKS, -1)
            logits = logits[1] + guidance * (logits[0] - logits[1])

            for k in range(CODEBOOKS):
                frame = step - k
                if 0 <= frame < frames:
                    tokens[k] = codes[k, frame] = _sample(logits[k], temperature, top_k, rng)
                else:
                    tokens[k] = PAD

            for name, tensor in out.items():
                # Cross-attention entries are only valid from the first step.
                if name.startswith("present.") and (step == 0 or ".decoder." in name):
                    feeds["past_key_values." + name[len("present.") :]] = tensor
            if step == 0:
                feeds["use_cache_branch"] = value(np.array([True]))
            if progress:
                progress((step + 1) / steps)

        audio = self.audio_decoder.run(None, {"audio_codes": codes[None, None]})[0]
        return np.asarray(audio, dtype=np.float32).reshape(-1)


def _sample(logits: np.ndarray, temperature: float, top_k: int, rng: np.random.Generator) -> int:
    top = np.argpartition(logits, -top_k)[-top_k:]
    scores = logits[top].astype(np.float64) / max(temperature, 1e-5)
    probs = np.exp(scores - scores.max())
    return top[rng.choice(top_k, p=probs / probs.sum())]
