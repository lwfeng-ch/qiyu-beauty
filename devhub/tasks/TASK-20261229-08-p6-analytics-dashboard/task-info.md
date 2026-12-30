# TASK-20261229-08 P6 经营分析与看板：经营指标、趋势与看板配置

| 项 | 内容 |
|---|---|
| 变更编号 | TASK-20261229-08 |
| 变更标题 | P6 经营分析与看板：经营指标、趋势与看板配置 |
| 提出人 / 日期 | 用户 / 2026-12-29 |
| 优先级 | P1 |
| 变更级别 | L3 |
| 目标迭代 | v3.0 合并 P6 |
| 期望上线 | 待定（本机运行与验收，不等同生产上线） |
| 状态 | 已上线 |
| 关联变更单 | 来源：IDEA-20261229-01 与合并蓝图 P6；前置：TASK-20261229-01/02/03/04/05/06/07（均已上线） |
| 验收人 / 日期 | 用户 / 2026-12-30 |
| 所属模块（建议） | 经营 / 分析与看板 |
| 模板版本 | V1.18 |

## L0. 当前态

| 项 | 内容 |
|---|---|
| 当前阶段 | 已上线（2026-12-30 用户终检通过；快改口径实现并自验；蓝图七期全部上线） |
| 执行目标（预算） | 预估 50 min · 估算 token 32 万（量级） · 依据 5 改动点 / 约 12 文件 / C 段已填 · 余量 — · 最省路线：快改直做（概览/趋势/看板/导出 + 测试 + 验收脚本） |
| 本次要做 / 下一步 | 合并期总收尾与交付（见 docs/06-合并期交付总览.md） |
| 未完成改动点 | 无（D1 5/5，已终检上线） |
| 最近临时决定 | 见 D4（#1 走快改；#2 指标只读聚合口径；#3 趋势区间口径；#4 dashboards 表与发布快照；#5 权限点 23→25 与 CSV 导出）；#6 合并期总收尾（见 docs/06） |
| 阻塞 / 挂起 | 无；F4 遗留：前端经营看板界面未做、devhub/api 未登记 /analytics 与 /dashboards、指标键与卡片上限为常量、Docker Compose 轨复核、覆盖率、真实模型 stub |
| 必读指针 | `devhub/ideas/IDEA-20261229-01-美业合并与品牌重塑/idea-info.md` · 旧归档蓝图第 8 节 P6（`D:/work/salon/old-archive/a-devhub-refs/`）· `docs/05-工程实施.md` · `devhub/项目认知.md` |

## A. 需求（AI 起草，人确认）

### A0. 需求的来源（人给）

形态：☑ 有结论的需求　☐ 客户的诉求
来源出处：讨论纪要 `IDEA-20261229-01` 与合并蓝图 P6「经营分析与看板」；用户 2026-12-29 在 P5 终检通过后选择「通过终检：回写 F1–F5 并转已上线，随后进入 P6 经营分析与看板」。

目标与结论：以 A 统一底座完成最后一期——只读聚合既有账本、预约、顾客、获客内容与工作流事实，形成本店经营指标概览与区间趋势、可配置看板与 CSV 导出；金额只取账本实收实退、不读预约预估，不写业务表、不接真实模型、不外发；保留既有回归。

### A1. 要什么（AI 起草，人确认）

要形成可验收的经营分析基线：① 店长与前台可查询本店经营指标概览（订单数、实收、实退、净额；预约状态计数；顾客风险分布；内容与发布计数；工作流运行数），只读且严格门店隔离；② 按上海日生成区间趋势（默认最近 30 天、闭区间、最长 90 天、非法区间 422）；③ 店长可维护看板配置（dashboards 表、卡片定义与发布快照），店长与前台可将指标与趋势导出为 CSV 文本响应（不落盘、不外发）；④ 权限点 analytics.view / analytics.manage 接入 role_mapping（店长全部、前台只读，共 25 权限点）；⑤ 种子/测试/验收脚本/文档；默认不改前端。

### A2. 为什么（业务价值）（AI 起草，人确认）

P1–P5 已补齐主数据、角色、交易账本、排班候补、客户经营、获客内容与智能体工作流，但缺少统一经营视图：不做 P6，门店无法从真实事实汇总经营状况，前几期数据也无法形成闭环。P6 是蓝图最后一期，必须最后做，确保指标口径与前面各期一致。

### A3. 功能清单 ★

| 功能编号 | 功能名称 | 一句话说明 | 优先级 | 可独立上线 | 依赖功能 | 交付批次 |
|---|---|---|---|---|---|---|
| F1 | 经营指标概览 | 本店只读概览：账本实收实退净额、预约状态、顾客风险、内容与发布、工作流运行 | P1 | 否 | — | 批次1 |
| F2 | 区间趋势与对比 | 按上海日分组输出指标趋势与区间汇总（闭区间，最长 90 天） | P1 | 否 | F1 | 批次1 |
| F3 | 看板配置与导出 | dashboards 看板草稿/发布快照；指标与趋势 CSV 文本导出（不落盘、不外发） | P1 | 否 | F1, F2 | 批次1 |
| F4 | 经营分析验收与回归 | 专项测试、验收脚本、全量回归与文档证据 | P1 | 否 | F1, F2, F3 | 批次1 |

