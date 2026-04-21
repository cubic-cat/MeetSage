from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT_DIR / "output"
FRONTEND_DATA_DIR = ROOT_DIR / "frontend" / "data"
MANIFEST_PATH = FRONTEND_DATA_DIR / "meetings.manifest.json"


def build_manifest_payload() -> dict[str, Any]:
    meetings: list[dict[str, Any]] = []

    if not OUTPUT_DIR.exists():
        return {"generatedAt": iso_now(), "meetings": meetings}

    directories = [path for path in OUTPUT_DIR.iterdir() if path.is_dir()]
    directories.sort(key=lambda path: path.stat().st_mtime, reverse=True)

    for directory in directories:
        task_info_path = directory / "task-info.json"
        if not task_info_path.exists():
            continue

        task_info = json.loads(task_info_path.read_text(encoding="utf-8"))
        summarization_path = directory / "Summarization.json"
        title = ""
        if summarization_path.exists():
            try:
                summarization = json.loads(summarization_path.read_text(encoding="utf-8"))
                title = summarization.get("Summarization", {}).get("ParagraphTitle", "")
            except json.JSONDecodeError:
                title = ""

        meetings.append(
            {
                "taskId": task_info.get("TaskId", directory.name),
                "taskStatus": task_info.get("TaskStatus", "UNKNOWN"),
                "title": title,
                "modifiedAt": datetime.fromtimestamp(
                    directory.stat().st_mtime,
                    tz=timezone.utc,
                ).isoformat(),
                "paths": {
                    "taskInfoPath": relative_to_frontend(task_info_path),
                    "transcriptionPath": relative_to_frontend(directory / "Transcription.json"),
                    "summarizationPath": relative_to_frontend(directory / "Summarization.json"),
                    "meetingAssistancePath": relative_to_frontend(directory / "MeetingAssistance.json"),
                    "autoChaptersPath": relative_to_frontend(directory / "AutoChapters.json"),
                },
            }
        )

    return {"generatedAt": iso_now(), "meetings": meetings}


def write_manifest() -> Path:
    FRONTEND_DATA_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps(build_manifest_payload(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return MANIFEST_PATH


def relative_to_frontend(path: Path) -> str | None:
    if not path.exists():
        return None
    return Path("..", path.relative_to(ROOT_DIR)).as_posix()


def iso_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()
