# TASK-20261229-05 P3 客户经营与留存：客户画像、随访许可与流失风险

| 项 | 内容 |
|---|---|
| 变更编号 | TASK-20261229-05 |
| 变更标题 | P3 客户经营与留存：客户画像、随访许可与流失风险 |
| 提出人 / 日期 | 用户 / 2026-12-29 |
| 优先级 | P1 |
| 变更级别 | L3 |
| 目标迭代 | v3.0 合并 P3 |
| 期望上线 | 待定（本机运行与验收，不等同生产上线） |
| 状态 | 已上线 |
| 关联变更单 | 来源：IDEA-20261229-01 与合并蓝图 P3；前置：TASK-20261229-01/02/03/04（均已上线）；后续：P4–P6 |
| 验收人 / 日期 | 用户 / 2026-12-29 |
| 所属模块（建议） | 客户 / 客户经营与留存 |
| 模板版本 | V1.18 |

## L0. 当前态

| 项 | 内容 |
|---|---|
| 当前阶段 | 已上线（2026-12-29 用户终检通过；快改口径实现并自验） |
| 执行目标（预算） | 预估 50 min · 估算 token 32 万（量级） · 依据 5 改动点 / 约 13 文件 / C 段已填 · 余量 — · 最省路线：快改直做（只读聚合 + 许可/随访 + 风险提示 + 测试 + 验收脚本） |
| 本次要做 / 下一步 | P4 获客内容与发布已建草稿 TASK-20261229-06（待用户确认 A 段与 A8 默认项） |
| 未完成改动点 | 无（D1 5/5，已终检上线） |
| 最近临时决定 | 见 D4（#1 走快改；#2 只读聚合不建画像历史表；#3 contactPrefs 存 people.data；#4 随访草稿 follow_up_tasks 与 013 迁移；#5 17 权限点与 45/60/90 天阈值） |
| 阻塞 / 挂起 | 无；F4 遗留：客户经营前端界面未做、devhub/api 未登记 /customers 与 /follow-ups 与 /retention、联系许可仅本地台账未接真实渠道、Docker Compose 轨复核、覆盖率、真实模型 stub |
| 必读指针 | `devhub/ideas/IDEA-20261229-01-美业合并与品牌重塑/idea-info.md` · 旧归档蓝图第 5.1/8 节 P3（`D:/work/salon/old-archive/a-devhub-refs/`）· `docs/05-工程实施.md` · `devhub/项目认知.md` |

## A. 需求（AI 起草，人确认）

### A0. 需求的来源（人给）

形态：☑ 有结论的需求　☐ 客户的诉求
来源出处：讨论纪要 `IDEA-20261229-01` 与合并蓝图 P3「客户经营与留存」；用户 2026-12-29 在 P2b 终检通过后选择「通过终检：回写 F1–F5 并转已上线，随后进入 P3 客户经营与留存」。

目标与结论：以 A 统一底座建立客户经营与留存能力：按门店与身份只读聚合既有预约、护理记录与交易账本形成客户画像与到店/消费历史；登记联系许可与拒联（尊重拒联、默认不允许营销）；生成站内随访草稿（仅待确认、不外发、幂等）；按纯规则做流失风险分层与留存建议（只提示不营销）；不迁原 B SQLite 客户数据、不接真实模型、不自动外发；保留既有回归。

### A1. 要什么（AI 起草，人确认）

要形成可验收的客户经营基线：① 顾客清单、画像与历史汇总（余额/次卡、偏好、完成服务与实收实退汇总，身份与门店隔离）；② 联系许可/拒联/人工接管登记与审计，拒联后随访草稿不可生成或不可发送；③ follow_up_tasks 表与随访草稿登记/列表/确认/取消（站内、不外发、幂等）；④ 流失风险分层（按最近完成服务/到店与今天差值）与留存建议清单；⑤ 权限点、种子/测试/验收脚本与文档；默认不改前端（按需后补）。

### A2. 为什么（业务价值）（AI 起草，人确认）

A 已有预约、护理记录、交易账本与角色主数据，但缺少统一的客户画像与留存视图：不做 P3，P4 获客与 P6 看板缺少客户维度事实源，也无法在合规前提下记录联系许可；拒联必须被尊重，否则后续营销存在越界风险。

### A3. 功能清单 ★

