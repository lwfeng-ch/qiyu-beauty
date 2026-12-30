# TASK-20261229-04 P2b 预约排班：排班绑定、候补、技师技能与履约

| 项 | 内容 |
|---|---|
| 变更编号 | TASK-20261229-04 |
| 变更标题 | P2b 预约排班：排班绑定、候补、技师技能与履约 |
| 提出人 / 日期 | 用户 / 2026-12-29 |
| 优先级 | P1 |
| 变更级别 | L3 |
| 目标迭代 | v3.0 合并 P2b |
| 期望上线 | 待定（本机运行与验收，不等同生产上线） |
| 状态 | 已上线 |
| 关联变更单 | 来源：IDEA-20261229-01 与合并蓝图 P2b；前置：TASK-20261229-01、TASK-20261229-02、TASK-20261229-03（均已上线）；后续：P3–P6 |
| 验收人 / 日期 | 用户 / 2026-12-29 |
| 所属模块（建议） | 预约 / 排班与候补 |
| 模板版本 | V1.18 |

## L0. 当前态

| 项 | 内容 |
|---|---|
| 当前阶段 | 已上线（2026-12-29 用户终检通过；快改口径实现并自验） |
| 执行目标（预算） | 预估 45 min · 估算 token 30 万（量级） · 依据 5 改动点 / 约 13 文件 / C 段已填 · 余量 — · 最省路线：快改直做（规则 + 候补表/服务/接口 + 测试 + 验收脚本） |
| 本次要做 / 下一步 | P3 客户经营与留存已建草稿 TASK-20261229-05（待用户确认 A 段与 A8 默认项） |
| 未完成改动点 | 无（D1 5/5，已终检上线） |
| 最近临时决定 | 见 D4（#1 走快改；#2 复用 people.data.shifts/skills/services；#3 休假键 leaveDates；#4 候补仅提示；#5 权限点 13→15） |
| 阻塞 / 挂起 | 无；F4 遗留：候补/排班前端界面未做、devhub/api 未登记 /waitlist、未指定时间候补只提示、Docker Compose 轨复核、覆盖率、真实模型 stub |
| 必读指针 | `devhub/ideas/IDEA-20261229-01-美业合并与品牌重塑/idea-info.md` · 旧归档蓝图第 5.1/8 节 P2b（`D:/work/salon/old-archive/a-devhub-refs/`）· `docs/05-工程实施.md` · `devhub/项目认知.md` |

## A. 需求（AI 起草，人确认）

### A0. 需求的来源（人给）

形态：☑ 有结论的需求　☐ 客户的诉求
来源出处：讨论纪要 `IDEA-20261229-01` 与合并蓝图 P2b「预约排班合并」；用户 2026-12-29 在 P2a 终检通过后选择「通过终检：回写 F1–F5 并转已上线，随后进入 P2b 预约排班」。

目标与结论：以 A 统一底座把原 B 的排班绑定、候补与技师技能匹配能力按 D 混合迁成 Python 规则与测试，并接入 A 既有预约事务与生命周期：员工按日班次/休假与技能标签、可服务项目在查档/报价/提交时生效；满档可登记候补并按规则给出空档/补位提示；改期/取消沿用既有生命周期并联动候补释放提示；不改价格权益与扣款扣次；不迁原 B SQLite 数据；保留既有回归。

### A1. 要什么（AI 起草，人确认）

要形成排班与候补基线：① 排班绑定校验（员工当日班次/休假、技能标签与可服务项目匹配，预约查档与提交时校验）；② 候补登记（满档时可加入、按门店/项目/美容师/日期登记、可取消、幂等、跨店隔离）；③ 候补列表与空档提示（取消/改期释放后可按规则提示或匹配候补，仅提示不自动占位、不自动通知）；④ 权限点与审计、种子/测试/验收脚本、文档；默认不改前端（按需后补）。

### A2. 为什么（业务价值）（AI 起草，人确认）

A 已有预约事务、主数据与角色映射，但排班与技能口径尚未在预约校验中生效，且满档时没有候补承接；P2b 是门店闭环「排得上、排得准」的收尾，也为后续客户经营与看板提供可信的排班数据。不做的话，预约可能指派到不在班或技能不符的美容师，满档流失也无法登记。