**交付批次**

| 批次 | 包含功能 | 处理方式 |
|---|---|---|
| 批次1（本次上线） | F1、F2、F3、F4 | 本变更单内完成 |

### A4. 验收标准（按功能分组）★

#### F1（经营指标概览）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本店存在账本实收/实退、预约、顾客、内容与工作流数据 | 店长或前台查询经营概览 | 返回订单数、实收/实退/净额（仅来自账本，不读预约预估）、预约状态计数、顾客风险分布、内容与发布计数、工作流运行数；仅本店数据 |
| 2 | 顾客、美容师或其他门店身份 | 查询经营概览 | 顾客与美容师 403；跨店不返回本店数据（403/404），不泄漏 |
| 3 | 概览查询完成 | 对比查询前后业务表 | 仅新增审计事件（如需要）；不写业务表、不外发、不调用模型 |

#### F2（区间趋势与对比）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 合法区间（携带日期时区口径） | 查询区间趋势 | 按上海日分组返回每日指标与区间汇总；结果确定；缺失日期补零；不写库 |
| 2 | 区间倒置、格式错误或超过 90 天 | 查询区间趋势 | 返回 422 并说明原因（如 TOO_LONG / INVALID_RANGE），不产生数据 |
| 3 | 顾客、美容师或跨店身份 | 查询区间趋势 | 服务端拒绝（403/404） |

#### F3（看板配置与导出）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 店长具备 analytics.manage | 创建看板并发布，再修改与再次发布 | 草稿可更新；发布生成快照并递增 version；发布后修改回草稿但原发布快照仍可读取；前台写操作 403；跨店 404 |
| 2 | 已有区间指标与趋势 | 请求 CSV 导出 | 返回 text/csv 与 UTF-8 BOM；列头与指标一致；不落盘、不外发；无权限 403；导出写审计事件 |

#### F4（经营分析验收与回归）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本期改动完成 | 跑全量 pytest、pip check、npm run build、check-brand/spec/change | 全部通过；旧品牌扫描 0 命中（豁免仅讨论纪要） |
| 2 | 迁移 016 已执行 | 空库 001→head 迁移与降级保护 | 迁移链兼容，已有记录保留 |

### A5. 明确不做什么

| 不做的事 | 原因 |
|---|---|
| 不接真实模型做预测或文案；不产生模型费用 | 模型默认 stub，真实模型调用需另行明确授权与预算 |
| 不写业务表、不回写账本/预约/顾客/内容/工作流数据；不建定时汇总表或数据库视图/触发器 | 经营分析只读聚合，避免口径分叉与写副作用 |
| 不自动外发、不做外部分享链接、不接外部 BI/数仓 | 外发需单独授权与真实渠道 |
| 不做前端看板拖拽界面与图表渲染 | 用户确认先 API+种子+验收脚本，界面按需后补 |
| 不迁原 B 的 SQLite 数据，不引入 Node 运行 | 蓝图数据边界；纯规则迁 Python |
| 不改既有接口语义；不扣款扣次；不接支付；不对外发布或收费 | 本机开发态；回归风险控制 |

### A6. 原型 / 参考与呈现基线

参考：沿用现有栖屿工作台；本期以 API+测试+验收脚本为主，前端界面按需后补。

| 项 | 本次怎么做 | 依据 |
|---|---|---|
| 沿用哪套既有观感 | 现有栖屿工作台与暖玫瑰主色（如有界面改动） | 现有实现 |
| 空状态 / 加载态 | 沿用现有模式 | 0.13 默认 |
| 错误怎么提示 | 行内/弹窗沿用现有模式 | 0.13 默认 |
| 成功有反馈吗 | 沿用现有结果提示 | 0.13 默认 |
| 窄屏适配 | 390px 基线 | 既有基线 |

### A7. 需求变更记录 ★

无。

### A8. 待澄清问题 ★

| # | 问题 | 属于哪类（0.13） | 谁答 | 结论 |
|---|---|---|---|---|
| 1 | 经营指标口径 | 上限 / 阈值 | 用户 | 已确认：只读聚合既有事实——金额只用账本实收与实退（不读预约预估）；预约按状态计数；顾客风险沿用 P3 规则；内容、发布与工作流按计数；不做预测或插值 |
| 2 | 趋势区间口径 | 上限 / 阈值 | 用户 | 已确认：按上海日分组；from/to 闭区间；缺省最近 30 天；最长 90 天；非法/倒置 422 |
| 3 | 看板存储与迁移 | 新增表 / 字段 | 用户 | 已确认：新建 dashboards 单表（cards 定义 JSON、status draft/published、version、发布快照），迁移 016，001–015 不动；只保留当前发布版本 |
| 4 | 权限、导出与界面 | 权限 · 界面 / 呈现 | 用户 | 已确认：新增 analytics.view / analytics.manage（23→25：店长全部、前台仅 view、美容师与顾客拒绝）；CSV 导出仅响应返回（UTF-8 BOM，不落盘、不外发）；前端按需后补 |