| 功能编号 | 功能名称 | 一句话说明 | 优先级 | 可独立上线 | 依赖功能 | 交付批次 |
|---|---|---|---|---|---|---|
| F1 | 客户画像与到店历史 | 本店顾客清单、画像与到店/服务/收付历史汇总（只读聚合既有数据） | P1 | 否 | — | 批次1 |
| F2 | 联系许可与随访草稿 | 登记营销许可/拒联/人工接管；生成站内随访草稿（仅待确认、不外发、幂等） | P1 | 否 | F1 | 批次1 |
| F3 | 流失风险与留存建议 | 按规则分层并给出留存建议清单（只提示不营销） | P1 | 否 | F1 | 批次1 |
| F4 | 客户经营验收与回归 | 专项测试、验收脚本、全量回归与文档证据 | P1 | 否 | F1, F2, F3 | 批次1 |

**交付批次**

| 批次 | 包含功能 | 处理方式 |
|---|---|---|
| 批次1（本次上线） | F1、F2、F3、F4 | 本变更单内完成 |

### A4. 验收标准（按功能分组）★

#### F1（客户画像与到店历史）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本店店长/前台具备 customer.read | 查询本店顾客清单、画像与历史汇总 | 返回画像、余额/次卡与到店/实收实退汇总；不含密码等敏感字段；金额来自账本实收实退而非预约预估 |
| 2 | 顾客本人身份 | 查询本人画像与历史 | 仅返回本人数据，不含内部备注与他人数据 |
| 3 | 其他门店身份或美容师 | 查询本店顾客画像 | 服务端拒绝（403 或 404），不泄漏跨店数据 |

#### F2（联系许可与随访草稿）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 顾客未登记拒联 | 店长/前台登记随访草稿 | 草稿落库为 draft，幂等；默认不允许营销，不自动发送、不外发 |
| 2 | 顾客已登记拒联 | 生成随访草稿或确认发送 | 服务端拒绝（不可创建或不可标记可发送）；拒联登记生效并留审计 |
| 3 | 美容师或顾客身份 | 登记许可或创建随访草稿 | 服务端拒绝（403） |

#### F3（流失风险与留存建议）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 存在完成服务与账本记录 | 查询流失风险分层与留存建议 | 按最近完成服务或到店日与今天（上海日）差值分层（watch/risk/churn）；建议只提示，不自动营销、不外发 |
| 2 | 非本店或无权身份 | 查询留存清单 | 服务端拒绝，不泄漏跨店数据 |

#### F4（客户经营验收与回归）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本期改动完成 | 跑全量 pytest、pip check、npm run build、check-brand/spec/change | 全部通过；旧品牌扫描 0 命中（豁免仅讨论纪要） |
| 2 | 迁移 013 已执行 | 空库 001→head 迁移与降级保护 | 迁移链兼容，已有记录保留 |

### A5. 明确不做什么

| 不做的事 | 原因 |
|---|---|
| 不做自动营销群发、自动外发（微信/短信/私信）；随访只落站内待确认草稿 | 外发需单独授权与真实渠道；拒联必须尊重 |
| 不做真实模型生成（文案仅规则/模板占位）；不接真实模型 | 本机开发态，预算未授权 |
| 不迁原 B 的 SQLite 客户数据、不引入 Node 运行 | 蓝图数据边界；纯规则迁 Python |
| 不做交易账本、预约排班新规则，只读聚合既有数据 | 属 P2a/P2b，已完成不重复 |
| 不改既有预约/账本接口语义；不扣款扣次 | 回归风险控制 |
| 不接支付、不对外发布、不收费；默认不改前端 | 本机开发态 |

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
| 1 | 客户画像与历史口径 | 新增表 / 字段 | 用户 | 已确认：只读聚合既有 appointments/care_records/ledger_orders/payments/refunds 与 people.data；画像标签存 people.data.customerProfile；不新增画像历史表 |
| 2 | 联系许可与拒联存放 | 权限 / 新增表 / 字段 | 用户 | 已确认：people.data.contactPrefs（allowMarketing 默认 false、denied、deniedAt、manualTakeover、note）；拒联后随访草稿不可创建或不可标记可发送 |
| 3 | 随访草稿形态 | 新增表 / 字段 · 外部依赖 / 异步 | 用户 | 已确认：新建 follow_up_tasks 表（迁移 013），仅站内待确认草稿（draft/confirmed/ignored/cancelled），不自动外发，幂等键 |
| 4 | 流失风险口径与权限 | 上限 / 阈值 · 权限 | 用户 | 已确认：纯规则分层（最近完成服务或到店日与今天差值：watch ≥45 / risk ≥60 / churn ≥90 天）；新增 customer.manage 与 retention.view（店长与前台，共 17 权限点）；前端按需后补 |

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
| 客户画像与历史聚合 | F1 | 只读聚合预约/护理/账本与顾客 data；身份与门店隔离 |
| 联系许可与随访草稿 | F2 | 许可/拒联与人工接管标记；follow_up_tasks 表与迁移 013 |
| 流失风险与留存建议 | F3 | 纯规则分层与建议清单；只提示 |
| 权限与入口 | F1–F3 | role_mapping 增加 customer.manage / retention.view；注册路由 |
| 测试与文档 | F4 | 专项测试、验收脚本、全量回归、功能地图/认知更新 |

