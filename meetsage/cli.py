from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from meetsage.core.constants import SUPPORTED_AUDIO_FORMATS, SUPPORTED_SAMPLE_RATES
from meetsage.core.exceptions import MeetSageError
from meetsage.core.logging import setup_logging
from meetsage.core.settings import AppSettings
from meetsage.models.messages import RealtimeMeetingOptions


CREDENTIAL_COMMANDS = {"create", "run-file", "run-mic", "status", "stop", "fetch"}


def build_parser(settings: AppSettings) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meetsage",
        description="基于通义听悟 OpenAPI 的会议助手",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create", help="创建实时会议任务")
    _add_meeting_options(create_parser, settings)

    run_parser = subparsers.add_parser("run-file", help="推送本地音频文件并打印实时结果")
    run_parser.add_argument("--audio", required=True, help="本地音频文件路径")
    _add_meeting_options(run_parser, settings)

    mic_parser = subparsers.add_parser("run-mic", help="采集麦克风并实时打印结果")
    mic_parser.add_argument(
        "--device",
        default=None,
        help="输入设备编号或设备名，可先用 list-devices 查看",
    )
    mic_parser.add_argument(
        "--max-seconds",
        type=int,
        default=None,
        help="最长录音秒数，不填则持续录音直到 Ctrl+C",
    )
    _add_meeting_options(mic_parser, settings)
    mic_parser.set_defaults(audio_format="pcm")

    subparsers.add_parser("list-devices", help="列出本机可用麦克风输入设备")

    status_parser = subparsers.add_parser("status", help="查询任务状态")
    status_parser.add_argument("--task-id", required=True, help="任务 TaskId")

    stop_parser = subparsers.add_parser("stop", help="停止实时会议任务")
    stop_parser.add_argument("--task-id", required=True, help="任务 TaskId")

    fetch_parser = subparsers.add_parser("fetch", help="下载任务结果并打印摘要")
    fetch_parser.add_argument("--task-id", required=True, help="任务 TaskId")

    web_parser = subparsers.add_parser("serve-web", help="启动本地 Web 页面和控制 API")
    web_parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    web_parser.add_argument("--port", type=int, default=4173, help="监听端口")

    return parser


def _add_meeting_options(parser: argparse.ArgumentParser, settings: AppSettings) -> None:
    parser.add_argument(
        "--source-language",
        default=settings.default_source_language,
        help="识别语言，如 cn/en/fspk/ja/yue",
    )
    parser.add_argument(
        "--format",
        dest="audio_format",
        default=settings.default_format,
        choices=sorted(SUPPORTED_AUDIO_FORMATS),
        help="输入音频编码格式",
    )
    parser.add_argument(
        "--sample-rate",
        type=int,
        default=settings.default_sample_rate,
        choices=sorted(SUPPORTED_SAMPLE_RATES),
        help="音频采样率",
    )
    parser.add_argument("--task-key", default=None, help="自定义任务标识")
    parser.add_argument(
        "--speaker-count",
        type=int,
        default=settings.default_speaker_count,
        help="说话人数，0 表示自动识别，2 表示双人",
    )
    parser.add_argument(
        "--disable-diarization",
        action="store_true",
        help="关闭发言人区分",
    )
    parser.add_argument(
        "--disable-translation",
        action="store_true",
        help="关闭翻译功能",
    )
    parser.add_argument(
        "--translate",
        default=",".join(settings.default_translation_target_languages),
        help="翻译目标语言，逗号分隔，如 en,ja",
    )
    parser.add_argument(
        "--disable-meeting-assistance",
        action="store_true",
        help="关闭智能纪要",
    )
    parser.add_argument(
        "--meeting-assistance-types",
        default=",".join(settings.default_meeting_assistance_types),
        help="纪要类型，逗号分隔，如 Actions,KeyInformation",
    )
    parser.add_argument(
        "--disable-summarization",
        action="store_true",
        help="关闭摘要功能",
    )
    parser.add_argument(
        "--summary-types",
        default=",".join(settings.default_summarization_types),
        help="摘要类型，逗号分隔，如 Paragraph,Conversational",
    )


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_device(value: str | None) -> int | str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    if stripped.isdigit():
        return int(stripped)
    return stripped


def _build_options(args: argparse.Namespace) -> RealtimeMeetingOptions:
    return RealtimeMeetingOptions(
        source_language=args.source_language,
        audio_format=args.audio_format,
        sample_rate=args.sample_rate,
        task_key=args.task_key,
        diarization_enabled=not args.disable_diarization,
        speaker_count=args.speaker_count,
        translation_enabled=not args.disable_translation,
        translation_target_languages=_csv(args.translate),
        auto_chapters_enabled=True,
        meeting_assistance_enabled=not args.disable_meeting_assistance,
        meeting_assistance_types=_csv(args.meeting_assistance_types),
        summarization_enabled=not args.disable_summarization,
        summarization_types=_csv(args.summary_types),
    )


def _build_command_handlers(settings: AppSettings) -> dict[str, Callable[[argparse.Namespace], None]]:
    from meetsage.services.meeting_service import MeetingService
    from meetsage.services.web_app import serve_web_app

    service = MeetingService(settings)

    return {
        "create": lambda args: service.create(_build_options(args)),
        "run-file": lambda args: service.run_file(Path(args.audio), _build_options(args)),
        "run-mic": lambda args: service.run_microphone(
            _build_options(args),
            device=_parse_device(args.device),
            max_seconds=args.max_seconds,
        ),
        "list-devices": lambda _args: service.list_devices(),
        "status": lambda args: service.status(args.task_id),
        "stop": lambda args: service.stop(args.task_id),
        "fetch": lambda args: service.fetch(args.task_id),
        "serve-web": lambda args: serve_web_app(settings, host=args.host, port=args.port),
    }


def main() -> None:
    settings = AppSettings.load()
    setup_logging(settings.logging_config_path)
    parser = build_parser(settings)
    args = parser.parse_args()

    if args.command in CREDENTIAL_COMMANDS:
        settings.validate_credentials()

    handler = _build_command_handlers(settings).get(args.command)
    if handler is None:
        parser.print_help()
        sys.exit(1)

    try:
        handler(args)
    except MeetSageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        sys.exit(130)