### A3. 功能清单 ★

| 功能编号 | 功能名称 | 一句话说明 | 优先级 | 可独立上线 | 依赖功能 | 交付批次 |
|---|---|---|---|---|---|---|
| F1 | 排班与技师技能校验 | 员工班次/休假与技能标签、可服务项目在预约查档与提交时校验 | P1 | 否 | — | 批次1 |
| F2 | 候补登记与空档提示 | 满档候补登记/取消/列表，改期取消释放后给出候补匹配提示（仅提示不占位） | P1 | 否 | F1 | 批次1 |
| F3 | 排班候补验收与回归 | 专项测试、验收脚本、全量回归与文档证据 | P1 | 否 | F1, F2 | 批次1 |

**交付批次**

| 批次 | 包含功能 | 处理方式 |
|---|---|---|
| 批次1（本次上线） | F1、F2、F3 | 本变更单内完成 |

### A4. 验收标准（按功能分组）★

#### F1（排班与技师技能校验）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 美容师 E1 当日有班次（shifts 含当日）且可服务项目包含所选项目 | 查档/报价并提交预约 | 校验通过，预约正常创建（沿用既有事务与资源排斥） |
| 2 | 美容师不在班（无当日班次或处于休假） | 提交预约 | 服务端拒绝并给出明确原因（不占用资源、不产生预约） |
| 3 | 美容师技能标签或可服务项目不包含所选项目 | 提交预约 | 服务端拒绝并给出明确原因 |

#### F2（候补登记与空档提示）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本店当日报满 | 登记候补（顾客/项目/美容师/日期） | 候补落库，重复请求幂等；列表可查；可取消 |
| 2 | 候补存在且原预约取消/改期释放空档 | 查询候补匹配/空档提示 | 返回匹配的候补清单（仅提示，不自动占位、不自动外发） |
| 3 | 非本店身份或顾客越权读取他人候补 | 访问候补接口 | 服务端拒绝（403/404），不泄漏跨店数据 |

#### F3（排班候补验收与回归）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本期改动完成 | 跑全量 pytest、pip check、npm run build、check-brand/spec/change | 全部通过；旧品牌扫描 0 命中（豁免仅讨论纪要） |
| 2 | 迁移 012 已执行 | 空库 001→head 迁移与降级保护 | 迁移链兼容，已有记录保留 |

### A5. 明确不做什么

| 不做的事 | 原因 |
|---|---|
| 不重写预约事务、价格权益与既有生命周期规则；不扣款扣次 | 复用 A 既有 booking/appointment_changes；避免回归风险 |
| 不做自动占位、自动通知、自动外发（微信/短信） | 候补只登记与提示；外发需单独授权与真实渠道 |
| 不做交易账本新规则、客户经营、获客发布、工作流画布、经营看板 | 属 P2a/P3–P6；P2a 已完成不重复 |
| 不迁原 B SQLite 数据、不引入 Node 运行 | 蓝图数据边界；纯规则迁 Python |
| 不改变既有接口语义 | 只回归验证，加法接口为主 |
| 不接真实模型、不对外发布/外发/收费；默认不改前端 | 本机开发态 |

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
| 1 | 排班口径：以 people.data.shifts（日期 + start/end）、demoShiftDates 与 P1 主数据 skills/services 为准？ | 状态流转 | 用户 | 已确认：是，复用 people.data.shifts 与 P1 的 skills/services，不新建独立排班表 |
| 2 | 技能/可服务项目不匹配时：拒绝预约还是提示？ | 权限 / 状态流转 | 用户 | 已确认：提交/查档时拒绝并说明原因（UNAVAILABLE，409） |
| 3 | 候补是否新建表？ | 新增表 / 字段 | 用户 | 已确认：新建 appointment_waitlist 表，迁移 012，001–011 不动 |
| 4 | 候补释放后动作 | 外部依赖 / 异步 | 用户 | 已确认：只返回匹配提示，不自动占位、不自动发消息；新增 waitlist.view/waitlist.manage（店长与前台） |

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
| 查档/报价/提交校验 | F1 | 在 booking 校验中增加当日班次、休假、技能与可服务项目校验 |
| 候补模型与迁移 | F2 | 新增 appointment_waitlist 表与迁移 012（保护性降级） |
| 候补服务与 API | F2 | 登记/取消/列表/匹配提示；幂等与跨店隔离 |
| 权限与入口 | F1, F2 | role_mapping 增加 waitlist.view / waitlist.manage；注册候补路由 |
| 测试与文档 | F3 | 专项测试、验收脚本、全量回归、功能地图/认知更新 |

