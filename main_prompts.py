#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 主控使用的大模型提示模板。"""

from langchain_core.prompts import ChatPromptTemplate


class EventFlowPrompts:
    @staticmethod
    def intent_prompt():
        return ChatPromptTemplate.from_template(
            """
你是大型活动票务平台的意图识别器。

支持意图：
- event：发现活动或查看活动详情
- ticket：查询场次、票档、价格和余票
- weather：查询城市和日期天气
- order：准备下单，不能让模型直接确认订单
- order_status：查询当前用户订单
- cancel_order：准备取消订单，不能让模型直接取消
- help：系统能力介绍
- out_of_scope：超出范围

根据对话历史和当前订单草稿识别意图，并提取结构化参数。
严格输出 JSON，不要输出 Markdown、SQL 或额外文字：
{{
  "intents": ["event", "weather"],
  "params": {{
    "city": "上海",
    "keyword": "周杰伦",
    "weather_date": "2026-11-20",
    "ticket_type": "内场",
    "quantity": 2,
    "order_id": null
  }},
  "follow_up_message": ""
}}

规则：
- 不猜测不存在的活动、票档、价格或订单号。
- 下单和取消请求只生成意图，必须由主控展示摘要并等待用户确认。
- “这场”“刚才那个”应结合历史补全。
- 信息不足时，在 follow_up_message 中只问一个最关键的问题。

当前日期：{current_date}（Asia/Shanghai）
最近对话：
{conversation_history}

当前订单草稿：
{order_draft}

用户输入：
{query}
"""
        )


# 兼容原项目中的名称，后续可逐步替换。
SmartVoyagePrompts = EventFlowPrompts
