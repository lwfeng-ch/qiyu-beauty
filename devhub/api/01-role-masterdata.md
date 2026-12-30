# P1 角色映射与门店主数据

- 路由：`apps/api/app/api/master_data.py`
- 服务：`app/services/role_mapping.py`、`app/services/master_data.py`
- 迁移：`apps/api/migrations/versions/010_role_masterdata.py`（`role_mappings` 表 + `people.role_code` 列，保护性降级）
- 权限点：`masterdata.view`（读与校验）、`masterdata.manage`（导入）。默认：店长含全部；前台仅有 `masterdata.view`；美容师、顾客无。

## 接口一览

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/master-data/role-mappings` | `masterdata.view` | 角色映射列表 |
| GET | `/master-data/store` | `masterdata.view` | 当前门店主数据 |
| GET | `/master-data/people` | `masterdata.view` | 门店人员列表 |
| GET | `/master-data/services` | `masterdata.view` | 服务项目列表 |
| GET | `/master-data/rooms` | `masterdata.view` | 房间与床位 |
| GET | `/master-data/skills` | `masterdata.view` | 技能标签 |
| POST | `/master-data/validate` | `masterdata.view` | 整包校验（不写库） |
| POST | `/master-data/import` | `masterdata.manage` | 整包导入（幂等、失败整单回滚） |

## GET `/master-data/role-mappings`

返回角色映射数组：`id`、`name`、`targetRole`、`permissions`、`active`。至少含 `store_manager` / `front_desk` / `beautician` / `customer` 四条默认映射；数据库缺失时按默认补齐返回。

## GET `/master-data/store`

返回当前门店：`id`、`name`、`opens`、`closes`、`step`、`phone`、`address`、`status`、`beds`、`rooms`、`skillTags`、`sampleData`。门店不存在返回 404 `NOT_FOUND`。

## GET `/master-data/people`

返回本店 `manager` / `staff` 人员数组：`id`、`name`、`role`、`roleCode`、`active`、`jobTitle`、`skills`、`services`、`canBook`。`roleCode` 为空时按旧 `role` 规则推断。

## GET `/master-data/services`

返回本店服务项目数组：`id`、`name`、`priceFen`、`minutes`、`active`、`code`、`category`、`skillTags`。

## GET `/master-data/rooms`

返回 `beds` 数组与 `rooms` 数组（房间含 `id`、`name`、`bedIds` 等既有字段）。

## GET `/master-data/skills`

返回门店 `skillTags` 数组（每项含 `code`、`name`）。

## POST `/master-data/validate`

请求体 `BundleInput`：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `store` | `StoreInput` | 否 | `phone`、`address`、`status`（active/paused）、`rooms`（≤50）、`skillTags`（≤50） |
| `people` | `PersonInput[]` | 否 | 最多 200；字段 `id`、`roleCode`、`jobTitle`、`skills`、`services` |
| `services` | `ServiceInput[]` | 否 | 最多 200；字段 `id`、`name`、`priceFen`、`minutes`、`active`、`code`、`category`、`skillTags` |

只做校验，不落库，返回校验报告（`valid` / `errors` / `warnings` / `counts`）。校验规则包括：门店存在、角色映射存在且目标角色与人员角色一致、房间引用的床位存在、技能标签存在、服务项目价格与时长范围合法等。

## POST `/master-data/import`

请求体同 `BundleInput`。行为：

- 校验失败：422 `MASTER_DATA_INVALID`，整单回滚，无部分写入。
- 成功：200，返回 `valid: true`、`errors: []`、`warnings`、`counts`。
- 幂等：同值字段跳过，变化字段更新；重复提交同一包时 `counts.created = 0`、`counts.updated = 0`。
- 跨店：人员/服务等必须属于当前门店，跨店数据校验失败。
- 审计：复用 `events` 记录。

## 错误码

| 状态码 | code | 场景 |
|---|---|---|
| 403 | `FORBIDDEN` | 无 `masterdata.view` / `masterdata.manage`；前台调用 `POST /import` 为 403 |
| 404 | `NOT_FOUND` | 门店不存在 |
| 422 | `MASTER_DATA_INVALID` | 导入时主数据校验未通过 |
| 422 | 参数校验错误 | 未知字段、超长、类型错误等，`detail` 为数组 |
