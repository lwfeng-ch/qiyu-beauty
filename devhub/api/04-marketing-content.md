# P4 获客内容与发布

- 路由：`apps/api/app/api/marketing_content.py`
- 服务：`app/services/marketing_content.py`、`app/services/marketing_assets.py`、`app/services/marketing_publish.py`
- 迁移：`apps/api/migrations/versions/014_marketing_content.py`（`marketing_contents` / `marketing_assets` / `publish_records`）
- 权限点：`content.view`（列表、详情、素材查询、发布记录查询、预检）、`content.manage`（创建、审批、归档、素材登记/更新/归档、发布记录登记/作废）。默认：店长与前台均有 `content.view` / `content.manage`；美容师、顾客无。

## 接口一览

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/marketing/contents` | `content.view` | 内容列表（`status` / `channel` 筛选） |
| POST | `/marketing/contents` | `content.manage` | 按模板生成内容草稿（纯规则，不调用模型） |
| GET | `/marketing/contents/{cid}` | `content.view` | 内容详情 |
| POST | `/marketing/contents/{cid}/approve` | `content.manage` | 审批内容（审批后才可人工复制/登记发布） |
| POST | `/marketing/contents/{cid}/archive` | `content.manage` | 归档内容 |
| POST | `/marketing/precheck` | `content.view` | 本地核对旧品牌字面、绝对化用语与渠道长度 |
| GET | `/marketing/assets` | `content.view` | 素材列表（`kind` / `tag` / `serviceId` / `includeArchived`） |
| POST | `/marketing/assets` | `content.manage` | 登记素材（只存元数据与本地相对路径） |
| POST | `/marketing/assets/{aid}/update` | `content.manage` | 更新素材 |
| POST | `/marketing/assets/{aid}/archive` | `content.manage` | 归档素材 |
| GET | `/marketing/publish-records` | `content.view` | 人工发布记录列表（`status` / `platform` / `contentId`） |
| POST | `/marketing/publish-records` | `content.manage` | 登记人工发布事实（不外发、不接真实渠道账号） |
| POST | `/marketing/publish-records/{rid}/void` | `content.manage` | 作废发布记录（留痕、幂等） |

## 内容草稿

`ContentInput`：`template`（`service_intro` / `care_reminder` / `winback` / `festival`，默认 `service_intro`）、`channel`（`douyin` / `xiaohongshu` / `wechat` / `moment`，默认 `xiaohongshu`）、`serviceId`（≤64）、`customerId`（≤64）、`title` / `body`（≤5000，可传自定义文案）、`requestKey`（≤128）。

- 模板由规则生成，不调用任何模型；`service_intro` 必须指定本店服务项目；`winback` 可指定本店顾客。
- 创建时本地核对：旧品牌字面（源码内编码内置）、绝对化用语、渠道长度；不通过 422 `MARKETING_CONTENT_INVALID`。
- 返回内容视图：`id`、`store`、`channel`、`title`、`body`、`template`、`status`（`draft` / `approved` / `archived`）、`serviceId`、`serviceName`、`topics`、`revision`、`createdAt`、`approvedAt`、`archivedAt`。
- 幂等：同 `requestKey` 重放返回同一内容；列表查询 `status` / `channel` 非法 422 `INVALID_MARKETING`。
- 审批：`approve` 对已归档内容返回 409 `INVALID_STATE`，核对未通过 422 `MARKETING_PRECHECK_FAILED`；重复审批幂等（返回当前记录，`revision` 不再递增）。

## POST `/marketing/precheck`

请求体 `PrecheckInput`：`title`（≤5000）、`body`（≤5000）、`channel`（≤20，可选）。返回 `ok`、`errors`、`warnings`、`channel`、`lengths`（`title` / `body`）。错误码包括 `LEGACY_BRAND`、`ABSOLUTE_TERM`、`TOO_LONG`。

## 素材库

`AssetInput`：`kind`（`image` / `copy` / `script` / `template`，默认 `image`）、`title`（1–80，必填）、`path`（≤200，相对路径）、`tags`（≤20）、`serviceId`（≤64）、`text`（≤3000）、`note`（≤300）、`requestKey`（≤128）。

- `path` 必须是本地相对路径：拒绝绝对路径与 `..`，否则 422 `INVALID_ASSET`；只存元数据与路径，不搬运文件。
- `AssetUpdate` 同名字段可选；已归档素材更新 409 `INVALID_STATE`。
- 返回素材视图：`id`、`store`、`kind`、`title`、`path`、`status`（`active` / `archived`）、`tags`、`serviceId`、`text`、`note`、`revision`、`createdAt`、`updatedAt`、`archivedAt`。
- 列表默认不含归档；`includeArchived=true` 才返回归档素材。归档幂等。

## 人工发布记录

`PublishInput`：`contentId`（≤64）、`platform`（1–40，必填）、`publishedAt`（≤40）、`link`（≤300）、`screenshot`（≤200）、`note`（≤500）、`requestKey`（≤128）。

- 可关联内容草稿；若提供 `contentId`，内容必须已审批通过，否则 409 `CONTENT_NOT_APPROVED`；发布前核对未通过 422 `PRECHECK_FAILED`。
- 仅登记人工发布事实，不外发、不接真实渠道账号；同内容+平台+时间段重复登记返回同一记录（业务去重），同 `requestKey` 幂等。
- 返回发布记录视图：`id`、`store`、`contentId`、`platform`、`status`（`recorded` / `voided`）、`publishedAt`、`link`、`screenshot`、`note`、`correction`、`voidedAt`、`voidNote`、`revision`、`createdAt`。
- 作废：请求体 `VoidInput`（`note`、`requestKey`、`correction`）；作废后 `status = voided`、`revision` 递增，重复作废幂等；跨店 404 `NOT_FOUND`。

## 错误码

| 状态码 | code | 场景 |
|---|---|---|
| 403 | `FORBIDDEN` | 美容师/顾客访问；无 `content.manage` 写 |
| 404 | `NOT_FOUND` | 内容/素材/发布记录不存在或跨店；门店不存在 |
| 409 | `CONTENT_NOT_APPROVED` | 登记发布时关联内容未审批通过 |
| 409 | `INVALID_STATE` | 已归档内容不能审批、已归档素材不能更新 |
| 422 | `INVALID_MARKETING` | 模板/渠道/状态非法、服务或顾客跨店/不存在、项目种草缺服务项目 |
| 422 | `MARKETING_CONTENT_INVALID` / `MARKETING_PRECHECK_FAILED` | 创建/审批时内容核对未通过 |
| 422 | `PRECHECK_FAILED` | 发布记录登记前核对未通过 |
| 422 | `INVALID_ASSET` / `INVALID_PUBLISH` | 素材路径非法、标签或字段校验失败；发布记录字段校验失败 |