### A9. 人确认（人填）★

| 项 | 内容 |
|---|---|
| A0 形态 | ☑ 有结论的需求　☐ 客户的诉求 |
| **A0 是否如实** | ☑ 是　☐ 已矫正 |
| A1 / A2 与我的意思 | ☑ 一致　☐ 已矫正 |
| 矫正了什么（指向 A0 / A1 / A2） | 无 |
| 确认人 / 日期 | 用户 / 2026-12-29 |

---

## B. 影响分析（AI 填，人确认）★

### B1. 涉及模块（按功能）

| 模块 | 涉及功能 | 说明 |
|---|---|---|
| 经营指标聚合 | F1 | 只读汇总账本、预约、顾客、内容、工作流事实 |
| 区间趋势 | F2 | 按上海日分组、区间校验与补零 |
| 看板配置与导出 | F3 | dashboards 表与发布快照；CSV 文本导出 |
| 权限与入口 | F1–F3 | role_mapping 增加 analytics.view / analytics.manage；注册路由 |
| 测试与文档 | F4 | 专项测试、验收脚本、全量回归、功能地图/认知更新 |

### B2. 涉及接口

| 接口 | 服务于 | 变更类型 | 是否破坏兼容 | 处理方式 |
|---|---|---|---|---|
| `GET /analytics/overview` | F1 | 新增 | 否 | 本店经营概览（只读；区间可选，缺省最近 30 天） |
| `GET /analytics/trends` | F2 | 新增 | 否 | 区间每日趋势与汇总（上海日；最长 90 天） |
| `GET/POST /dashboards`、`GET /dashboards/{id}`、`POST /dashboards/{id}/update`、`POST /dashboards/{id}/publish` | F3 | 新增 | 否 | 看板草稿/详情/更新/发布快照（加法接口） |
| `POST /analytics/export` | F3 | 新增 | 否 | 按区间导出概览与趋势 CSV 文本（不落盘） |
| 现有接口 | F4 | 保留 | 否 | 回归验证，不改语义 |

### B3. 涉及数据表

| 表名 | 服务于 | 变更类型 | 数据量级 | 是否需要迁移 |
|---|---|---|---|---|
| `dashboards`（新建） | F3 | 新建表 | 小～中 | 是：016_analytics_dashboard.py（revision 016 / down_revision 015） |
| `role_mappings`（现有） | F1–F3 | 新增权限点种子（analytics.view / analytics.manage） | 小 | 否（数据种子） |

**字段级设计**（L3 强制，草稿）

| 表 | 字段 | 类型 | 可空 | 默认值 | 注释 | 是否加索引 |
|---|---|---|---|---|---|---|
| dashboards | id | varchar | 否 | — | 看板号（可按幂等键派生） | 主键 |
| dashboards | store | varchar | 否 | — | 门店 | 是 |
| dashboards | name | varchar | 否 | — | 看板名称 | 否 |
| dashboards | status | varchar | 否 | draft | draft / published | 否 |
| dashboards | version | integer | 否 | 1 | 发布版本 | 否 |
| dashboards | data | json | 否 | — | cards、published 快照、操作人、幂等键 | 否 |
| dashboards | created_at | timestamptz | 否 | now() | 创建时间 | 是 |

### B4. 需同步修改的地方

| # | 位置 | 服务于 | 说明 | 对应改动点 |
|---|---|---|---|---|
| 1 | `apps/api/app/db/models.py`、`apps/api/migrations/versions/016_analytics_dashboard.py` | F1–F3 | 看板表与 016 迁移（保护性降级） | 1 |
| 2 | `apps/api/app/services/analytics.py`、`apps/api/app/api/analytics.py` | F1 | 经营指标概览服务与接口（只读聚合） | 2 |
| 3 | `apps/api/app/services/analytics.py` | F2 | 区间趋势服务（上海日分组、90 天上限、非法 422） | 3 |
| 4 | `apps/api/app/services/dashboards.py`、`apps/api/app/api/analytics.py` | F3 | 看板配置/发布快照与 CSV 导出（不落盘） | 4 |
| 5 | `apps/api/app/services/role_mapping.py`、`apps/api/app/main.py`、`apps/api/tests/conftest.py`、`apps/api/tests/test_analytics_dashboard.py`、`apps/api/scripts/p6_acceptance.py`、`docs/05-工程实施.md`、`devhub/项目认知.md` | F1–F4 | 权限点 23→25、路由注册、TRUNCATE、专项测试、验收脚本与文档 | 5 |

### B5. 风险点

