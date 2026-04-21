from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import websocket

from meetsage.core.exceptions import StreamingError
from meetsage.core.settings import AppSettings
from meetsage.models.messages import RealtimeMeetingOptions, StreamRunResult
from meetsage.utils.audio import calculate_pcm_chunk_size, iter_audio_chunks, stream_sleep
from meetsage.utils.console import print_event, print_json
from meetsage.utils.microphone import MicrophoneChunkStream


class RealtimeMeetingSession:
    def __init__(
        self,
        settings: AppSettings,
        meeting_join_url: str,
        options: RealtimeMeetingOptions,
        event_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._settings = settings
        self._meeting_join_url = meeting_join_url
        self._options = options
        self._event_callback = event_callback
        self._stop_event = threading.Event()
        self._stop_control_sent = threading.Event()
        self._receiver_thread: threading.Thread | None = None
        self._socket: websocket.WebSocket | None = None
        self._final_sentences: list[dict[str, Any]] = []
        self._translations: list[dict[str, Any]] = []
        self._bytes_sent = 0

    def stop(self) -> None:
        self._stop_event.set()
        if self._socket is not None and not self._stop_control_sent.is_set():
            try:
                self._send_control("StopTranscription", payload={})
                self._stop_control_sent.set()
                print_event("[WebSocket]", "已收到手动结束指令，立即停止收音")
            except websocket.WebSocketException:
                pass

    def run_file(self, audio_path: Path) -> StreamRunResult:
        if not audio_path.exists():
            raise StreamingError(f"音频文件不存在: {audio_path}")
        self._ensure_join_url()

        try:
            self._open_connection()
            self._send_control("StartTranscription", payload={"format": self._options.audio_format})
            self._stream_audio(audio_path)
            self._send_stop_if_needed()
            self._wait_for_tail()
        except websocket.WebSocketException as exc:
            raise StreamingError(f"实时推流失败: {exc}") from exc
        finally:
            self._close_connection()

        return StreamRunResult(
            final_sentences=self._final_sentences,
            translations=self._translations,
            bytes_sent=self._bytes_sent,
        )

    def run_microphone(
        self,
        device: int | str | None = None,
        max_seconds: int | None = None,
    ) -> StreamRunResult:
        if self._options.audio_format != "pcm":
            raise StreamingError("麦克风实时输入目前仅支持 PCM 格式。")
        self._ensure_join_url()

        stream = MicrophoneChunkStream(
            sample_rate=self._options.sample_rate,
            chunk_ms=self._settings.chunk_ms,
            device=device,
            channels=1,
        )
        try:
            self._open_connection()
            self._send_control("StartTranscription", payload={"format": self._options.audio_format})
            self._stream_microphone(stream, max_seconds=max_seconds)
            self._send_stop_if_needed()
            self._wait_for_tail()
        except KeyboardInterrupt:
            print_event("[Mic]", "收到 Ctrl+C，准备结束录音并停止任务")
            try:
                self._send_stop_if_needed()
            except websocket.WebSocketException:
                pass
        except websocket.WebSocketException as exc:
            raise StreamingError(f"实时推流失败: {exc}") from exc
        finally:
            self._close_connection()

        return StreamRunResult(
            final_sentences=self._final_sentences,
            translations=self._translations,
            bytes_sent=self._bytes_sent,
        )

    def _ensure_join_url(self) -> None:
        if not self._meeting_join_url:
            raise StreamingError("MeetingJoinUrl 为空，无法启动实时会话。")

    def _open_connection(self) -> None:
        self._stop_event.clear()
        self._stop_control_sent.clear()
        self._socket = websocket.create_connection(
            self._meeting_join_url,
            timeout=self._settings.ws_timeout_seconds,
            enable_multithread=True,
        )
        self._socket.settimeout(1)
        print_event("[WebSocket]", "已连接到 MeetingJoinUrl")
        self._emit_event({"type": "session_connected"})

        self._receiver_thread = threading.Thread(
            target=self._receive_loop,
            name="meetsage-receiver",
            daemon=True,
        )
        self._receiver_thread.start()

    def _close_connection(self) -> None:
        self._stop_event.set()
        if self._receiver_thread and self._receiver_thread.is_alive():
            self._receiver_thread.join(timeout=2)
        if self._socket:
            try:
                self._socket.close()
            except websocket.WebSocketException:
                pass
        self._socket = None
        self._receiver_thread = None

    def _stream_audio(self, audio_path: Path) -> None:
        assert self._socket is not None
        chunk_size = self._settings.chunk_size
        if self._options.audio_format == "pcm" and chunk_size <= 0:
            chunk_size = calculate_pcm_chunk_size(self._options.sample_rate, self._settings.chunk_ms)

        print_event(
            "[推流开始]",
            f"文件={audio_path} format={self._options.audio_format} sample_rate={self._options.sample_rate} chunk_size={chunk_size}",
        )
        for chunk in iter_audio_chunks(
            audio_path=audio_path,
            audio_format=self._options.audio_format,
            sample_rate=self._options.sample_rate,
            chunk_size=chunk_size,
        ):
            if self._stop_event.is_set():
                break
            self._socket.send(chunk, opcode=websocket.ABNF.OPCODE_BINARY)
            self._bytes_sent += len(chunk)
            stream_sleep(
                audio_format=self._options.audio_format,
                sample_rate=self._options.sample_rate,
                chunk=chunk,
                chunk_ms=self._settings.chunk_ms,
            )
        print_event("[推流结束]", f"已发送 {self._bytes_sent} 字节音频数据")

    def _stream_microphone(self, stream: MicrophoneChunkStream, max_seconds: int | None = None) -> None:
        assert self._socket is not None
        print_event(
            "[Mic]",
            f"开始采集麦克风音频 sample_rate={self._options.sample_rate} chunk_size={stream.chunk_size}",
        )
        for chunk in stream.iter_chunks(max_seconds=max_seconds):
            if self._stop_event.is_set():
                break
            self._socket.send(chunk, opcode=websocket.ABNF.OPCODE_BINARY)
            self._bytes_sent += len(chunk)
            status = stream.consume_status()
            if status:
                print_event("[Mic]", f"输入状态: {status}")
        print_event("[Mic]", f"麦克风采集结束，已发送 {self._bytes_sent} 字节音频数据")

    def _send_stop_if_needed(self) -> None:
        if self._socket is None or self._stop_control_sent.is_set():
            return
        self._send_control("StopTranscription", payload={})
        self._stop_control_sent.set()

    def _wait_for_tail(self) -> None:
        if self._stop_event.is_set():
            return
        print_event("[WebSocket]", f"已发送 StopTranscription，等待 {self._settings.close_wait_seconds}s 收尾")
        time.sleep(self._settings.close_wait_seconds)

    def _receive_loop(self) -> None:
        assert self._socket is not None
        while not self._stop_event.is_set():
            try:
                message = self._socket.recv()
            except websocket.WebSocketTimeoutException:
                continue
            except websocket.WebSocketConnectionClosedException:
                return
            except websocket.WebSocketException:
                return

            if not isinstance(message, str):
                continue

            print_event("[WebSocket原始返回]", message)

            try:
                event = json.loads(message)
            except json.JSONDecodeError:
                continue
            print_event("[WebSocket解析结果]", "")
            print_json(event)
            self._handle_event(event)

    def _handle_event(self, event: dict[str, Any]) -> None:
        header = event.get("header", {})
        payload = event.get("payload", {})
        name = header.get("name", "Unknown")
        speaker_id = payload.get("speaker_id", "未知发言人")
        index = payload.get("index", "-")

        if name == "SentenceBegin":
            print_event("[句子开始]", f"idx={index} speaker={speaker_id}")
            self._emit_event(
                {
                    "type": "sentence_begin",
                    "index": index,
                    "speaker_id": speaker_id,
                    "begin_time": payload.get("begin_time"),
                }
            )
            return

        if name == "TranscriptionResultChanged":
            result_text = payload.get("result", "")
            print_event("[实时转写]", f"idx={index} speaker={speaker_id} text={result_text}")
            self._emit_event(
                {
                    "type": "transcription_changed",
                    "index": index,
                    "speaker_id": speaker_id,
                    "text": result_text,
                    "begin_time": payload.get("begin_time"),
                    "time": payload.get("time"),
                }
            )
            return

        if name == "SentenceEnd":
            final_text = f"{payload.get('result', '')}{payload.get('stash_result', {}).get('text', '')}"
            record = {
                "index": index,
                "speaker_id": speaker_id,
                "begin_time": payload.get("begin_time"),
                "time": payload.get("time"),
                "text": final_text,
            }
            self._final_sentences.append(record)
            print_event("[句子结束]", f"idx={index} speaker={speaker_id} text={final_text}")
            self._emit_event({"type": "sentence_end", **record})
            return

        if name == "ResultTranslated":
            translation = {
                "speaker_id": speaker_id,
                "target_lang": payload.get("target_lang"),
                "translate_result": payload.get("translate_result"),
            }
            self._translations.append(translation)
            print_event(
                "[实时翻译]",
                f"speaker={speaker_id} target={payload.get('target_lang')} text={json.dumps(payload.get('translate_result'), ensure_ascii=False)}",
            )
            self._emit_event({"type": "translation", **translation})
            return

        print_event("[事件]", f"{name} -> {json.dumps(payload, ensure_ascii=False)}")

    def _send_control(self, name: str, payload: dict[str, Any]) -> None:
        assert self._socket is not None
        message = {
            "header": {
                "name": name,
                "namespace": "SpeechTranscriber",
                "message_id": uuid.uuid4().hex,
            },
            "payload": payload,
        }
        print_event("[WebSocket发送]", "")
        print_json(message)
        self._socket.send(json.dumps(message, ensure_ascii=False))

    def _emit_event(self, event: dict[str, Any]) -> None:
        print_event("[内部事件]", "")
        print_json(event)
        if self._event_callback is None:
            return
        self._event_callback(event)
