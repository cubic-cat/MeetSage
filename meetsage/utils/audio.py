from __future__ import annotations

import math
import time
import wave
from pathlib import Path
from typing import Iterator

from meetsage.core.exceptions import StreamingError


def calculate_pcm_chunk_size(sample_rate: int, chunk_ms: int) -> int:
    bytes_per_second = sample_rate * 2
    return max(int(bytes_per_second * (chunk_ms / 1000.0)), 640)


def iter_audio_chunks(
    audio_path: Path,
    audio_format: str,
    sample_rate: int,
    chunk_size: int,
) -> Iterator[bytes]:
    if audio_format == "pcm" and audio_path.suffix.lower() == ".wav":
        yield from _iter_wav_pcm_frames(audio_path, sample_rate, chunk_size)
        return

    with audio_path.open("rb") as file:
        while True:
            chunk = file.read(chunk_size)
            if not chunk:
                return
            yield chunk


def _iter_wav_pcm_frames(
    audio_path: Path,
    sample_rate: int,
    chunk_size: int,
) -> Iterator[bytes]:
    with wave.open(str(audio_path), "rb") as wav_file:
        if wav_file.getframerate() != sample_rate:
            raise StreamingError(
                f"WAV 采样率是 {wav_file.getframerate()}，但当前任务配置是 {sample_rate}。"
            )
        if wav_file.getsampwidth() != 2:
            raise StreamingError("仅支持 16bit WAV 自动转 PCM。")

        frame_count = max(math.floor(chunk_size / wav_file.getsampwidth()), 1)
        while True:
            frames = wav_file.readframes(frame_count)
            if not frames:
                return
            yield frames


def stream_sleep(audio_format: str, sample_rate: int, chunk: bytes, chunk_ms: int) -> None:
    if audio_format == "pcm":
        bytes_per_second = sample_rate * 2
        delay = len(chunk) / bytes_per_second
        time.sleep(max(delay, 0.02))
        return

    time.sleep(max(chunk_ms / 1000.0, 0.02))

