from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RealtimeMeetingOptions:
    source_language: str
    audio_format: str
    sample_rate: int
    task_key: str | None = None
    diarization_enabled: bool = True
    speaker_count: int = 2
    transcription_output_level: int = 2
    translation_enabled: bool = True
    translation_target_languages: list[str] = field(default_factory=lambda: ["en"])
    translation_output_level: int = 2
    auto_chapters_enabled: bool = True
    meeting_assistance_enabled: bool = True
    meeting_assistance_types: list[str] = field(
        default_factory=lambda: ["Actions", "KeyInformation"]
    )
    summarization_enabled: bool = True
    summarization_types: list[str] = field(
        default_factory=lambda: ["Paragraph", "Conversational"]
    )

    def to_request_body(self, app_key: str) -> dict[str, Any]:
        input_payload: dict[str, Any] = {
            "SourceLanguage": self.source_language,
            "Format": self.audio_format,
            "SampleRate": self.sample_rate,
        }
        if self.task_key:
            input_payload["TaskKey"] = self.task_key

        parameters: dict[str, Any] = {
            "Transcription": {
                "DiarizationEnabled": self.diarization_enabled,
                "Diarization": {"SpeakerCount": self.speaker_count},
                "OutputLevel": self.transcription_output_level,
            },
            "Translation": {
                "TranslationEnabled": self.translation_enabled,
                "TargetLanguages": self.translation_target_languages,
                "OutputLevel": self.translation_output_level,
            },
            "AutoChaptersEnabled": self.auto_chapters_enabled,
            "MeetingAssistanceEnabled": self.meeting_assistance_enabled,
            "MeetingAssistance": {
                "Types": self.meeting_assistance_types,
            },
            "SummarizationEnabled": self.summarization_enabled,
            "Summarization": {"Types": self.summarization_types},
        }

        return {
            "AppKey": app_key,
            "Input": input_payload,
            "Parameters": parameters,
        }


@dataclass
class TaskIdentity:
    task_id: str
    task_key: str | None
    task_status: str
    meeting_join_url: str | None = None


@dataclass
class TaskArtifacts:
    task_id: str
    task_status: str
    output_dir: str
    results: dict[str, Any]


@dataclass
class StreamRunResult:
    final_sentences: list[dict[str, Any]]
    translations: list[dict[str, Any]]
    bytes_sent: int
