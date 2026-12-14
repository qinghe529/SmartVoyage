# EventFlow 详细技术方案

> 版本：v1.0（第 6 步评审稿）
>
> 输入依据：[成品架构图](./architecture.png)、[架构说明](./02-architecture.md)、[20 条场景走查](./03-scenario-walkthrough.md)
>
> 本文只定义实现方案，不包含代码。经评审确认后才进入第 7 步编码。

## 1. 方案目标

在现有 SmartVoyage 项目结构上完成 EventFlow MVP，满足以下闭环：

```text
活动/余票/天气查询
  -> 多轮补全订单信息
  -> 用户确认
  -> 事务创建订单并扣减库存
  -> 查询订单
  -> 确认后取消订单并恢复库存
```

实现原则：

1. 保留现有 Streamlit、LangChain、A2A、MCP 和 MySQL。
2. 不增加新的业务 Agent、消息队列、向量数据库或运营后台。
3. LLM 只负责理解、改写和总结；交易结果必须来自 MCP 和 MySQL。
4. 查询操作允许自动执行；创建订单和取消订单必须确认。
5. 使用数据库事务、行锁和幂等键解决重复下单与超卖。
6. 所有外部结果使用统一 JSON 契约，避免 Agent 解析自由文本。

## 2. 关键技术决策

| 决策 | 方案 | 原因 |
| --- | --- | --- |
| 页面 | 继续使用 Streamlit | 原项目已经使用，改造成本最低 |
| 对话状态 | `st.session_state` + `OrderDraft` | 支持“刚才那个”“第一场”等多轮指代 |
| 意图识别 | LLM 输出严格 JSON | 保持现有 Prompt 路线，便于组合意图 |
| Agent 协议 | A2A 传输 JSON 文本 | 兼容现有 `python-a2a` 用法 |
| 工具协议 | FastMCP 参数化工具 | 禁止模型生成任意 SQL |
| 业务数据库 | MySQL InnoDB | 使用事务和行锁处理订单与库存 |
| 用户身份 | MVP 使用演示用户选择器 | 支持订单归属校验，不引入完整登录系统 |
| 支付 | 模拟成功 | 不伪造真实支付能力 |
| 天气 | 本地 `weather_data` 优先 | 降低外部接口对演示稳定性的影响 |
| 可观测性 | 结构化日志 + `trace_id` | 串联会话、意图、Agent 和 MCP 调用 |

## 3. 运行拓扑

| 进程 | 默认端口 | 作用 |
| --- | --- | --- |
| Streamlit | 8501 | 用户对话、订单摘要、确认和结果展示 |
| Weather Query Agent | 5005 | 天气 A2A Agent |
| Ticket Query Agent | 5006 | 活动与票务 A2A Agent |
| Ticket Order Agent | 5007 | 订单 A2A Agent |
| Ticket MCP | 8001 | 活动、场次和票档查询工具 |
| Weather MCP | 8002 | 天气查询工具 |
| Order MCP | 8003 | 下单、查单和取消工具 |
| MySQL | 3306 | 全部业务数据 |

启动顺序：

```text
MySQL
  -> MCP Servers
  -> A2A Agents
  -> Streamlit
```

第 7 步应提供 `scripts/start-local.ps1` 和 `scripts/stop-local.ps1`，统一管理进程。

## 4. 最小改造目录

继续使用原目录，不做大规模重构：

```text
SmartVoyage/
├── app.py                       # Streamlit 页面与会话状态
├── main.py                      # 主控编排与命令行演示
├── main_prompts.py              # 意图、追问和总结 Prompt
├── config.py                    # 环境变量和 Intent 映射
├── contracts.py                 # 新增：JSON 契约与数据类
├── conversation_state.py        # 新增：OrderDraft 合并与确认状态
├── trace_context.py             # 新增：trace_id 与结构化日志
├── a2a_server/
│   ├── ticket_server.py         # 改造为 TicketQueryAgent
│   ├── weather_server.py        # 小幅适配统一契约
│   └── order_server.py          # 改造为 Order Agent
├── mcp_server/
│   ├── mcp_ticket_server.py     # 参数化活动/票务查询
│   ├── mcp_weather_server.py    # 参数化天气查询
│   └── mcp_order_server.py      # 事务下单、查单、取消
├── query_data/
│   ├── ticket_service.py        # 新增：活动/票档查询服务
│   └── order_service.py         # 新增：订单事务服务
├── sql/
│   ├── eventflow_schema.sql     # 新增：EventFlow 表结构
│   └── eventflow_seed.sql       # 新增：演示数据
├── scripts/                     # 新增：本地启停与数据库初始化
└── test/                        # 契约、事务、编排和端到端测试
```

