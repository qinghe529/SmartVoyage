#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow 命令行入口，便于不启动 Streamlit 时测试主流程。"""

from SmartVoyage.config import Config
from SmartVoyage.eventflow_engine import EventFlowEngine


def main() -> None:
    engine = EventFlowEngine(Config())
    state = engine.new_state("USER-001")
    print("EventFlow CLI：输入“帮助”查看能力，输入 quit 退出。")
    while True:
        text = input("\n你：").strip()
        if text.lower() in {"quit", "exit"}:
            break
        if not text:
            continue
        reply = engine.handle(text, state)
        state = reply.state
        print(f"\nEventFlow：{reply.content}")
        print(f"[trace_id] {reply.trace_id}")


if __name__ == "__main__":
    main()
