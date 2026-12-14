#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Streamlit 与 A2A Agent 之间的客户端。"""

import asyncio
import json
from uuid import uuid4

from python_a2a import A2AClient, Message, MessageRole, Task, TextContent

from SmartVoyage.config import Config
from SmartVoyage.contracts import agent_payload, result


class EventFlowAgentClient:
    def __init__(self, config: Config | None = None):
        self.config = config or Config()

    def call(
        self,
        agent_name: str,
        action: str,
        user_id: str,
        session_id: str,
        trace_id: str,
        params: dict | None = None,
        query: str = "",
        confirmation_token: str | None = None,
    ) -> dict:
        url = self.config.agent_urls[agent_name]
        payload = agent_payload(
            request_id=f"req-{uuid4().hex}",
            trace_id=trace_id,
            user_id=user_id,
            session_id=session_id,
            action=action,
            query=query,
            params=params,
            confirmation_token=confirmation_token,
        )
        message = Message(
            content=TextContent(text=payload),
            role=MessageRole.USER,
        )
        task = Task(id=f"task-{uuid4().hex}", message=message.to_dict())
        try:
            response = asyncio.run(A2AClient(url).send_task_async(task))
            if response.status.state == "completed" and response.artifacts:
                text = response.artifacts[0]["parts"][0]["text"]
                return json.loads(text)
            status_message = response.status.message or {}
            text = status_message.get("content", {}).get("text", "")
            if text:
                return json.loads(text)
            return result(
                "error",
                message=f"{agent_name} 未返回有效结果。",
                error_code="AGENT_EMPTY_RESPONSE",
                trace_id=trace_id,
            )
        except Exception as exc:
            return result(
                "error",
                message=f"无法连接 {agent_name}：{exc}",
                error_code="AGENT_UNAVAILABLE",
                trace_id=trace_id,
            )
