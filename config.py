#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
文件名: config.py
作者: ZZS
项目: LlmProject
创建日期: 2026/1/17
描述: 
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# 项目根目录
project_root = str(Path(__file__).resolve().parent)
load_dotenv(Path(project_root) / ".env")

# 运行环境：dev / test / pre_prod / prod
env = os.getenv("APP_ENV", "dev")



#定义配置文件
class Config:

    def __init__(self):
        # 大模型配置。密钥只能通过环境变量注入，不要提交到仓库。
        self.base_url = os.getenv("LLM_BASE_URL", "https://api.siliconflow.cn/v1")
        self.api_key = os.getenv("LLM_API_KEY", "")
        self.model_name = os.getenv("LLM_MODEL", "Qwen/Qwen2.5-72B-Instruct")

        # 数据库配置
        self.host = os.getenv("DB_HOST", "localhost")
        self.port = int(os.getenv("DB_PORT", "3306"))
        self.user = os.getenv("DB_USER", "root")
        self.password = os.getenv("DB_PASSWORD", "")
        self.database = os.getenv("DB_NAME", "travel_rag")

        # 日志配置
        configured_log_file = os.getenv("LOG_FILE", "logs/app.log")
        self.log_file = (
            configured_log_file
            if os.path.isabs(configured_log_file)
            else os.path.join(project_root, configured_log_file)
        )

        # 票务查询的12306接口地址
        self.url_123 = os.getenv("TICKET_API_URL", "")

        self.intent = {
            "event": "TicketQueryAssistant",
            "ticket": "TicketQueryAssistant",
            "weather": "WeatherQueryAssistant",
            "order": "TicketOrderAssistant",
            "order_status": "TicketOrderAssistant",
            "cancel_order": "TicketOrderAssistant",
        }

        self.temperature = float(os.getenv("LLM_TEMPERATURE", "0.1"))
        self.app_secret = os.getenv("APP_SECRET", "dev-only-change-me")
        self.confirmation_ttl_seconds = int(
            os.getenv("CONFIRMATION_TTL_SECONDS", "300")
        )
        self.agent_urls = {
            "TicketQueryAssistant": os.getenv(
                "TICKET_AGENT_URL", "http://localhost:5006"
            ),
            "WeatherQueryAssistant": os.getenv(
                "WEATHER_AGENT_URL", "http://localhost:5005"
            ),
            "TicketOrderAssistant": os.getenv(
                "ORDER_AGENT_URL", "http://localhost:5007"
            ),
        }


    def get_mysql_config(self, env):
        """
        通过不同的环境获取不同的数据库配置
        :return:
        """
        return self.host, self.user, self.password, self.database


if __name__ == '__main__':
    print(Config().log_file)
    print(Config().get_mysql_config(env))
    # ('localhost', 'root', 'root', 'travel_rag')
    # ('localhost', 'root2', 'root2', 'travel_rag')