### B2. 涉及接口

| 接口 | 服务于 | 变更类型 | 是否破坏兼容 | 处理方式 |
|---|---|---|---|---|
| `GET /customers` | F1 | 新增 | 否 | 本店顾客清单（含基础画像与风险标签，只读） |
| `GET /customers/{id}/profile` | F1 | 新增 | 否 | 顾客画像（余额/次卡/偏好/许可状态）与最近摘要 |
| `GET /customers/{id}/history` | F1 | 新增 | 否 | 到店/服务/收付历史汇总（只读聚合） |
| `POST /customers/{id}/contact-prefs` | F2 | 新增 | 否 | 登记营销许可/拒联/人工接管（审计） |
| `GET /follow-ups`、`POST /follow-ups`、`POST /follow-ups/{id}/confirm`、`POST /follow-ups/{id}/cancel` | F2 | 新增 | 否 | 随访草稿列表/创建/确认/取消；不自动外发 |
| `GET /retention/risks`、`GET /retention/suggestions` | F3 | 新增 | 否 | 流失风险分层与留存建议（只提示） |
| 现有接口 | F4 | 保留 | 否 | 回归验证，不改语义 |

### B3. 涉及数据表

| 表名 | 服务于 | 变更类型 | 数据量级 | 是否需要迁移 |
|---|---|---|---|---|
| `follow_up_tasks`（新建） | F2 | 新建表 | 小～中 | 是：013_customer_retention.py（revision 013 / down_revision 012） |
| `people`（现有） | F1, F2 | 不改结构；扩展 people.data.customerProfile 与 contactPrefs | 中 | 否 |
| `role_mappings`（现有） | F1–F3 | 新增权限点种子（customer.manage / retention.view） | 小 | 否（数据种子） |

**字段级设计**（L3 强制，草稿）

| 表 | 字段 | 类型 | 可空 | 默认值 | 注释 | 是否加索引 |
|---|---|---|---|---|---|---|
| follow_up_tasks | id | varchar | 否 | — | 随访号（可用幂等键派生） | 主键 |
| follow_up_tasks | store | varchar | 否 | — | 门店 | 是 |
| follow_up_tasks | customer | varchar | 否 | — | 顾客（本店） | 是 |
| follow_up_tasks | kind | varchar | 否 | — | 随访类型（care/recall/manual） | 否 |
| follow_up_tasks | status | varchar | 否 | draft | draft / confirmed / ignored / cancelled | 否 |
| follow_up_tasks | due_date | varchar(10) | 是 | — | 计划日期 | 否 |
| follow_up_tasks | data | json | 否 | — | 摘要、操作人、幂等键、结果 | 否 |
| follow_up_tasks | revision | integer | 否 | 1 | 版本 | 否 |
| follow_up_tasks | created_at | timestamptz | 否 | now() | 创建时间 | 是 |

### B4. 需同步修改的地方

| # | 位置 | 服务于 | 说明 | 对应改动点 |
|---|---|---|---|---|
| 1 | `apps/api/app/services/customer_profile.py`、`app/api/customer_profile.py`（拟） | F1 | 画像与历史只读聚合接口，身份与门店隔离 | 1 |
| 2 | `apps/api/app/db/models.py`、`migrations/versions/013_customer_retention.py` | F2 | follow_up_tasks 表与 013 迁移（保护性降级） | 2 |
| 3 | `apps/api/app/services/retention.py`、`app/api/retention.py`（拟） | F2, F3 | 联系许可/拒联、随访草稿、风险分层与留存建议 | 3, 4 |
| 4 | `apps/api/app/services/role_mapping.py`、`app/main.py`、`tests/conftest.py` | F1–F4 | 权限点 customer.manage / retention.view；注册路由；TRUNCATE 加 follow_up_tasks | 5 |
| 5 | `apps/api/tests/test_customer_retention.py`、`scripts/p3_acceptance.py`、`docs/05-工程实施.md`、`devhub/项目认知.md` | F1–F4 | 专项测试、验收脚本、文档与证据 | 5 |

### B5. 风险点