### B2. 涉及接口

| 接口 | 服务于 | 变更类型 | 是否破坏兼容 | 处理方式 |
|---|---|---|---|---|
| `POST /waitlist`、`GET /waitlist`、`POST /waitlist/{id}/cancel`、`GET /waitlist/matches` | F2 | 新增 | 否 | 加法接口；服务端鉴权与门店隔离 |
| `/quotes`、`/reviews/{id}/confirm`（预约查档/提交） | F1 | 修改（新增校验） | 否 | 仅在既有校验链增加排班/技能校验，错误统一 422；成功路径不变 |
| 现有接口 | F3 | 保留 | 否 | 回归验证，不改语义 |

### B3. 涉及数据表

| 表名 | 服务于 | 变更类型 | 数据量级 | 是否需要迁移 |
|---|---|---|---|---|
| `appointment_waitlist`（新建） | F2 | 新建表 | 小～中 | 是：012_schedule_waitlist.py（revision 012 / down_revision 011） |
| `role_mappings`（现有） | F1, F2 | 新增权限点种子（waitlist.view/waitlist.manage） | 小 | 否（数据种子） |
| `people`（现有） | F1 | 不改结构；校验读取 `data.shifts`、`data.skills`、`data.services` | 中 | 否 |

**字段级设计**（L3 强制，草稿）

| 表 | 字段 | 类型 | 可空 | 默认值 | 注释 | 是否加索引 |
|---|---|---|---|---|---|---|
| appointment_waitlist | id | varchar | 否 | — | 候补号（可用幂等键派生） | 主键 |
| appointment_waitlist | store | varchar | 否 | — | 门店 | 是 |
| appointment_waitlist | customer | varchar | 否 | — | 顾客（本店） | 是 |
| appointment_waitlist | service_id | varchar | 否 | — | 项目 | 否 |
| appointment_waitlist | staff_id | varchar | 是 | — | 意向美容师（可空=任意） | 是 |
| appointment_waitlist | want_date | varchar(10) | 否 | — | 期望日期 YYYY-MM-DD | 是 |
| appointment_waitlist | start_time | varchar(5) | 是 | — | 期望开始时间 HH:MM（可空=当日任意） | 否 |
| appointment_waitlist | status | varchar | 否 | waiting | waiting / cancelled | 否 |
| appointment_waitlist | data | json | 否 | — | 备注、操作人、幂等键 | 否 |
| appointment_waitlist | revision | integer | 否 | 1 | 版本 | 否 |
| appointment_waitlist | created_at | timestamptz | 否 | now() | 创建时间 | 是 |

### B4. 需同步修改的地方

| # | 位置 | 服务于 | 说明 | 对应改动点 |
|---|---|---|---|---|
| 1 | `apps/api/app/services/scheduling_rules.py`（拟）、`app/services/booking.py` | F1 | 班次/休假/技能与可服务项目校验，接入查档与提交 | 1 |
| 2 | `apps/api/app/db/models.py`、`migrations/versions/012_schedule_waitlist.py` | F2 | 候补表与迁移（保护性降级） | 2 |
| 3 | `apps/api/app/services/waitlist.py`、`app/api/waitlist.py` | F2 | 候补登记/取消/列表/匹配提示 + 路由 | 3 |
| 4 | `apps/api/app/services/role_mapping.py`、`app/main.py`、`tests/conftest.py` | F1, F2 | 权限点 waitlist.view/waitlist.manage；注册路由；TRUNCATE 加候补表 | 4 |
| 5 | `apps/api/tests/test_schedule_waitlist.py`、`scripts/p2b_acceptance.py`、`docs/05-工程实施.md`、`devhub/项目认知.md` | F3 | 专项测试、验收脚本、文档与证据 | 5 |

### B5. 风险点

