from __future__ import annotations

import queue
import time
from dataclasses import dataclass
from typing import Any, Iterator

from meetsage.core.exceptions import StreamingError
from meetsage.utils.audio import calculate_pcm_chunk_size

try:
    import sounddevice as sd
except ImportError:
    sd = None


def ensure_sounddevice() -> None:
    if sd is None:
        raise StreamingError(
            "未安装 sounddevice，无法使用麦克风输入。请先执行 `pip install -r requirements.txt`。"
        )


@dataclass
class InputDeviceInfo:
    index: int
    name: str
    max_input_channels: int
    default_samplerate: float


def list_input_devices() -> list[InputDeviceInfo]:
    ensure_sounddevice()
    devices = sd.query_devices()
    results: list[InputDeviceInfo] = []
    for index, device in enumerate(devices):
        max_input_channels = int(device.get("max_input_channels", 0))
        if max_input_channels <= 0:
            continue
        results.append(
            InputDeviceInfo(
                index=index,
                name=str(device.get("name", "")),
                max_input_channels=max_input_channels,
                default_samplerate=float(device.get("default_samplerate", 0.0)),
            )
        )
    return results


class MicrophoneChunkStream:
    def __init__(
        self,
        sample_rate: int,
        chunk_ms: int,
        device: int | str | None = None,
        channels: int = 1,
    ) -> None:
        ensure_sounddevice()
        self._sample_rate = sample_rate
        self._chunk_ms = chunk_ms
        self._device = device
        self._channels = channels
        self._chunk_size = calculate_pcm_chunk_size(sample_rate, chunk_ms)
        self._queue: queue.Queue[bytes] = queue.Queue()
        self._buffer = bytearray()
        self._last_status: str | None = None

    @property
    def chunk_size(self) -> int:
        return self._chunk_size

    @property
    def last_status(self) -> str | None:
        return self._last_status

    def consume_status(self) -> str | None:
        status = self._last_status
        self._last_status = None
        return status

    def iter_chunks(self, max_seconds: int | None = None) -> Iterator[bytes]:
        blocksize = max(int(self._sample_rate * (self._chunk_ms / 1000.0)), 1)
        deadline = time.monotonic() + max_seconds if max_seconds else None

        with sd.RawInputStream(
            samplerate=self._sample_rate,
            blocksize=blocksize,
            device=self._device,
            channels=self._channels,
            dtype="int16",
            callback=self._callback,
        ):
            while True:
                if deadline and time.monotonic() >= deadline:
                    break
                try:
                    chunk = self._queue.get(timeout=0.5)
                except queue.Empty:
                    continue
                yield chunk

        if self._buffer:
            yield bytes(self._buffer)
            self._buffer.clear()

    def _callback(
        self,
        indata: Any,
        frames: int,
        time_info: Any,
        status: Any,
    ) -> None:
        del frames
        del time_info
        if status:
            self._last_status = str(status)

        self._buffer.extend(bytes(indata))
        while len(self._buffer) >= self._chunk_size:
            chunk = bytes(self._buffer[: self._chunk_size])
            del self._buffer[: self._chunk_size]
            self._queue.put(chunk)
