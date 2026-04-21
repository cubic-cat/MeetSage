from __future__ import annotations

import json
import logging
import time
from typing import Any

import httpx

from meetsage.core.constants import FINAL_TASK_STATUSES
from meetsage.core.exceptions import StreamingError
from meetsage.core.settings import AppSettings
from meetsage.models.messages import TaskArtifacts
from meetsage.services.aliyun_client import TingwuOpenAPIClient
from meetsage.utils.console import print_event, print_kv, print_title, summarize_text


LOGGER = logging.getLogger(__name__)


class ResultService:
    def __init__(self, settings: AppSettings, client: TingwuOpenAPIClient) -> None:
        self._settings = settings
        self._client = client

    def poll_until_finished(self, task_id: str) -> dict[str, Any]:
        started = time.monotonic()
        last_status = None

        while True:
            response = self._client.get_task_info(task_id)
            data = response.get("Data", {})
            task_status = data.get("TaskStatus")

            if task_status != last_status:
                print_event("[任务状态]", f"{task_id} -> {task_status}")
                last_status = task_status

            if task_status in FINAL_TASK_STATUSES:
                return data

            if (time.monotonic() - started) > self._settings.poll_timeout_seconds:
                raise StreamingError(
                    f"任务 {task_id} 轮询超时，超过 {self._settings.poll_timeout_seconds} 秒。"
                )

            time.sleep(self._settings.poll_interval_seconds)

    def download_results(self, task_data: dict[str, Any]) -> TaskArtifacts:
        task_id = task_data["TaskId"]
        result_links = task_data.get("Result") or {}
        task_output_dir = self._settings.output_dir / task_id
        task_output_dir.mkdir(parents=True, exist_ok=True)

        with (task_output_dir / "task-info.json").open("w", encoding="utf-8") as file:
            json.dump(task_data, file, indent=2, ensure_ascii=False)

        results: dict[str, Any] = {}
        for result_name, url in result_links.items():
            if not url:
                continue
            LOGGER.info("Downloading artifact %s from %s", result_name, url)
            content = self._download_json(url)
            results[result_name] = content
            with (task_output_dir / f"{result_name}.json").open(
                "w",
                encoding="utf-8",
            ) as file:
                json.dump(content, file, indent=2, ensure_ascii=False)

        return TaskArtifacts(
            task_id=task_id,
            task_status=task_data.get("TaskStatus", ""),
            output_dir=str(task_output_dir),
            results=results,
        )

    def print_result_digest(self, artifacts: TaskArtifacts) -> None:
        print_title("结果摘要")
        print_kv("TaskId", artifacts.task_id)
        print_kv("TaskStatus", artifacts.task_status)
        print_kv("保存目录", artifacts.output_dir)

        if not artifacts.results:
            print("没有可下载的结果链接。")
            return

        for name, payload in artifacts.results.items():
            print_title(name)
            lines = summarize_text(payload, limit=8)
            if not lines:
                print("无可提取文本，已保存原始 JSON。")
                continue
            for line in lines:
                print(f"- {line}")

    @staticmethod
    def _download_json(url: str) -> Any:
        response = httpx.get(url, timeout=60)
        response.raise_for_status()
        return response.json()