| # | 风险 | 影响功能 | 影响 | 应对 |
|---|---|---|---|---|
| 1 | 用预约预估或不完整数据当经营收入 | F1, F2 | 指标失真 | 金额仅取账本实收与实退，测试断言与预约价格解耦 |
| 2 | 聚合查询写库或产生副作用 | F1–F3 | 影响业务数据 | 只读查询；写审计事件除外；测试断言业务表计数不变 |
| 3 | 跨店或低权限身份看到经营数据 | F1–F3 | 数据泄漏 | 严格按 actor.store；角色与权限点校验；测试覆盖跨店与越权 |
| 4 | 新迁移影响既有迁移链 | F4 | 空库迁移用例失败 | 新表在 016 用 ORM checkfirst 创建，不塞进 001 ORIGINAL；跑空库 001→head 用例 |
| 5 | 权限点增加未同步默认映射 | F1–F3 | 旧默认行缺新权限 | 沿用 seed_defaults 同步逻辑并更新测试断言（23→25） |
| 6 | 范围膨胀为前端看板或真实模型预测 | F1–F4 | 周期与合规失控 | A5 明确不做；界面与模型另行立项授权 |

### B6. 回归范围

| 需回归的功能 | 原因 |
|---|---|
| 既有账本、预约、顾客经营、内容发布、工作流与角色权限 | 确认只读聚合未改变既有业务口径与接口语义 |
| 现有预约/身份/日程/护理/发布/人员权限/角色主数据/排班候补 | 确认改动无副作用 |
| 全量 pytest（当前基线 254 passed）、pip check、npm run build | 回归证据 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

---

## C. 技术方案（AI 填，人确认）★

### C1. 方案要点

1) 经营指标只读聚合：金额取 ledger_payments 与 ledger_refunds（区间内按上海日转换 created_at 过滤），订单数取 ledger_orders；预约按 appointments.start 的上海日与状态计数；顾客总数与风险分布沿用 P3 的 risk_of 规则（以今天上海日为准）；内容与发布计数取 marketing_contents 与 publish_records；工作流运行数取 workflow_runs（区间内）。绝不读预约预估金额、不写业务表。
2) 区间趋势：from/to 均为 YYYY-MM-DD，闭区间；缺省 to=today、from=to-29；倒置或格式错误 422；超过 90 天 422 TOO_LONG；按上海日分组，缺失日补零；同时返回区间汇总。
3) 看板：新增 dashboards 表并在 016 迁移创建（不依赖 001 ORIGINAL）；cards 为数组，每项含 metric（限定为 overview 返回的指标键）、title、order；校验 metric 合法、不能重复、最多 12 张卡；更新草稿或发布后修改回 draft；发布把当前 cards 固化到 data.published 并递增 version；原发布快照在 data.published 中保留供读取。
4) CSV 导出：POST /analytics/export 计算 overview 与 trends 后拼装 CSV 文本，响应头 text/csv; charset=utf-8，正文带 UTF-8 BOM；不写任何文件、不外发；写 analytics.exported 审计事件。
5) 权限点：新增 analytics.view（店长与前台）与 analytics.manage（仅店长），接入 role_mapping DEFAULTS 并同步默认行；美容师与顾客拒绝；共 25 权限点。
6) 测试 + 验收脚本 + 文档；默认不改前端；不接真实模型、不写业务表、不外发。

### C2. 为什么不选其他方案

| 被否决方案 | 否决原因 |
|---|---|
| 用预约预估金额计算经营收入 | 预估不等于实收；账本实收实退才是事实源 |
| 建定时汇总表或数据库视图/触发器 | 口径易分叉且引入写入与迁移复杂性；P6 只读聚合足够 |
| 接外部 BI 或数仓、自动分享外链 | 外发与外部依赖未经授权；重生态能力移出合并范围 |
| 接真实模型做经营预测 | 未授权预算与凭据；默认 stub |
| 前端看板拖拽界面与后端同批做 | 用户确认先 API+种子+验收脚本，界面按需后补 |

### C3. 新增 / 修改的文件清单（草稿，实现前核实）

| # | 文件 | 服务于 | 操作 | 说明 |
|---|---|---|---|---|
| 1 | `apps/api/app/db/models.py`、`apps/api/migrations/versions/016_analytics_dashboard.py` | F1–F3 | 修改/新增 | dashboards 表与 016 迁移 |
| 2 | `apps/api/app/services/analytics.py`、`apps/api/app/api/analytics.py` | F1, F2 | 新增 | 概览与趋势只读聚合、区间校验 |
| 3 | `apps/api/app/services/dashboards.py`、`apps/api/app/api/analytics.py` | F3 | 新增 | 看板草稿/发布与 CSV 导出 |
| 4 | `apps/api/app/services/role_mapping.py`、`apps/api/app/main.py`、`apps/api/tests/conftest.py` | F1–F4 | 修改 | 权限点 23→25、路由注册、TRUNCATE |
| 5 | `apps/api/tests/test_analytics_dashboard.py`、`apps/api/scripts/p6_acceptance.py` | F4 | 新增 | 专项测试与可重复验收脚本 |
| 6 | `docs/05-工程实施.md`、`devhub/项目认知.md` | F4 | 修改 | 功能地图与术语更新 |

