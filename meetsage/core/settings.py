from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional dependency fallback
    def load_dotenv(*_args: object, **_kwargs: object) -> bool:
        return False

try:
    import yaml
except ImportError:  # pragma: no cover - optional dependency fallback
    yaml = None

from meetsage.core.exceptions import ConfigurationError


ROOT_DIR = Path(__file__).resolve().parents[2]


def _load_env_fallback(path: Path, override: bool = False) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue

        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]

        if override or key not in os.environ:
            os.environ[key] = value


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists() or yaml is None:
        return {}
    with path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def _csv_to_list(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return int(value.strip())


@dataclass
class AppSettings:
    root_dir: Path
    config_path: Path
    logging_config_path: Path
    access_key_id: str
    access_key_secret: str
    app_key: str
    region_id: str
    endpoint: str
    output_dir: Path
    chunk_ms: int
    chunk_size: int
    ws_timeout_seconds: int
    close_wait_seconds: int
    poll_interval_seconds: int
    poll_timeout_seconds: int
    default_source_language: str
    default_format: str
    default_sample_rate: int
    default_diarization_enabled: bool
    default_speaker_count: int
    default_transcription_output_level: int
    default_translation_enabled: bool
    default_translation_target_languages: list[str]
    default_translation_output_level: int
    default_auto_chapters_enabled: bool
    default_meeting_assistance_enabled: bool
    default_meeting_assistance_types: list[str]
    default_summarization_enabled: bool
    default_summarization_types: list[str]

    @classmethod
    def load(cls) -> "AppSettings":
        env_path = ROOT_DIR / ".env"
        loaded = load_dotenv(env_path, override=False)
        if not loaded:
            _load_env_fallback(env_path, override=False)

        config_path = ROOT_DIR / os.getenv("MEETSAGE_CONFIG_PATH", "config/app.yaml")
        logging_config_path = ROOT_DIR / os.getenv("MEETSAGE_LOGGING_CONFIG", "config/logging.yaml")
        config = _read_yaml(config_path)

        aliyun = config.get("aliyun", {})
        runtime = config.get("runtime", {})
        defaults = config.get("meeting_defaults", {})

        output_dir = ROOT_DIR / os.getenv("MEETSAGE_OUTPUT_DIR", runtime.get("output_dir", "output"))

        return cls(
            root_dir=ROOT_DIR,
            config_path=config_path,
            logging_config_path=logging_config_path,
            access_key_id=os.getenv("ALIBABA_CLOUD_ACCESS_KEY_ID", "").strip(),
            access_key_secret=os.getenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET", "").strip(),
            app_key=os.getenv("TINGWU_APP_KEY", "").strip(),
            region_id=os.getenv("TINGWU_REGION_ID", aliyun.get("region_id", "cn-beijing")),
            endpoint=os.getenv("TINGWU_ENDPOINT", aliyun.get("endpoint", "tingwu.cn-beijing.aliyuncs.com")),
            output_dir=output_dir,
            chunk_ms=int(runtime.get("chunk_ms", 100)),
            chunk_size=int(runtime.get("chunk_size", 3200)),
            ws_timeout_seconds=int(runtime.get("ws_timeout_seconds", 3)),
            close_wait_seconds=int(runtime.get("close_wait_seconds", 10)),
            poll_interval_seconds=int(runtime.get("poll_interval_seconds", 5)),
            poll_timeout_seconds=int(runtime.get("poll_timeout_seconds", 600)),
            default_source_language=defaults.get("source_language", "cn"),
            default_format=defaults.get("format", "pcm"),
            default_sample_rate=_env_int("MEETSAGE_SAMPLE_RATE", int(defaults.get("sample_rate", 16000))),
            default_diarization_enabled=bool(defaults.get("diarization_enabled", True)),
            default_speaker_count=int(defaults.get("speaker_count", 0)),
            default_transcription_output_level=_env_int(
                "MEETSAGE_TRANSCRIPTION_OUTPUT_LEVEL",
                int(defaults.get("transcription_output_level", 2)),
            ),
            default_translation_enabled=bool(defaults.get("translation_enabled", True)),
            default_translation_target_languages=_csv_to_list(
                os.getenv("MEETSAGE_TRANSLATION_LANGUAGES"),
                list(defaults.get("translation_target_languages", ["en"])),
            ),
            default_translation_output_level=_env_int(
                "MEETSAGE_TRANSLATION_OUTPUT_LEVEL",
                int(defaults.get("translation_output_level", 2)),
            ),
            default_auto_chapters_enabled=bool(defaults.get("auto_chapters_enabled", True)),
            default_meeting_assistance_enabled=bool(defaults.get("meeting_assistance_enabled", True)),
            default_meeting_assistance_types=list(defaults.get("meeting_assistance_types", ["Actions", "KeyInformation"])),
            default_summarization_enabled=bool(defaults.get("summarization_enabled", True)),
            default_summarization_types=list(defaults.get("summarization_types", ["Paragraph", "Conversational"])),
        )

    def validate_credentials(self) -> None:
        missing = []
        if not self.access_key_id:
            missing.append("ALIBABA_CLOUD_ACCESS_KEY_ID")
        if not self.access_key_secret:
            missing.append("ALIBABA_CLOUD_ACCESS_KEY_SECRET")
        if not self.app_key:
            missing.append("TINGWU_APP_KEY")

        if missing:
            raise ConfigurationError(
                "缺少必要配置: "
                + ", ".join(missing)
                + "。请先填写项目根目录下的 .env。"
            )
