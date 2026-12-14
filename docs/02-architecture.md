# VoyageOps 系统架构说明

![VoyageOps 系统架构](./architecture.svg)

架构图源文件：[architecture.svg](./architecture.svg)

## 1. 架构目标

VoyageOps 的架构围绕四个约束设计：

1. 业务可闭环：从申请到报销、审批和归档都在同一套状态与权限体系内。
2. 智能可治理：模型可以理解和规划，但不能绕过规则、权限、审批或幂等控制。
3. 故障可恢复：工具超时、订单结果未知、模型输出异常时，工作流可以从检查点恢复。
4. 证据可追踪：每一次模型判断、工具调用和人工决策都能被审计。

## 2. 分层架构

### 2.1 体验层

- 员工工作台：对话申请、行程详情、票据上传、审批进度。
- 审批中心：待办列表、预算上下文、异常原因和审批操作。
- 财务合规台：风险队列、费用明细、规则命中原因和批量处理。
- 运营配置台：Agent、Prompt、MCP 工具、政策版本和租户配置。

前端不直接调用模型或 MCP 工具。所有操作通过受鉴权的 BFF/API 进入后端。

### 2.2 接入与治理层

- API Gateway/BFF：面向 Web 的聚合接口、SSE 流式响应和请求追踪。
- AuthN/AuthZ：OIDC 登录、JWT 校验、RBAC + ABAC 授权。
- Tenant Isolation：租户上下文由服务端解析，业务表与向量检索强制过滤。
- Audit & Rate Limit：审计事件、敏感操作留痕、限流和幂等键校验。

### 2.3 Agent 编排层

Workflow Orchestrator 使用 LangGraph 实现显式状态机。每轮请求包含：

- `tenant_id`、`user_id`、`roles`、`trace_id`、`session_id`
- 当前工作流状态、已完成步骤和待确认信息
- 可用 Agent/工具白名单
- 截止时间、最大工具调用次数和风险等级

编排器先做规则可判定的路由，再让模型处理自然语言槽位。复杂任务拆成可恢复节点，节点结果写入检查点。涉及金额、审批或不可逆订单时暂停，等待用户确认或人工审批。

### 2.4 Agent 层

| Agent | 输入 | 输出 | 关键保护 |
| --- | --- | --- | --- |
| Policy Agent | 城市、职级、日期、费用类型、制度问题 | 适用条款、引用、例外提示 | 版本过滤、来源引用、不得修改制度 |
| Travel Planning Agent | 出发地、目的地、时间、偏好、预算 | 2～3 个行程方案与风险说明 | 只生成候选，不直接下单 |
| Booking Agent | 已选方案、审批单号、乘客信息 | 查询/预订/改签/取消结果 | 审批前置、幂等、两阶段确认 |
| Expense Audit Agent | 票据、行程、费用明细、政策片段 | 分类建议、风险项、缺失材料 | 最终金额和结论由规则引擎计算 |
| Approval Coordinator | 申请、金额、风险、组织关系 | 审批任务和路径 | 服务端计算审批人，模型只解释 |
| Change/Risk Agent | 天气、航班状态、行程约束 | 延误影响和改签候选 | 额外费用需重新审批 |

A2A 用于 Agent 间的任务协议和异构服务发现；Agent 内部需要访问业务能力时统一走 MCP。不能为了“多 Agent”而重复拆出无独立职责的 Agent。

### 2.5 业务服务层

- Policy Service：制度版本、适用范围、规则 DSL 和命中解释。
- Trip Service：申请单、行程、预算和状态机。
- Booking Service：供应商适配、库存、订单、改签和退款。
- Expense Service：票据、费用项、成本中心和报销单。
- Approval Service：审批定义、审批实例、委托和超时。
- Notification Service：站内信、邮件和行前提醒。

这些服务使用确定性代码和数据库事务。Agent 通过受控接口调用它们，不允许直接写表。

### 2.6 工具接入层

所有 MCP 工具都要声明输入 Schema、输出 Schema、权限范围、超时、幂等性和风险级别。

