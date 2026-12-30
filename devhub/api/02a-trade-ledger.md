# P2a 交易账本与对账

- 路由：`apps/api/app/api/ledger.py`
- 服务：`app/services/ledger.py`、`app/services/reconciliation.py`
- 迁移：`apps/api/migrations/versions/011_trade_ledger.py`（`ledger_orders` / `ledger_payments` / `ledger_refunds` / `ledger_reconciliations`）
- 权限点：`ledger.view`（查询与对账查看）、`ledger.write`（订单、收款、退款、对账导入）。默认：店长读写；前台只读；美容师、顾客无权限。

## 接口一览

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/ledger/orders` | `ledger.view` | 本店订单列表 |
| POST | `/ledger/orders` | `ledger.write` | 登记订单（服务项目快照价） |
| GET | `/ledger/orders/{order_id}` | `ledger.view` | 订单详情 |
| POST | `/ledger/orders/{order_id}/payments` | `ledger.write` | 登记收款（追加式） |
| POST | `/ledger/orders/{order_id}/refunds` | `ledger.write` | 登记退款（追加式） |
| GET | `/ledger/summary` | `ledger.view` | 本店账本汇总 |
| POST | `/ledger/reconciliations/import` | `ledger.write` | 导入收银 CSV 并对账 |
| GET | `/ledger/reconciliations` | `ledger.view` | 对账记录列表 |
| GET | `/ledger/reconciliations/{rid}` | `ledger.view` | 对账记录详情 |

## GET `/ledger/orders`

返回订单数组。订单视图：`id`、`store`、`customer`、`serviceId`、`serviceName`、`amountFen`、`paidFen`、`refundedFen`、`netFen`、`status`、`note`、`createdAt`。`status` 随实收/实退计算（如 `unpaid`、`paid`、`partial_refund`、`refunded`）。

## POST `/ledger/orders`

请求体 `OrderInput`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `serviceId` | string(≥1, ≤64) | 是 | 必须属于本店且启用；价格作为订单快照 |
| `customer` | string(≤64) | 否 | 必须是本店顾客 |
| `note` | string(≤500) | 否 | 备注 |
| `requestKey` | string(≤128) | 否 | 幂等键；重放返回同一订单 |

返回订单视图。金额取服务项目 `priceFen` 快照；非法服务、停用项目、跨店顾客、异常价格均 422 `INVALID_LEDGER`。

## GET `/ledger/orders/{order_id}`

返回订单视图；不存在或跨店 404 `NOT_FOUND`。

## POST `/ledger/orders/{order_id}/payments`

请求体 `PaymentInput`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `amountFen` | integer(>0, ≤100000000) | 是 | 收款金额（分） |
| `channel` | string(≤32) | 否 | 收款渠道 |
| `voucher` | string(≤64) | 否 | 凭证号；同店重复凭证 409 |
| `note` | string(≤500) | 否 | 备注 |
| `requestKey` | string(≤128) | 否 | 幂等键；重放返回同一收款 |

返回 `{payment, order}`，`payment` 含 `id`、`orderId`、`amountFen`、`channel`、`voucher`、`note`、`createdAt`。错误：422 `PAYMENT_EXCEEDS_ORDER`（超过订单金额）、422 `INVALID_LEDGER`、409 `DUPLICATE_VOUCHER`。

## POST `/ledger/orders/{order_id}/refunds`

请求体 `RefundInput`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `amountFen` | integer(>0, ≤100000000) | 是 | 退款金额（分） |
| `reason` | string(1–300) | 是 | 退款原因 |
| `paymentId` | string(≤64) | 否 | 关联收款；必须是该订单的收款记录 |
| `note` | string(≤500) | 否 | 备注 |
| `requestKey` | string(≤128) | 否 | 幂等键；重放返回同一退款 |

返回 `{refund, order}`，`refund` 含 `id`、`orderId`、`paymentId`、`amountFen`、`reason`、`note`、`createdAt`。错误：422 `REFUND_WITHOUT_PAYMENT`、422 `REFUND_EXCEEDS_PAID`（累计退款不得超过原单实收）、422 `INVALID_LEDGER`。

## GET `/ledger/summary`

返回 `ordersCount`、`paidFen`、`refundedFen`、`netFen`、`statusCounts`（按订单状态计数）。

## POST `/ledger/reconciliations/import`

请求体 `ReconciliationInput`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `sourceName` | string(≤80) | 否 | 来源名称 |
| `csvText` | string(1–600000) | 是 | 收银 CSV，必须含 `voucher` 与 `amountFen` 列 |
| `requestKey` | string(≤128) | 否 | 幂等键；重放返回同一对账 |

返回对账记录：`id`、`store`、`sourceName`、`createdAt`、`rows`、`uniqueVouchers`、`duplicates`、`matched`、`mismatched`、`missingInLedger`、`missingInStatement` 及金额合计。重复凭证会去重并计入 `duplicates`；CSV 缺列、金额非整数分、格式非法或超过 1000 行返回 422 `RECONCILIATION_INVALID` 且整单回滚。

## GET `/ledger/reconciliations`

返回本店对账记录数组。

## GET `/ledger/reconciliations/{rid}`

返回对账记录详情；不存在或跨店 404 `NOT_FOUND`。

## 错误码

| 状态码 | code | 场景 |
|---|---|---|
| 403 | `FORBIDDEN` | 美容师/顾客访问；前台调用写接口 |
| 404 | `NOT_FOUND` | 订单或对账记录不存在 / 跨店 |
| 409 | `DUPLICATE_VOUCHER` | 同店凭证号重复 |
| 422 | `INVALID_LEDGER` | 金额、服务、顾客、退款原因等校验失败 |
| 422 | `PAYMENT_EXCEEDS_ORDER` | 收款超过订单金额 |
| 422 | `REFUND_WITHOUT_PAYMENT` / `REFUND_EXCEEDS_PAID` | 无收款退款 / 退款超过实收 |
| 422 | `RECONCILIATION_INVALID` | CSV 对账文件非法 |
