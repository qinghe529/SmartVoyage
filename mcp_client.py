#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A2A Agent 共用的 MCP 调用封装。"""

import asyncio
import json
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def _extract_text(call_result: Any) -> str:
    if isinstance(call_result, str):
        return call_result
    if isinstance(call_result, dict):
        return json.dumps(call_result, ensure_ascii=False)
    content = getattr(call_result, "content", None)
    if content:
        texts = [
            getattr(item, "text", "")
            for item in content
            if getattr(item, "text", "")
        ]
        if texts:
            return "".join(texts)
    structured = getattr(call_result, "structuredContent", None)
    if structured is not None:
        return json.dumps(structured, ensure_ascii=False)
    raise ValueError("MCP response does not contain text data")


async def call_mcp_tool(url: str, tool_name: str, arguments: dict) -> dict:
    async with streamablehttp_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            call_result = await session.call_tool(tool_name, arguments)
            value = json.loads(_extract_text(call_result))
            if not isinstance(value, dict):
                raise ValueError("MCP tool must return a JSON object")
            return value


def call_mcp_tool_sync(url: str, tool_name: str, arguments: dict) -> dict:
    return asyncio.run(call_mcp_tool(url, tool_name, arguments))