| MCP 服务 | 主要工具 | 风险 |
| --- | --- | --- |
| Policy Tools | `search_policy`、`match_policy_rules` | 低，只读 |
| HR Tools | `get_employee_profile`、`get_cost_center` | 中，敏感数据 |
| Travel Tools | `search_flights`、`search_trains`、`get_weather` | 低，只读 |
| Booking Tools | `create_order`、`cancel_order`、`rebook_order` | 高，涉及资金和不可逆状态 |
| Expense Tools | `extract_receipt`、`check_duplicate`、`submit_expense` | 高，涉及财务数据 |
| Approval Tools | `create_approval`、`approve`、`reject` | 高，必须人工触发 |
| ERP Tools | `post_expense`、`get_budget_balance` | 高，外部系统写入 |

### 2.7 数据与集成层

- PostgreSQL：申请、行程、订单、费用、审批、租户、角色和审计事件。
- pgvector：带租户、部门、生效日期和文档版本过滤的政策向量。
- Redis：会话缓存、限流、幂等键、短期任务状态和通知队列。
- S3/MinIO：发票、行程单、附件和 OCR 中间结果。
- Event Bus：生产版可使用 Kafka；MVP 使用 Redis Streams 降低部署复杂度。
- 外部系统：企业 SSO/HR、票务供应商、天气服务、OCR、ERP/支付。

## 3. 核心状态机

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> PENDING_APPROVAL: 提交申请
    DRAFT --> APPROVED: 规则直接通过且无需审批
    PENDING_APPROVAL --> APPROVED: 审批通过
    PENDING_APPROVAL --> REJECTED: 审批驳回
    REJECTED --> DRAFT: 修改后重提
    APPROVED --> BOOKING
    BOOKING --> BOOKED: 供应商确认
    BOOKING --> BOOKING_UNKNOWN: 超时/结果未知
    BOOKING_UNKNOWN --> BOOKED: 幂等查询确认成功
    BOOKING_UNKNOWN --> APPROVED: 确认失败后可重试
    BOOKED --> IN_TRIP
    IN_TRIP --> CHANGE_PENDING: 改签/新增费用
    CHANGE_PENDING --> APPROVED: 重新审批通过
    IN_TRIP --> EXPENSE_REVIEW
    EXPENSE_REVIEW --> PENDING_FINANCE: 风险命中
    PENDING_FINANCE --> SETTLED: 财务通过
    PENDING_FINANCE --> EXPENSE_REVIEW: 要求补充材料
    EXPENSE_REVIEW --> SETTLED: 低风险自动通过
    SETTLED --> ARCHIVED
    ARCHIVED --> [*]
```

状态迁移必须由服务端命令触发，禁止模型返回一个字符串后直接改库。每次迁移写入：

- 操作者与角色
- 来源（人工、规则、Agent）
- 前后状态
- 关联审批单、订单或票据
- Trace ID 与时间戳

## 4. 关键时序

### 4.1 带政策校验的订票

```mermaid
sequenceDiagram
    actor E as 员工
    participant O as Orchestrator
    participant P as Policy Agent
    participant B as Booking Agent
    participant A as Approval Service
    participant M as MCP Supplier
    actor F as 部门负责人

    E->>O: 下周去上海出差，偏好高铁
    O->>P: 校验职级、城市、日期与预算
    P-->>O: 引用条款 + 命中规则
    O->>B: 查询符合差标的车次
    B-->>O: 候选方案
    O-->>E: 展示方案、价格和政策依据
    E->>O: 选择 G123 二等座
    O->>A: 创建审批实例
    A-->>F: 待办：确认出差预订
    F->>A: 审批通过
    A-->>O: approved + approval_id
    O->>E: 二次确认订单
    E->>O: 确认下单
    O->>M: create_order(idempotency_key)
    M-->>O: 订单成功/结果未知
    O-->>E: 展示订单号或查询进度