| # | 风险 | 影响功能 | 影响 | 应对 |
|---|---|---|---|---|
| 1 | 既有 239 项测试中大量查档/报价/预约用例的美容师班次与技能数据 | F1, F3 | 新增校验可能让既有测试误红 | 先核实 fixtures/种子中 E1/E2 的 shifts 与 services；校验口径与测试数据对齐；全量回归把关 |
| 2 | 候补自动占位或外发误解 | F2 | 越权/误导 | A5 明确只提示不占位；测试断言不产生预约、不外发 |
| 3 | 新迁移影响既有迁移链 | F3 | 空库迁移用例失败 | 新表在 012 用 ORM checkfirst 创建；不塞进 001 ORIGINAL；跑空库 001→head 用例 |
| 4 | 权限点增加需同步默认映射 | F1, F2 | 旧默认行缺新权限 | 沿用 P2a 的 seed_defaults 同步逻辑并更新测试断言 |

### B6. 回归范围

| 需回归的功能 | 原因 |
|---|---|
| 现有预约（查档/报价/核对/提交）、改期取消到店、服务与护理记录 | 确认排班与候补校验未破坏既有事务 |
| 现有身份/日程/护理/发布/人员权限/角色主数据/交易账本 | 确认改动无副作用 |
| 全量 pytest（当前基线 239 passed）、pip check、npm run build | 回归证据 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

---

## C. 技术方案（AI 填，人确认）★

### C1. 方案要点

1) 排班口径复用 P1 主数据键：`people.data.shifts`（日期 + start/end）、`data.skills`、`data.services`；提交/查档时校验美容师在班且具备所选项目的技能/可服务资格，缺省（未配置字段）时保持既有兼容（只对已配置数据生效，避免误伤存量）；2) 新建 appointment_waitlist 表在 012 迁移创建（不依赖 001 ORIGINAL）；3) 候补登记/取消/列表/匹配提示：幂等键派生 ID、门店隔离、审计复用 events；释放后只给提示不占位不等同预约；4) 权限点 waitlist.view（店长/前台）与 waitlist.manage（店长/前台），接入 role_mapping 默认映射并同步已存在默认行；美容师与顾客拒绝；5) 测试+验收脚本+文档；默认不改前端。

### C2. 为什么不选其他方案

| 被否决方案 | 否决原因 |
|---|---|
| 新建独立排班表/日历表 | P1 主数据已以 JSON 键承载班次与技能，新建会重复建模并与既有 seeds/tests 冲突 |
| 候补登记即自动占位或自动发送微信 | 违反 A5「仅提示」，且外发需授权与真实渠道；会自动锁资源 |
| 在 Node 边车里保留原 B 排班/候补规则 | 违反 D 混合（纯规则当期内迁 Python）；多栈维护 |
| 重写 A 既有预约事务 | 风险高；P2b 只补排班/技能校验与候补，不改既有价格权益与生命周期 |
| 本期先做前端候补界面 | 用户已确认先 API+种子+验收脚本，界面按需后补 |

### C3. 新增 / 修改的文件清单（草稿，实现前核实）

| # | 文件 | 服务于 | 操作 | 说明 |
|---|---|---|---|---|
| 1 | `apps/api/app/services/scheduling_rules.py` | F1 | 新增 | 班次/休假/技能与可服务项目校验 |
| 2 | `apps/api/app/services/booking.py` | F1 | 修改 | 在查档/报价/提交中调用校验（保持既有成功路径） |
| 3 | `apps/api/app/db/models.py`、`apps/api/migrations/versions/012_schedule_waitlist.py` | F2 | 修改/新增 | 候补表与 012 迁移 |
| 4 | `apps/api/app/services/waitlist.py`、`apps/api/app/api/waitlist.py` | F2 | 新增 | 候补服务与路由 |
| 5 | `apps/api/app/services/role_mapping.py`、`apps/api/app/main.py`、`apps/api/tests/conftest.py` | F1, F2 | 修改 | 权限点、注册路由、TRUNCATE |
| 6 | `apps/api/tests/test_schedule_waitlist.py`、`apps/api/scripts/p2b_acceptance.py` | F3 | 新增 | 专项测试与可重复验收脚本 |
| 7 | `docs/05-工程实施.md`、`devhub/项目认知.md` | F3 | 修改 | 功能地图与术语更新 |

## D. 改动点清单与工作日志 ★

### D1. 改动点清单

