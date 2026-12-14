#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 天气查询 A2A Agent。"""

import json
import time

from python_a2a import (
    A2AServer,
    AgentCard,
    AgentSkill,
    TaskState,
    TaskStatus,
    run_server,
)

from SmartVoyage.contracts import dumps, result
from SmartVoyage.create_logger import logger
from SmartVoyage.mcp_client import call_mcp_tool_sync


WEATHER_MCP_URL = "http://127.0.0.1:8002/mcp"

agent_card = AgentCard(
    name="WeatherQueryAssistant",
    description="查询演出城市和日期的天气。",
    url="http://localhost:5005",
    version="2.0.0",
    capabilities={"streaming": False},
    skills=[
        AgentSkill(
            name="query event weather",
            description="按城市和日期查询天气及观演提示。",
            examples=["11月20日上海会下雨吗"],
        )
    ],
)


class WeatherQueryServer(A2AServer):
    def __init__(self):
        super().__init__(agent_card=agent_card)

    def handle_task(self, task):
        started = time.perf_counter()
        try:
            text = (task.message or {}).get("content", {}).get("text", "")
            request = json.loads(text)
            params = request.get("params", {})
            payload = call_mcp_tool_sync(
                WEATHER_MCP_URL,
                "query_weather",
                {
                    "city": params.get("city", ""),
                    "weather_date": params.get("weather_date", ""),
                },
            )
            payload["meta"] = {
                "agent": "WeatherQueryAgent",
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            }
            task.artifacts = [{"parts": [{"type": "text", "text": dumps(payload)}]}]
            task.status = TaskStatus(state=TaskState.COMPLETED)
            return task
        except Exception as exc:
            logger.exception("WeatherQueryAgent failed")
            payload = result("error", message=str(exc), error_code="AGENT_ERROR")
            task.status = TaskStatus(
                state=TaskState.FAILED,
                message={"role": "agent", "content": {"text": dumps(payload)}},
            )
            return task


if __name__ == "__main__":
    print("WeatherQueryAgent: http://127.0.0.1:5005")
    run_server(WeatherQueryServer(), host="127.0.0.1", port=5005)
