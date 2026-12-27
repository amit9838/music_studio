"""Stable Audio 3 Small Music on Apple Silicon.

Adapted from Stability AI's MLX code (github.com/Stability-AI/stable-audio-3, optimized/mlx).
Copyright (c) 2026 Stability AI, MIT License:

Permission is hereby granted, free of charge, to any person obtaining a copy of this software
and associated documentation files (the "Software"), to deal in the Software without
restriction, including without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING
BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

The model weights have their own licence, the Stability AI Community License.
"""

import math
from collections.abc import Callable
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import numpy as np
import sentencepiece

STEPS = 8  # the model was trained to finish in this many
CHANNELS = 256  # numbers per position in the compressed audio
SAMPLES_PER_POSITION = 4096
PATCHES = 16  # audio patches per position, of 256 stereo samples each
HEAD = 64  # size of one attention head
MAX_TEXT = 256
MAX_SECONDS = 384

Weights = dict[str, mx.array]


def _linear(w: Weights, name: str, x: mx.array) -> mx.array:
    x = x @ w[f"{name}.weight"].T
    return x + w[f"{name}.bias"] if f"{name}.bias" in w else x


def _heads(x: mx.array) -> mx.array:
    """(batch, length, size) to (batch, heads, length, 64)."""
    return x.reshape(*x.shape[:2], -1, HEAD).transpose(0, 2, 1, 3)


def _join(x: mx.array) -> mx.array:
    return x.transpose(0, 2, 1, 3).reshape(x.shape[0], x.shape[2], -1)


def _rope(x: mx.array, dims: int = 32) -> mx.array:
    return mx.fast.rope(x, dims, traditional=False, base=10000.0, scale=1.0, offset=0)


def _attend(q: mx.array, k: mx.array, v: mx.array) -> mx.array:
    return mx.fast.scaled_dot_product_attention(q, k, v, scale=HEAD**-0.5)


def _waves(x: mx.array) -> mx.array:
    """Describe numbers from 0 to 1 as 256 waves, from slow to fast."""
    low, high = math.log(0.5), math.log(10000.0)
    speeds = mx.exp(mx.linspace(0.0, 1.0, 128) * (high - low) + low) * 2 * math.pi
    angles = x[:, None] * speeds
    return mx.concatenate([mx.cos(angles), mx.sin(angles)], axis=-1)


