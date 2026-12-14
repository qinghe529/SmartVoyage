#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 订单 A2A Agent。"""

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


ORDER_MCP_URL = "http://127.0.0.1:8003/mcp"

agent_card = AgentCard(
    name="TicketOrderAssistant",
    description="在用户确认后创建、查询和取消观演票订单。",
    url="http://localhost:5007",
    version="2.0.0",
    capabilities={"streaming": False},
    skills=[
        AgentSkill(
            name="manage ticket orders",
            description="创建订单、查询本人订单和取消订单。",
            examples=["确认下单", "查询订单 EF202611080001", "取消订单"],
        )
    ],
)


class TicketOrderServer(A2AServer):
    def __init__(self):
        super().__init__(agent_card=agent_card)

    def handle_task(self, task):
        started = time.perf_counter()
        try:
            text = (task.message or {}).get("content", {}).get("text", "")
            request = json.loads(text)
            action = request.get("action", "get_order")
            params = request.get("params", {})
            token = request.get("confirmation_token")
            user_id = request.get("user_id", "")

            if action == "create_order":
                tool_name = "create_order"
                tool_args = {
                    **params,
                    "user_id": user_id,
                    "confirmation_token": token,
                    "request_id": request.get("request_id", ""),
                }
            elif action == "get_order":
                tool_name = "get_order"
                tool_args = {"user_id": user_id, "order_id": params.get("order_id", "")}
            elif action == "cancel_order":
                tool_name = "cancel_order"
                tool_args = {
                    "user_id": user_id,
                    "order_id": params.get("order_id", ""),
                    "request_id": request.get("request_id", ""),
                    "confirmation_token": token,
                }
            else:
                payload = result("input_required", message="不支持的订单操作。")
                task.status = TaskStatus(
                    state=TaskState.INPUT_REQUIRED,
                    message={"role": "agent", "content": {"text": dumps(payload)}},
                )
                return task

            payload = call_mcp_tool_sync(ORDER_MCP_URL, tool_name, tool_args)
            payload["meta"] = {
                "agent": "TicketOrderAgent",
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            }
            task.artifacts = [{"parts": [{"type": "text", "text": dumps(payload)}]}]
            task.status = TaskStatus(state=TaskState.COMPLETED)
            return task
        except Exception as exc:
            logger.exception("TicketOrderAgent failed")
            payload = result("error", message=str(exc), error_code="AGENT_ERROR")
            task.status = TaskStatus(
                state=TaskState.FAILED,
                message={"role": "agent", "content": {"text": dumps(payload)}},
            )
            return task


if __name__ == "__main__":
    print("TicketOrderAgent: http://127.0.0.1:5007")
    run_server(TicketOrderServer(), host="127.0.0.1", port=5007)