| 编号 | 功能编号 | 改动点 | 文件 | 负责人 | 自测 | 状态 |
|---|---|---|---|---|---|---|
| 1 | F1 | 排班与技能校验：班次/休假/技能/可服务项目，接入查档与提交（仅已配置数据生效） | `apps/api/app/services/scheduling_rules.py`、`apps/api/app/services/booking.py` | dev-engineer | 已执行：scheduling_rules.py 班次/休假/技能校验，booking.snapshot 改走该规则（错误码与不在班文案保持兼容） | ☑ |
| 2 | F2 | 候补表与 012 迁移（保护性降级） | `apps/api/app/db/models.py`、`apps/api/migrations/versions/012_schedule_waitlist.py` | dev-engineer | 已执行：AppointmentWaitlist 模型 + 012 迁移（appointment_waitlist 表 + 索引，保护性降级）；开发库与测试库升级至 012（40 表） | ☑ |
| 3 | F2 | 候补服务与 API：登记/取消/列表/匹配提示，幂等与跨店隔离 | `apps/api/app/services/waitlist.py`、`apps/api/app/api/waitlist.py` | dev-engineer | 已执行：waitlist.py 登记/取消/列表/匹配提示（幂等、跨店隔离、审计事件）；/waitlist 4 端点；候补只提示不占位 | ☑ |
| 4 | F1, F2 | 权限点 waitlist.view/waitlist.manage 接入 role_mapping；注册路由；TRUNCATE 加候补表 | `apps/api/app/services/role_mapping.py`、`apps/api/app/main.py`、`apps/api/tests/conftest.py` | dev-engineer | 已执行：role_mapping 增 waitlist.view/waitlist.manage（共 15 权限点，店长与前台拥有）；main 注册路由；conftest TRUNCATE 加 appointment_waitlist | ☑ |
| 5 | F3 | 专项测试、验收脚本、文档与证据 | `apps/api/tests/test_schedule_waitlist.py`、`apps/api/scripts/p2b_acceptance.py`、`docs/05-工程实施.md`、`devhub/项目认知.md` | dev-engineer | 已执行：test_schedule_waitlist.py 4 项；p2b_acceptance.py exit 0；docs/05 与项目认知已更新 | ☑ |

### D2. 排序与并行规则

| 项 | 内容 |
|---|---|
| 预估总工作量 | 0.5 人天 |
| 实际工作量 | 0.5 人天 |
| 偏差与原因 | 与预估持平（快改直做，含 012 迁移、验收脚本与全量回归） |

**排序**：排班校验（1）→ 候补模型与迁移（2）→ 候补服务与 API（3）→ 权限与入口（4）→ 测试/脚本/文档（5）。共享校验与模型先行；3、4 在模型确定后可并行。

### D3. 验证

按 E2 执行；E5 由验证方回填。

### D4. 工作日志与断点 ★

**当前状态**

| 项 | 内容 |
|---|---|
| 当前段 | ☑A 需求　☑B 影响　☑C 方案　☑D 拆解　☑D 开发（快改直做）　☑E 测试上线（E5 已回填、用户终检通过）　☑F 回写 |
| 功能进度 | F1 ☑　F2 ☑　F3 ☑（已终检） |
| 已完成改动点 | 5 / 5（已终检上线） |
| **下一步要做** | P2b 已终检上线（2026-12-29）；下一步 P3 客户经营与留存（TASK-20261229-05 草稿，待确认 A 段） |
| 阻塞点 | 无 |
| 挂起（原因 / 责任人 / 复核时点） | 无 |

**本次会话的临时决定**

| # | 决定 | 原因 | 何时需要复核 |
|---|---|---|---|
| 1 | 用户 2026-12-29 确认 A 段与四项默认并选择继续走快改；主上下文直接实现并自验，未做独立互审 | 用户要求快速实现 | 后续如需正式互审可补审 |
| 2 | 技能与班次校验复用 people.data.skills / people.data.shifts，不新建排班表；未配置 skills/shifts 的存量数据沿用既有行为（shifts 为空仍按不在班拒绝） | 避免与既有种子/测试冲突；skill 缺失视为未配置不拦截 | 存量门店批量配置技能后复核 |
| 3 | 休假用 people.data.leaveDates（日期数组）表示，优先于班次判断 | 主数据 JSON 扩展键，不加列 | P3 主数据界面按需写入 |
| 4 | 候补匹配提示区分两类：指定 startTime 时按班次/技能/占用/床位（含 beds 列表）真实判定 offerStaffId/offerBed；未指定 startTime 时仅在有已取消或改期释放记录时给 canOffer=true 提示 | 无时间约定的候补无法精确判定空档，只做人工回看提示 | 如需精确匹配可要求必填 startTime |
| 5 | 权限点 13→15：waitlist.view/waitlist.manage 加入 store_manager 与 front_desk；seed_defaults 已同步默认行 | 店长与前台负责接待候补 | 如美容师需查看候补可再调 |