## D. 改动点清单与工作日志 ★

### D1. 改动点清单

| 编号 | 功能编号 | 改动点 | 文件 | 负责人 | 自测 | 状态 |
|---|---|---|---|---|---|---|
| 1 | F1–F3 | 看板模型与 016 迁移（dashboards 表 + 索引 + 保护性降级，不依赖 001 列表） | `apps/api/app/db/models.py`、`apps/api/migrations/versions/016_analytics_dashboard.py` | dev-engineer | 已执行：Dashboard 模型 + 016 迁移（48 表，dashboards 表与索引，保护性降级） | ☑ |
| 2 | F1 | 经营指标概览服务与接口：账本实收实退、预约状态、顾客风险、内容与发布、工作流运行（只读） | `apps/api/app/services/analytics.py`、`apps/api/app/api/analytics.py` | dev-engineer | 已执行：analytics.py 概览只读聚合（账本实收实退、预约状态、顾客风险、内容/发布、工作流运行）；金额不读预约预估 | ☑ |
| 3 | F2 | 区间趋势服务与接口：上海日分组、闭区间、90 天上限、补零、非法 422 | `apps/api/app/services/analytics.py`、`apps/api/app/api/analytics.py` | dev-engineer | 已执行：analytics.trends 上海日分组、闭区间、缺省 30 天、最长 90 天、补零、非法/倒置 422 | ☑ |
| 4 | F3 | 看板配置/发布快照与 CSV 导出（不落盘、不外发、审计事件） | `apps/api/app/services/dashboards.py`、`apps/api/app/api/analytics.py` | dev-engineer | 已执行：dashboards.py 看板卡片校验（指标合法/不重复/最多 12 张）、草稿与发布快照版本；analytics.export_csv 返回 UTF-8 BOM CSV 文本并写审计事件，不落盘 | ☑ |
| 5 | F4 | 权限点接入、路由注册、专项测试、验收脚本、文档与回归证据 | `apps/api/app/services/role_mapping.py`、`apps/api/app/main.py`、`apps/api/tests/conftest.py`、`apps/api/tests/test_analytics_dashboard.py`、`apps/api/scripts/p6_acceptance.py`、`docs/05-工程实施.md`、`devhub/项目认知.md` | dev-engineer | 已执行：role_mapping 增 analytics.view/analytics.manage（共 25 权限点）；main 注册路由；conftest TRUNCATE 加 dashboards；test_analytics_dashboard.py 4 项；p6_acceptance.py exit 0；docs/05 与项目认知已更新 | ☑ |

### D2. 排序与并行规则

| 项 | 内容 |
|---|---|
| 预估总工作量 | 0.5 人天 |
| 实际工作量 | 0.5 人天 |
| 偏差与原因 | 与预估持平（快改直做，含 016 迁移、验收脚本、后台 PG 恢复与全量回归） |

**排序**：模型与迁移（1）→ 概览聚合（2）→ 趋势（3）→ 看板与导出（4）→ 权限/测试/文档（5）。共享模型与口径先行；3、4 在概览口径确定后可并行。

### D3. 验证

按 E2 执行；E5 由验证方回填。

### D4. 工作日志与断点 ★

**当前状态**

| 项 | 内容 |
|---|---|
| 当前段 | ☑A 需求　☑B 影响　☑C 方案　☑D 拆解　☑D 开发（快改直做）　☑E 测试上线（E5 已回填、用户终检通过）　☑F 回写 |
| 功能进度 | F1 ☑　F2 ☑　F3 ☑　F4 ☑（已终检） |
| 已完成改动点 | 5 / 5（已终检上线） |
| **下一步要做** | P6 已终检上线（2026-12-30）；蓝图七期全部上线，进入合并期总收尾与交付 |
| 阻塞点 | 无 |
| 挂起（原因 / 责任人 / 复核时点） | 无 |

**本次会话的临时决定**