现有 `train_tickets`、`flight_tickets` 可以保留为历史示例，但 EventFlow 主流程不引用。

## 5. 统一接口契约

### 5.1 意图识别结果

```json
{
  "intents": ["event", "weather"],
  "queries": {
    "event": "2026年11月20日上海周杰伦演唱会余票",
    "weather": "上海2026年11月20日天气"
  },
  "follow_up_message": "",
  "confidence": 0.93
}
```

支持的意图：

- `event`：发现活动或活动详情。
- `ticket`：查询场次、票档、价格和余票。
- `weather`：查询演出城市和日期天气。
- `order`：创建订单。
- `order_status`：查询订单。
- `cancel_order`：取消订单。
- `help`：介绍系统能力。
- `out_of_scope`：超出业务范围。

约束：

- `intents` 只允许上述枚举。
- `queries` 的键必须属于 `intents`。
- `follow_up_message` 非空时，不允许执行写操作。
- JSON 解析失败最多重试一次；仍失败则显示安全提示，不路由 Agent。

### 5.2 Agent 请求与响应

A2A 的消息文本中传输 JSON 字符串：

```json
{
  "request_id": "req-...",
  "trace_id": "trace-...",
  "user_id": "USER-001",
  "session_id": "session-...",
  "action": "search | create_order | get_order | cancel_order",
  "query": "用户改写后的问题",
  "params": {},
  "confirmation_token": null
}
```

Agent 返回：

```json
{
  "status": "success | no_data | input_required | error",
  "data": [],
  "message": "可供用户阅读的说明",
  "trace_id": "trace-...",
  "meta": {
    "agent": "TicketQueryAgent",
    "elapsed_ms": 138
  }
}
```

规则：

- Agent 不返回 Markdown 表格作为机器数据。
- `data` 必须是结构化对象或数组。
- `input_required` 必须提供缺失字段列表。
- 错误信息不得包含数据库连接串、密码或完整 SQL。

### 5.3 MCP 工具结果

所有 MCP 工具统一返回：

```json
{
  "status": "success | no_data | input_required | conflict | error",
  "data": {},
  "message": "",
  "error_code": null,
  "trace_id": "trace-..."
}
```

建议错误码：

- `INVALID_ARGUMENT`
- `EVENT_NOT_FOUND`
- `TICKET_TYPE_NOT_FOUND`
- `INSUFFICIENT_STOCK`
- `ORDER_NOT_FOUND`
- `ORDER_FORBIDDEN`
- `ORDER_NOT_CANCELLABLE`
- `IDEMPOTENCY_CONFLICT`
- `DB_ERROR`
- `UPSTREAM_TIMEOUT`

## 6. 会话与订单草稿

`st.session_state` 至少保存：

```text
user_id
session_id
messages
conversation_history
last_candidates
order_draft
pending_action
last_trace_id
```

`OrderDraft`：

```json
{
  "draft_id": "draft-uuid",
  "version": 3,
  "event_id": "EVT-001",
  "event_name": "周杰伦嘉年华巡演",
  "performance_id": "PERF-001",
  "performance_time": "2026-11-20T19:30:00+08:00",
  "ticket_type_id": "TT-002",
  "ticket_type_name": "内场",
  "quantity": 2,
  "unit_price": 1280.0,
  "total_amount": 2560.0,
  "buyer_id": "USER-001",
  "status": "DRAFT | WAITING_CONFIRMATION | SUBMITTED | COMPLETED"
}
```

合并规则：

1. 新查询产生新的活动候选时，清空与旧活动绑定的场次和票档。
2. 用户确认场次后，保留活动 ID，更新场次 ID。
3. 用户确认票档和数量后，重新计算总金额。
4. 任何字段变化都将 `version + 1`，并使旧确认失效。
5. 用户说出“重新订”“换一个”时创建新的 `draft_id`。

