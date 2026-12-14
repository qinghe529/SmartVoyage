#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 的轻量数据契约、幂等键和确认令牌。"""

import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any


CHINA_TZ = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(CHINA_TZ).isoformat(timespec="seconds")


def new_trace_id() -> str:
    return f"trace-{secrets.token_hex(8)}"


def json_default(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Unsupported value: {type(value)!r}")


def dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=json_default)


def result(
    status: str,
    data: Any = None,
    message: str = "",
    error_code: str | None = None,
    trace_id: str | None = None,
) -> dict:
    return {
        "status": status,
        "data": data,
        "message": message,
        "error_code": error_code,
        "trace_id": trace_id or new_trace_id(),
    }


def agent_payload(
    request_id: str,
    trace_id: str,
    user_id: str,
    session_id: str,
    action: str,
    query: str = "",
    params: dict | None = None,
    confirmation_token: str | None = None,
) -> str:
    return dumps(
        {
            "request_id": request_id,
            "trace_id": trace_id,
            "user_id": user_id,
            "session_id": session_id,
            "action": action,
            "query": query,
            "params": params or {},
            "confirmation_token": confirmation_token,
        }
    )


def parse_json_text(text: str) -> dict:
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def make_idempotency_key(
    user_id: str,
    session_id: str,
    draft_id: str,
    draft_version: int,
    operation: str,
) -> str:
    raw = f"{user_id}|{session_id}|{draft_id}|{draft_version}|{operation}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _signature(secret: str, encoded_payload: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        encoded_payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def create_confirmation_token(
    secret: str,
    operation: str,
    user_id: str,
    draft_id: str,
    draft_version: int,
    ttl_seconds: int = 300,
) -> str:
    payload = {
        "operation": operation,
        "user_id": user_id,
        "draft_id": draft_id,
        "draft_version": draft_version,
        "expires_at": int(datetime.now(timezone.utc).timestamp()) + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{encoded}.{_signature(secret, encoded)}"


def verify_confirmation_token(
    token: str,
    secret: str,
    operation: str,
    user_id: str,
    draft_id: str,
    draft_version: int,
) -> bool:
    try:
        encoded, supplied_signature = token.split(".", 1)
        expected_signature = _signature(secret, encoded)
        if not hmac.compare_digest(supplied_signature, expected_signature):
            return False

        padding = "=" * (-len(encoded) % 4)
        payload = json.loads(
            base64.urlsafe_b64decode(encoded + padding).decode("utf-8")
        )
        return all(
            [
                payload["operation"] == operation,
                payload["user_id"] == user_id,
                payload["draft_id"] == draft_id,
                int(payload["draft_version"]) == int(draft_version),
                int(payload["expires_at"]) >= int(datetime.now(timezone.utc).timestamp()),
            ]
        )
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return False


def is_affirmative(text: str) -> bool:
    normalized = text.strip().lower()
    return normalized in {
        "确认",
        "确认下单",
        "确认取消",
        "确定",
        "是的",
        "是",
        "对",
        "好的",
        "可以",
        "yes",
        "ok",
    }
