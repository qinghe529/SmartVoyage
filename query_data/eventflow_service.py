#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 的 MySQL 业务服务。

MCP Server 只调用这里的方法，Agent 和 Streamlit 不直接写数据库。
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import mysql.connector

from SmartVoyage.config import Config
from SmartVoyage.contracts import result, verify_confirmation_token
from SmartVoyage.create_logger import logger


class EventFlowService:
    def __init__(self, config: Config | None = None):
        self.config = config or Config()

    def _connect(self, with_database: bool = True):
        kwargs = {
            "host": self.config.host,
            "port": self.config.port,
            "user": self.config.user,
            "password": self.config.password,
            "charset": "utf8mb4",
            "autocommit": False,
        }
        if with_database:
            kwargs["database"] = self.config.database
        return mysql.connector.connect(**kwargs)

    @staticmethod
    def _plain(row: dict) -> dict:
        converted = {}
        for key, value in row.items():
            if isinstance(value, datetime):
                converted[key] = value.isoformat(sep=" ", timespec="seconds")
            elif isinstance(value, date):
                converted[key] = value.isoformat()
            elif isinstance(value, Decimal):
                converted[key] = float(value)
            else:
                converted[key] = value
        return converted

    def search_events(
        self,
        keyword: str | None = None,
        city: str | None = None,
        category: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 10,
    ) -> dict:
        trace_id = f"db-{uuid4().hex[:8]}"
        clauses = ["e.status <> 'ENDED'"]
        params: list[Any] = []
        if keyword:
            clauses.append("(e.name LIKE %s OR e.artist_team LIKE %s)")
            params.extend([f"%{keyword}%", f"%{keyword}%"])
        if city:
            clauses.append("e.city = %s")
            params.append(city)
        if category:
            clauses.append("e.category = %s")
            params.append(category)
        if start_date:
            clauses.append("DATE(p.start_time) >= %s")
            params.append(start_date)
        if end_date:
            clauses.append("DATE(p.start_time) <= %s")
            params.append(end_date)
        params.append(max(1, min(int(limit), 20)))

        sql = f"""
            SELECT e.id AS event_id, e.name AS event_name, e.category,
                   e.artist_team, e.city, e.venue AS event_venue,
                   e.description, e.status AS event_status,
                   p.id AS performance_id, p.start_time, p.end_time,
                   p.venue AS performance_venue, p.status AS performance_status,
                   tt.id AS ticket_type_id, tt.name AS ticket_type_name,
                   tt.price, tt.remaining_stock, tt.status AS ticket_status
            FROM events e
            JOIN performances p ON p.event_id = e.id
            LEFT JOIN ticket_types tt ON tt.performance_id = p.id
            WHERE {' AND '.join(clauses)}
            ORDER BY p.start_time, tt.price
            LIMIT %s
        """
        connection = None
        try:
            connection = self._connect()
            cursor = connection.cursor(dictionary=True)
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            cursor.close()
            events: dict[str, dict] = {}
            for raw in rows:
                row = self._plain(raw)
                event = events.setdefault(
                    row["event_id"],
                    {
                        "id": row["event_id"],
                        "name": row["event_name"],
                        "category": row["category"],
                        "artist_team": row["artist_team"],
                        "city": row["city"],
                        "venue": row["event_venue"],
                        "description": row["description"],
                        "status": row["event_status"],
                        "performances": [],
                    },
                )
                performance = next(
                    (
                        item
                        for item in event["performances"]
                        if item["id"] == row["performance_id"]
                    ),
                    None,
                )
                if performance is None:
                    performance = {
                        "id": row["performance_id"],
                        "start_time": row["start_time"],
                        "end_time": row["end_time"],
                        "venue": row["performance_venue"],
                        "status": row["performance_status"],
                        "tickets": [],
                    }
                    event["performances"].append(performance)
                if row["ticket_type_id"]:
                    performance["tickets"].append(
                        {
                            "id": row["ticket_type_id"],
                            "name": row["ticket_type_name"],
                            "price": row["price"],
                            "remaining_stock": row["remaining_stock"],
                            "status": row["ticket_status"],
                        }
                    )
            data = list(events.values())
            return result(
                "success" if data else "no_data",
                data=data,
                message="" if data else "没有找到符合条件的活动。",
                trace_id=trace_id,
            )
        except mysql.connector.Error as exc:
            logger.exception("search_events failed")
            return result("error", message=str(exc), error_code="DB_ERROR", trace_id=trace_id)
        finally:
            if connection and connection.is_connected():
                connection.close()

    def query_weather(self, city: str, weather_date: str) -> dict:
        trace_id = f"db-{uuid4().hex[:8]}"
        connection = None
        try:
            connection = self._connect()
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT city, fx_date, text_day, text_night, temp_min, temp_max,
                       precip, humidity, wind_dir_day, wind_scale_day, update_time
                FROM weather_data
                WHERE city = %s AND fx_date = %s
                LIMIT 1
                """,
                (city, weather_date),
            )
            row = cursor.fetchone()
            cursor.close()
            if not row:
                return result(
                    "no_data",
                    message=f"暂无 {city} {weather_date} 的天气数据。",
                    trace_id=trace_id,
                )
            return result("success", data=self._plain(row), trace_id=trace_id)
        except mysql.connector.Error as exc:
            logger.exception("query_weather failed")
            return result("error", message=str(exc), error_code="DB_ERROR", trace_id=trace_id)
        finally:
            if connection and connection.is_connected():
                connection.close()

    def create_order(
        self,
        user_id: str,
        performance_id: str,
        ticket_type_id: str,
        quantity: int,
        idempotency_key: str,
        request_id: str,
        confirmation_token: str,
        draft_id: str,
        draft_version: int,
    ) -> dict:
        trace_id = f"order-{uuid4().hex[:8]}"
        if not verify_confirmation_token(
            confirmation_token,
            self.config.app_secret,
            "create_order",
            user_id,
            draft_id,
            draft_version,
        ):
            return result(
                "error",
                message="确认信息无效或已过期，请重新确认订单。",
                error_code="INVALID_CONFIRMATION",
                trace_id=trace_id,
            )

        connection = None
        try:
            connection = self._connect()
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                "SELECT * FROM orders WHERE idempotency_key = %s LIMIT 1",
                (idempotency_key,),
            )
            existing = cursor.fetchone()
            if existing:
                cursor.close()
                same_request = all(
                    [
                        existing["buyer_id"] == user_id,
                        existing["performance_id"] == performance_id,
                        existing["ticket_type_id"] == ticket_type_id,
                        existing["quantity"] == quantity,
                    ]
                )
                if not same_request:
                    return result(
                        "conflict",
                        message="幂等键与已有订单参数不一致。",
                        error_code="IDEMPOTENCY_CONFLICT",
                        trace_id=trace_id,
                    )
                return result(
                    "success",
                    data=self._plain(existing),
                    message="该请求已处理，返回原订单。",
                    trace_id=trace_id,
                )

            cursor.execute(
                """
                SELECT tt.id AS ticket_type_id, tt.price, tt.remaining_stock,
                       tt.status AS ticket_status, p.start_time,
                       e.name AS event_name
                FROM ticket_types tt
                JOIN performances p ON p.id = tt.performance_id
                JOIN events e ON e.id = p.event_id
                WHERE tt.id = %s AND p.id = %s
                FOR UPDATE
                """,
                (ticket_type_id, performance_id),
            )
            ticket = cursor.fetchone()
            if not ticket:
                connection.rollback()
                return result(
                    "error",
                    message="票档不存在。",
                    error_code="TICKET_TYPE_NOT_FOUND",
                    trace_id=trace_id,
                )
            if ticket["ticket_status"] != "ACTIVE":
                connection.rollback()
                return result(
                    "error",
                    message="该票档当前不可购买。",
                    error_code="TICKET_TYPE_NOT_FOUND",
                    trace_id=trace_id,
                )
            if ticket["start_time"] <= datetime.now():
                connection.rollback()
                return result(
                    "error",
                    message="演出已经开始，无法继续下单。",
                    error_code="EVENT_ENDED",
                    trace_id=trace_id,
                )
            if quantity < 1 or ticket["remaining_stock"] < quantity:
                connection.rollback()
                return result(
                    "conflict",
                    data={"remaining_stock": ticket["remaining_stock"]},
                    message=f"余票不足，当前仅剩 {ticket['remaining_stock']} 张。",
                    error_code="INSUFFICIENT_STOCK",
                    trace_id=trace_id,
                )

            order_id = f"EF{datetime.now():%Y%m%d%H%M%S}{uuid4().hex[:6].upper()}"
            unit_price = Decimal(ticket["price"])
            total_amount = unit_price * quantity
            cursor.execute(
                """
                INSERT INTO orders (
                    id, buyer_id, performance_id, ticket_type_id, quantity,
                    unit_price, total_amount, status, idempotency_key,
                    request_id, draft_id, draft_version
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'CREATED', %s, %s, %s, %s)
                """,
                (
                    order_id, user_id, performance_id, ticket_type_id, quantity,
                    unit_price, total_amount, idempotency_key, request_id,
                    draft_id, draft_version,
                ),
            )
            cursor.execute(
                "UPDATE ticket_types SET remaining_stock = remaining_stock - %s WHERE id = %s",
                (quantity, ticket_type_id),
            )
            connection.commit()
            cursor.execute("SELECT * FROM orders WHERE id = %s", (order_id,))
            order = cursor.fetchone()
            cursor.close()
            return result(
                "success",
                data=self._plain(order),
                message=f"{ticket['event_name']} 下单成功。",
                trace_id=trace_id,
            )
        except mysql.connector.IntegrityError:
            if connection:
                connection.rollback()
            return result(
                "conflict",
                message="相同订单请求已存在，请按幂等键查询原订单。",
                error_code="IDEMPOTENCY_CONFLICT",
                trace_id=trace_id,
            )
        except mysql.connector.Error as exc:
            if connection:
                connection.rollback()
            logger.exception("create_order failed")
            return result("error", message=str(exc), error_code="DB_ERROR", trace_id=trace_id)
        finally:
            if connection and connection.is_connected():
                connection.close()

    def get_order(self, user_id: str, order_id: str) -> dict:
        trace_id = f"order-{uuid4().hex[:8]}"
        connection = None
        try:
            connection = self._connect()
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT o.*, e.name AS event_name, p.start_time,
                       tt.name AS ticket_type_name
                FROM orders o
                JOIN performances p ON p.id = o.performance_id
                JOIN events e ON e.id = p.event_id
                JOIN ticket_types tt ON tt.id = o.ticket_type_id
                WHERE o.id = %s AND o.buyer_id = %s
                LIMIT 1
                """,
                (order_id, user_id),
            )
            row = cursor.fetchone()
            cursor.close()
            if not row:
                return result(
                    "no_data",
                    message="订单不存在或无权查看。",
                    error_code="ORDER_NOT_FOUND",
                    trace_id=trace_id,
                )
            return result("success", data=self._plain(row), trace_id=trace_id)
        except mysql.connector.Error as exc:
            logger.exception("get_order failed")
            return result("error", message=str(exc), error_code="DB_ERROR", trace_id=trace_id)
        finally:
            if connection and connection.is_connected():
                connection.close()

    def cancel_order(
        self,
        user_id: str,
        order_id: str,
        confirmation_token: str,
        request_id: str,
    ) -> dict:
        trace_id = f"order-{uuid4().hex[:8]}"
        if not verify_confirmation_token(
            confirmation_token,
            self.config.app_secret,
            "cancel_order",
            user_id,
            order_id,
            1,
        ):
            return result(
                "error",
                message="取消确认无效或已过期，请重新确认。",
                error_code="INVALID_CONFIRMATION",
                trace_id=trace_id,
            )

        connection = None
        try:
            connection = self._connect()
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT o.*, p.start_time
                FROM orders o
                JOIN performances p ON p.id = o.performance_id
                WHERE o.id = %s AND o.buyer_id = %s
                FOR UPDATE
                """,
                (order_id, user_id),
            )
            order = cursor.fetchone()
            if not order:
                connection.rollback()
                return result(
                    "no_data",
                    message="订单不存在或无权取消。",
                    error_code="ORDER_NOT_FOUND",
                    trace_id=trace_id,
                )
            if order["status"] == "CANCELLED":
                connection.rollback()
                return result(
                    "success",
                    data=self._plain(order),
                    message="订单已经取消，无需重复操作。",
                    trace_id=trace_id,
                )
            if order["status"] != "CREATED":
                connection.rollback()
                return result(
                    "error",
                    message="当前订单状态不允许取消。",
                    error_code="ORDER_NOT_CANCELLABLE",
                    trace_id=trace_id,
                )
            if order["start_time"] <= datetime.now():
                connection.rollback()
                return result(
                    "error",
                    message="演出已经开始，无法取消订单。",
                    error_code="ORDER_NOT_CANCELLABLE",
                    trace_id=trace_id,
                )
            cursor.execute(
                """
                UPDATE orders
                SET status = 'CANCELLED', cancelled_at = NOW(), updated_at = NOW()
                WHERE id = %s AND buyer_id = %s
                """,
                (order_id, user_id),
            )
            cursor.execute(
                """
                UPDATE ticket_types
                SET remaining_stock = remaining_stock + %s
                WHERE id = %s
                """,
                (order["quantity"], order["ticket_type_id"]),
            )
            connection.commit()
            cursor.close()
            return result(
                "success",
                data={"order_id": order_id, "status": "CANCELLED"},
                message="订单已取消，库存已恢复。",
                trace_id=trace_id,
            )
        except mysql.connector.Error as exc:
            if connection:
                connection.rollback()
            logger.exception("cancel_order failed")
            return result("error", message=str(exc), error_code="DB_ERROR", trace_id=trace_id)
        finally:
            if connection and connection.is_connected():
                connection.close()
