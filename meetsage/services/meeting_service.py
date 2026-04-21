from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from meetsage.core.settings import AppSettings
from meetsage.models.messages import RealtimeMeetingOptions, StreamRunResult, TaskIdentity
from meetsage.utils.console import print_json, print_kv, print_title
from meetsage.utils.microphone import list_input_devices

if TYPE_CHECKING:
    from meetsage.services.aliyun_client import TingwuOpenAPIClient
    from meetsage.services.realtime_session import RealtimeMeetingSession
    from meetsage.services.result_service import ResultService


class MeetingService:
    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings
        self._client: TingwuOpenAPIClient | None = None
        self._result_service: ResultService | None = None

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

    def create(self, options: RealtimeMeetingOptions) -> str:
        identity = self._get_client().create_realtime_task(options)
        self._print_task_created(identity)
        return identity.task_id

    def status(self, task_id: str) -> None:
        response = self._get_client().get_task_info(task_id)
        print_json(response)

    def stop(self, task_id: str) -> None:
        response = self._get_client().stop_realtime_task(task_id)
        print_title("停止实时会议")
        print_json(response)

    def fetch(self, task_id: str) -> None:
        response = self._get_client().get_task_info(task_id)
        task_data = response.get("Data", {})
        artifacts = self._get_result_service().download_results(task_data)
        self._get_result_service().print_result_digest(artifacts)

    def list_devices(self) -> None:
        devices = list_input_devices()
        print_title("Input Devices")
        if not devices:
            print("No microphone input device found.")
            return
        for device in devices:
            print(
                f"[{device.index}] {device.name} | channels={device.max_input_channels} | default_samplerate={device.default_samplerate}"
            )

    def run_file(self, audio_path: Path, options: RealtimeMeetingOptions) -> None:
        self._run_streaming_task(
            options,
            runner=lambda session: session.run_file(audio_path),
        )

    def run_microphone(
        self,
        options: RealtimeMeetingOptions,
        device: int | str | None = None,
        max_seconds: int | None = None,
    ) -> None:
        self._run_streaming_task(
            options,
            runner=lambda session: session.run_microphone(
                device=device,
                max_seconds=max_seconds,
            ),
        )

    def _run_streaming_task(
        self,
        options: RealtimeMeetingOptions,
        runner: Callable[[RealtimeMeetingSession], StreamRunResult],
    ) -> None:
        from meetsage.services.realtime_session import RealtimeMeetingSession

        client = self._get_client()
        result_service = self._get_result_service()
        identity = client.create_realtime_task(options)
        self._print_task_created(identity)

        try:
            session = RealtimeMeetingSession(
                settings=self._settings,
                meeting_join_url=identity.meeting_join_url or "",
                options=options,
            )
            session_result = runner(session)
            self._print_session_result(session_result)
        finally:
            self._stop_task_safely(client, identity.task_id)

        self._download_and_print_results(result_service, identity.task_id)

    @staticmethod
    def _print_task_created(identity: TaskIdentity) -> None:
        print_title("实时会议已创建")
        print_kv("TaskId", identity.task_id)
        print_kv("TaskKey", identity.task_key or "")
        print_kv("TaskStatus", identity.task_status)
        print_kv("MeetingJoinUrl", identity.meeting_join_url or "")

    @staticmethod
    def _print_session_result(session_result: StreamRunResult) -> None:
        print_title("实时会话完成")
        print_kv("最终句子数", len(session_result.final_sentences))
        print_kv("翻译条数", len(session_result.translations))
        print_kv("发送字节数", session_result.bytes_sent)

    @staticmethod
    def _stop_task_safely(client: TingwuOpenAPIClient, task_id: str) -> None:
        try:
            client.stop_realtime_task(task_id)
        except Exception as exc:
            print_kv("停止任务失败", exc)

    @staticmethod
    def _download_and_print_results(result_service: ResultService, task_id: str) -> None:
        task_data = result_service.poll_until_finished(task_id)
        artifacts = result_service.download_results(task_data)
        result_service.print_result_digest(artifacts)
