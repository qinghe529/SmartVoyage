# EventFlow

EventFlow 是在 SmartVoyage 多 Agent 教程项目基础上改造的“大型活动智能票务与观演服务平台”。

## 业务闭环

活动发现 → 余票查询 → 场馆天气 → 选票预订 → 订单查询/取消。

主要用户是演唱会、音乐节和体育赛事的观演用户。平台运营数据在本期通过 SQL 或导入脚本维护，不建设完整运营后台。

## 当前进度

- 第 1 步：已确定大型活动智能票务业务场景。
- 第 2 步：已确定目标用户、MVP 范围和最小技术方案。
- 第 3 步：已完成整体架构设计。
- 第 4 步：已完成 20 条业务场景与架构走查，并补齐订单草稿、确认门禁、归属校验、事务、幂等和部分成功处理。
- 第 5 步：已完成白底 v2.0 成品架构图。
- 第 6 步：已完成数据模型、接口契约、Agent/MCP 职责、订单事务、异常处理和测试方案。
- 第 7 步：已完成可运行的 EventFlow MVP，包括 MySQL、3 个 MCP、3 个 A2A Agent、Streamlit 和订单事务测试。

## 设计文档

- [目标用户与技术方案](docs/event-ticketing/01-users-and-tech-plan.md)
- [系统架构说明](docs/event-ticketing/02-architecture.md)
- [20 条场景与架构走查](docs/event-ticketing/03-scenario-walkthrough.md)
- [详细技术方案](docs/event-ticketing/04-technical-design.md)
- [代码阅读地图](docs/event-ticketing/05-code-map.md)
- [架构图 PNG](docs/event-ticketing/architecture.png)
- [架构图 SVG 源文件](docs/event-ticketing/architecture.svg)

![EventFlow 架构图](docs/event-ticketing/architecture.png)

## 架构原则

- 沿用现有 Streamlit、A2A、MCP 和 MySQL。
- 保留三个业务 Agent：票务查询、天气查询和票务订单。
- 主控只负责意图识别、路由、追问和结果汇总。
- 查询可以自动执行；下单和取消必须二次确认。
- 下单、取消通过数据库事务、订单归属校验和幂等键保证一致性。
- 不引入 RAG、审批系统、费用审核、消息队列或微服务。

`docs` 根目录下关于企业差旅的早期草稿已经作废，仅保留作历史记录；当前方案以 `docs/event-ticketing` 为准。

## 本地运行

推荐使用 Python 3.10，MySQL 需要保持启动。下面的命令从仓库 `SmartVoyage/` 的上一级目录执行；首次克隆时先进入仓库完成安装与配置：

```powershell
git clone https://github.com/qinghe529/SmartVoyage.git
cd SmartVoyage
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
cd ..

python -m SmartVoyage.scripts.init_db
powershell -ExecutionPolicy Bypass -File .\SmartVoyage\scripts\start-local.ps1
```

打开 `http://127.0.0.1:8501`。停止所有 EventFlow 进程：

```powershell
powershell -ExecutionPolicy Bypass -File .\SmartVoyage\scripts\stop-local.ps1
```

运行自动化测试：

```powershell
python -m unittest discover -s .\SmartVoyage\test -p "test_eventflow*.py" -v
```

如果 `python` 不在 PATH，可向启动脚本显式传入：

```powershell
powershell -ExecutionPolicy Bypass -File .\SmartVoyage\scripts\start-local.ps1 -Python C:\path\to\python.exe
```

## 本地配置与安全

按 `.env.example` 填写本机的模型、数据库与天气服务配置。`.env` 已被 `.gitignore` 忽略，不要提交模型密钥、数据库口令、票据或员工信息。需要自检时，可将 `WEATHER_API_KEY` 作为环境变量提供给 `test/weather_api_test.py`，脚本不会内置真实 Key。

> 安全提醒：如果旧版本配置或命令记录曾包含真实 API Key，请立即在服务商控制台撤销并重新生成。