| # | 风险 | 影响功能 | 影响 | 应对 |
|---|---|---|---|---|
| 1 | 拒联后仍生成可发送随访 | F2 | 越界营销风险 | 服务端创建/确认时复核 contactPrefs.denied；测试断言拒联被拒 |
| 2 | 把预约预估或账本金额重复统计 | F1, F3 | 数据失真 | 历史只读聚合账本实收与实退，不读预约预估；文档口径写明 |
| 3 | 新迁移影响既有迁移链 | F4 | 空库迁移用例失败 | 新表在 013 用 ORM checkfirst 创建，不塞进 001 ORIGINAL；跑空库 001→head 用例 |
| 4 | 权限点增加未同步默认映射 | F1–F3 | 旧默认行缺新权限 | 沿用 seed_defaults 同步逻辑并更新测试断言（15→17） |
| 5 | 范围膨胀为自动营销或真实模型 | F2, F3 | 越权外发与费用 | A5 明确只提示不外发；不接真实模型 |

### B6. 回归范围

| 需回归的功能 | 原因 |
|---|---|
| 现有预约/身份/日程/护理/发布/人员权限/角色主数据/交易账本/排班候补 | 确认客户经营改动无副作用 |
| 全量 pytest（当前基线 243 passed）、pip check、npm run build | 回归证据 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

---

## C. 技术方案（AI 填，人确认）★

### C1. 方案要点

1) 顾客画像与历史只读聚合：从 appointments/care_records/ledger_orders/ledger_payments/ledger_refunds 与 people.data（余额、次卡、偏好）读取，不新建画像历史表；画像标签写 people.data.customerProfile；严格按门店与身份过滤（店长/前台看本店；顾客仅本人；美容师拒绝或仅本人服务范围）。
2) 联系许可：people.data.contactPrefs（allowMarketing 默认 false、denied、deniedAt、manualTakeover、note），由店长/前台登记并写审计；拒联后随访草稿不可创建或不可标记可发送。
3) 随访草稿：新建 follow_up_tasks 表并在 013 迁移创建（不依赖 001 ORIGINAL）；状态 draft/confirmed/ignored/cancelled；幂等键派生 ID；只站内草稿，不自动发送、不外发。
4) 流失风险：纯规则按最近一次完成服务或到店日（无则以建档日）与今天（上海日）差值分层（watch ≥45 天、risk ≥60 天、churn ≥90 天为常量）；留存建议为只读提示清单，不自动营销。
5) 权限点：新增 customer.manage 与 retention.view（复用已有 customer.read），接入 role_mapping DEFAULTS 并同步默认行；店长与前台拥有，美容师与顾客拒绝；共 17 权限点。
6) 审计复用 events（customer.prefs.updated / followup.created / followup.cancelled / followup.confirmed）。
7) 测试+验收脚本+文档；默认不改前端；不接真实模型、不外发。

### C2. 为什么不选其他方案

| 被否决方案 | 否决原因 |
|---|---|
| 新建独立客户画像表并复制预约/账本数据 | 与既有模型重复且易造成金额重复计数；只读聚合更稳 |
| 用预约预估金额当消费或收入 | 预估不等于实收；历史只读聚合账本实收与实退 |
| 随访草稿自动外发或自动群发 | 违反 A5 与拒联合规；外发需单独授权与真实渠道 |
| 在 Node 边车保留原 B 客户留存规则 | 违反 D 混合（纯规则当期内迁 Python） |
| 本期先做前端客户经营界面 | 用户确认先 API+种子+验收脚本，界面按需后补 |

### C3. 新增 / 修改的文件清单（草稿，实现前核实）

| # | 文件 | 服务于 | 操作 | 说明 |
|---|---|---|---|---|
| 1 | `apps/api/app/services/customer_profile.py` | F1 | 新增 | 画像与历史只读聚合 |
| 2 | `apps/api/app/api/customer_profile.py` | F1 | 新增 | /customers 与画像/历史接口 |
| 3 | `apps/api/app/services/retention.py`、`apps/api/app/api/retention.py` | F2, F3 | 新增 | 联系许可、随访草稿、风险分层与建议 |
| 4 | `apps/api/app/db/models.py`、`apps/api/migrations/versions/013_customer_retention.py` | F2 | 修改/新增 | follow_up_tasks 表与 013 迁移 |
| 5 | `apps/api/app/services/role_mapping.py`、`apps/api/app/main.py`、`apps/api/tests/conftest.py` | F1–F4 | 修改 | 权限点 15→17、注册路由、TRUNCATE |
| 6 | `apps/api/tests/test_customer_retention.py`、`apps/api/scripts/p3_acceptance.py` | F4 | 新增 | 专项测试与可重复验收脚本 |
| 7 | `docs/05-工程实施.md`、`devhub/项目认知.md` | F4 | 修改 | 功能地图与术语更新 |

