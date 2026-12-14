#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""天气接口的手动连通性测试。

运行前设置：
  WEATHER_API_KEY      和风天气 API Key
  WEATHER_API_BASE_URL 可选，默认使用公共开发域名
"""

import gzip
import json
import os

import requests


API_KEY = os.getenv("WEATHER_API_KEY", "")
BASE_URL = os.getenv(
    "WEATHER_API_BASE_URL", "https://devapi.qweather.com/v7/weather/30d"
)


def main():
    if not API_KEY:
        raise SystemExit("请先设置 WEATHER_API_KEY。")

    response = requests.get(
        BASE_URL,
        params={"location": "101010100"},  # 北京
        headers={
            "X-QW-Api-Key": API_KEY,
            "Accept-Encoding": "gzip",
        },
        timeout=10,
    )
    response.raise_for_status()
    parsed_data = json.loads(gzip.decompress(response.content) if response.content[:2] == b"\x1f\x8b" else response.text)
    print(json.dumps(parsed_data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
