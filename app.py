#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow Streamlit 入口。"""

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st

from SmartVoyage.config import Config
from SmartVoyage.contracts import new_trace_id
from SmartVoyage.eventflow_engine import EventFlowEngine


st.set_page_config(
    page_title="EventFlow 智能观演票务",
    page_icon="🎫",
    layout="wide",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.6rem; }
    .event-card {
        border: 1px solid #dbe4f0;
        border-radius: 14px;
        padding: 14px 16px;
        margin-bottom: 10px;
        background: #ffffff;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

config = Config()
engine = EventFlowEngine(config=config)

st.sidebar.title("EventFlow")
user_id = st.sidebar.selectbox(
    "当前演示用户",
    ["USER-001", "USER-002"],
    format_func=lambda value: {
        "USER-001": "演示用户 A",
        "USER-002": "演示用户 B",
    }[value],
)
if st.session_state.get("user_id") != user_id:
    st.session_state.user_id = user_id
    st.session_state.engine_state = engine.new_state(user_id)
    welcome = (
        "你好，我是 EventFlow。你可以查询演唱会活动、余票和天气，"
        "选定票档后我会先展示订单摘要，只有你确认后才会创建订单。"
    )
    st.session_state.engine_state["messages"].append(
        {"role": "assistant", "content": welcome}
    )

st.sidebar.markdown("### 已连接能力")
st.sidebar.info(
    "TicketQueryAgent · WeatherQueryAgent · TicketOrderAgent\n\n"
    "所有业务查询通过 MCP 完成，网页不会直接访问数据库。"
)
st.sidebar.caption("演示支付：确认下单后直接创建订单，不接入真实支付。")

st.title("🎫 EventFlow 智能观演票务")
st.caption("活动发现 · 余票查询 · 场馆天气 · 确认下单 · 订单查询/取消")

state = st.session_state.engine_state
for message in state["messages"]:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("例如：上海有什么演唱会？11月20日上海会下雨吗？")
if prompt:
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.spinner("正在协调 Agent..."):
        reply = engine.handle(prompt, state)
    st.session_state.engine_state = reply.state
    st.rerun()

state = st.session_state.engine_state
rows = []
for event in state.get("last_events", []):
    for performance in event.get("performances", []):
        for ticket in performance.get("tickets", []):
            if ticket.get("remaining_stock", 0) > 0:
                rows.append(
                    {
                        "event": event,
                        "performance": performance,
                        "ticket": ticket,
                        "label": (
                            f"{event['name']}｜{performance['start_time']}｜"
                            f"{ticket['name']} ¥{ticket['price']:.2f}｜"
                            f"余 {ticket['remaining_stock']}"
                        ),
                    }
                )

if rows:
    with st.expander("从查询结果准备订单", expanded=False):
        with st.form("prepare_order"):
            selected_index = st.selectbox(
                "选择场次和票档",
                range(len(rows)),
                format_func=lambda index: rows[index]["label"],
            )
            quantity = st.number_input("数量", min_value=1, max_value=6, value=1)
            submitted = st.form_submit_button("生成订单摘要")
        if submitted:
            selected = rows[selected_index]
            reply = engine.prepare_order(
                state,
                selected["event"],
                selected["performance"],
                selected["ticket"],
                int(quantity),
            )
            reply.state["messages"].append(
                {"role": "assistant", "content": reply.content}
            )
            reply.state["conversation_history"].append(
                f"Assistant: {reply.content}"
            )
            st.session_state.engine_state = reply.state
            st.rerun()

state = st.session_state.engine_state
pending = state.get("pending_action") or {}
if pending.get("type") == "create_order":
    st.warning("订单尚未创建。请核对上方摘要后确认。")
    if st.button("确认下单", type="primary"):
        reply = engine.handle("确认下单", state)
        st.session_state.engine_state = reply.state
        st.rerun()
elif pending.get("type") == "cancel_order":
    st.warning("订单尚未取消。请核对订单后确认。")
    if st.button("确认取消", type="primary"):
        reply = engine.handle("确认取消", state)
        st.session_state.engine_state = reply.state
        st.rerun()

if state.get("last_order_id"):
    st.caption(f"最近订单：{state['last_order_id']}")