## D. 改动点清单与工作日志 ★

### D1. 改动点清单

| 编号 | 功能编号 | 改动点 | 文件 | 负责人 | 自测 | 状态 |
|---|---|---|---|---|---|---|
| 1 | F1 | 客户画像与历史只读聚合（含清单/画像/历史接口），身份与门店隔离 | `apps/api/app/services/customer_profile.py`、`apps/api/app/api/customer_profile.py` | dev-engineer | 已执行：customer_profile.py 只读聚合（清单/画像/历史；店长与前台看本店、顾客仅本人、美容师与跨店拒绝）；金额取账本实收实退；不含内部护理备注 | ☑ |
| 2 | F2 | 随访草稿表与 013 迁移（保护性降级） | `apps/api/app/db/models.py`、`apps/api/migrations/versions/013_customer_retention.py` | dev-engineer | 已执行：FollowUpTask 模型 + 013 迁移（follow_up_tasks 表 + 索引，保护性降级）；开发库与测试库升级至 013（41 表） | ☑ |
| 3 | F2 | 联系许可/拒联与随访草稿服务及 API（站内待确认、不外发、幂等） | `apps/api/app/services/retention.py`、`apps/api/app/api/retention.py` | dev-engineer | 已执行：retention.py 联系许可/拒联（审计 customer.prefs.updated）与随访草稿（创建/列表/确认/取消；幂等；拒联 409 CONTACT_DENIED；不外发） | ☑ |
| 4 | F3 | 流失风险分层与留存建议（纯规则，只提示） | `apps/api/app/services/retention.py`、`apps/api/app/api/retention.py` | dev-engineer | 已执行：retention.py 流失风险分层（45/60/90）与留存建议（拒联仅人工回访提示，canAutoDraft）；只读只提示 | ☑ |
| 5 | F4 | 权限点接入、专项测试、验收脚本、文档与回归证据 | `apps/api/app/services/role_mapping.py`、`apps/api/app/main.py`、`apps/api/tests/conftest.py`、`apps/api/tests/test_customer_retention.py`、`apps/api/scripts/p3_acceptance.py`、`docs/05-工程实施.md`、`devhub/项目认知.md` | dev-engineer | 已执行：role_mapping 增 customer.manage/retention.view（共 17 权限点）；main 注册两路由；conftest TRUNCATE 加 follow_up_tasks；test_customer_retention.py 3 项；p3_acceptance.py exit 0；docs/05 与项目认知已更新 | ☑ |

### D2. 排序与并行规则

| 项 | 内容 |
|---|---|
| 预估总工作量 | 0.5 人天 |
| 实际工作量 | 0.5 人天 |
| 偏差与原因 | 与预估持平（快改直做，含 013 迁移、验收脚本、测试夹具修复与全量回归） |

**排序**：画像与历史（1）→ 模型与迁移（2）→ 许可/随访与风险（3、4）→ 权限/测试/文档（5）。共享模型与权限先行；3、4 在模型确定后可并行。

### D3. 验证

按 E2 执行；E5 由验证方回填。

### D4. 工作日志与断点 ★

**当前状态**

| 项 | 内容 |
|---|---|
| 当前段 | ☑A 需求　☑B 影响　☑C 方案　☑D 拆解　☑D 开发（快改直做）　☑E 测试上线（E5 已回填、用户终检通过）　☑F 回写 |
| 功能进度 | F1 ☑　F2 ☑　F3 ☑　F4 ☑（已终检） |
| 已完成改动点 | 5 / 5（已终检上线） |
| **下一步要做** | P3 已终检上线（2026-12-29）；下一步 P4 获客内容与发布（TASK-20261229-06 草稿，待确认 A 段） |
| 阻塞点 | 无 |
| 挂起（原因 / 责任人 / 复核时点） | 无 |

**本次会话的临时决定**

