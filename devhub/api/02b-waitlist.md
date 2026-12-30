# P2b 预约排班与候补

- 路由：`apps/api/app/api/waitlist.py`
- 服务：`app/services/scheduling_rules.py`、`app/services/waitlist.py`、`app/services/booking.py`（接入排班/休假/技能校验）
- 迁移：`apps/api/migrations/versions/012_schedule_waitlist.py`（`appointment_waitlist` 表）
- 权限点：`waitlist.view`（列表、匹配提示）、`waitlist.manage`（登记、取消）。默认：店长与前台拥有；美容师、顾客无权限。

## 排班与技能校验（接入既有 `/quotes`）

`POST /quotes` 在排班规则启用后额外校验：

- 员工班次覆盖预约时段；
- `people.data.leaveDates` 命中当天则拒绝休假员工；
- 服务项目 `skillTags` 与员工 `data.skills` 仅在双方均配置时要求交集。

错误仍为 409（文案沿用原「指定美容师不在班」及技能/休假说明，不新增端点）；回归用例见 `tests/test_schedule_waitlist.py`。

## 接口一览

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/waitlist` | `waitlist.view` | 候补列表（可按状态筛选） |
| POST | `/waitlist` | `waitlist.manage` | 登记候补（幂等 / 同条件去重） |
| GET | `/waitlist/matches` | `waitlist.view` | 指定日期的候补匹配提示（只提示不占位） |
| POST | `/waitlist/{wid}/cancel` | `waitlist.manage` | 取消候补（幂等） |

## GET `/waitlist`

查询参数 `status`：可选 `waiting` / `cancelled`；其他值 422 `INVALID_WAITLIST`。返回候补数组。候补视图：`id`、`store`、`customer`、`customerName`、`serviceId`、`serviceName`、`staffId`、`wantDate`、`startTime`、`status`、`note`、`revision`、`createdAt`。

## POST `/waitlist`

请求体 `WaitlistInput`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `customer` | string(≤64) | 是 | 本店顾客 |
| `serviceId` | string(≤64) | 是 | 本店服务项目 |
| `staffId` | string(≤64) | 否 | 指定美容师 |
| `wantDate` | string(10) | 是 | `YYYY-MM-DD`，不能是过去日期 |
| `startTime` | string(5) | 否 | `HH:MM`；不传表示时间灵活 |
| `note` | string(≤300) | 否 | 备注 |
| `requestKey` | string(≤128) | 否 | 幂等键 |

成功返回候补视图（新登记 `status = waiting`、`revision = 1`）。幂等：同 `requestKey` 重放返回同一记录；同条件（同顾客/服务/日期/时段）再次登记也返回同一记录。跨店顾客/服务、非法日期/时间、服务已停用等返回 422 `INVALID_WAITLIST`。

## GET `/waitlist/matches`

查询参数：`date`（必填，`YYYY-MM-DD`）、`serviceId`（可选）。

返回：

- `date`、`entries`、`released`、`notice`；
- `entries` 为候补视图加上 `canOffer`、`offerStaffId`、`offerBed`、`reasons`；
- `notice` 固定说明仅提示可回看的候补与空档，不自动占位、不自动通知；
- `released` 列出当日因取消/改期释放的空档。

该接口只读，不写 `appointments` 表。

## POST `/waitlist/{wid}/cancel`

请求体 `CancelInput`（可空）：`requestKey`（≤128）、`note`（≤200）。成功返回候补视图：`status = cancelled`，`revision` 递增；重复取消幂等（同 `requestKey` 或已取消状态返回当前记录）。不存在或跨店 404 `NOT_FOUND`；状态非法 422 `INVALID_WAITLIST`。

## 错误码

| 状态码 | code | 场景 |
|---|---|---|
| 403 | `FORBIDDEN` | 美容师/顾客访问 `/waitlist`；无 `waitlist.manage` 写 |
| 404 | `NOT_FOUND` | 候补记录不存在 / 跨店；门店不存在 |
| 409 | 预约校验错误 | `/quotes` 命中技能或休假校验（沿用既有预约错误码与文案） |
| 422 | `INVALID_WAITLIST` | 状态、日期、时间、顾客、服务、员工校验失败 |
