#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 票务查询 A2A Agent。"""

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

from SmartVoyage.config import Config
from SmartVoyage.contracts import dumps, result
from SmartVoyage.create_logger import logger
from SmartVoyage.mcp_client import call_mcp_tool_sync


conf = Config()
TICKET_MCP_URL = "http://127.0.0.1:8001/mcp"

agent_card = AgentCard(
    name="TicketQueryAssistant",
    description="查询活动、场次、票档、价格和余票。",
    url="http://localhost:5006",
    version="2.0.0",
    capabilities={"streaming": False},
    skills=[
        AgentSkill(
            name="search events and tickets",
            description="按城市、活动、场次或票档查询观演票务。",
            examples=["上海有什么演唱会", "周杰伦上海站还有内场票吗"],
        )
    ],
)


class TicketQueryServer(A2AServer):
    def __init__(self):
        super().__init__(agent_card=agent_card)

    def handle_task(self, task):
        started = time.perf_counter()
        try:
            text = (task.message or {}).get("content", {}).get("text", "")
            request = json.loads(text)
            action = request.get("action", "search_events")
            params = request.get("params", {})
            if action == "search_tickets":
                tool_name = "search_tickets"
            elif action == "search_events":
                tool_name = "search_events"
            else:
                payload = result(
                    "input_required",
                    message="票务 Agent 仅支持 search_events 和 search_tickets。",
                )
                task.status = TaskStatus(
                    state=TaskState.INPUT_REQUIRED,
                    message={"role": "agent", "content": {"text": dumps(payload)}},
                )
                return task

            payload = call_mcp_tool_sync(TICKET_MCP_URL, tool_name, params)
            payload["meta"] = {
                "agent": "TicketQueryAgent",
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            }
            task.artifacts = [{"parts": [{"type": "text", "text": dumps(payload)}]}]
            task.status = TaskStatus(state=TaskState.COMPLETED)
            return task
        except Exception as exc:
            logger.exception("TicketQueryAgent failed")
            payload = result("error", message=str(exc), error_code="AGENT_ERROR")
            task.status = TaskStatus(
                state=TaskState.FAILED,
                message={"role": "agent", "content": {"text": dumps(payload)}},
            )
            return task


if __name__ == "__main__":
    print("TicketQueryAgent: http://127.0.0.1:5006")
    run_server(TicketQueryServer(), host="127.0.0.1", port=5006)