| # | 决定 | 原因 | 何时需要复核 |
|---|---|---|---|
| 1 | 用户 2026-12-29 确认 A 段与四项默认并选择继续走快改；主上下文直接实现并自验，未做独立互审 | 用户要求快速实现 | 后续如需正式互审可补审 |
| 2 | 客户画像与历史只读聚合既有预约、已发布护理记录、账本实收实退与 people.data；不新建画像历史表，金额不读预约预估 | A8#1 确认口径；避免重复建模与虚增 | 后续若需历史快照性能优化再评估 |
| 3 | 联系许可/拒联存 people.data.contactPrefs；拒联后随访草稿创建与确认均 409 CONTACT_DENIED；拒联状态下尝试开启营销许可 422 | A8#2 确认口径；拒联必须被尊重 | 后续接入真实营销渠道前复核 |
| 4 | 随访草稿只落 follow_up_tasks（draft/confirmed/ignored/cancelled）站内状态；不自动外发；同请求键与同顾客/类型/日期/摘要草稿均幂等返回同记录 | A8#3 确认口径与外发禁令 | 后续外发需单独立项授权 |
| 5 | 流失分层阈值 45/60/90 天为常量（按最近到店或完成服务日与今天上海日差值）；无到店记录 riskLevel=none 不计分；权限点 15→17（customer.manage/retention.view，店长与前台） | A8#4 确认口径；按门店隔离 | 阈值未来可配置时改为配置项 |

**会话记录**

| 日期 | 完成 | 遗留 | 下一步 |
|---|---|---|---|
| 2026-12-29 | 按蓝图 P3 建草稿 TASK-20261229-05；A 段与 A8 默认项待确认 | A/B/C/D 草案待细化 | 用户确认后进入实现 |
| 2026-12-29 | 用户确认 P3 A 段与四项默认并要求快速实现；快改直做：新增 customer_profile.py（服务+API）/ retention.py（服务+API）/ 013 迁移 / test_customer_retention.py / p3_acceptance.py；改 models、role_mapping（17 权限点）、main、conftest、test_role_mapping 断言 | 首次定向 2 失败已修（随访去重分支、夹具补齐 service_started_at/completed_at、自建顾客 ID 改 C3P 避与种子冲突）；全量 246 passed；待用户终检 | 用户终检 → F 段回写 → 进入 P4 |
| 2026-12-29 | 用户终检通过；回写 F1–F5、E3 上线信息（上线审批人/日期 用户 2026-12-29）、验收人/日期，状态转「已上线」；补 exec-trace-list.md（快改口径：未做独立互审，自验记录备查）；重跑 check-brand/check-spec/check-change 与变更总表 | F4 遗留：客户经营前端界面、devhub/api 登记、联系许可仅本地台账、Docker Compose 轨复核、覆盖率、真实模型 stub | 建 P4 获客内容与发布草稿（TASK-20261229-06） |

**续做须知（给下一个会话的 AI）★**

| 规定字段 | 内容 |
|---|---|
| **必读文件清单** | 本单 A 段、讨论纪要 `IDEA-20261229-01`、蓝图 P3、`docs/05-工程实施.md`、`devhub/项目认知.md` |
| **上次临时决定编号** | 1–5 |
| **未闭环项指针** | 无（P3 已上线） |

## E. 测试与上线（AI 填，人确认）

### E1. 测试要点

- F1：清单/画像/历史只读聚合；店长与前台看本店、顾客仅本人、美容师与跨店拒绝；金额取账本实收实退；不含敏感字段。
- F2：许可/拒联登记与审计；拒联后随访草稿不可创建或不可标记可发送；随访草稿幂等、确认/取消；不外发。
- F3：分层规则边界（45/60/90 天）、建议只提示；越权与跨店拒绝。
- F4：全量 pytest、pip check、npm build、check-brand/spec/change、空库 001→head 迁移。

#### 必须回归

| 回归项 | 原因 |
|---|---|
| 全量 pytest（当前基线 243 passed，以最新为准） | 确认客户经营改动未破坏既有业务 |
| `npm run build` | 前端构建回归 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

### E2. 验证方式

| # | 验证项 | 服务于 | 操作步骤 | 预期结果 |
|---|---|---|---|---|
| 1 | 画像与历史 | F1 | 启动本地 PG19（runtime/pgdata）→ 013 迁移 → 跑 tests/test_customer_retention.py | 店长/前台/顾客范围正确；跨店与美容师拒绝；实收实退汇总正确 |
| 2 | 许可与随访 | F2 | 跑同测试与 p3_acceptance.py | 拒联被尊重；草稿幂等；确认/取消生效；不外发 |
| 3 | 风险与留存 | F3 | 跑同测试与 p3_acceptance.py | 分层正确；建议只提示；越权拒绝 |
| 4 | 后端全量回归 | F4 | `apps/api` qiyu 环境 `python -m pytest -q` | 全量通过（基线 243+，0 failed） |
| 5 | 前端构建 | F4 | `apps/web` `npm run build` | 通过 |
| 6 | 品牌与机械门禁 | F4 | check-brand / check-spec / check-change | 退出码 0 |

