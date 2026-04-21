from __future__ import annotations

import json
from typing import Any

from aliyunsdkcore.auth.credentials import AccessKeyCredential
from aliyunsdkcore.client import AcsClient
from aliyunsdkcore.request import CommonRequest

from meetsage.core.constants import (
    TINGWU_REALTIME_TASK_PATH,
    TINGWU_TASK_INFO_PATH,
    TINGWU_VERSION,
)
from meetsage.core.exceptions import AliyunAPIError
from meetsage.core.settings import AppSettings
from meetsage.models.messages import RealtimeMeetingOptions, TaskIdentity
from meetsage.utils.console import print_event, print_json


class TingwuOpenAPIClient:
    def __init__(self, settings: AppSettings) -> None:
        credentials = AccessKeyCredential(
            settings.access_key_id,
            settings.access_key_secret,
        )
        self._settings = settings
        self._client = AcsClient(
            region_id=settings.region_id,
            credential=credentials,
        )

    def create_realtime_task(self, options: RealtimeMeetingOptions) -> TaskIdentity:
        response = self._request(
            method="PUT",
            uri=TINGWU_REALTIME_TASK_PATH,
            query={"type": "realtime"},
            body=options.to_request_body(self._settings.app_key),
        )
        data = response.get("Data", {})
        return TaskIdentity(
            task_id=data["TaskId"],
            task_key=data.get("TaskKey"),
            task_status=data.get("TaskStatus", ""),
            meeting_join_url=data.get("MeetingJoinUrl"),
        )

    def stop_realtime_task(self, task_id: str) -> dict[str, Any]:
        body = {
            "AppKey": self._settings.app_key,
            "Input": {"TaskId": task_id},
        }
        return self._request(
            method="PUT",
            uri=TINGWU_REALTIME_TASK_PATH,
            query={"type": "realtime", "operation": "stop"},
            body=body,
        )

    def get_task_info(self, task_id: str) -> dict[str, Any]:
        return self._request(
            method="GET",
            uri=TINGWU_TASK_INFO_PATH.format(task_id=task_id),
        )

    def _request(
        self,
        method: str,
        uri: str,
        query: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        request = CommonRequest()
        request.set_accept_format("json")
        request.set_domain(self._settings.endpoint)
        request.set_version(TINGWU_VERSION)
        request.set_protocol_type("https")
        request.set_method(method)
        request.set_uri_pattern(uri)
        request.add_header("Content-Type", "application/json")

        if query:
            for key, value in query.items():
                request.add_query_param(key, value)

        if body is not None:
            request.set_content(json.dumps(body).encode("utf-8"))

        print_event("[OpenAPI请求]", f"{method} {uri}")
        if query:
            print_event("[OpenAPI请求Query]", "")
            print_json(query)
        if body is not None:
            print_event("[OpenAPI请求Body]", "")
            print_json(body)

        raw_response = self._client.do_action_with_exception(request)
        if isinstance(raw_response, bytes):
            raw_response = raw_response.decode("utf-8")
        print_event("[OpenAPI原始响应]", raw_response)
        data = json.loads(raw_response)
        print_event("[OpenAPI解析响应]", "")
        print_json(data)

        code = str(data.get("Code", ""))
        if code not in {"0", "200"}:
            raise AliyunAPIError(
                f"阿里云接口调用失败: code={code}, message={data.get('Message')}"
            )
        return data
