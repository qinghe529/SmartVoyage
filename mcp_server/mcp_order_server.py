#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 订单 MCP：创建、查询和取消订单。"""

from mcp.server.fastmcp import FastMCP

from SmartVoyage.contracts import dumps
from SmartVoyage.query_data.eventflow_service import EventFlowService


order_mcp = FastMCP(
    name="EventFlowOrderTools",
    instructions="在事务中创建、查询和取消观演票订单。",
    log_level="ERROR",
    host="127.0.0.1",
    port=8003,
)
service = EventFlowService()


@order_mcp.tool(
    name="create_order",
    description="确认后创建订单，扣减库存，并通过幂等键避免重复下单。",
)
def create_order(
    user_id: str,
    performance_id: str,
    ticket_type_id: str,
    quantity: int,
    idempotency_key: str,
    request_id: str,
    confirmation_token: str,
    draft_id: str,
    draft_version: int,
) -> str:
    return dumps(
        service.create_order(
            user_id=user_id,
            performance_id=performance_id,
            ticket_type_id=ticket_type_id,
            quantity=quantity,
            idempotency_key=idempotency_key,
            request_id=request_id,
            confirmation_token=confirmation_token,
            draft_id=draft_id,
            draft_version=draft_version,
        )
    )


@order_mcp.tool(
    name="get_order",
    description="按当前用户和订单号查询订单。",
)
def get_order(user_id: str, order_id: str) -> str:
    return dumps(service.get_order(user_id, order_id))


@order_mcp.tool(
    name="cancel_order",
    description="确认后取消订单并恢复一次库存。",
)
def cancel_order(
    user_id: str,
    order_id: str,
    request_id: str,
    confirmation_token: str,
) -> str:
    return dumps(
        service.cancel_order(
            user_id=user_id,
            order_id=order_id,
            confirmation_token=confirmation_token,
            request_id=request_id,
        )
    )


if __name__ == "__main__":
    print("Order MCP: http://127.0.0.1:8003/mcp")
    order_mcp.run(transport="streamable-http")