### E3. 上线信息

| 项 | 内容 |
|---|---|
| 变更类型 | ☑ 纯代码　☑ 含配置　☑ 含表结构（新增迁移 013）　☑ 含数据（仅权限点默认映射补 customer.manage/retention.view） |
| 是否需要停机 | 否（本机开发态，迁移 013 已分别执行于开发库与测试库） |
| 数据库脚本 | apps/api/migrations/versions/013_customer_retention.py（revision 013，down_revision 012，保护性降级：有随访数据时拒绝） |
| 配置变更 | 无环境变量变更；role_mapping 默认映射新增 customer.manage / retention.view（共 17 个权限点） |
| 灰度策略 | 不适用（本机开发环境，仅 127.0.0.1；非生产发布） |
| 观察指标 | pytest 246 passed；npm build 通过；check-brand 0 命中；p3_acceptance.py exit 0 |
| 上线顺序 | 013 迁移（已执行）→ 客户画像/留存服务与 API、权限点 → 全量回归与验收脚本 → 用户终检 |
| **本批次交付哪些功能** | F1 客户画像与到店历史、F2 联系许可与随访草稿、F3 流失风险与留存建议、F4 客户经营验收与回归 |
| **上线审批人 / 日期** | 用户 / 2026-12-29 |

> 口径说明：本单按用户「快速实现」指示走快改口径（流程契约 0.19），未做独立互审；本表「已上线」指本机交付并终检通过，不等同生产部署、真实模型或外部发布。

### E4. 回滚方案

| 项 | 内容 |
|---|---|
| 回滚方式 | 停本地 API/前端；013 迁移 downgrade（保护性：有随访数据时拒绝并要求备份）；恢复上一版本代码 |
| 回滚步骤 | 停服务 → alembic downgrade 012 或从备份恢复 → 恢复代码 → 重跑回归 |
| 数据回滚 | 仅虚构数据；随访草稿可重建；不涉及原 B 数据 |
| 回滚决策人 | 用户 |
| 回滚判定条件 | 拒联未生效导致越界生成、既有回归大面积失败且无法快速修复 |

### E5. 执行结果（验证后回填）★

| 项 | 结果 |
|---|---|
| 定向测试 | tests/test_role_mapping.py + tests/test_customer_retention.py：7 passed in 4.12s（runtime/logs/p3-targeted.log） |
| 单测（全量） | apps/api qiyu 环境 python -m pytest -q：246 passed in 163.34s（243 基线 + 3 新增；runtime/logs/pytest-p3-full.log） |
| 前端构建 | apps/web npm run build：NPM_BUILD_EXIT=0（runtime/logs/web-build-p3.log；本期未改前端） |
| 迁移 | 开发库 qiyu 与测试库 qiyu_test 均 alembic upgrade head 至 013 成功（41 张表；follow_up_tasks 已建）；空库 001→head 用例含在全量 246 项中 |
| 验收脚本 | python scripts/p3_acceptance.py：ACCEPT_EXIT=0（runtime/logs/p3-acceptance.log）：顾客清单 5（不含跨店）、画像 riskLevel=churn / daysSinceLastVisit=100 / balanceFen=50000 / money 实收实退口径；历史 1 条 completed；随访草稿幂等、确认后 confirmed、revision=2；拒联后创建随访 409 CONTACT_DENIED 且开启营销许可 422；风险提示 denied=true、建议为「仅保留人工回访记录，不发起营销联系」、canAutoDraft=false；顾客清单 403、美容师看画像 403、跨店 404 |
| 静态/机械扫描 | bash scripts/check-brand.sh exit 0（0 命中，豁免仅讨论纪要）；check-spec.sh exit 0；check-change.sh exit 0 |
| E2 逐项 | #1 画像与历史：通过；#2 许可与随访：通过；#3 风险与留存：通过；#4 后端全量回归：通过；#5 前端构建：通过；#6 品牌与机械门禁：通过 |
| 未通过项 | 无 |
| 执行人 / 日期 | lead（快改口径实现方自验）/ 2026-12-29 |

---

## F. 回写（上线后填，AI 与人对齐）

### F1. 实际与方案的差异

