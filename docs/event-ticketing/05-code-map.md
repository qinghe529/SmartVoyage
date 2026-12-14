# EventFlow 代码地图

## 1. 先看哪里

| 你的问题 | 对应文件 |
| --- | --- |
| 页面怎么展示、用户怎么确认订单 | `app.py` |
| 自然语言如何识别意图、如何多轮补全 | `eventflow_engine.py` |
| 主控如何调用 A2A Agent | `eventflow_agent_client.py` |
| 活动、票档、天气和订单如何操作 MySQL | `query_data/eventflow_service.py` |
| 确认令牌和幂等键怎么生成 | `contracts.py` |
| MCP 工具如何包装数据库服务 | `mcp_server/` |
| A2A Agent 如何包装 MCP 工具 | `a2a_server/` |
| 演示表和演示数据 | `sql/eventflow_schema.sql`、`sql/eventflow_seed.sql` |

## 2. 一次查询如何执行

```text
app.py
  -> eventflow_engine.py 识别 event/ticket/weather
  -> eventflow_agent_client.py 发送 A2A Task
  -> a2a_server/*.py 接收任务
  -> mcp_client.py 调用 MCP
  -> mcp_server/*.py 调用 EventFlowService
  -> query_data/eventflow_service.py 查询 MySQL
  -> 原路径逐层返回结构化 JSON
  -> app.py 展示结果
```

## 3. 一次下单如何执行

```text
用户选择票档和数量
  -> EventFlowEngine.prepare_order() 生成 OrderDraft
  -> 页面展示订单摘要，但不写数据库
  -> 用户点击“确认下单”
  -> contracts.py 生成确认令牌和幂等键
  -> TicketOrderAgent
  -> Order MCP
  -> EventFlowService.create_order()
  -> MySQL 事务：锁票档 -> 查余票 -> 建订单 -> 扣库存
```

如果重复点击，幂等键相同，Order MCP 返回原订单，不会重复扣库存。

## 4. 一次取消如何执行

```text
用户提供订单号并说出“取消”
  -> 先查询本人订单，只生成取消预览
  -> 用户再次确认
  -> 生成 cancel_order 确认令牌
  -> Order MCP
  -> MySQL 事务：CREATED -> CANCELLED -> 恢复库存
```

如果订单已经取消，系统不会再次恢复库存。

## 5. 关键测试

| 测试文件 | 验证内容 |
| --- | --- |
| `test/test_eventflow_contracts.py` | 幂等键、确认令牌、确认词 |
| `test/test_eventflow_service.py` | 活动/天气查询、重复下单、订单归属、取消恢复库存 |
| `test/test_eventflow_engine.py` | 意图、订单草稿、订单确认 |
| `scripts/smoke_test.py` | 通过真实 A2A + MCP 跑完整链路 |

## 6. 当前边界

- 用户身份是演示用户选择器，不是真实登录系统。
- 支付是模拟成功。
- 第三方票务供应商未接入。
- 天气优先读取本地 `weather_data`。
- LLM API Key 为空时使用本地规则识别意图；配置 Key 后会优先使用模型。
