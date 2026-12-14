#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 票务 MCP：只暴露参数化活动与票档查询工具。"""

from mcp.server.fastmcp import FastMCP

from SmartVoyage.contracts import dumps
from SmartVoyage.query_data.eventflow_service import EventFlowService


ticket_mcp = FastMCP(
    name="EventFlowTicketTools",
    instructions="查询演唱会、音乐节和体育赛事及票档余票。",
    log_level="ERROR",
    host="127.0.0.1",
    port=8001,
)
service = EventFlowService()


@ticket_mcp.tool(
    name="search_events",
    description="按关键词、城市、类别和日期范围查询活动。",
)
def search_events(
    keyword: str | None = None,
    city: str | None = None,
    category: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 10,
) -> str:
    return dumps(
        service.search_events(
            keyword=keyword,
            city=city,
            category=category,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )
    )


@ticket_mcp.tool(
    name="search_tickets",
    description="按活动名称或场次 ID 查询场次、票档、价格和剩余库存。",
)
def search_tickets(
    event_id: str | None = None,
    performance_id: str | None = None,
    event_name: str | None = None,
    ticket_type: str | None = None,
) -> str:
    keyword = event_name
    if event_id:
        result = service.search_events(limit=20)
        data = [
            event
            for event in result.get("data", [])
            if event["id"] == event_id
        ]
    elif performance_id:
        result = service.search_events(limit=20)
        data = [
            event
            for event in result.get("data", [])
            if any(
                performance["id"] == performance_id
                for performance in event["performances"]
            )
        ]
    else:
        result = service.search_events(keyword=keyword, limit=20)
        data = result.get("data", [])
    if ticket_type:
        for event in data:
            filtered_performances = []
            for performance in event["performances"]:
                performance["tickets"] = [
                    ticket
                    for ticket in performance["tickets"]
                    if ticket_type in ticket["name"]
                ]
                if performance["tickets"]:
                    filtered_performances.append(performance)
            event["performances"] = filtered_performances
        data = [
            event
            for event in data
            if event["performances"]
        ]
    result["data"] = data
    if not data:
        result["status"] = "no_data"
        result["message"] = "没有找到对应的票档。"
    return dumps(result)


if __name__ == "__main__":
    print("Ticket MCP: http://127.0.0.1:8001/mcp")
    ticket_mcp.run(transport="streamable-http")
