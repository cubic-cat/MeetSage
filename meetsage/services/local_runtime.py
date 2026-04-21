from __future__ import annotations

import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from meetsage.core.settings import AppSettings
from meetsage.models.messages import RealtimeMeetingOptions
from meetsage.services.frontend_manifest import write_manifest


ACTIVE_RUNTIME_STATUSES = {"starting", "running", "finalizing"}


def utc_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


@dataclass
class DraftSentence:
    index: str
    speaker_id: str
    text: str = ""
    begin_time: int = 0
    time: int = 0


@dataclass
class FinalSentence:
    index: str
    speaker_id: str
    text: str
    begin_time: int = 0
    time: int = 0


@dataclass
class RuntimeSnapshot:
    status: str = "idle"
    task_id: str | None = None
    task_status: str | None = None
    title: str = "实时会议"
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    output_dir: str | None = None
    completed_task_id: str | None = None
    partial_sentence: DraftSentence | None = None
    final_sentences: list[FinalSentence] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "taskId": self.task_id,
            "taskStatus": self.task_status,
            "title": self.title,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
            "error": self.error,
            "outputDir": self.output_dir,
            "completedTaskId": self.completed_task_id,
            "partialSentence": asdict(self.partial_sentence) if self.partial_sentence else None,
            "finalSentences": [asdict(item) for item in self.final_sentences],
        }


class LocalMeetingRuntime:
    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings
        self._lock = threading.RLock()
        self._snapshot = RuntimeSnapshot()
        self._session_thread: threading.Thread | None = None
        self._session: Any | None = None
        self._client: Any | None = None
        self._result_service: Any | None = None

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot.to_dict()

    def start(self, *, device: int | str | None = None, max_seconds: int | None = None) -> dict[str, Any]:
        self._settings.validate_credentials()
        with self._lock:
            if self._snapshot.status in ACTIVE_RUNTIME_STATUSES:
                raise RuntimeError("当前已有实时会议正在进行中。")

            from meetsage.utils.microphone import ensure_sounddevice

            ensure_sounddevice()
            self._get_client()
            self._get_result_service()
            self._snapshot = RuntimeSnapshot(
                status="starting",
                title="实时会议",
                started_at=utc_now(),
            )
            self._session_thread = threading.Thread(
                target=self._run_session,
                kwargs={"device": device, "max_seconds": max_seconds},
                daemon=True,
                name="meetsage-local-runtime",
            )
            self._session_thread.start()
            return self._snapshot.to_dict()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            if self._snapshot.status not in ACTIVE_RUNTIME_STATUSES:
                return self._snapshot.to_dict()
            self._snapshot.status = "finalizing"
            self._snapshot.partial_sentence = None
            session = self._session

        if session is not None:
            session.stop()

        return self.snapshot()

    def _run_session(self, *, device: int | str | None, max_seconds: int | None) -> None:
        identity = None
        try:
            from meetsage.services.realtime_session import RealtimeMeetingSession

            client = self._get_client()
            result_service = self._get_result_service()
            options = self._build_default_options()
            identity = client.create_realtime_task(options)

            with self._lock:
                self._snapshot.task_id = identity.task_id
                self._snapshot.task_status = identity.task_status
                self._snapshot.title = f"实时会议 {identity.task_id[:8]}"
                self._snapshot.status = "running"

            session = RealtimeMeetingSession(
                settings=self._settings,
                meeting_join_url=identity.meeting_join_url or "",
                options=options,
                event_callback=self._handle_session_event,
            )
            with self._lock:
                self._session = session

            session.run_microphone(device=device, max_seconds=max_seconds)

            with self._lock:
                self._snapshot.status = "finalizing"
                self._snapshot.partial_sentence = None

            try:
                client.stop_realtime_task(identity.task_id)
            except Exception:
                pass

            task_data = result_service.poll_until_finished(identity.task_id)
            artifacts = result_service.download_results(task_data)
            write_manifest()

            title = self._extract_title(artifacts.results) or self._snapshot.title
            with self._lock:
                self._snapshot.status = "completed"
                self._snapshot.task_status = task_data.get("TaskStatus")
                self._snapshot.finished_at = utc_now()
                self._snapshot.output_dir = artifacts.output_dir
                self._snapshot.completed_task_id = artifacts.task_id
                self._snapshot.title = title
        except Exception as exc:
            with self._lock:
                self._snapshot.status = "error"
                self._snapshot.error = str(exc)
                self._snapshot.finished_at = utc_now()
        finally:
            with self._lock:
                self._session = None

    def _handle_session_event(self, event: dict[str, Any]) -> None:
        event_type = event.get("type")
        with self._lock:
            if event_type == "sentence_begin":
                self._snapshot.partial_sentence = DraftSentence(
                    index=str(event.get("index", "")),
                    speaker_id=str(event.get("speaker_id", "")),
                    begin_time=int(event.get("begin_time") or 0),
                    time=int(event.get("begin_time") or 0),
                )
                return

            if event_type == "transcription_changed":
                current = self._snapshot.partial_sentence
                index = str(event.get("index", ""))
                if current is None or current.index != index:
                    current = DraftSentence(
                        index=index,
                        speaker_id=str(event.get("speaker_id", "")),
                    )
                    self._snapshot.partial_sentence = current
                current.text = str(event.get("text", ""))
                current.begin_time = int(event.get("begin_time") or current.begin_time or 0)
                current.time = int(event.get("time") or current.time or 0)
                return

            if event_type == "sentence_end":
                record = FinalSentence(
                    index=str(event.get("index", "")),
                    speaker_id=str(event.get("speaker_id", "")),
                    text=str(event.get("text", "")),
                    begin_time=int(event.get("begin_time") or 0),
                    time=int(event.get("time") or 0),
                )
                self._snapshot.final_sentences.append(record)
                current = self._snapshot.partial_sentence
                if current and current.index == record.index:
                    self._snapshot.partial_sentence = None

    def _get_client(self) -> TingwuOpenAPIClient:
        from meetsage.services.aliyun_client import TingwuOpenAPIClient

        if self._client is None:
            self._client = TingwuOpenAPIClient(self._settings)
        return self._client

    def _get_result_service(self) -> ResultService:
        from meetsage.services.result_service import ResultService

        if self._result_service is None:
            self._result_service = ResultService(self._settings, self._get_client())
        return self._result_service

    def _build_default_options(self) -> RealtimeMeetingOptions:
        return RealtimeMeetingOptions(
            source_language=self._settings.default_source_language,
            audio_format="pcm",
            sample_rate=self._settings.default_sample_rate,
            diarization_enabled=self._settings.default_diarization_enabled,
            speaker_count=self._settings.default_speaker_count,
            transcription_output_level=self._settings.default_transcription_output_level,
            translation_enabled=self._settings.default_translation_enabled,
            translation_target_languages=self._settings.default_translation_target_languages,
            translation_output_level=self._settings.default_translation_output_level,
            auto_chapters_enabled=self._settings.default_auto_chapters_enabled,
            meeting_assistance_enabled=self._settings.default_meeting_assistance_enabled,
            meeting_assistance_types=self._settings.default_meeting_assistance_types,
            summarization_enabled=self._settings.default_summarization_enabled,
            summarization_types=self._settings.default_summarization_types,
        )

    @staticmethod
    def _extract_title(results: dict[str, Any]) -> str:
        summarization = results.get("Summarization", {})
        if isinstance(summarization, dict):
            payload = summarization.get("Summarization", {})
            if isinstance(payload, dict):
                return str(payload.get("ParagraphTitle", "")).strip()
        return ""