| # | 决定 | 原因 | 何时需要复核 |
|---|---|---|---|
| 1 | 用户 2026-12-29 确认 P6 A 段与四项默认并选择继续走快改；主上下文直接实现并自验，未做独立互审 | 用户要求快速实现 | 后续如需正式互审可补审 |
| 2 | 经营指标只读聚合：金额仅取账本实收与实退、订单数取账本订单；预约按上海日与状态计数；顾客风险沿用 P3 的 risk_of；内容/发布/工作流按计数；不读预约预估、不写业务表、不建汇总表 | A8#1 确认口径；避免口径分叉与虚增 | 后续若需新指标按同一事实源扩展 |
| 3 | 趋势区间按上海日分组，from/to 闭区间，缺省 to=today、from=to-29；倒置/非法 422 INVALID_RANGE，超过 90 天 422 TOO_LONG；缺失日补零 | A8#2 确认口径 | 区间上限如调整需同步常量与测试 |
| 4 | dashboards 单表：cards 限定 METRIC_KEYS 且不重复、最多 12 张；更新已发布看板回 draft 但 data.published 快照保留；再次发布递增 version 并覆盖当前发布快照 | A8#3 确认口径 | 多版本并行发布如需要另立单 |
| 5 | 权限点 23→25：analytics.view（店长与前台）、analytics.manage（仅店长）；美容师与顾客拒绝；CSV 导出由 POST /analytics/export 返回 text/csv（UTF-8 BOM，不落盘、不外发）并写 analytics.exported 审计事件 | A8#4 确认口径 | 前台如需维护看板可再调权限点 |

**会话记录**

| 日期 | 完成 | 遗留 | 下一步 |
|---|---|---|---|
| 2026-12-29 | 按蓝图 P6 建草稿 TASK-20261229-08；A 段与 A8 默认项待确认 | A/B/C/D 草案待细化 | 用户确认后进入实现 |
| 2026-12-30 | 用户确认 P6 A 段与四项默认并要求快速实现；快改直做：新增 analytics.py / dashboards.py（服务）/ api/analytics.py / 016 迁移 / test_analytics_dashboard.py / p6_acceptance.py；改 models、role_mapping（25 权限点）、main、conftest、test_role_mapping 断言 | 定向 8 passed；验收脚本 exit 0；首次全量因本地 PG 被终止中断（0xC0000142），改为后台常驻数据库后重跑 258 passed；待用户终检 | 用户终检 → F 段回写 → 合并期收尾与交付 |
| 2026-12-30 | 用户终检通过；回写 F1–F5、E3 上线信息（上线审批人/日期 用户 2026-12-30）、验收人/日期，状态转「已上线」；补 exec-trace-list.md（快改口径：未做独立互审，自验记录备查）；重跑 check-brand/check-spec/check-change 与变更总表 | F4 遗留：前端看板界面、devhub/api 登记、指标常量、Docker Compose 轨复核、覆盖率、真实模型 stub | 合并期总收尾与交付（docs/06-合并期交付总览.md） |

**续做须知（给下一个会话的 AI）★**

| 规定字段 | 内容 |
|---|---|
| **必读文件清单** | 本单 A 段、讨论纪要 `IDEA-20261229-01`、蓝图 P6、`docs/05-工程实施.md`、`devhub/项目认知.md` |
| **上次临时决定编号** | 1–5 |
| **未闭环项指针** | 无（P6 已上线）；F4 遗留：前端界面、devhub/api 登记、Docker Compose 轨复核、覆盖率、真实模型 stub |

## E. 测试与上线（AI 填，人确认）

### E1. 测试要点

- F1：概览指标口径（账本实收实退与订单、预约状态、顾客风险、内容与发布、工作流运行）；金额与预约预估解耦；权限与跨店隔离；只读无副作用。
- F2：区间默认最近 30 天、闭区间、倒置/非法/超 90 天 422、缺日补零、结果确定。
- F3：看板卡片校验、草稿更新、发布快照与版本递增、发布后修改回草稿但原快照可读、跨店与权限；CSV 含 UTF-8 BOM、列头正确、不落盘。
- F4：全量 pytest、pip check、npm build、check-brand/spec/change、空库 001→head 迁移。

#### 必须回归

| 回归项 | 原因 |
|---|---|
| 全量 pytest（当前基线 254 passed，以最新为准） | 确认经营分析改动未破坏既有业务 |
| `npm run build` | 前端构建回归 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

### E2. 验证方式

| # | 验证项 | 服务于 | 操作步骤 | 预期结果 |
|---|---|---|---|---|
| 1 | 经营概览 | F1 | 启动本地 PG19（runtime/pgdata）→ 016 迁移 → 跑 tests/test_analytics_dashboard.py 与 p6_acceptance.py | 指标与真实事实一致；权限与跨店正确；业务表计数不变 |
| 2 | 区间趋势 | F2 | 跑同测试与验收脚本 | 默认 30 天、闭区间、补零正确；非法与超 90 天 422 |
| 3 | 看板与导出 | F3 | 跑同测试与验收脚本 | 卡片校验与发布版本正确；发布后修改不影响快照；CSV 带 BOM 且不落盘 |
| 4 | 后端全量回归 | F4 | `apps/api` qiyu 环境 `python -m pytest -q` | 全量通过（基线 254+，0 failed） |
| 5 | 前端构建 | F4 | `apps/web` `npm run build` | 通过 |
| 6 | 品牌与机械门禁 | F4 | check-brand / check-spec / check-change | 退出码 0 |
| 7 | 迁移链 | F4 | 空库 001→head 迁移用例 | 通过，已有记录保留 |

### E3. 上线信息

