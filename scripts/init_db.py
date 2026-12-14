#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""创建 EventFlow 表并导入演示数据，不删除已有表。"""

from pathlib import Path

import mysql.connector

from SmartVoyage.config import Config


def split_sql(text: str) -> list[str]:
    return [item.strip() for item in text.split(";") if item.strip()]


def main() -> None:
    config = Config()
    root = Path(__file__).resolve().parents[1]
    connection = mysql.connector.connect(
        host=config.host,
        port=config.port,
        user=config.user,
        password=config.password,
        charset="utf8mb4",
        autocommit=True,
    )
    cursor = connection.cursor()
    cursor.execute(
        f"CREATE DATABASE IF NOT EXISTS `{config.database}` "
        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
    )
    cursor.execute(f"USE `{config.database}`")
    for filename in ("eventflow_schema.sql", "eventflow_seed.sql"):
        sql = (root / "sql" / filename).read_text(encoding="utf-8")
        for statement in split_sql(sql):
            cursor.execute(statement)
        print(f"applied {filename}")
    cursor.close()
    connection.close()
    print("EventFlow database initialized")


if __name__ == "__main__":
    main()