## 7. 确认门禁与执行令牌

下单和取消都属于写操作，主控必须确认：

- 当前存在 `pending_action`。
- 用户最后一条输入是明确确认，而不是模糊的“嗯”“可能吧”。
- 订单摘要展示后，草稿版本没有变化。
- 当前用户与订单草稿的 `buyer_id` 一致。

确认后，主控生成短期执行上下文：

```json
{
  "operation": "create_order",
  "user_id": "USER-001",
  "draft_id": "draft-uuid",
  "draft_version": 3,
  "expires_at": "2026-11-20T10:05:00+08:00",
  "confirmation_token": "HMAC-SHA256..."
}
```

`confirmation_token` 使用 `APP_SECRET` HMAC 签名。Order MCP 在写操作前验证签名、操作人、草稿版本和过期时间。这样即使模型错误地调用写工具，也不能绕过主控确认门禁。

MVP 中令牌有效期建议为 5 分钟，一次性使用不由令牌本身保证；订单幂等键继续负责重复点击去重。

## 8. 幂等键设计

幂等键必须由服务端生成，不能由模型自由填写。

```text
idempotency_key =
  SHA256(user_id + session_id + draft_id + draft_version + operation)
```

规则：

- 同一订单草稿版本重复点击“确认下单”，生成相同幂等键。
- 用户修改草稿后 `version` 增加，生成新的幂等键。
- `orders.idempotency_key` 加唯一索引。
- 捕获唯一键冲突后，查询并返回第一次创建的订单。
- 取消订单也生成包含 `operation=cancel_order` 的独立幂等键。

## 9. 数据模型

所有表使用 InnoDB、`utf8mb4`。金额使用 `DECIMAL(10,2)`，时间使用 `DATETIME`。

### 9.1 `users`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | VARCHAR(32) PK | 用户 ID |
| `display_name` | VARCHAR(80) | 演示名称 |
| `created_at` | DATETIME | 创建时间 |

MVP 预置 2～3 个演示用户，页面侧边栏选择当前用户。该方案只用于演示订单隔离，不宣称是生产级认证。

### 9.2 `events`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | VARCHAR(32) PK | 活动 ID |
| `name` | VARCHAR(160) | 活动名称 |
| `category` | VARCHAR(32) | concert / festival / sports |
| `artist_team` | VARCHAR(120) | 艺人或队伍 |
| `city` | VARCHAR(50) | 城市 |
| `venue` | VARCHAR(120) | 场馆 |
| `description` | TEXT | 简介 |
| `status` | VARCHAR(20) | ON_SALE / SOLD_OUT / ENDED |

索引：`(city, status)`、`(category, status)`、`name`。

### 9.3 `performances`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | VARCHAR(32) PK | 场次 ID |
| `event_id` | VARCHAR(32) FK | 活动 ID |
| `start_time` | DATETIME | 开始时间 |
| `end_time` | DATETIME | 结束时间 |
| `venue` | VARCHAR(120) | 场次场馆 |
| `status` | VARCHAR(20) | SCHEDULED / CANCELLED |

索引：`(event_id, start_time)`。

### 9.4 `ticket_types`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | VARCHAR(32) PK | 票档 ID |
| `performance_id` | VARCHAR(32) FK | 场次 ID |
| `name` | VARCHAR(50) | 内场 / 看台 / VIP |
| `price` | DECIMAL(10,2) | 单价 |
| `total_stock` | INT | 总库存 |
| `remaining_stock` | INT | 剩余库存 |
| `status` | VARCHAR(20) | ACTIVE / INACTIVE |

约束：

- `remaining_stock >= 0`。
- `remaining_stock <= total_stock`。
- 索引：`(performance_id, name)`。

