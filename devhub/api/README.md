# 栖屿美业智能经营系统 · 接口文档

> 范围：本目录登记 P1–P6 新增接口（共 7 组、67 个操作）。全系统 OpenAPI 快照为 121 条路径 / 139 个操作（2026-12-30 导出，见 `runtime/tmp/openapi.json`）。口径以 `apps/api/app/api/` 与 `apps/api/app/services/` 代码为准；文档与代码不一致时先报告，不自行选边。

## 文件索引

| 文件 | 模块 | 主要路由 | 权限点 |
|---|---|---|---|
| `01-role-masterdata.md` | P1 角色映射与门店主数据 | `/master-data/*` | `masterdata.view` / `masterdata.manage` |
| `02a-trade-ledger.md` | P2a 交易账本与对账 | `/ledger/*` | `ledger.view` / `ledger.write` |
| `02b-waitlist.md` | P2b 预约排班与候补 | `/waitlist/*`，以及 `booking` 的排班/技能校验 | `waitlist.view` / `waitlist.manage` |
| `03-customer-retention.md` | P3 客户经营与留存 | `/customers*`、`/follow-ups*`、`/retention/*` | `customer.read` 继承 / `customer.manage` / `retention.view` |
| `04-marketing-content.md` | P4 获客内容与发布 | `/marketing/*` | `content.view` / `content.manage` |
| `05-agent-workflow.md` | P5 智能体与工作流画布 | `/agents*`、`/workflows*`、`/workflow-runs/*` | `agent.view` / `agent.manage`、`workflow.view` / `workflow.manage` |
| `06-analytics-dashboard.md` | P6 经营分析与看板 | `/analytics/*`、`/dashboards*` | `analytics.view` / `analytics.manage` |

## 通用约定

- 鉴权：除登录与健康检查外，均需 `Authorization: Bearer <token>`。前端会话键只使用 `qiyu.token`；`/dev/login` 仅 loopback 开发环境可用。
- 请求与响应：JSON（`POST /analytics/export` 除外，返回 `text/csv`）。金额一律整数分；日期 `YYYY-MM-DD`；业务日按上海时区（Asia/Shanghai）；数据库时间存 UTC。
- 未知字段：Pydantic 模型默认 `extra=forbid`，多余字段按 422 处理。
- 幂等键：写接口可传 `requestKey`（不超过 128 字符）。同店同键重放返回同一记录；部分业务按自然条件去重（各模块单独说明）。
- 错误响应：业务错误为 `detail.code` + `detail.message`；参数校验错误时 `detail` 为数组（含 `type` / `loc` / `msg`）。
- 常见状态码：`403` 权限不足（`FORBIDDEN`）；`404` 不存在或跨店不可见（`NOT_FOUND`）；`409` 冲突/状态不允许（如 `DUPLICATE_VOUCHER`、`CONTACT_DENIED`、`WORKFLOW_NOT_PUBLISHED`）；`422` 参数或业务校验失败（如 `INVALID_LEDGER`、`INVALID_RANGE`）。
- 权限点共 25 个（`app/services/role_mapping.py`）：店长拥有全部；前台为受控角色（含 `ledger.view`、`waitlist.manage`、`customer.manage`、`retention.view`、`content.manage`、`agent.view`、`workflow.view`、`analytics.view` 等，详见各模块）；美容师与顾客按默认映射。
- 安全边界：模型默认 stub，不调用真实模型；不自动外发、不自动发布、不接真实平台账号；仅使用虚构数据。
