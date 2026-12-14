#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 天气 MCP：按城市和日期读取本地天气数据。"""

from mcp.server.fastmcp import FastMCP

from SmartVoyage.contracts import dumps
from SmartVoyage.query_data.eventflow_service import EventFlowService


weather_mcp = FastMCP(
    name="EventFlowWeatherTools",
    instructions="查询活动城市的日期天气。",
    log_level="ERROR",
    host="127.0.0.1",
    port=8002,
)
service = EventFlowService()


@weather_mcp.tool(
    name="query_weather",
    description="按城市和日期查询天气，日期格式 YYYY-MM-DD。",
)
def query_weather(city: str, weather_date: str) -> str:
    return dumps(service.query_weather(city, weather_date))


if __name__ == "__main__":
    print("Weather MCP: http://127.0.0.1:8002/mcp")
    weather_mcp.run(transport="streamable-http")