### 9.5 `orders`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | VARCHAR(32) PK | 订单号 |
| `buyer_id` | VARCHAR(32) FK | 下单用户 |
| `performance_id` | VARCHAR(32) FK | 场次 |
| `ticket_type_id` | VARCHAR(32) FK | 票档 |
| `quantity` | INT | 数量 |
| `unit_price` | DECIMAL(10,2) | 下单时单价快照 |
| `total_amount` | DECIMAL(10,2) | 总金额快照 |
| `status` | VARCHAR(20) | CREATED / CANCELLED / COMPLETED |
| `idempotency_key` | VARCHAR(128) UNIQUE | 幂等键 |
| `request_id` | VARCHAR(64) | 链路请求 ID |
| `created_at` | DATETIME | 创建时间 |
| `updated_at` | DATETIME | 更新时间 |
| `cancelled_at` | DATETIME NULL | 取消时间 |

索引：`(buyer_id, created_at)`、`(performance_id, status)`。

### 9.6 `weather_data`

沿用现有表，查询按 `(city, fx_date)` 唯一键读取。页面应展示 `update_time`，提示数据时效。

## 10. MCP 工具契约

### 10.1 Ticket MCP

```text
search_events(
  keyword?,
  city?,
  category?,
  start_date?,
  end_date?,
  limit=10
)
```

```text
search_tickets(
  event_id?,
  performance_id?,
  event_name?,
  ticket_type?
)
```

返回活动、场次、票档、单价和剩余库存。所有参数用于 SQL 预编译占位，不接受 SQL 字符串。

### 10.2 Weather MCP

```text
query_weather(city: string, date: date)
```

返回天气、温度范围、降水、湿度和 `update_time`。没有数据时返回 `no_data`。

### 10.3 Order MCP

```text
create_order(
  user_id,
  performance_id,
  ticket_type_id,
  quantity,
  idempotency_key,
  request_id,
  confirmation_token
)
```

```text
get_order(user_id, order_id)
```

```text
cancel_order(
  user_id,
  order_id,
  idempotency_key,
  request_id,
  confirmation_token
)
```

`create_order` 的单价和总金额必须从数据库读取并计算，模型不得提交价格。

## 11. 订单事务

### 11.1 创建订单

```text
验证参数与 confirmation_token
  -> 开启事务
  -> 查询订单幂等键；若存在，直接返回原订单
  -> SELECT ticket_types ... FOR UPDATE
  -> 校验票档状态和 remaining_stock >= quantity
  -> 查询场次，校验活动未结束
  -> 使用数据库单价计算总金额
  -> INSERT order
  -> UPDATE remaining_stock = remaining_stock - quantity
  -> COMMIT
```

异常处理：

- 库存不足：回滚，返回 `INSUFFICIENT_STOCK`。
- 唯一键冲突：回滚，再按幂等键查询原订单返回。
- 数据库异常：回滚，返回 `DB_ERROR`，页面不得显示下单成功。
- 重复请求且参数一致：返回原订单。
- 幂等键相同但关键参数不同：返回 `IDEMPOTENCY_CONFLICT`。

### 11.2 查询订单

查询条件必须包含 `buyer_id` 和 `order_id`：

```text
SELECT ... FROM orders
WHERE id = ? AND buyer_id = ?
```

找不到时统一返回“订单不存在或无权查看”，避免泄露他人订单是否存在。

### 11.3 取消订单

```text
验证 confirmation_token
  -> 开启事务
  -> 按 user_id + order_id 锁定订单
  -> 校验订单归属
  -> 若已取消，幂等返回取消结果，不再恢复库存
  -> 校验 performance.start_time > NOW()
  -> 锁定对应 ticket_types
  -> UPDATE orders SET status='CANCELLED'
  -> UPDATE remaining_stock = remaining_stock + quantity
  -> COMMIT
```

订单状态机：

```text
CREATED -> CANCELLED
CREATED -> COMPLETED   # MVP 可暂不实现自动完成
```

`CANCELLED` 和 `COMPLETED` 都是终态，不允许再次取消。

## 12. 主控编排

主控处理顺序：

```text
1. 生成/读取 trace_id
2. 将当前用户、session_id、最近 6 轮历史和 OrderDraft 传入意图 Prompt
3. 解析并校验 Intent JSON
4. 如果 follow_up_message 非空，只返回追问
5. 更新候选结果和 OrderDraft
6. 如果包含写意图，检查 order_draft 是否完整
7. 不完整则追问；完整则展示摘要，不立即写库
8. 如果是明确的确认消息，生成 confirmation_token 并调用对应 Agent
9. 对组合只读意图分别调用 Agent，按部分成功规则合并
10. 记录结果与追溯信息，返回页面
```