| # | 差异 | 原因 |
|---|---|---|
| 1 | 客户画像与历史只读聚合既有预约、已发布护理记录、账本实收实退与 people.data；不建画像历史表、不读预约预估金额 | A8#1 确认口径；避免重复建模与虚增 |
| 2 | 联系许可/拒联存 people.data.contactPrefs；拒联后随访创建与确认均 409 CONTACT_DENIED；拒联状态下尝试开启营销许可 422 | A8#2 确认口径；拒联必须被尊重 |
| 3 | 随访草稿只落 follow_up_tasks（draft/confirmed/ignored/cancelled）站内状态，不自动外发；同请求键与同顾客/类型/日期/摘要草稿均幂等返回同记录 | A8#3 确认口径与外发禁令 |
| 4 | 流失分层阈值 45/60/90 天为常量（按最近到店或完成服务日与今天上海日差值）；无到店记录 riskLevel=none 不计分 | A8#4 确认口径 |
| 5 | 权限点 15→17：新增 customer.manage / retention.view，店长与前台拥有；seed_defaults 同步默认行 | 店长与前台负责客户经营（D4#5） |
| 6 | 未改前端；未做客户经营界面 | 用户确认 A8#4 先 API+种子+验收脚本，界面按需后补 |

### F2. 功能完成情况 ★

| 功能 | 交付情况 | 验收结果 | 备注 |
|---|---|---|---|
| F1 客户画像与到店历史 | ✅ 已交付 | 通过 | /customers、/{id}/profile、/{id}/history 只读聚合；店长与前台看本店、顾客仅本人、美容师 403、跨店 404；金额取账本实收实退 |
| F2 联系许可与随访草稿 | ✅ 已交付 | 通过 | contactPrefs 登记与审计；拒联阻断创建与确认（409 CONTACT_DENIED）；follow_up_tasks 与 013 迁移；/follow-ups 创建/列表/确认/取消；幂等、站内不外发 |
| F3 流失风险与留存建议 | ✅ 已交付 | 通过 | /retention/risks 与 /retention/suggestions；45/60/90 天分层；只提示；拒联条目 canAutoDraft=false 且建议仅人工回访 |
| F4 客户经营验收与回归 | ✅ 已交付 | 通过 | 定向 7 passed；全量 246 passed in 163.34s；npm build 通过；p3_acceptance.py exit 0；check-brand/spec/change exit 0 |

**未交付的功能如何处理**：☐ 顺延到新变更单 ______　☐ 取消（无未交付功能）
**验收不通过的功能如何处理**：☐ 回 D 段返工（无）

### F3. 文档同步

- [x] 功能地图已更新（docs/05-工程实施.md 新增「客户经营与留存（P3）」与当前状态）
- [x] 项目规范已更新（若需：本期未改规范正文；docs/05 已同步）
- [ ] 接口文档已更新（devhub/api 未登记新增端点，记 F4 遗留）
- [x] 本变更单状态已改为「已上线」
- [x] 验收人 / 日期已填写
- [x] 变更总表.md 已重新生成

### F4. 遗留问题

| # | 问题 | 严重度 | 归宿 |
|---|---|---|---|
| 1 | 前端客户经营界面未做（A8#4 界面按需后补） | 低 | 新变更单（界面按需） |
| 2 | devhub/api 未登记 /customers、/follow-ups、/retention 端点 | 低 | 新变更单（文档同步） |
| 3 | 联系许可/拒联仅本地台账，未接任何真实营销渠道或外发；流失阈值 45/60/90 为常量不可配置 | 低 | 新变更单（按需配置化/渠道接入另行授权） |
| 4 | 待复核项延续：Docker Compose 轨未实跑、覆盖率未统计、真实模型仍 stub（BananaRouter 凭据 401 未联调） | 中 | 新变更单 / 环境就绪后复核 |

### F5. 本次学到的

| # | 教训 | 下次注意 |
|---|---|---|
| 1 | 测试夹具直接插入 status=completed 的预约会触发 service_time_order 约束：完成态必须同时有 service_started_at 与 service_completed_at | 手工造 completed 夹具时补齐两列，或走既有生命周期流程 |
| 2 | 幂等去重分支若挂在 if requestKey 的 else 上，带新请求键的同条件草稿会跳过同条件去重而重复建单 | 幂等按「同请求键」与「同业务条件」两条路径各自独立检查 |
| 3 | 测试自建数据 ID 与种子数据冲突（种子已有 C1/C2/C3/M1/E1 等）会报 people_pkey 重复 | 自建夹具用独立前缀（如 C3P/P3FD）避开种子 |
| 4 | 只提示不营销要用断言固化（无 FollowUpTask/Event 写入、canAutoDraft=false） | 合规边界用断言守住，防止后续演变成自动营销 |
| 5 | 拒联必须在服务端强制（创建与确认两处校验），不能只在界面层拦截 | 合规规则在事务内校验并写审计 |