**会话记录**

| 日期 | 完成 | 遗留 | 下一步 |
|---|---|---|---|
| 2026-12-29 | 按蓝图 P2b 建草稿 TASK-20261229-04；A 段与 A8 默认项待确认 | A/B/C/D 草案待细化 | 用户确认后进入实现 |
| 2026-12-29 | 用户确认 P2b A 段与四项默认并要求快速实现；快改直做：新增 scheduling_rules.py / waitlist.py / api/waitlist.py / 012 迁移 / test_schedule_waitlist.py / p2b_acceptance.py；改 booking、models、role_mapping（15 权限点）、main、conftest、test_role_mapping 断言 | 全量 243 passed；待用户终检；F 段待验收后回写 | 用户终检 → F 段回写 → 进入 P3 |
| 2026-12-29 | 用户终检通过；回写 F1–F5、E3 上线信息（上线审批人/日期 用户 2026-12-29）、验收人/日期，状态转「已上线」；补 exec-trace-list.md（快改口径：未做独立互审，自验记录备查）；重跑 check-brand/check-spec/check-change 与变更总表 | F4 遗留：候补/排班前端界面、devhub/api 登记、未指定时间候补只提示、Docker Compose 轨复核、覆盖率、真实模型 stub | 建 P3 客户经营与留存草稿（TASK-20261229-05） |

**续做须知（给下一个会话的 AI）★**

| 规定字段 | 内容 |
|---|---|
| **必读文件清单** | 本单 A 段、讨论纪要 `IDEA-20261229-01`、蓝图 P2b、`docs/05-工程实施.md`、`devhub/项目认知.md` |
| **上次临时决定编号** | 1–5 |
| **未闭环项指针** | 无（P2b 已上线） |

## E. 测试与上线（AI 填，人确认）

### E1. 测试要点

- F1：在班/不在班/休假；技能与可服务项目匹配与不匹配；未配置字段时兼容既有行为；查档与提交一致校验；错误 422 且不占资源。
- F2：候补登记幂等、取消、列表、匹配提示（不占位、不外发）；跨店/越权拒绝；审计事件。
- F3：全量 pytest、pip check、npm build、check-brand/spec/change、空库 001→head 迁移。

#### 必须回归

| 回归项 | 原因 |
|---|---|
| 全量 pytest（当前基线 239 passed，以最新为准） | 确认排班/候补改动未破坏既有业务 |
| `npm run build` | 前端构建回归 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

### E2. 验证方式

| # | 验证项 | 服务于 | 操作步骤 | 预期结果 |
|---|---|---|---|---|
| 1 | 排班与技能校验 | F1 | 启动本地 PG19（runtime/pgdata）→ 012 迁移 → 跑 tests/test_schedule_waitlist.py | 在班/技能匹配通过；不在班/休假/技能不符被拒且无预约 |
| 2 | 候补与匹配提示 | F2 | 跑 tests/test_schedule_waitlist.py 与 p2b_acceptance.py | 登记幂等、取消生效、匹配提示正确、跨店/越权拒绝、无自动占位 |
| 3 | 后端全量回归 | F3 | `apps/api` qiyu 环境 `python -m pytest -q` | 全量通过（基线 239+，0 failed） |
| 4 | 前端构建 | F3 | `apps/web` `npm run build` | 通过 |
| 5 | 品牌与机械门禁 | F3 | check-brand / check-spec / check-change | 退出码 0 |
| 6 | 迁移链 | F3 | 空库 001→head 迁移用例 | 通过，已有记录保留 |

### E3. 上线信息