组合意图执行策略：

- `event + ticket`：可合并为一次 Ticket Agent 请求。
- `ticket + weather`：分别调用 Ticket 和 Weather Agent。
- 一个只读 Agent 失败时保留另一个成功结果。
- 只有写订单失败时，整体交易结果判定为失败。

## 13. Prompt 设计

### 13.1 意图 Prompt 输入

- 当前日期与 Asia/Shanghai 时区。
- 最近 6 轮用户与助手对话。
- 当前 `OrderDraft` 的脱敏结构。
- 支持意图枚举和业务边界。
- 严格 JSON Schema。

### 13.2 意图 Prompt 输出约束

- 不输出 Markdown。
- 不生成 SQL。
- 不猜测不存在的活动、票档或价格。
- 用户指代不清时返回追问。
- 订购请求只生成 `order` 意图，不能由模型直接确认。
- 取消请求只生成 `cancel_order` 意图，不能由模型伪造订单号。

### 13.3 结果总结 Prompt

输入结构化工具结果和缺失状态，输出：

- 活动/票档列表。
- 明确的余票和价格。
- 天气缺失说明。
- 下一步可执行操作。
- 不改变数据库返回的数字。

## 14. Agent 实现差异

### 14.1 TicketQueryAgent

- 从现有 `ticket_server.py` 改造。
- 移除“模型生成 SQL 字符串”的主路径。
- 使用 `search_events` 和 `search_tickets` MCP 工具。
- 对活动名称歧义返回候选并要求选择。

### 14.2 WeatherQueryAgent

- 保留现有结构。
- 工具调用参数改为 `city + date`。
- 无数据时返回 `no_data`，不生成猜测天气。

### 14.3 TicketOrderAgent

- 从 `order_server.py` 改造。
- 不再先调用票务 Agent 后由 LLM 拼下单参数。
- 直接接收主控生成的结构化 OrderDraft。
- 只设置查单、下单、取消三类 action。
- 所有写操作都必须携带 `confirmation_token`。
- 订单结果以 MCP 返回值作为唯一事实来源。

## 15. 部分成功与异常

| 情况 | 页面行为 | 是否允许写库 |
| --- | --- | --- |
| 意图 JSON 解析失败 | 提示重试或换一种说法 | 否 |
| 活动名称有多个结果 | 展示候选并追问 | 否 |
| 票档/数量缺失 | 展示已经补全的信息并追问 | 否 |
| 余票不足 | 说明当前剩余库存 | 否 |
| 天气无数据 | 显示“天气暂缺”，保留票务结果 | 查询可以 |
| Weather MCP 超时 | 显示天气查询失败，保留票务结果 | 查询可以 |
| Order MCP 超时且结果未知 | 按幂等键查询订单，提示不要重复提交 | 不再次创建 |
| 数据库异常 | 显示服务异常，回滚事务 | 否 |
| 订单不属于当前用户 | 统一显示不存在或无权查看 | 否 |
| 确认令牌无效/过期 | 重新展示订单摘要并要求确认 | 否 |

Agent 超时建议：

- 只读 Agent：15 秒。
- Order Agent：20 秒。
- MCP 调用：8 秒。
- LLM：20 秒。

## 16. 安全与可观测性

### 16.1 安全

- 配置全部通过环境变量读取。
- `.env` 不进入仓库。
- 不向模型暴露数据库连接信息和任意 SQL 工具。
- `confirmation_token` 使用 HMAC-SHA256。
- 订单查询与取消强制过滤 `buyer_id`。
- 写操作参数由服务端校验，不信任模型给出的金额。
- 日志隐藏完整用户输入中的敏感信息。

### 16.2 日志字段

```json
{
  "timestamp": "2026-11-08T10:00:00+08:00",
  "level": "INFO",
  "trace_id": "trace-...",
  "session_id": "session-...",
  "user_id": "USER-001",
  "intent": ["ticket"],
  "agent": "TicketQueryAgent",
  "tool": "search_tickets",
  "request_id": "req-...",
  "status": "success",
  "elapsed_ms": 182,
  "error_code": null
}
```

