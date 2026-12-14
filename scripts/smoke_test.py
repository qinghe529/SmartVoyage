#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通过真实 A2A 和 MCP 进程验证 EventFlow 主流程。"""

from SmartVoyage.eventflow_engine import EventFlowEngine


def main() -> None:
    engine = EventFlowEngine(use_llm=False)
    state = engine.new_state("USER-001")

    found = engine.handle("上海有什么演唱会？", state)
    state = found.state
    assert state["last_events"], found.content
    print("event_query: ok", found.trace_id)

    weather = engine.handle("11月20日上海会下雨吗？", state)
    state = weather.state
    assert "上海" in weather.content and "2026-11-20" in weather.content
    print("weather_query: ok", weather.trace_id)

    event = state["last_events"][0]
    performance = event["performances"][0]
    ticket = performance["tickets"][0]
    prepared = engine.prepare_order(state, event, performance, ticket, 1)
    state = prepared.state
    assert state["pending_action"]["type"] == "create_order"
    print("order_preview: ok", prepared.trace_id)

    confirmed = engine.handle("确认下单", state)
    state = confirmed.state
    assert state["last_order_id"], confirmed.content
    order_id = state["last_order_id"]
    print("order_created:", order_id, confirmed.trace_id)

    status = engine.handle(f"查询订单 {order_id}", state)
    state = status.state
    assert order_id in status.content
    print("order_query: ok", status.trace_id)

    cancel_preview = engine.handle(f"取消订单 {order_id}", state)
    state = cancel_preview.state
    assert state["pending_action"]["type"] == "cancel_order"
    cancelled = engine.handle("确认取消", state)
    state = cancelled.state
    assert state["pending_action"] is None
    print("order_cancelled:", cancelled.trace_id)
    print("end_to_end: ok")


if __name__ == "__main__":
    main()