| 项 | 内容 |
|---|---|
| 变更类型 | ☑ 纯代码　☑ 含配置　☑ 含表结构（新增迁移 016）　☑ 含数据（仅权限点默认映射补 analytics.view / analytics.manage） |
| 是否需要停机 | 否（本机开发态，迁移 016 已分别执行于开发库与测试库） |
| 数据库脚本 | apps/api/migrations/versions/016_analytics_dashboard.py（revision 016，down_revision 015，保护性降级：有看板数据时拒绝） |
| 配置变更 | 无环境变量变更；role_mapping 默认映射新增 analytics.view / analytics.manage（共 25 个权限点） |
| 灰度策略 | 不适用（本机开发环境，仅 127.0.0.1；非生产发布） |
| 观察指标 | pytest 258 passed；npm build 通过；check-brand 0 命中；p6_acceptance.py exit 0 |
| 上线顺序 | 016 迁移（已执行）→ 经营分析/看板服务与 API、权限点 → 全量回归与验收脚本 → 用户终检 |
| **本批次交付哪些功能** | F1 经营指标概览、F2 区间趋势与对比、F3 看板配置与导出、F4 经营分析验收与回归 |
| **上线审批人 / 日期** | 用户 / 2026-12-30 |

> 口径说明：本单按用户「快速实现」指示走快改口径（流程契约 0.19），未做独立互审；本表「已上线」指本机交付并终检通过，不等同生产部署、真实模型或外部发布。

### E4. 回滚方案

| 项 | 内容 |
|---|---|
| 回滚方式 | 停本地 API/前端；016 迁移 downgrade（保护性：有看板数据时拒绝并要求备份）；恢复上一版本代码 |
| 回滚步骤 | 停服务 → alembic downgrade 015 或从备份恢复 → 恢复代码 → 重跑回归 |
| 数据回滚 | 仅虚构数据；dashboards 表可重建；不涉及原 B 数据 |
| 回滚决策人 | 用户 |
| 回滚判定条件 | 指标口径与既有事实不一致、既有回归大面积失败且无法快速修复 |

### E5. 执行结果（验证后回填）★

| 项 | 结果 |
|---|---|
| 定向测试 | tests/test_role_mapping.py + tests/test_analytics_dashboard.py：8 passed in 9.10s（runtime/logs/p6-targeted.log） |
| 单测（全量） | apps/api qiyu 环境 python -m pytest -q：**258 passed in 341.77s**（254 基线 + 4 新增；runtime/logs/pytest-p6-full2.log） |
| 前端构建 | apps/web npm run build：NPM_BUILD_EXIT=0（runtime/logs/web-build-p6.log；本期未改前端） |
| 迁移 | 开发库 qiyu 与测试库 qiyu_test 均 alembic upgrade head 至 016 成功（48 张表；dashboards 已建）；空库 001→head 用例含在全量 258 项中 |
| 验收脚本 | python scripts/p6_acceptance.py：ACCEPT_EXIT=0（runtime/logs/p6-acceptance.log）：概览 ordersCount=1 / paidFen=10000 / refundedFen=4000 / netFen=6000 / appointmentsTotal=1 / contentsTotal=1 / contentsApproved=1 / publishRecordsTotal=1 / workflowRunsTotal=1，相对基线各项增量一致；趋势默认 30 天（from 2026-12-01 到 2026-12-30）且 totals 与概览一致；倒置区间 422 INVALID_RANGE、超 90 天 422 TOO_LONG、恰好 90 天 200；看板草稿发布 v1 → 修改回 draft（publishedVersion 仍为 1）→ 再发布 v2；导出 bytes=1260、指标行 22、趋势行 30、带 UTF-8 BOM、前台导出 200；顾客/美容师查看与导出 403、前台查看 200 但创建 403、跨店看板 404 |
| 静态/机械扫描 | bash scripts/check-brand.sh exit 0（0 命中，豁免仅讨论纪要）；check-spec.sh exit 0；check-change.sh exit 0 |
| E2 逐项 | #1 经营概览：通过；#2 区间趋势：通过；#3 看板与导出：通过；#4 后端全量回归：通过；#5 前端构建：通过；#6 品牌与机械门禁：通过；#7 迁移链：通过 |
| 未通过项 | 无 |
| 执行人 / 日期 | lead（快改口径实现方自验）/ 2026-12-30 |

说明：首次全量回归在运行中因本地 PostgreSQL 实例被连带终止（pg.log 记录 startup process was terminated by exception 0xC0000142）而中断，非测试断言失败；改为后台常驻数据库实例（win-bash-61a71cc459914f38）后重跑全量 258 passed。

---

## F. 回写（上线后填，AI 与人对齐）

### F1. 实际与方案的差异