不记录完整 API Key、数据库密码、确认令牌原文或大段个人敏感信息。

## 17. 配置项

在现有 `.env.example` 基础上增加：

```text
APP_SECRET=replace-with-random-secret
CONFIRMATION_TTL_SECONDS=300
MCP_TICKET_URL=http://127.0.0.1:8001/mcp
MCP_WEATHER_URL=http://127.0.0.1:8002/mcp
MCP_ORDER_URL=http://127.0.0.1:8003/mcp
TICKET_AGENT_URL=http://localhost:5006
WEATHER_AGENT_URL=http://localhost:5005
ORDER_AGENT_URL=http://localhost:5007
```

`APP_SECRET` 必须替换为随机值，不能使用示例值启动演示。

## 18. 测试方案

### 18.1 单元测试

- 意图 JSON 解析与非法字段拒绝。
- OrderDraft 字段合并与版本递增。
- 确认语句识别。
- 幂等键稳定性和参数变化。
- HMAC 确认令牌验证与过期。
- 订单金额只按数据库单价计算。

### 18.2 数据层集成测试

- 下单成功扣减库存。
- 相同幂等键只创建一个订单。
- 库存为 0 或数量超库存时回滚。
- 并发下单最后一张票只有一个成功。
- 查询/取消他人订单被拒绝。
- 取消恢复库存且重复取消不重复恢复。
- 已开场订单不可取消。

### 18.3 Agent 与端到端测试

- Ticket Agent 返回活动与票档。
- Weather Agent 返回天气和 `no_data`。
- 组合查询部分成功。
- 完整下单确认流程。
- A2A/MCP 超时和异常响应。
- Streamlit 状态从比较候选到订单摘要不丢失。

建议第 7 步优先实现以下自动化测试：

1. `test_order_service.py`：幂等、库存、取消和归属。
2. `test_conversation_state.py`：多轮订单草稿。
3. `test_contracts.py`：意图与工具响应 Schema。
4. `test_eventflow_e2e.py`：查询 → 确认 → 下单 → 取消。

## 19. 验收矩阵

| 验收项 | 通过标准 |
| --- | --- |
| 活动查询 | 能按城市、日期、关键词返回活动 |
| 票档查询 | 返回票档、价格、余票和场次 |
| 天气查询 | 返回天气或明确的 `no_data` |
| 组合意图 | 同时展示余票与天气，支持部分成功 |
| 多轮下单 | “第一场”“两张”等语义能正确补全 |
| 确认门禁 | 未确认时不创建订单 |
| 下单 | 库存减少，订单金额来自数据库 |
| 幂等 | 重复确认只返回同一订单 |
| 并发 | 最后一张票只能被一个请求购买 |
| 查单 | 只能查询当前用户订单 |
| 取消 | 正确恢复库存，不重复恢复 |
| 异常 | 超时、数据库失败不显示虚假成功 |
| 追踪 | 页面可拿到 `trace_id` 用于日志定位 |

## 20. 第 7 步实施顺序

为避免一次性大改后难以排查，第 7 步按以下顺序编码：

1. 新增表结构、种子数据和数据库初始化脚本。
2. 实现 Ticket/Order Service 和事务测试。
3. 改造三个 MCP Server，统一返回契约。
4. 改造三个 A2A Agent 和 Agent Card。
5. 实现 `contracts.py`、`conversation_state.py`、确认令牌和 Trace。
6. 改造主控意图、路由、订单草稿和部分成功汇总。
7. 改造 Streamlit 页面、候选选择和订单确认。
8. 增加启动脚本、端到端测试和 README。
9. 使用 S01～S20 做回归验收并输出演示数据。

## 21. 评审重点

本方案当前采用的默认假设：

- 使用演示用户选择器实现最基本的订单隔离，不做真实登录。
- 支付直接模拟成功，实际只创建已确认订单。
- 取消在演出开始前允许，取消后模拟全额退款。
- 组合只读意图允许部分成功。
- 幂等键和确认令牌都由主控生成，并由 Order MCP 验证。

如果这些假设与预期不同，应在进入第 7 步前单独调整；确认后再开始代码改造。
