# P6 经营分析与看板

- 路由：`apps/api/app/api/analytics.py`
- 服务：`app/services/analytics.py`、`app/services/dashboards.py`
- 迁移：`apps/api/migrations/versions/016_analytics_dashboard.py`（`dashboards` 单表）
- 权限点：`analytics.view`（概览、趋势、导出、看板查询）、`analytics.manage`（看板创建、更新、发布）。默认：店长全部；前台仅 `analytics.view`；美容师、顾客无。

## 接口一览

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/analytics/overview` | `analytics.view` | 经营指标概览（只读聚合） |
| GET | `/analytics/trends` | `analytics.view` | 区间趋势（上海日分组） |
| POST | `/analytics/export` | `analytics.view` | 导出 CSV（`text/csv`，UTF-8 BOM，不落盘） |
| GET | `/dashboards` | `analytics.view` | 看板列表（`status` 筛选） |
| POST | `/dashboards` | `analytics.manage` | 创建看板 |
| GET | `/dashboards/{did}` | `analytics.view` | 看板详情 |
| POST | `/dashboards/{did}/update` | `analytics.manage` | 更新看板（发布后修改回草稿，原快照保留） |
| POST | `/dashboards/{did}/publish` | `analytics.manage` | 发布看板（固化 `data.published` 快照并递增版本） |

## 日期区间规则（`overview` / `trends` / `export` 共用）

- 查询参数 `from` / `to`：`YYYY-MM-DD`，闭区间；缺省最近 30 天（含今天）；最长 90 天。
- 倒置或非法日期 422 `INVALID_RANGE`；超过 90 天 422 `TOO_LONG`；恰好 90 天通过。
- 按 Asia/Shanghai 自然日分组，缺失日补零；数据库时间 UTC。

## GET `/analytics/overview`

返回 `store`、`from`、`to`、`metrics`（22 个指标键）、`details`（`ledger` / `appointments` / `customers` / `marketing` / `workflow`）。

`metrics`：`ordersCount`、`paidFen`、`refundedFen`、`netFen`（账本实收与实退，不读预约预估）、`appointmentsTotal`、`appointmentsScheduled`、`appointmentsArrived`、`appointmentsInService`、`appointmentsCompleted`、`appointmentsCancelled`、`customersTotal`、`customersOk`、`customersWatch`、`customersRisk`、`customersChurn`、`customersNone`、`contentsTotal`、`contentsDraft`、`contentsApproved`、`contentsArchived`、`publishRecordsTotal`、`workflowRunsTotal`。

只读聚合，不写业务表；严格按 `actor.store` 隔离。

## GET `/analytics/trends`

返回 `store`、`from`、`to`、`days`、`daily`、`totals`。

- `daily` 每项：`date`、`ordersCount`、`paidFen`、`refundedFen`、`netFen`、`appointmentsTotal`、`appointmentsCompleted`；缺失日补零，`netFen = paidFen - refundedFen`。
- `totals` 为各项合计，与概览同区间金额一致。

## POST `/analytics/export`

请求体 `ExportInput`（可空）：`from`、`to`（≤10）。返回 `text/csv; charset=utf-8`，`Content-Disposition: attachment; filename="qiyu-analytics.csv"`，内容含 UTF-8 BOM、不落盘、不外发；写 `analytics.exported` 审计事件（唯一写副作用）。

CSV 结构：

1. `metric,value` 表头 + 22 行指标（顺序与 `metrics` 键一致）；
2. 空行；
3. `date,ordersCount,paidFen,refundedFen,netFen,appointmentsTotal,appointmentsCompleted` 表头 + 每日趋势行（默认 30 行）。

## 看板

`DashboardInput`：`name`（1–80，必填）、`cards`（1–12，必填）、`note`（≤300）、`requestKey`（≤128）。

`CardInput`：`metric`（必填，须为上述 22 个指标键之一）、`title`（≤80，缺省取指标中文名）、`order`（0–100，缺省按数组顺序）；同一看板内指标不得重复，否则 422 `INVALID_DASHBOARD`。

`DashboardUpdate`：`name` / `cards` / `note` 均可选；更新后 `status` 回到 `draft`，`published` 与 `publishedVersion` 保留原发布快照。

`publish`：请求体 `PublishInput`（`note`，可空）；固化当前卡片为 `data.published` 快照并递增 `version`；`publishedVersion` 等于最新发布版本；重复发布产生新版本。

返回看板视图：`id`、`store`、`name`、`status`（`draft` / `published`）、`version`、`cards`、`published`、`publishedVersion`、`publishedAt`、`createdAt`、`updatedAt`。

## 错误码

| 状态码 | code | 场景 |
|---|---|---|
| 403 | `FORBIDDEN` | 美容师/顾客访问；前台调用导出以外写接口或创建看板 |
| 404 | `NOT_FOUND` | 看板不存在或跨店 |
| 422 | `INVALID_RANGE` | 日期格式非法或开始晚于结束 |
| 422 | `TOO_LONG` | 区间超过 90 天 |
| 422 | `INVALID_DASHBOARD` | 看板名称、卡片数量（0 或 >12）、指标非法或重复等 |
