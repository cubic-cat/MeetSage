from __future__ import annotations

import json
from datetime import datetime
from typing import Any


def print_title(title: str) -> None:
    print(f"\n=== {title} ===")


def print_kv(key: str, value: Any) -> None:
    print(f"{key}: {value}")


def print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def print_event(prefix: str, message: str) -> None:
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {prefix} {message}")


def summarize_text(value: Any, limit: int = 8) -> list[str]:
    lines: list[str] = []
    _collect_lines(value, lines, limit)
    seen: list[str] = []
    for line in lines:
        compact = " ".join(str(line).split())
        if compact and compact not in seen:
            seen.append(compact)
        if len(seen) >= limit:
            break
    return seen


def _collect_lines(node: Any, lines: list[str], limit: int) -> None:
    if len(lines) >= limit:
        return

    if isinstance(node, str):
        text = node.strip()
        if text:
            lines.append(text)
        return

    if isinstance(node, list):
        for item in node:
            _collect_lines(item, lines, limit)
            if len(lines) >= limit:
                return
        return

    if isinstance(node, dict):
        priority_keys = [
            "title",
            "Title",
            "text",
            "Text",
            "summary",
            "Summary",
            "content",
            "Content",
            "paragraph",
            "Paragraph",
            "result",
            "Result",
            "value",
            "Value",
            "keyword",
            "Keyword",
            "sentence",
            "Sentence",
            "name",
            "Name",
        ]
        for key in priority_keys:
            if key in node:
                _collect_lines(node[key], lines, limit)
                if len(lines) >= limit:
                    return
        for value in node.values():
            _collect_lines(value, lines, limit)
            if len(lines) >= limit:
                return