| 项 | 内容 |
|---|---|
| 变更类型 | ☑ 纯代码　☑ 含配置　☑ 含表结构（新增迁移 012）　☑ 含数据（仅权限点默认映射补 waitlist.view/waitlist.manage） |
| 是否需要停机 | 否（本机开发态，迁移 012 已分别执行于开发库与测试库） |
| 数据库脚本 | apps/api/migrations/versions/012_schedule_waitlist.py（revision 012，down_revision 011，保护性降级：有候补数据时拒绝） |
| 配置变更 | 无环境变量变更；role_mapping 默认映射新增 waitlist.view / waitlist.manage（共 15 个权限点） |
| 灰度策略 | 不适用（本机开发环境，仅 127.0.0.1；非生产发布） |
| 观察指标 | pytest 243 passed；npm build 通过；check-brand 0 命中；p2b_acceptance.py exit 0 |
| 上线顺序 | 012 迁移（已执行）→ 排班规则/候补服务与 API、权限点 → 全量回归与验收脚本 → 用户终检 |
| **本批次交付哪些功能** | F1 排班与技师技能校验、F2 候补登记与空档提示、F3 排班候补验收与回归 |
| **上线审批人 / 日期** | 用户 / 2026-12-29 |

> 口径说明：本单按用户「快速实现」指示走快改口径（流程契约 0.19），未做独立互审；本表「已上线」指本机交付并终检通过，不等同生产部署、真实模型或外部发布。

### E4. 回滚方案

| 项 | 内容 |
|---|---|
| 回滚方式 | 停本地 API/前端；012 迁移 downgrade（保护性：有候补数据时拒绝并要求备份）；恢复上一版本代码 |
| 回滚步骤 | 停服务 → alembic downgrade 011 或从备份恢复 → 恢复代码 → 重跑回归 |
| 数据回滚 | 仅虚构数据；候补表可新建并重迁；不涉及原 B 数据 |
| 回滚决策人 | 用户 |
| 回滚判定条件 | 既有预约回归大面积失败、排班校验误伤存量数据且无法快速修复 |

### E5. 执行结果（验证后回填）★

| 项 | 结果 |
|---|---|
| 定向测试 | tests/test_role_mapping.py + tests/test_schedule_waitlist.py：8 passed in 4.15s（runtime/logs/p2b-targeted.log） |
| 单测（全量） | apps/api qiyu 环境 python -m pytest -q：243 passed in 150.19s（239 基线 + 4 新增；runtime/logs/pytest-p2b-full.log） |
| 前端构建 | apps/web npm run build：NPM_BUILD_EXIT=0（runtime/logs/web-build-p2b.log；本期未改前端） |
| 迁移 | 开发库 qiyu 与测试库 qiyu_test 均 alembic upgrade head 至 012 成功（40 张表；appointment_waitlist 已建）；空库 001→head 用例含在全量 243 项中 |
| 验收脚本 | python scripts/p2b_acceptance.py：ACCEPT_EXIT=0（runtime/logs/p2b-acceptance.log）：技能不符 409、休假 409、匹配后报价 200；候补登记幂等（重放同 id、同条件重复返回同记录）；前台创建 200；顾客/美容师创建与列表 403；匹配提示 canOffer=true、offerStaffId=E1、offerBed=B1、released=[]（未自动占位，无改期释放时未指定时间候补仅提示）；5 类非法输入均 422；取消后 status=cancelled、revision=2，重复取消 revision 仍为 2；跨店 404 |
| 静态/机械扫描 | bash scripts/check-brand.sh exit 0（0 命中，豁免仅讨论纪要）；check-spec.sh exit 0；check-change.sh exit 0 |
| E2 逐项 | #1 排班与技能校验：通过；#2 候补与匹配提示：通过；#3 后端全量回归：通过；#4 前端构建：通过；#5 品牌与机械门禁：通过；#6 迁移链：通过 |
| 未通过项 | 无 |
| 执行人 / 日期 | lead（快改口径实现方自验）/ 2026-12-29 |

---

## F. 回写（上线后填，AI 与人对齐）

### F1. 实际与方案的差异