class StableAudio:
    sample_rate = 44_100

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.mixer = mx.load(str(folder / "dit_sm-music_f16.npz"))
        # This part needs full precision.
        self.decoder = mx.load(str(folder / "same_s_decoder_f32.npz"))
        mx.eval(self.mixer, self.decoder)

    def close(self) -> None:
        self.mixer = self.decoder = None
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
        """Return stereo float32 audio, shaped (samples, 2).

        guidance and temperature are not used: this model was trained to work without them.
        """
        text, length = self._conditions(prompt, seconds)
        size = math.ceil(seconds * self.sample_rate / SAMPLES_PER_POSITION)
        x = mx.random.normal((1, CHANNELS, size), dtype=mx.float16, key=mx.random.key(seed))
        key = mx.random.key(seed + 1)
        times = _schedule()
        for step in range(STEPS):
            now, after = times[step], times[step + 1]
            clean = x - now.astype(x.dtype) * self._predict(x, now.astype(x.dtype), text, length)
            x = clean
            if step < STEPS - 1:
                key, part = mx.random.split(key)
                noise = mx.random.normal(x.shape, dtype=x.dtype, key=part)
                x = (1.0 - after).astype(x.dtype) * clean + after.astype(x.dtype) * noise
            mx.eval(x)
            if progress:
                progress((step + 1) / (STEPS + 1))  # turning it into sound is the last step
        patches = self._decode(x.astype(mx.float32))
        audio = patches.reshape(2, 256, -1).transpose(2, 1, 0).reshape(-1, 2)
        result = np.array(audio)[: round(seconds * self.sample_rate)]
        mx.clear_cache()
        if progress:
            progress(1.0)
        return result

    def _conditions(self, prompt: str, seconds: float) -> tuple[mx.array, mx.array]:
        """Turn the prompt and the length into numbers the model understands."""
        w = self.mixer
        words, used = encode_text(self.folder / "t5gemma_f16.npz", prompt)
        empty = w["cond.padding_embedding"].astype(mx.float16)
        words = mx.where(mx.arange(MAX_TEXT)[None, :, None] < used, words, empty)
        share = mx.array([min(seconds, MAX_SECONDS) / MAX_SECONDS], dtype=mx.float32)
        weight = w["cond.seconds_total_weight"].astype(mx.float32)
        length = _waves(share) @ weight.T + w["cond.seconds_total_bias"].astype(mx.float32)
        length = length.astype(mx.float16)
        text = mx.concatenate([words, length[:, None]], axis=1)
        mx.eval(text, length)
        return text, length

    def _predict(self, x: mx.array, time: mx.array, text: mx.array, length: mx.array) -> mx.array:
        """One pass of the diffusion transformer."""
        w = self.mixer

        def embed(name: str, value: mx.array) -> mx.array:
            return _linear(w, f"{name}.2", nn.silu(_linear(w, f"{name}.0", value)))

        def convolve(name: str, value: mx.array) -> mx.array:
            return value @ w[f"{name}.weight"][:, 0].T + value

        context = embed("to_cond_embed", text)
        overall = embed("to_global_embed", length)
        overall = overall + embed("to_timestep_embed", _waves(time[None]))
        overall = embed("transformer.global_cond_embedder", overall)

        h = convolve("preprocess_conv", x.transpose(0, 2, 1))
        h = _linear(w, "transformer.project_in", h)
        memory = w["transformer.memory_tokens"][None]
        h = mx.concatenate([memory, h], axis=1)
        layer = 0
        while f"transformer.layers.{layer}.to_scale_shift_gate" in w:
            h = self._layer(f"transformer.layers.{layer}", h, context, overall, memory.shape[1])
            layer += 1
        h = _linear(w, "transformer.project_out", h[:, memory.shape[1] :])
        return convolve("postprocess_conv", h).transpose(0, 2, 1)

    def _layer(
        self, name: str, x: mx.array, context: mx.array, overall: mx.array, memory: int
    ) -> mx.array:
        w = self.mixer

        def norm(part: str, value: mx.array, eps: float = 1e-5) -> mx.array:
            return mx.fast.rms_norm(value, w[f"{name}.{part}.weight"], eps)

        changes = (w[f"{name}.to_scale_shift_gate"] + overall)[:, None]
        scale, shift, gate, ff_scale, ff_shift, ff_gate = mx.split(changes, 6, axis=-1)

        h = norm("pre_norm", x) * (1 + scale) + shift
        q, k, v = map(_heads, mx.split(_linear(w, f"{name}.self_attn.to_qkv", h), 3, axis=-1))
        q = _rope(norm("self_attn.q_norm", q, 1e-6))
        k = _rope(norm("self_attn.k_norm", k, 1e-6))
        h = _linear(w, f"{name}.self_attn.to_out", _join(_attend(q, k, v)))
        x = h * mx.sigmoid(1 - gate) + x

        q = _heads(_linear(w, f"{name}.cross_attn.to_q", norm("cross_attend_norm", x)))
        k, v = map(_heads, mx.split(_linear(w, f"{name}.cross_attn.to_kv", context), 2, axis=-1))
        q, k = norm("cross_attn.q_norm", q, 1e-6), norm("cross_attn.k_norm", k, 1e-6)
        x = x + _linear(w, f"{name}.cross_attn.to_out", _join(_attend(q, k, v)))

        # The slot for audio to edit is always empty here, so only its bias is left.
        local = nn.silu(w[f"{name}.to_local_embed.seq.0.bias"])
        local = _linear(w, f"{name}.to_local_embed.seq.2", local[None])
        x = mx.concatenate([x[:, :memory], x[:, memory:] + local], axis=1)

        h = norm("ff_norm", x) * (1 + ff_scale) + ff_shift
        h, by = mx.split(_linear(w, f"{name}.ff.ff.0.proj", h), 2, axis=-1)
        h = _linear(w, f"{name}.ff.ff.2", h * nn.silu(by))
        return h * mx.sigmoid(1 - ff_gate) + x

    def _decode(self, x: mx.array) -> mx.array:
        """Turn compressed audio into patches of sound, a piece at a time to save memory."""
        size = x.shape[-1]
        chunk, overlap = (8, 2) if size > 12 else (2, 2)
        window = chunk + 2 * overlap  # must be even
        if size == 12 or size <= window:
            return self._decode_window(x if size % 2 == 0 else _pad(x))[..., : size * PATCHES]
        pieces = [self._decode_window(x[..., :window])[..., : (chunk + overlap) * PATCHES]]
        done = chunk + overlap
        while done + chunk + overlap <= size:
            piece = self._decode_window(x[..., done - overlap : done + chunk + overlap])
            pieces.append(piece[..., overlap * PATCHES : (overlap + chunk) * PATCHES])
            done += chunk
        if done < size:
            last = self._decode_window(x[..., size - window :])
            pieces.append(last[..., -(size - done) * PATCHES :])
        return mx.concatenate(pieces, axis=-1)

    def _decode_window(self, x: mx.array) -> mx.array:
        w = self.decoder
        size, group = x.shape[-1], PATCHES + 1
        h = _linear(w, "project_in", (x * w["running_std"]).transpose(0, 2, 1))
        width = h.shape[-1]
        # Each position is followed by 16 blank slots, which become the patches.
        blanks = mx.broadcast_to(w["new_tokens"], (size, PATCHES, width))
        h = mx.concatenate([h.reshape(size, 1, width), blanks], axis=1)
        h = h.reshape(-1, 2 * group, width)  # attention looks at two positions at a time
        for block in range(3):
            h = self._decoder_block(f"blocks.{block}", h)
        # Then at pairs that start one position later.
        h = h.reshape(-1, width)
        h = mx.concatenate([h[:group], h, h[-group:]]).reshape(-1, 2 * group, width)
        for block in range(3, 6):
            h = self._decoder_block(f"blocks.{block}", h)
        h = h.reshape(-1, width)[group:-group].reshape(size, group, width)[:, 1:]
        weight = w["mapping.weight"].transpose(0, 2, 1)
        h = mx.conv1d(h.reshape(1, -1, width), weight, padding=1) + w["mapping.bias"]
        h = h.transpose(0, 2, 1)
        mx.eval(h)
        return h

    def _decoder_block(self, name: str, x: mx.array) -> mx.array:
        w = self.decoder

        def norm(part: str, value: mx.array) -> mx.array:
            alpha, gamma, beta = (w[f"{name}.{part}.{key}"] for key in ("alpha", "gamma", "beta"))
            return gamma * mx.tanh(alpha * value) + beta

        parts = mx.split(_linear(w, f"{name}.attn.to_qkv", norm("pre_norm", x)), 5, axis=-1)
        q, k, v, q2, k2 = map(_heads, parts)
        q, q2 = (_rope(norm("attn.q_norm", value)) for value in (q, q2))
        k, k2 = (_rope(norm("attn.k_norm", value)) for value in (k, k2))
        x = x + _linear(w, f"{name}.attn.to_out", _join(_attend(q, k, v) - _attend(q2, k2, v)))
        h, by = mx.split(_linear(w, f"{name}.ff.glu_proj", norm("ff_norm", x)), 2, axis=-1)
        return x + _linear(w, f"{name}.ff.proj_out", h * nn.silu(by))


