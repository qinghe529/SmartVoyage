#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 主控：意图识别、参数补全、确认门禁和结果汇总。"""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from langchain_openai import ChatOpenAI

from SmartVoyage.config import Config
from SmartVoyage.contracts import (
    create_confirmation_token,
    is_affirmative,
    make_idempotency_key,
    new_trace_id,
)
from SmartVoyage.eventflow_agent_client import EventFlowAgentClient
from SmartVoyage.main_prompts import EventFlowPrompts


CITIES = ["北京", "上海", "广州", "深圳", "杭州", "成都", "西安", "南京", "武汉", "重庆"]
KNOWN_ARTISTS = ["周杰伦", "五月天"]
CHINESE_NUMBERS = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6}


@dataclass
class EngineReply:
    content: str
    state: dict
    trace_id: str


class EventFlowEngine:
    def __init__(
        self,
        config: Config | None = None,
        client: EventFlowAgentClient | None = None,
        use_llm: bool = True,
    ):
        self.config = config or Config()
        self.client = client or EventFlowAgentClient(self.config)
        self.llm = None
        if use_llm and self.config.api_key:
            self.llm = ChatOpenAI(
                model=self.config.model_name,
                base_url=self.config.base_url,
                api_key=self.config.api_key,
                temperature=self.config.temperature,
            )

    def new_state(self, user_id: str) -> dict:
        return {
            "user_id": user_id,
            "session_id": f"session-{uuid4().hex}",
            "messages": [],
            "conversation_history": [],
            "last_events": [],
            "order_draft": None,
            "pending_action": None,
            "last_order_id": None,
        }

    def handle(self, text: str, state: dict) -> EngineReply:
        trace_id = new_trace_id()
        state = dict(state)
        state["messages"] = list(state.get("messages", []))
        state["conversation_history"] = list(state.get("conversation_history", []))
        state["messages"].append({"role": "user", "content": text})
        state["conversation_history"].append(f"User: {text}")

        if state.get("pending_action") and is_affirmative(text):
            reply = self.confirm_pending(state, trace_id)
        else:
            intents, params, follow_up = self.extract_intent(text, state)
            if follow_up:
                reply = self._reply(follow_up, state, trace_id)
            else:
                reply = self._route_intents(text, intents, params, state, trace_id)

        reply.state["messages"].append(
            {"role": "assistant", "content": reply.content}
        )
        reply.state["conversation_history"].append(f"Assistant: {reply.content}")
        return reply

    def extract_intent(self, text: str, state: dict) -> tuple[list[str], dict, str]:
        if self.llm:
            try:
                prompt = EventFlowPrompts.intent_prompt()
                chain = prompt | self.llm
                response = chain.invoke(
                    {
                        "current_date": datetime.now().strftime("%Y-%m-%d"),
                        "conversation_history": "\n".join(
                            state.get("conversation_history", [])[-6:]
                        ),
                        "order_draft": json.dumps(
                            state.get("order_draft"), ensure_ascii=False
                        ),
                        "query": text,
                    }
                ).content.strip()
                response = re.sub(r"^```json\s*|\s*```$", "", response).strip()
                parsed = json.loads(response)
                return (
                    parsed.get("intents", []),
                    parsed.get("params", {}),
                    parsed.get("follow_up_message", ""),
                )
            except Exception:
                pass
        return self._rule_intent(text)

    def _rule_intent(self, text: str) -> tuple[list[str], dict, str]:
        normalized = text.strip().lower()
        city = next((item for item in CITIES if item in text), None)
        weather_date = self._extract_date(text)
        ticket_type = next(
            (item for item in ["VIP", "内场", "看台", "普通票", "单日票"] if item in text),
            None,
        )
        quantity = self._extract_quantity(text)
        artist = next((item for item in KNOWN_ARTISTS if item in text), None)
        params = {
            "city": city,
            "weather_date": weather_date,
            "ticket_type": ticket_type,
            "quantity": quantity,
            "keyword": artist,
            "order_id": self._extract_order_id(text),
        }

        if any(word in text for word in ["你好", "能做什么", "帮助", "help"]):
            return ["help"], params, ""
        if any(word in text for word in ["取消", "退票"]):
            return ["cancel_order"], params, ""
        if "订单" in text and any(word in text for word in ["查", "状态", "哪一步"]):
            return ["order_status"], params, ""

        has_weather = any(word in text for word in ["天气", "下雨", "温度", "冷不冷"])
        has_order = any(word in text for word in ["订票", "买票", "下单", "帮我订", "购买"])
        has_ticket = any(word in text for word in ["余票", "票档", "票价", "还有票", "多少钱"])
        has_event = any(word in text for word in ["演唱会", "音乐节", "比赛", "有什么活动"])

        intents = []
        if has_weather:
            intents.append("weather")
        if has_order:
            intents.append("order")
        elif has_ticket:
            intents.append("ticket")
        elif has_event:
            intents.append("event")
        if not intents:
            return ["help"], params, ""
        return intents, params, ""

    def _route_intents(
        self,
        text: str,
        intents: list[str],
        params: dict,
        state: dict,
        trace_id: str,
    ) -> EngineReply:
        if "help" in intents:
            return self._reply(
                "我可以帮你：1）查询活动和余票；2）查询演出天气；"
                "3）准备并确认下单；4）查询或取消订单。",
                state,
                trace_id,
            )

        blocks = []
        for intent in intents:
            if intent in {"event", "ticket"}:
                action = "search_events" if intent == "event" else "search_tickets"
                payload = self.client.call(
                    "TicketQueryAssistant",
                    action,
                    state["user_id"],
                    state["session_id"],
                    trace_id,
                    {
                        "city": params.get("city"),
                        "keyword": params.get("keyword"),
                        "ticket_type": params.get("ticket_type"),
                    },
                    text,
                )
                if payload.get("status") == "success":
                    state["last_events"] = payload.get("data", [])
                blocks.append(self._format_event_payload(payload))
            elif intent == "weather":
                if not params.get("city") or not params.get("weather_date"):
                    blocks.append("请补充城市和日期，例如“11月20日上海天气”。")
                    continue
                payload = self.client.call(
                    "WeatherQueryAssistant",
                    "query_weather",
                    state["user_id"],
                    state["session_id"],
                    trace_id,
                    {
                        "city": params["city"],
                        "weather_date": params["weather_date"],
                    },
                    text,
                )
                blocks.append(self._format_weather_payload(payload))
            elif intent == "order":
                return self._prepare_order_from_text(text, params, state, trace_id)
            elif intent == "order_status":
                order_id = params.get("order_id") or state.get("last_order_id")
                if not order_id:
                    return self._reply("请提供订单号，例如 EF202611080001。", state, trace_id)
                payload = self.client.call(
                    "TicketOrderAssistant",
                    "get_order",
                    state["user_id"],
                    state["session_id"],
                    trace_id,
                    {"order_id": order_id},
                    text,
                )
                blocks.append(self._format_order_payload(payload))
            elif intent == "cancel_order":
                order_id = params.get("order_id") or state.get("last_order_id")
                if not order_id:
                    return self._reply("请告诉我需要取消的订单号。", state, trace_id)
                payload = self.client.call(
                    "TicketOrderAssistant",
                    "get_order",
                    state["user_id"],
                    state["session_id"],
                    trace_id,
                    {"order_id": order_id},
                    text,
                )
                if payload.get("status") != "success":
                    return self._reply(self._format_order_payload(payload), state, trace_id)
                order = payload["data"]
                state["pending_action"] = {
                    "type": "cancel_order",
                    "order": order,
                }
                return self._reply(
                    f"即将取消订单 {order['id']}（{order['event_name']}，"
                    f"{order['ticket_type_name']} × {order['quantity']}）。"
                    "\n\n如确认取消，请回复“确认取消”。",
                    state,
                    trace_id,
                )
        return self._reply("\n\n".join(blocks), state, trace_id)

    def _prepare_order_from_text(
        self, text: str, params: dict, state: dict, trace_id: str
    ) -> EngineReply:
        quantity = params.get("quantity") or 1
        ticket_type = params.get("ticket_type")
        events = state.get("last_events", [])
        if not events:
            return self._reply(
                "请先查询活动或余票，选定场次和票档后我再准备订单。",
                state,
                trace_id,
            )
        for event in events:
            for performance in event.get("performances", []):
                for ticket in performance.get("tickets", []):
                    if ticket_type and ticket_type not in ticket["name"]:
                        continue
                    if ticket["remaining_stock"] < quantity:
                        continue
                    return self.prepare_order(
                        state,
                        event,
                        performance,
                        ticket,
                        quantity,
                        trace_id,
                    )
        return self._reply("没有找到余票足够的票档，请换一个票档。", state, trace_id)

    def prepare_order(
        self,
        state: dict,
        event: dict,
        performance: dict,
        ticket: dict,
        quantity: int,
        trace_id: str | None = None,
        draft: dict | None = None,
    ) -> EngineReply:
        trace_id = trace_id or new_trace_id()
        if ticket["remaining_stock"] < quantity:
            return self._reply("当前票档余票不足。", state, trace_id)
        draft = draft or {
            "draft_id": f"draft-{uuid4().hex}",
            "version": 0,
        }
        draft.update(
            {
                "version": int(draft.get("version", 0)) + 1,
                "event_id": event["id"],
                "event_name": event["name"],
                "performance_id": performance["id"],
                "performance_time": performance["start_time"],
                "ticket_type_id": ticket["id"],
                "ticket_type_name": ticket["name"],
                "quantity": quantity,
                "unit_price": ticket["price"],
                "total_amount": round(float(ticket["price"]) * quantity, 2),
                "buyer_id": state["user_id"],
                "status": "WAITING_CONFIRMATION",
            }
        )
        state["order_draft"] = draft
        state["pending_action"] = {"type": "create_order"}
        return self._reply(
            f"订单摘要：\n\n"
            f"- 活动：{draft['event_name']}\n"
            f"- 场次：{draft['performance_time']}\n"
            f"- 票档：{draft['ticket_type_name']}\n"
            f"- 数量：{draft['quantity']}\n"
            f"- 总价：¥{draft['total_amount']:.2f}\n\n"
            "请确认信息无误后点击“确认下单”或回复“确认下单”。",
            state,
            trace_id,
        )

    def confirm_pending(self, state: dict, trace_id: str) -> EngineReply:
        pending = state.get("pending_action") or {}
        if pending.get("type") == "create_order":
            draft = state.get("order_draft") or {}
            token = create_confirmation_token(
                self.config.app_secret,
                "create_order",
                state["user_id"],
                draft["draft_id"],
                draft["version"],
                self.config.confirmation_ttl_seconds,
            )
            key = make_idempotency_key(
                state["user_id"],
                state["session_id"],
                draft["draft_id"],
                draft["version"],
                "create_order",
            )
            payload = self.client.call(
                "TicketOrderAssistant",
                "create_order",
                state["user_id"],
                state["session_id"],
                trace_id,
                {
                    "performance_id": draft["performance_id"],
                    "ticket_type_id": draft["ticket_type_id"],
                    "quantity": draft["quantity"],
                    "idempotency_key": key,
                    "draft_id": draft["draft_id"],
                    "draft_version": draft["version"],
                },
                "确认下单",
                token,
            )
            if payload.get("status") == "success":
                state["last_order_id"] = payload["data"]["id"]
                draft["status"] = "COMPLETED"
            state["pending_action"] = None
            return self._reply(self._format_order_payload(payload), state, trace_id)

        if pending.get("type") == "cancel_order":
            order = pending["order"]
            token = create_confirmation_token(
                self.config.app_secret,
                "cancel_order",
                state["user_id"],
                order["id"],
                1,
                self.config.confirmation_ttl_seconds,
            )
            payload = self.client.call(
                "TicketOrderAssistant",
                "cancel_order",
                state["user_id"],
                state["session_id"],
                trace_id,
                {"order_id": order["id"]},
                "确认取消",
                token,
            )
            state["pending_action"] = None
            return self._reply(self._format_order_payload(payload), state, trace_id)

        return self._reply("当前没有等待确认的操作。", state, trace_id)

    @staticmethod
    def _reply(content: str, state: dict, trace_id: str) -> EngineReply:
        return EngineReply(content=content, state=state, trace_id=trace_id)

    @staticmethod
    def _extract_date(text: str) -> str | None:
        exact = re.search(r"(20\d{2}-\d{1,2}-\d{1,2})", text)
        if exact:
            year, month, day = exact.group(1).split("-")
            return f"{year}-{int(month):02d}-{int(day):02d}"
        short = re.search(r"(\d{1,2})月(\d{1,2})日", text)
        if short:
            year = datetime.now().year
            return f"{year}-{int(short.group(1)):02d}-{int(short.group(2)):02d}"
        return None

    @staticmethod
    def _extract_quantity(text: str) -> int | None:
        number = re.search(r"(\d+)\s*张", text)
        if number:
            return int(number.group(1))
        chinese = re.search(r"([一两二三四五六])\s*张", text)
        if chinese:
            return CHINESE_NUMBERS[chinese.group(1)]
        return None

    @staticmethod
    def _extract_order_id(text: str) -> str | None:
        match = re.search(r"\bEF[A-Z0-9]{8,}\b", text.upper())
        return match.group(0) if match else None

    @staticmethod
    def _format_event_payload(payload: dict) -> str:
        if payload.get("status") != "success":
            return f"票务查询：{payload.get('message', '暂无结果')}"
        lines = ["查询结果："]
        for event in payload.get("data", []):
            lines.append(
                f"\n**{event['name']}** · {event['city']} · {event['venue']}"
            )
            for performance in event.get("performances", []):
                tickets = performance.get("tickets", [])
                ticket_text = "；".join(
                    f"{ticket['name']} ¥{ticket['price']:.2f}，余 {ticket['remaining_stock']}"
                    for ticket in tickets
                )
                lines.append(f"- {performance['start_time']}：{ticket_text}")
        return "\n".join(lines)

    @staticmethod
    def _format_weather_payload(payload: dict) -> str:
        if payload.get("status") != "success":
            return f"天气查询：{payload.get('message', '暂无数据')}"
        data = payload["data"]
        return (
            f"**{data['city']} {data['fx_date']} 天气**："
            f"{data['text_day']}，{data['temp_min']}～{data['temp_max']}℃，"
            f"降水 {data['precip']}mm，湿度 {data['humidity']}%。"
        )

    @staticmethod
    def _format_order_payload(payload: dict) -> str:
        if payload.get("status") != "success":
            return f"订单操作：{payload.get('message', '操作失败')}"
        data = payload.get("data") or {}
        if "event_name" in data:
            return (
                f"订单 {data['id']}：{data['event_name']}，"
                f"{data['ticket_type_name']} × {data['quantity']}，"
                f"总价 ¥{float(data['total_amount']):.2f}，状态 {data['status']}。"
            )
        return payload.get("message", "订单操作成功。")