| # | 差异 | 原因 |
|---|---|---|
| 1 | 技能校验仅在双方均配置（服务项目 skillTags 与美容师 skills 均非空）时生效；未配置时不拦截存量 | 避免误伤既有 243 项回归与存量门店数据 |
| 2 | 休假以 people.data.leaveDates（日期数组）表达，优先于班次判断；查档与改期共用同一 scheduling_rules 校验 | 复用 P1 主数据 JSON 扩展键，不新建排班表（A8#1） |
| 3 | 候补匹配分两类：指定 startTime 时按班次/技能/占用/床位真实判定 offerStaffId 与 offerBed；未指定时间仅在有取消或改期释放记录时给 canOffer=true 提示 | 无时间约定的候补无法精确判定空档，只做人工回看提示（D4#4） |
| 4 | 权限点 13→15：waitlist.view / waitlist.manage 加入 store_manager 与 front_desk；seed_defaults 同步默认行 | 店长与前台负责接待候补（D4#5） |
| 5 | 未改前端；未做候补/排班界面 | 用户确认 A8#4 先 API+种子+验收脚本，界面按需后补 |

### F2. 功能完成情况 ★

| 功能 | 交付情况 | 验收结果 | 备注 |
|---|---|---|---|
| F1 排班与技师技能校验 | ✅ 已交付 | 通过 | 班次覆盖、休假 leaveDates、技能标签匹配接入 booking.snapshot；UNAVAILABLE 同码同文案；错误 409 且不占资源 |
| F2 候补登记与空档提示 | ✅ 已交付 | 通过 | appointment_waitlist 表与 012 迁移；/waitlist 4 端点（登记/列表/取消/匹配提示）；幂等、跨店 404、审计可见；只提示不占位不外发 |
| F3 排班候补验收与回归 | ✅ 已交付 | 通过 | 定向 8 passed；全量 243 passed in 150.19s；npm build 通过；p2b_acceptance.py exit 0；check-brand/spec/change exit 0 |

**未交付的功能如何处理**：☐ 顺延到新变更单 ______　☐ 取消（无未交付功能）
**验收不通过的功能如何处理**：☐ 回 D 段返工（无）

### F3. 文档同步

- [x] 功能地图已更新（docs/05-工程实施.md 新增「预约排班与候补（P2b）」与当前状态）
- [x] 项目规范已更新（若需：本期未改规范正文；docs/05 已同步）
- [ ] 接口文档已更新（devhub/api 未登记新增 /waitlist 端点，记 F4 遗留）
- [x] 本变更单状态已改为「已上线」
- [x] 验收人 / 日期已填写
- [x] 变更总表.md 已重新生成

### F4. 遗留问题

| # | 问题 | 严重度 | 归宿 |
|---|---|---|---|
| 1 | 前端候补/排班界面未做（A8#4 界面按需后补） | 低 | 新变更单（界面按需） |
| 2 | devhub/api 未登记 /waitlist 4 个端点 | 低 | 新变更单（文档同步） |
| 3 | 未指定 startTime 的候补只做释放提示、不精确判空档；技能校验依赖主数据配置，未配置时跳过 | 低 | 新变更单（按需收紧） |
| 4 | 待复核项延续：Docker Compose 轨未实跑、覆盖率未统计、真实模型仍 stub（BananaRouter 凭据 401 未联调） | 中 | 新变更单 / 环境就绪后复核 |

### F5. 本次学到的

| # | 教训 | 下次注意 |
|---|---|---|
| 1 | booking.snapshot 是既有回归的核心链路：新增规则必须保持同码同文案，并对未配置的存量数据放行 | 改核心校验前先跑全量，规则设计带兼容开关注 |
| 2 | 候补释放判定需要同时读 Appointment 取消记录与 AppointmentChange（reschedule）的 before 快照 | 多源状态要都覆盖，避免只认一种释放方式 |
| 3 | 每次新增权限点都要同步更新 PERMISSIONS、DEFAULTS、seed_defaults 同步逻辑与测试断言（本次 13→15） | 权限点变更当作跨模块事项检查清单逐项核对 |
| 4 | 只提示不占位必须用测试断言 Appointment 数量与候补 revision 不变来守住 | 合规边界用断言固化，防止后续演变成自动占位 |
| 5 | 新表只在各自迁移用 ORM checkfirst 创建，不塞进 001 ORIGINAL 列表 | 迁移链兼容用例（空库 001→head）每期都要保留 |