def _pad(x: mx.array) -> mx.array:
    return mx.concatenate([x, x[..., -1:]], axis=-1)


def _schedule() -> mx.array:
    """How much noise is left at each step, from 1 to 0."""
    times = mx.sigmoid(mx.linspace(1.0, 0.0, STEPS + 1) * 8.2 - 2.0)
    times[0], times[-1] = 1.0, 0.0
    return times


def encode_text(file: Path, prompt: str) -> tuple[mx.array, int]:
    """Run the T5Gemma text encoder, which is in memory only while needed.

    Returns (1, 256, 768) numbers and how many of the 256 places the prompt uses.
    """
    w = mx.load(str(file))
    words = sentencepiece.SentencePieceProcessor()
    words.LoadFromSerializedProto(np.array(w.pop("TOKENIZER_MODEL")).tobytes())
    ids = words.Encode(prompt)[:MAX_TEXT]
    used = len(ids)
    places = mx.arange(MAX_TEXT)
    hidden = mx.where(places < used, 0.0, -1e9).astype(mx.float16)
    angles = mx.outer(places.astype(mx.float32), w["rope_inv_freq"].astype(mx.float32))
    cos, sin = (
        mx.concatenate([f(angles)] * 2, axis=-1).astype(mx.float16) for f in (mx.cos, mx.sin)
    )

    def norm(name: str, value: mx.array) -> mx.array:
        full = value.astype(mx.float32)
        full = full * mx.rsqrt((full * full).mean(axis=-1, keepdims=True) + 1e-6)
        return (full * (1.0 + w[f"{name}.weight"].astype(mx.float32))).astype(value.dtype)

    def rotate(value: mx.array) -> mx.array:
        first, second = mx.split(value, 2, axis=-1)
        return value * cos + mx.concatenate([-second, first], axis=-1) * sin

    x = w["embed_tokens.weight"][mx.array(ids + [0] * (MAX_TEXT - used))][None].astype(mx.float16)
    x = x * mx.array(math.sqrt(x.shape[-1]), dtype=mx.float16)
    layer = 0
    while f"layers.{layer}.self_attn.q_proj.weight" in w:
        name = f"layers.{layer}"
        h = norm(f"{name}.pre_self_attn_layernorm", x)
        q, k, v = (_heads(_linear(w, f"{name}.self_attn.{part}_proj", h)) for part in "qkv")
        scores = (rotate(q) @ rotate(k).transpose(0, 1, 3, 2)) * HEAD**-0.5
        scores = mx.tanh(scores / 50.0) * 50.0 + hidden
        shares = mx.softmax(scores.astype(mx.float32), axis=-1).astype(v.dtype)
        h = _linear(w, f"{name}.self_attn.o_proj", _join(shares @ v))
        x = x + norm(f"{name}.post_self_attn_layernorm", h)
        h = norm(f"{name}.pre_feedforward_layernorm", x)
        h = nn.gelu_approx(_linear(w, f"{name}.mlp.gate_proj", h)) * _linear(
            w, f"{name}.mlp.up_proj", h
        )
        h = _linear(w, f"{name}.mlp.down_proj", h)
        x = x + norm(f"{name}.post_feedforward_layernorm", h)
        layer += 1
    x = norm("norm", x)
    mx.eval(x)
    return x, used
