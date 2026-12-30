# P3 客户经营与留存

- 路由：`apps/api/app/api/customer_profile.py`、`apps/api/app/api/retention.py`
- 服务：`app/services/customer_profile.py`、`app/services/retention.py`
- 迁移：`apps/api/migrations/versions/013_customer_retention.py`（`follow_up_tasks` 表）
- 权限点：`customer.read`（客户清单、画像、历史；顾客本人查看资料走本人校验）、`customer.manage`（联系许可、随访草稿）、`retention.view`（随访列表、流失风险、留存建议）。默认：店长含全部；前台含 `customer.read` / `customer.manage` / `retention.view`；美容师、顾客无。

## 接口一览

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/customers` | `customer.read` + manager | 本店顾客清单 |
| GET | `/customers/{cid}/profile` | 本人 / `customer.read` | 顾客画像（只读聚合） |
| GET | `/customers/{cid}/history` | 本人 / `customer.read` | 预约与已发布护理记录、账本口径金额 |
| POST | `/customers/{cid}/contact-prefs` | `customer.manage` | 更新联系许可与拒联 |
| GET | `/follow-ups` | `retention.view` | 随访列表（可按状态/顾客筛选） |
| POST | `/follow-ups` | `customer.manage` | 创建随访草稿（站内，不外发） |
| POST | `/follow-ups/{fid}/confirm` | `customer.manage` | 确认随访（站内） |
| POST | `/follow-ups/{fid}/cancel` | `customer.manage` | 取消随访 |
| GET | `/retention/risks` | `retention.view` | 流失风险分层 |
| GET | `/retention/suggestions` | `retention.view` | 留存建议（只提示） |

## GET `/customers`

仅 `manager` 且具 `customer.read` 可调用；返回本店启用顾客数组：`id`、`name`、`roleCode`、`balanceFen`、`lastVisitDate`、`daysSinceLastVisit`、`riskLevel`、`denied`。风险分层：`watch` ≥45 天、`risk` ≥60 天、`churn` ≥90 天、其余 `ok`、无到店记录 `none`（按上海日计算，取最近到店或完成服务日）。

## GET `/customers/{cid}/profile`

权限解析：顾客仅可看本人（否则 403）；美容师 403；manager 需 `customer.read`；跨店 404 `NOT_FOUND`。返回：`id`、`name`、`store`、`role`、`roleCode`、`active`、`balanceFen`、`cards`、`profile`、`contactPrefs`、`money`（`ordersCount` / `paidFen` / `refundedFen` / `netFen`）、`lastVisitDate`、`daysSinceLastVisit`、`riskLevel`。`contactPrefs` 见下；只读聚合，不写业务表，不含内部护理备注。

## GET `/customers/{cid}/history`

权限同上。返回 `customer`、`name`、`appointments`（含状态）、`careRecords`（已发布护理记录）、`money`。

## POST `/customers/{cid}/contact-prefs`

请求体 `PrefsInput`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `allowMarketing` | boolean | 否 | 允许营销（默认 false） |
| `denied` | boolean | 否 | 拒联登记；拒联优先，登记后 `allowMarketing` 为 false |
| `manualTakeover` | boolean | 否 | 人工接管标记 |
| `note` | string(≤300) | 否 | 备注 |

返回 `{customer, contactPrefs}`；`contactPrefs` 含 `allowMarketing`、`denied`、`deniedAt`、`manualTakeover`、`note`。已登记拒联后再次设置 `allowMarketing: true` 返回 422（拒联优先）；默认不允许营销。

## POST `/follow-ups`

请求体 `FollowUpInput`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `customer` | string(≤64) | 是 | 本店顾客 |
| `kind` | enum(care / recall / manual) | 否 | 默认 `manual` |
| `dueDate` | string(10) | 否 | `YYYY-MM-DD` |
| `summary` | string(1–500) | 是 | 随访摘要 |
| `note` | string(≤300) | 否 | 备注 |
| `requestKey` | string(≤128) | 否 | 幂等键 |

返回随访视图：`id`、`store`、`customer`、`customerName`、`kind`、`status`（`draft` / `confirmed` / `cancelled`）、`dueDate`、`summary`、`note`、`revision`、`createdAt`、`confirmedAt`、`cancelledAt`。顾客已登记拒联时返回 409 `CONTACT_DENIED`（创建与确认均阻断）；纯站内草稿，不外发。

## GET `/follow-ups`

查询参数 `status`、`customer`。返回随访数组。

## POST `/follow-ups/{fid}/confirm` 与 `/cancel`

请求体 `ActionInput`（可空）：`note`（≤300）、`requestKey`（≤128）。确认后 `status = confirmed`、`revision` 递增；取消后 `status = cancelled`。不存在或跨店 404 `NOT_FOUND`；拒联时确认 409 `CONTACT_DENIED`。

## GET `/retention/risks`

返回 `date`、`thresholds`（`watchDays` / `riskDays` / `churnDays`）、`counts`（`watch` / `risk` / `churn` / `ok` / `none`）、`customers` 数组（`customer`、`name`、`lastVisitDate`、`daysSinceLastVisit`、`riskLevel`、`denied`、`allowMarketing`、`manualTakeover`）与 `notice`。只读，不含 `none` 条目。

## GET `/retention/suggestions`

返回 `date`、`suggestions` 数组与 `notice`；每条含 `customer`、`name`、`riskLevel`、`daysSinceLastVisit`、`suggestion`、`canAutoDraft`。拒联或人工接管条目 `canAutoDraft = false` 并给出对应文案；只提示不营销、不外发。

## 错误码

| 状态码 | code | 场景 |
|---|---|---|
| 403 | `FORBIDDEN` | 角色/权限不足（美容师看资料、顾客看他人或清单、无权限写） |
| 404 | `NOT_FOUND` | 顾客不存在 / 跨店；随访记录不存在 / 跨店 |
| 409 | `CONTACT_DENIED` | 顾客已登记拒联，阻止随访草稿创建与确认 |
| 422 | 参数校验错误 | 未知字段、长度越界、拒联后开启营销等 |