| # | 差异 | 原因 |
|---|---|---|
| 1 | 经营指标只读聚合：金额仅取账本实收与实退、不读预约预估；预约按上海日与状态计数；顾客风险沿用 P3 的 risk_of；内容/发布/工作流按计数；不写业务表 | A8#1 确认口径，避免口径分叉与虚增 |
| 2 | 趋势按上海日分组、闭区间、缺省最近 30 天、最长 90 天、缺日补零；倒置/非法 422 INVALID_RANGE，超限 422 TOO_LONG | A8#2 确认口径 |
| 3 | dashboards 单表：cards 限定指标键、不重复、最多 12 张；发布固化 data.published 快照并递增 version；发布后修改回 draft 但原发布快照保留 | A8#3 确认口径 |
| 4 | 权限点 23→25：analytics.view（店长与前台）、analytics.manage（仅店长）；美容师与顾客拒绝 | A8#4 确认口径 |
| 5 | CSV 导出为 POST /analytics/export 返回 text/csv（UTF-8 BOM），指标行 22 + 空行 + 趋势行，不落盘、不外发，写 analytics.exported 审计事件 | 响应返回不落盘；审计可追溯 |
| 6 | 未改前端；未做经营看板界面 | 用户确认 A8#4 先 API+种子+验收脚本，界面按需后补 |

### F2. 功能完成情况 ★

| 功能 | 交付情况 | 验收结果 | 备注 |
|---|---|---|---|
| F1 经营指标概览 | ✅ 已交付 | 通过 | /analytics/overview 只读聚合；金额取账本实收实退；跨店与权限隔离；业务表计数不变 |
| F2 区间趋势与对比 | ✅ 已交付 | 通过 | /analytics/trends 上海日分组、闭区间、30 天缺省、90 天上限、缺日补零、非法/倒置 422 |
| F3 看板配置与导出 | ✅ 已交付 | 通过 | /dashboards 草稿/更新/发布快照版本；/analytics/export CSV 带 BOM 不落盘；权限与跨店正确 |
| F4 经营分析验收与回归 | ✅ 已交付 | 通过 | 定向 8 passed；全量 258 passed in 341.77s；npm build 通过；p6_acceptance.py exit 0；check-brand/spec/change exit 0 |

**未交付的功能如何处理**：☐ 顺延到新变更单 ______　☐ 取消（无未交付功能）
**验收不通过的功能如何处理**：☐ 回 D 段返工（无）

### F3. 文档同步

- [x] 功能地图已更新（docs/05-工程实施.md 新增「经营分析与看板（P6）」与当前状态）
- [x] 项目规范已更新（若需：本期未改规范正文；docs/05 已同步）
- [ ] 接口文档已更新（devhub/api 未登记 /analytics 与 /dashboards 端点，记 F4 遗留）
- [x] 本变更单状态已改为「已上线」
- [x] 验收人 / 日期已填写
- [x] 变更总表.md 已重新生成

### F4. 遗留问题

| # | 问题 | 严重度 | 归宿 |
|---|---|---|---|
| 1 | 前端经营看板界面未做（A8#4 界面按需后补） | 低 | 新变更单（界面按需） |
| 2 | devhub/api 未登记 /analytics 与 /dashboards 端点 | 低 | 新变更单（文档同步） |
| 3 | 指标键固定 22 个、看板最多 12 张卡、趋势区间上限 90 天为常量；不接外部 BI 或数仓 | 低 | 新变更单（按需配置化/扩展） |
| 4 | 待复核项延续：Docker Compose 轨未实跑、覆盖率未统计、真实模型仍 stub（BananaRouter 凭据 401 未联调）；前置各单遗留（P1 演示前台账号、P2a–P5 前端界面、devhub/api 端点登记等） | 中 | 新变更单 / 环境就绪后复核（见 docs/06 合并期交付总览） |

### F5. 本次学到的

| # | 教训 | 下次注意 |
|---|---|---|
| 1 | 本地 PostgreSQL 在前台 shell 超时被终止时会连带被杀（pg.log 记 startup process was terminated by exception 0xC0000142），长跑全量会中途连接断开 | 跑长测试时用后台常驻方式启动数据库与 pytest，并从 pg.log 判断中断原因而非误判为测试失败 |
| 2 | 只读聚合必须用业务表计数断言固化（Appointment/Task/FollowUpTask/LedgerOrder/MarketingContent/WorkflowRun/Dashboard 不变），导出写审计事件除外 | 合规与无副作用边界用断言守住 |
| 3 | CSV 导出用 UTF-8 BOM 便于 Excel 正确显示中文；导出只返回响应文本，不落盘、不外发 | 导出类接口显式校验 BOM、列头与行数 |
| 4 | 区间类接口要覆盖边界：90 天恰好通过、91 天拒绝、倒置拒绝、非法日期拒绝、缺日补零、跨月与默认区间 | 日期区间作为一等用例矩阵 |
| 5 | 每次新增权限点都要同步 PERMISSIONS、DEFAULTS、seed_defaults 同步逻辑与测试断言（本次 23→25） | 权限点变更当作跨模块事项检查清单逐项核对 |