```

### 4.2 报销审核

```mermaid
sequenceDiagram
    actor E as 员工
    participant O as Orchestrator
    participant X as Expense Agent
    participant R as Rule Engine
    participant F as 财务

    E->>O: 上传发票和行程单
    O->>X: OCR + 结构化 + 分类
    X->>R: 提交费用明细和建议
    R->>R: 金额、税号、重复、差标、预算校验
    alt 低风险且材料完整
        R-->>O: 自动通过
        O-->>E: 已通过并归档
    else 风险命中
        R-->>F: 进入人工复核队列
        F->>R: 通过/驳回/补充材料
        R-->>E: 同步结果与原因
    end
```

## 5. 数据模型

核心实体：

- `tenants`、`users`、`roles`、`user_roles`、`departments`
- `policy_documents`、`policy_chunks`、`policy_rules`
- `trip_requests`、`trip_itineraries`、`trip_segments`
- `bookings`、`booking_events`
- `expenses`、`expense_items`、`receipts`
- `approval_definitions`、`approval_instances`、`approval_tasks`
- `audit_logs`、`agent_runs`、`tool_invocations`

所有业务表都包含 `tenant_id`。金额使用 `NUMERIC`，时间使用 `TIMESTAMPTZ`，外部消息保留原始 ID 和幂等键。

关键唯一约束：

- `bookings(tenant_id, provider, idempotency_key)`
- `receipts(tenant_id, file_hash)`
- `tool_invocations(tenant_id, tool_name, idempotency_key)`
- `approval_tasks(approval_instance_id, step_no, assignee_id)`

## 6. 关键架构决策

| 决策 | 原因 | 代价 |
| --- | --- | --- |
| 使用单体模块化后端作为 MVP | 降低部署和事务复杂度，项目更容易展示完整闭环 | 后续需要按边界拆服务 |
| 用 LangGraph 而不是自由循环 Agent | 状态显式、可恢复、可限制步数、便于人工介入 | 需要维护图与状态迁移 |
| 规则引擎与 LLM 分离 | 金额、审批、权限需要确定性和可测试性 | 需要定义规则 DSL 和数据映射 |
| A2A + MCP 同时保留 | A2A 负责任务协作，MCP 负责工具能力，边界清晰 | 增加协议与可观测性复杂度 |
| PostgreSQL + pgvector | 减少基础设施数量，支持事务与过滤 | 超大规模检索需专用向量库 |
| 所有高风险动作两阶段执行 | 防止模型误调用不可逆工具 | 交互步数增加 |

## 7. 失败与降级

| 故障 | 处理 |
| --- | --- |
| 模型超时 | 返回可重试状态；规则和表单流程继续可用 |
| 模型输出不符合 Schema | 有限次数修复；仍失败则转人工/结构化表单 |
| 政策无检索结果 | 明确“不确定”，展示已检索范围，不编造条款 |
| 供应商超时且可能已下单 | 进入 `BOOKING_UNKNOWN`，按幂等键查询，禁止直接重试创建 |
| 审批人缺失 | 按代理规则升级或转管理员，不自动通过 |
| 票据 OCR 置信度低 | 要求员工确认字段，保留原图 |
| MCP 工具异常 | 熔断、重试、降级为只读或人工处理 |
| 检索到疑似 Prompt Injection | 隔离文本，不执行其中指令，记录安全事件 |

## 8. 可观测性

每次请求生成统一 `trace_id`，串联：

1. HTTP 请求与用户身份摘要。
2. Workflow 节点、状态迁移和检查点。
3. Agent 输入输出摘要、模型与 Prompt 版本。
4. MCP 工具名、耗时、结果状态和幂等键。
5. 审批、订单、费用等业务事件。

指标面板至少包含：请求量、成功率、P95 延迟、模型错误率、工具失败率、人工接管率、审批积压、重复报销拦截数。日志中不记录完整 Token、密钥、身份证号、银行卡号或票据原图。

## 9. 部署边界

本地演示使用 Docker Compose：

- `web`
- `api`
- `worker`
- `postgres`
- `redis`
- `minio`
- 可选 Mock 供应商服务

生产化再引入 Ingress、Kubernetes、托管 PostgreSQL、集中日志、密钥管理和多可用区部署。架构图表达逻辑边界，不意味着 MVP 第一版必须拆成同等数量的微服务。
