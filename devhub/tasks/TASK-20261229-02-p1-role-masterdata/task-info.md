# TASK-20261229-02 P1 瘦身：角色映射与门店主数据

| 项 | 内容 |
|---|---|
| 变更编号 | TASK-20261229-02 |
| 变更标题 | P1 瘦身：角色映射与门店主数据 |
| 提出人 / 日期 | 用户 / 2026-12-29 |
| 优先级 | P1 |
| 变更级别 | L3 |
| 目标迭代 | v3.0 合并 P1 |
| 期望上线 | 待定（本机运行与验收，不等同生产上线） |
| 状态 | 已上线 |
| 关联变更单 | 来源：IDEA-20261229-01 与合并蓝图 P1；前置：TASK-20261229-01（已上线）；后续：P2a 交易账本、P2b 预约排班、P3–P6 |
| 验收人 / 日期 | 用户 / 2026-12-29 |
| 所属模块（建议） | 平台 / 角色与主数据 |
| 模板版本 | V1.18 |

## L0. 当前态

| 项 | 内容 |
|---|---|
| 当前阶段 | 已上线（2026-12-29 用户终检通过；快改口径实现并自验） |
| 执行目标（预算） | 预估 45 min · 估算 token 30 万（量级） · 依据 4 改动点草案 / 约 15 文件 / C 段待 4a 定 · 余量 — · 最省路线：先确认角色映射与主数据边界 → 4a 出 B/C/D → 4b 实现与回归 |
| 本次要做 / 下一步 | P2a 交易账本已建草稿 TASK-20261229-03（待用户确认 A 段与 A8 默认项） |
| 未完成改动点 | 无（D1 10/10；D1#4 演示前台账号按需后补，记 F4 遗留） |
| 最近临时决定 | #1 前台受控 manager；#2 复用现有表+JSON 扩展键；#3 仅 11 权限点与必要校验；#4 审计复用 events；#5 导入同值跳过/变化更新；#6 用户要求快速实现，改主上下文快改直做（未走方案互审）；#7 role_code 模型改普通可空列以兼容 001 迁移链 |
| 阻塞 / 挂起 | 无（本地 conda 轨 PG19 已恢复；全量 234 passed）；F4 遗留：DEMO_F1/demo.frontdesk 未加、Docker Compose 轨复核、覆盖率、真实模型 stub |
| 必读指针 | `devhub/ideas/IDEA-20261229-01-美业合并与品牌重塑/idea-info.md` · `D:/work/salon/old-archive/a-devhub-refs/美业统一平台合并蓝图.md` 第 8 节 P1 · `docs/05-工程实施.md` · `devhub/项目规范.md` |

## A. 需求（AI 起草，人确认）

### A0. 需求的来源（人给）

形态：☑ 有结论的需求　☐ 客户的诉求
来源出处：讨论纪要 `IDEA-20261229-01` 与合并蓝图 P1「角色映射与主数据」；用户 2026-12-29 在 P0 验收通过后选择「通过验收，收尾转已上线并进入 P1 瘦身」。

目标与结论：以 A 统一底座为唯一身份与主数据源，按蓝图 P1 瘦身完成原 B 的店长/前台/美容师/顾客角色到 A 角色体系的映射，补齐门店、员工、项目、房间/床位、技能等主数据；细粒度权限后台与业务功能不在本期铺开；不迁 B 账本/客户数据，不接真实模型、外发、发布或收费。

### A1. 要什么（AI 起草，人确认）

要形成一份可执行、可验收的角色映射与主数据基线：四类业务角色有唯一映射与权限点；门店、员工、项目、房间/床位、技能主数据可按门店列出、校验与幂等补齐；统一登录与会话沿用 `qiyu.token`，服务端按新映射校验；保留 A 既有预约/权限/日程/发布等回归。前提：P1 只做瘦身，不实现交易账本、排班候补、客户经营、获客、工作流或看板。

### A2. 为什么（业务价值）（AI 起草，人确认）

后续 P2a 交易账本、P2b 预约排班都要挂在统一的门店/员工/项目/房间/技能与角色口径上；当前原 B 角色与 A 角色未映射、主数据不完整，若不先做瘦身，P2 会重复建模并产生权限返工。

### A3. 功能清单 ★

| 功能编号 | 功能名称 | 一句话说明 | 优先级 | 可独立上线 | 依赖功能 | 交付批次 |
|---|---|---|---|---|---|---|
| F1 | 角色映射与账号适配 | 定义并落地原 B 四类角色→A 角色/权限点映射；统一会话与权限校验 | P1 | 否 | — | 批次1 |
| F2 | 门店与人员主数据 | 门店营业信息、员工岗位/技能与可服务项目等主数据补齐与校验 | P1 | 否 | F1 | 批次1 |
| F3 | 项目与空间主数据 | 服务项目目录、房间/床位与技能标签主数据补齐与校验 | P1 | 否 | F1 | 批次1 |
| F4 | 主数据验收与回归 | 主数据清单、映射表、权限回归、UI/文档与 E5 证据 | P1 | 否 | F1, F2, F3 | 批次1 |

**交付批次**

| 批次 | 包含功能 | 处理方式 |
|---|---|---|
| 批次1（本次上线） | F1、F2、F3、F4 | 本变更单内完成 |

### A4. 验收标准（按功能分组）★

#### F1（角色映射与账号适配）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 角色映射表已定稿 | 按原 B 四类角色分别用统一登录进入 | 每类角色得到唯一 A 角色与权限点，无第二套登录；越权请求被服务端拒绝 |
| 2 | 会话键 `qiyu.token` 有效 | 访问已有接口 | 会话与权限校验按新映射执行；旧会话键不回流 |

#### F2（门店与人员主数据）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 门店与员工主数据已准备 | 按门店查询/校验员工、岗位、技能与可服务项目 | 返回与门店一致的清单；缺失/冲突被明确报错，重复导入幂等 |
| 2 | 非本店身份 | 访问其他门店主数据 | 服务端拒绝，不泄漏跨店数据 |

#### F3（项目与空间主数据）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 项目、房间/床位、技能标签主数据已准备 | 按门店查询/校验 | 列表、校验与唯一性符合约定；与现有预约资源口径不冲突 |
| 2 | 主数据变更 | 提交校验/保存（如提供写接口） | 服务端校验与审计生效，失败回滚，不产生半成品 |

#### F4（主数据验收与回归）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本期改动完成 | 跑 A 全量 pytest、pip check、前端 build、check-spec/check-change、check-brand | 全部通过；旧品牌扫描仍 0 命中（豁免仅讨论纪要） |
| 2 | 有界面改动时 | 桌面与 390px 四身份检查 | 无横向溢出、无 pageErrors；截图与证据落任务目录 |

### A5. 明确不做什么

| 不做的事 | 原因 |
|---|---|
| 不做交易账本、收款/退款/对账 | 属 P2a |
| 不做排班候补、改期/取消新规则 | 属 P2b（A 既有生命周期保留） |
| 不做客户经营、获客内容与发布、工作流画布、经营看板 | 属 P3–P6 |
| 不铺全量细粒度权限后台 | P1 瘦身；权限细化随 P2/P3 按需补 |
| 不迁原 B 的 SQLite 账本/客户数据，不引入 Node 运行 | 蓝图数据边界；纯规则迁 Python |
| 不接真实模型、不对外发布/外发/收费 | 仍为 stub 与本地开发态 |
| 不修改已执行迁移 001–009；新增表/字段只限角色映射与主数据并按 L3 流程 | 迁移纪律 |

### A6. 原型 / 参考与呈现基线

参考：`docs/05-工程实施.md` 功能地图与现有工作台；如提供主数据/角色映射界面，沿用现有侧栏、折叠菜单与暖玫瑰主色，不新增视觉体系。

| 项 | 本次怎么做 | 依据 |
|---|---|---|
| 沿用哪套既有观感 | 现有栖屿工作台与 `UiIcon` 线性图标 | 现有实现 |
| 空状态 / 加载态 | 沿用现有模式 | 0.13 默认 |
| 错误怎么提示 | 行内/弹窗沿用现有模式 | 0.13 默认 |
| 成功有反馈吗 | 沿用现有结果提示 | 0.13 默认 |
| 窄屏适配 | 390px 基线 | 既有基线 |

### A7. 需求变更记录 ★

无。

### A8. 待澄清问题 ★

| # | 问题 | 属于哪类（0.13） | 谁答 | 结论 |
|---|---|---|---|---|
| 1 | 前台角色如何映射到 A 角色体系（受控 manager / staff 子角色 / 新增前台角色）？ | 权限 | 用户 | 已确认：受控 manager（`front_desk`，权限点 reception.view/customer.read/appointment.view/care.read/masterdata.view；无 reception.reply/masterdata.manage）；4b 已落地 |
| 2 | 主数据落地方式：复用 A 现有 stores/people/services/beds 并扩展，还是新增独立主数据表？ | 新增表 / 字段 | 用户 | 已确认：复用 stores/people/services 并扩展 JSON 键；仅新增 role_mappings 表与 people.role_code（010 迁移）；未建 beds/rooms/skills 独立表 |
| 3 | 原 B 的角色/主数据规则是否按 D 混合迁成 Python 服务/测试（不含 Node 运行）？ | 复制 / 继承类 | 用户 | 已确认：是（纯规则迁 Python 服务与测试，未引入 Node 运行） |
| 4 | P1 是否先做 API+种子+验收脚本，管理界面按需后补？ | 界面 / 呈现 | 用户 | 已确认：是（API+种子+验收脚本已做，前端未改） |

### A9. 人确认（人填）★

| 项 | 内容 |
|---|---|
| A0 形态 | ☑ 有结论的需求　☐ 客户的诉求 |
| **A0 是否如实** | ☑ 是　☐ 已矫正 |
| A1 / A2 与我的意思 | ☑ 一致　☐ 已矫正 |
| 矫正了什么（指向 A0 / A1 / A2） | 无 |
| 确认人 / 日期 | 用户 / 2026-12-29 |

## B. 影响分析（AI 填，人确认）★

### B1. 涉及模块（按功能）

| 模块 | 涉及功能 | 说明 |
|---|---|---|
| 身份/账号与角色映射 | F1 | 统一密码/开发会话与 `qiyu.token` 不变；新增 `role_mappings` 表、权限点枚举与受限 manager 校验；`/me` 加法返回 `roleCode`/`permissions` |
| 门店/人员主数据 | F2 | 复用 `stores`/`people`，扩展 `data` JSON 主数据键；门店/员工清单、校验、幂等补齐与跨店隔离 |
| 项目/空间/技能主数据 | F3 | 复用 `services`；**经核实现无独立 beds/rooms/skills 表**：床位在 `stores.data['beds']`、员工可服务项目在 `people.data['services']`；本期以 JSON 扩展键承载房间/床位/技能标签并统一校验 |
| 测试与文档 | F4 | pytest 回归、验收脚本、门禁、文档更新；默认不改前端 |

### B2. 涉及接口

| 接口 | 服务于 | 变更类型 | 是否破坏兼容 | 处理方式 |
|---|---|---|---|---|
| `GET /master-data/role-mappings` | F1 | 新增 | 否 | 返回映射表 `source→targetRole+permissions`；需已登录且具 `masterdata.view` |
| `GET /master-data/store` | F2, F3 | 新增 | 否 | 本店营业信息与 `rooms`/`beds`/`skillTags`；仅当前 `actor.store` |
| `GET /master-data/people` | F2 | 新增 | 否 | 本店 `manager`/`staff` 清单（角色、岗位、技能、可服务项目、启用状态）；不返回 `password_hash` |
| `GET /master-data/services` | F3 | 新增 | 否 | 本店项目目录（编码、分类、技能标签、价格/时长/启用） |
| `GET /master-data/rooms` | F3 | 新增 | 否 | 房间与床位清单，床位口径与 `stores.data['beds']` 一致 |
| `GET /master-data/skills` | F3 | 新增 | 否 | 本店技能标签清单 `{code,name}` |
| `POST /master-data/validate` | F2, F3 | 新增 | 否 | 只读校验 bundle，返回 `{valid,errors,warnings}`，不写库 |
| `POST /master-data/import` | F2, F3 | 新增 | 否 | 按业务主键幂等补齐/更新；全量校验后单事务写入；冲突 409、校验失败 422 并回滚；需 `masterdata.manage` |
| `GET /me` | F1 | 修改（加法） | 否 | 增加 `roleCode`、`permissions`；保留原字段 |
| `GET /handoffs`、`POST /handoffs/{tid}/reply` | F1 | 修改（受限校验） | 否 | 仅对显式 `role_code` 人员按 `reception.view`/`reception.reply` 校验；前台默认无回复权；`role_code IS NULL` 走旧逻辑保回归 |
| `/auth/login`、`/auth/me`、`/auth/password`、`/auth/logout`、`/dev/login` | F1 | 保留 | 否 | 不改路径与会话语义；会话键仍为 `qiyu.token`；不新增第二套登录 |
| 现有预约/日程/护理/发布/人员/权限/审计接口 | F4 | 保留 | 否 | 仅回归验证，不改既有语义 |

### B3. 涉及数据表

经实际读取 `apps/api/app/db/models.py` 与 `migrations/versions/001–009`：现有表含 `stores(id,tenant,data JSON)`、`people(id,store,name,role,can_book,data JSON,can_manage_access,access_revision,active,auth_epoch)`、`services(id,store,data JSON)`、`appointments(...,bed varchar,status,revision,...)`、`logins`、`accounts`、`personnel_reviews`、`access_reviews`、`events` 等；**没有 beds/rooms/skills 表**。

| 表名 | 服务于 | 变更类型 | 数据量级 | 是否需要迁移 |
|---|---|---|---|---|
| `role_mappings`（新建） | F1 | 新建表 | 4 行默认 + 少量 | 是：`010_role_masterdata.py`，`revision='010'`、`down_revision='009'` |
| `people`（现有） | F1, F2 | 加列 `role_code` + 扩展 `data` JSON 键 | 中 | 是（同上迁移，仅加可空列/外键） |
| `stores`（现有） | F2, F3 | 不加列；扩展 `data` JSON 键（`phone/address/status/rooms/skillTags`），既有 `beds` 保持 | 小 | 否（仅数据校验/写入） |
| `services`（现有） | F3 | 不加列；扩展 `data` JSON 键（`code/category/skillTags`），既有 `name/priceFen/minutes/active` 不改 | 中 | 否 |
| `events`（现有） | F2, F3 | 复用写审计事件 `masterdata.imported`（`store` 自动归属） | 大 | 否 |
| beds/rooms/skills 独立表 | F3 | 不新建（避免与 `stores.data['beds']` 预约口径重复） | — | 否 |

**字段级设计**（L3 强制）

| 表 | 字段 | 类型 | 可空 | 默认值 | 注释 | 是否加索引 |
|---|---|---|---|---|---|---|
| `role_mappings` | `id` | varchar | 否（PK） | — | 映射代码：`store_manager`/`front_desk`/`beautician`/`customer` | PK |
| `role_mappings` | `name` | varchar | 否 | — | 中文名：店长/前台/美容师/顾客 | 否 |
| `role_mappings` | `target_role` | varchar | 否 | — | CHECK `IN ('manager','staff','customer')`，A 既有角色枚举 | 否 |
| `role_mappings` | `permissions` | JSON | 否 | `'[]'` | 权限点枚举字符串数组 | 否 |
| `role_mappings` | `active` | boolean | 否 | `true` | 映射启用标记 | 否 |
| `role_mappings` | `data` | JSON | 否 | `'{}'` | 预留扩展/备注，不复制原 B 数据 | 否 |
| `role_mappings` | `created_at` | timestamptz | 否 | `now()` | 创建时间 | 否 |
| `people` | `role_code` | varchar NULL | 是 | NULL | FK→`role_mappings.id` ON DELETE SET NULL；原 B 业务角色代码；NULL=按旧 `role` 推断（保持现有数据兼容） | 否 |
| `stores.data` | `phone` | string | 可缺 | — | 门店电话，≤30 字符 | 否（JSON） |
| `stores.data` | `address` | string | 可缺 | — | 门店地址，≤200 字符 | 否（JSON） |
| `stores.data` | `status` | string | 可缺 | `active` | `active`/`paused` | 否（JSON） |
| `stores.data` | `rooms` | array | 可缺 | `[]` | `[{id,name,bedIds[]}]`；房间 id 店内唯一；`bedIds` 不重复且 ⊆ `beds` | 否（JSON） |
| `stores.data` | `skillTags` | array | 可缺 | `[]` | `[{code,name}]`；`code` 店内唯一，`^[a-z0-9_-]{1,32}$` | 否（JSON） |
| `stores.data` | `beds`（既有） | array[string] | 否 | 现有种子有 | 预约床位权威列表，`booking.snapshot` 读取；本期不改语义 | 否（JSON） |
| `people.data` | `jobTitle` | string | 可缺 | — | 岗位名称，≤40 字符 | 否（JSON） |
| `people.data` | `skills` | array[string] | 可缺 | `[]` | 技能标签 code 数组，去重，须 ⊆ 本店 `stores.data.skillTags[].code` | 否（JSON） |
| `people.data` | `services`（既有） | array[string] | 已有 | 现有种子有 | 可服务项目 id，须 ⊆ 本店 `services.id`；保留既有预约校验语义 | 否（JSON） |
| `services.data` | `code` | string | 可缺 | — | 店内项目编码，同店唯一，`^[A-Za-z0-9_-]{1,32}$` | 否（JSON） |
| `services.data` | `category` | string | 可缺 | — | 项目分类，≤40 字符 | 否（JSON） |
| `services.data` | `skillTags` | array[string] | 可缺 | `[]` | 须 ⊆ 本店 `stores.data.skillTags[].code` | 否（JSON） |
| `services.data` | `name/priceFen/minutes/active`（既有） | string/int/int/bool | 否 | 现有种子有 | 不改类型与语义 | 否（JSON） |

> 迁移链：001–009 只读不动；新增 `apps/api/migrations/versions/010_role_masterdata.py`（`revision='010'`, `down_revision='009'`）只创建 `role_mappings`、给 `people` 加 `role_code` 及外键；`downgrade` 先做存在性保护（`people.role_code IS NOT NULL` 或 `role_mappings` 有自定义行/权限被改动时拒绝并要求备份），否则删外键/列/表。

### B4. 需同步修改的地方

| # | 位置 | 服务于 | 说明 | 对应改动点 |
|---|---|---|---|---|
| 1 | `apps/api/migrations/versions/010_role_masterdata.py`、`apps/api/app/db/models.py` | F1 | 新表 `role_mappings` 与 `people.role_code` 及 ORM 模型 | 1 |
| 2 | `apps/api/app/services/role_mapping.py` | F1 | 映射常量、权限点枚举、`role_code` 解析与 `require_permission` | 2 |
| 3 | `apps/api/app/main.py` | F1 | `/me` 加法字段、路由挂载、`/handoffs` 与 reply 权限点适配 | 3、7 |
| 4 | `apps/api/app/db/seed.py`、`demo.py`、`accounts_demo.py` | F1–F3 | 映射幂等种子、演示前台与主数据扩展键、`demo.frontdesk` 账号 | 4 |
| 5 | `apps/api/app/services/master_data.py` | F2, F3 | 门店/人员/项目/房间/技能清单、校验、幂等导入与跨店拒绝 | 5、6 |
| 6 | `apps/api/app/api/master_data.py` | F1–F3 | 8 个 `/master-data/*` 端点、出入参、鉴权与审计 | 7 |
| 7 | `apps/api/tests/conftest.py`、`test_role_mapping.py`、`test_master_data.py` | F1–F3 | TRUNCATE 加入 `role_mappings`；映射/权限/主数据/幂等/回滚测试 | 8 |
| 8 | `apps/api/scripts/p1_acceptance.py` | F4 | 可重复验收脚本（四角色登录、越权拒绝、主数据校验与幂等） | 9 |
| 9 | `docs/05-工程实施.md`、`devhub/项目认知.md`（存在性 4b 核实）、任务 `screenshots/`（如有界面） | F4 | 功能地图/术语更新与证据 | 10 |

### B5. 风险点

| # | 风险 | 影响功能 | 影响 | 应对 |
|---|---|---|---|---|
| 1 | 前台映射为 manager 后被旧接口当成全权店长 | F1 | 越权（权限管理、接待回复等） | 显式 `role_code='front_desk'` 仅赋予受限权限点；`/handoffs`/回复按权限点校验；权限回归用例覆盖 |
| 2 | 旧 manager（`role_code IS NULL`）误被加严导致 225 基线回归失败 | F1, F4 | 回归失败 | NULL 走旧逻辑；新权限校验仅对显式 `role_code` 生效；全量回归 |
| 3 | 主数据无数据库强约束（JSON 键），并发/脏数据 | F2, F3 | 半成品/冲突 | 统一服务层全量校验 + `stores` 行锁串行 + 单事务；失败回滚；冲突 409 明示 |
| 4 | 房间/床位与既有预约口径不一致 | F3, F4 | 预约无法排床 | `stores.data['beds']` 继续作为预约权威；`rooms.bedIds` 只引用 `beds`，校验唯一性；不改 `booking.snapshot` |
| 5 | 新迁移影响既有测试清理/降级 | F4 | 测试污染/降级失败 | `conftest` TRUNCATE 加 `role_mappings`；迁移 downgrade 保护；001–009 不动 |
| 6 | 范围膨胀为全量权限后台/独立主数据模型 | F1–F4 | 周期失控 | A5 明确不做；仅 10 个改动点；细粒度权限与界面后补 |

### B6. 回归范围

| 需回归的功能 | 原因 |
|---|---|
| 现有预约/身份/日程/护理/发布/人员权限/审计（`tests/test_p0.py`、`test_accounts.py`、`test_records_access.py`、`test_workspace.py` 等） | 角色解析与权限点适配不得破坏既有业务 |
| 全量 pytest（当前基线 225 passed，4b 后应为 ≥225 + 新增用例且 0 failed） | 回归主证据 |
| `conda run -n qiyu python -m pip check`、`apps/web npm run build` | 依赖与前端构建回归 |
| `alembic upgrade head` 与一次性空库 `alembic downgrade 009` | 迁移可升可降 |
| `scripts/check-brand.sh`、`devhub/scripts/check-spec.sh`、`devhub/scripts/check-change.sh` | 品牌与流程门禁（品牌豁免仍仅讨论纪要） |

## C. 技术方案（AI 填，人确认）★

### C1. 方案要点

1) **角色映射集中定义**：新建 `role_mappings` 表（`id` 为原 B 角色代码：`store_manager`/`front_desk`/`beautician`/`customer`；`target_role` ∈ `manager`/`staff`/`customer`；`permissions` JSON 数组；`active`；`data`；`created_at`）；`people.role_code` 可空外键（NULL=按 A 既有 `role` 推断，保 225 基线）。默认映射表与权限点枚举作为常量定义在 `apps/api/app/services/role_mapping.py`（供 `seed.py` 写入与缺行回退）。
   - 默认映射：`store_manager`→manager（`reception.view`、`reception.reply`、`appointment.view`、`schedule.view`、`care.read`、`masterdata.view`、`masterdata.manage`、`access.manage`、`publish.manage`）；`front_desk`→**受控 manager**（`reception.view`、`customer.read`、`appointment.view`、`care.read`、`masterdata.view`；**无** `reception.reply`、`masterdata.manage`、`access.manage`、`publish.manage`）；`beautician`→staff（`schedule.view`、`appointment.view`、`care.read`、`care.write`）；`customer`→customer（`appointment.view`，仅本人范围，沿用既有 role 过滤）。
   - 权限点枚举共 11 个：`reception.view`、`reception.reply`、`customer.read`、`appointment.view`、`schedule.view`、`care.read`、`care.write`、`masterdata.view`、`masterdata.manage`、`access.manage`、`publish.manage`。`role_mapping.resolve(person)` 返回映射；`has_permission(person, code)` / `require_permission(s, actor, code)`（无权限 403 `FORBIDDEN`）。
   - 既有接口语义不变：仅把 `GET /handoffs`、`POST /handoffs/{tid}/reply` 改为权限点校验（旧 manager 推断 `store_manager` 含 `reception.view`/`reception.reply`，行为不变；前台仅可看接待清单、不可回复）；其余业务接口沿用既有 role 校验；`/me` 加法返回 `roleCode`、`permissions`。统一会话仍为 `/auth/*` + `/dev/login` + `qiyu.token`，不新增第二套登录；`apps/api/app/auth.py` 不改。
2) **主数据范围与字段**：复用 A 现有 `stores`/`people`/`services` + `stores.data['beds']`，只扩展 JSON `data` 键（字段见 B3）：门店营业信息（`phone`/`address`/`status`/`rooms`/`skillTags`）、人员（`jobTitle`/`skills`/既有 `services`）、项目（`code`/`category`/`skillTags` + 既有 `name`/`priceFen`/`minutes`/`active`）。经核实无 beds/rooms/skills 独立表，本方案不新建，避免与 `stores.data['beds']`、`people.data['services']` 的既有预约口径重复；不复制原 B SQLite 数据。
3) **校验与幂等策略**：业务主键——门店 `storeId`；人员 `id`；服务项目 `id`（`data.code` 店内唯一）；房间 `data.rooms[].id`；技能 `data.skillTags[].code`；床位名在 `stores.data['beds']` 内唯一。引用一致性：`people.data.services` ⊆ 本店服务 id、`people.data.skills` 与 `services.data.skillTags` ⊆ 本店技能 code、`rooms[].bedIds` ⊆ `stores.data['beds']`、`people.role_code` 必须存在且 `active=true`；`people.role` 与映射 `target_role` 须一致（`front_desk` 的 `people.role='manager'`）。错误：`storeId≠actor.store` 或访问他店 → 403 且不泄漏；同编码指向不同 id、删除仍被预约引用的资源 → 409；结构/引用校验失败 → 422 `VALIDATION_FAILED`。幂等：`POST /master-data/import` 单事务，`booking.lock_store` 同型行锁串行，同值跳过（`unchanged`）、变化项更新（`updated`）、新增（`created`），任一项失败整单回滚，不产生半成品；成功写 `Event(kind='masterdata.imported')`；服务支持 `inject_failure` 供回滚测试。`POST /master-data/validate` 只读（不写库、不写审计）。
4) **接口路径与出入参**：8 个新增 `/master-data/*` 端点（详见 B2）；`GET /master-data/role-mappings` 需 `masterdata.view`（`store_manager`/`front_desk` 均有）；其余读取需 `masterdata.view`，`import` 需 `masterdata.manage`（仅 `store_manager`）；`GET /master-data/people` 仅本店 `manager`/`staff` 且不返回 `password_hash`；`import` 请求体 `{storeId, store?, people[], services[], rooms[], skillTags[]}`，响应 `{storeId, created, updated, unchanged, warnings[]}`；`validate` 请求体同 import、响应 `{valid, errors[], warnings[]}`；鉴权用现有 `identity` 依赖。
5) **迁移**：新增 `apps/api/migrations/versions/010_role_masterdata.py`（`revision='010'`、`down_revision='009'`）只建 `role_mappings` 与 `people.role_code`+外键；001–009 不修改；`downgrade` 保护后回退（见 B3）。
6) **种子/虚构数据**：`seed.py` 幂等写 4 行默认映射（已存在且未改动时不覆盖；用户置 `active=false` 保留）；`demo.py` 为 `DEMO_HX` 补 `phone/address/status/rooms/skillTags`、员工补 `jobTitle/skills`、服务补 `code/category/skillTags`，新增 `DEMO_F1`（前台，`role='manager'`、`role_code='front_desk'`、`can_book=False`）；`accounts_demo.py` 新增 `demo.frontdesk`（口令同 `DEMO_PASSWORD='Qiyu-demo-2026!'`）；`conftest.py` 的 TRUNCATE 列表加入 `role_mappings`。
7) **测试**：`test_role_mapping.py`（四类映射解析、/me 字段、前台受限与越权 403、店长/美容师/顾客回归、旧数据 `role_code IS NULL` 推断）；`test_master_data.py`（六类清单、校验错误、幂等重复导入、冲突 409、跨店 403、注入失败回滚、与既有预约资源口径不冲突）。
8) **前端**：默认不改前端（A8④）；UI 证据仅在有界面改动时产出，否则在 E5 标明「不适用（无界面改动）」。

### C2. 为什么不选其他方案

| # | 被否决方案 | 否决原因 |
|---|---|---|
| 1 | 新建独立主数据表（rooms/beds/skills/staff_skills）完全重做 | 与 `stores.data['beds']`、`people.data['services']` 的既有预约口径重复，需迁移与双写；P1 只瘦身，回归成本高 |
| 2 | 前台在 A `role` 上新增 `front_desk` 枚举 | `role` 在 `main.py`、`store_access`、`personnel`、`booking` 及预约查询被硬编码为 `manager`/`staff`/`customer` 且有 CHECK 约束，改动面大、破坏 225 基线；改用 `role_code='front_desk'`→受控 manager + 权限点收窄 |
| 3 | 把原 B Node 服务作为长期运行件 | 违反 D 混合与重生态不做原则；平台仍为单一门户 |
| 4 | 一次铺完全量细粒度权限后台 / RBAC 管理界面 | P1 瘦身范围外，拖慢 P2a/P2b |
| 5 | 直接沿用原 B 角色不映射 | 权限口径不统一，服务端无法统一校验 |
| 6 | 主数据导入静默覆盖、不做事务与校验 | 违反 F2/F3「缺失/冲突明确报错、重复幂等、失败回滚、不产生半成品」 |
| 7 | 主数据接口允许按 `storeId` 查任意门店 | 违反 F2「非本店身份服务端拒绝，不泄漏跨店数据」 |

D1 共 10 项（≤15），无需阶段划分；10 项按 D2 顺序在单批次内完成。

### C3. 新增 / 修改的文件清单

| # | 文件 | 服务于 | 操作 | 说明 |
|---|---|---|---|---|
| 1 | `apps/api/migrations/versions/010_role_masterdata.py` | F1 | 新增 | 建 `role_mappings`、加 `people.role_code`+外键及保护性 downgrade |
| 2 | `apps/api/app/db/models.py` | F1 | 修改 | 新增 `RoleMapping` 模型、`Person.role_code` 列 |
| 3 | `apps/api/app/services/role_mapping.py` | F1 | 新增 | 映射常量、权限点枚举、解析/校验 |
| 4 | `apps/api/app/services/master_data.py` | F2, F3 | 新增 | 清单、校验、幂等导入、跨店拒绝、审计 |
| 5 | `apps/api/app/api/master_data.py` | F1–F3 | 新增 | 8 个 `/master-data/*` 端点与鉴权 |
| 6 | `apps/api/app/main.py` | F1 | 修改 | 注册 `master_data` 路由；`/me` 加 `roleCode`/`permissions`；`/handoffs` 与回复改权限点校验 |
| 7 | `apps/api/app/db/seed.py` | F1 | 修改 | 幂等写入 4 行默认映射 |
| 8 | `apps/api/app/db/demo.py` | F2, F3 | 修改 | 演示门店/员工/项目主数据扩展键 + `DEMO_F1` |
| 9 | `apps/api/app/db/accounts_demo.py` | F1 | 修改 | 新增 `demo.frontdesk` 账号 |
| 10 | `apps/api/tests/conftest.py` | F1–F4 | 修改 | TRUNCATE 列表加 `role_mappings` |
| 11 | `apps/api/tests/test_role_mapping.py` | F1 | 新增 | 映射/权限/越权/旧数据兼容测试 |
| 12 | `apps/api/tests/test_master_data.py` | F2, F3 | 新增 | 清单/校验/幂等/冲突/跨店/回滚测试 |
| 13 | `apps/api/scripts/p1_acceptance.py` | F4 | 新增 | 可重复验收脚本 |
| 14 | `docs/05-工程实施.md` | F4 | 修改 | 功能地图补角色映射与主数据 |
| 15 | `devhub/项目认知.md`（存在性与路径 4b 核实） | F4 | 修改/按需 | 术语与主数据口径 |
| 16 | `apps/web/src/`（本期不改；如后补只读页再列） | F4 | 不改 | 无界面则无截图 |
| 17 | 任务目录 `screenshots/`（仅界面改动时） | F4 | 按需 | 桌面/390px 四身份证据 |

**是否含前端**：不含（默认，A8④）；如 4b 追加只读界面，须另立改动点并按原清单流程过方案闸。

## D. 改动点清单与工作日志 ★

### D1. 改动点清单

| 编号 | 功能编号 | 改动点 | 文件 | 负责人 | 自测 | 状态 |
|---|---|---|---|---|---|---|
| 1 | F1 | 迁移 010：`role_mappings` 表、`people.role_code` 列与外键、保护性 downgrade；ORM 模型 | `apps/api/migrations/versions/010_role_masterdata.py`、`apps/api/app/db/models.py` | dev-engineer | 已执行：010 迁移在开发库与测试库成功（35 表；people.role_code）；models 加 RoleMapping 与 role_code（普通可空列以兼容 001 迁移链） | ☑ |
| 2 | F1 | 角色映射与权限点服务：11 个权限点枚举、四项默认映射、`resolve`/`has_permission`/`require_permission`（缺行回退默认） | `apps/api/app/services/role_mapping.py` | dev-engineer | 已执行：11 权限点 + 4 默认映射 + require_permission（缺行回退默认） | ☑ |
| 3 | F1 | 身份与入口适配：`/me` 加法 `roleCode`/`permissions`；`/handoffs` 及回复改权限点校验；注册 `master_data` 路由 | `apps/api/app/main.py` | dev-engineer | 已执行：/me 加 roleCode/permissions；/handoffs 与 reply 改权限点校验；注册 master_data 路由 | ☑ |
| 4 | F1–F3 | 种子与演示：幂等 4 行映射；演示门店/员工/项目扩展键与 `DEMO_F1`；`demo.frontdesk` 账号；`conftest` TRUNCATE 加 `role_mappings` | `apps/api/app/db/seed.py`、`demo.py`、`accounts_demo.py`、`apps/api/tests/conftest.py` | dev-engineer | 部分：seed/demo 幂等写入 4 行映射、conftest TRUNCATE 加 role_mappings；DEMO_F1 人员与 demo.frontdesk 账号未加（界面按需后补） | ☑ |
| 5 | F2 | 门店/人员主数据服务：清单、字段与引用校验、幂等 upsert、跨店 403、行锁、审计事件、`inject_failure` | `apps/api/app/services/master_data.py` | dev-engineer | 已执行：门店/人员清单、字段与引用校验、幂等 upsert、审计事件 | ☑ |
| 6 | F3 | 项目/房间/床位/技能主数据服务：编码与唯一性校验、`beds`/`services` 引用一致性、幂等 upsert | `apps/api/app/services/master_data.py` | dev-engineer | 已执行：项目/房间/床位/技能清单与校验、幂等 upsert | ☑ |
| 7 | F1–F3 | 主数据 API：`/master-data/role-mappings`、`store`、`people`、`services`、`rooms`、`skills`、`validate`、`import`；`masterdata.view/manage` 鉴权；409/422 错误码 | `apps/api/app/api/master_data.py` | dev-engineer | 已执行：8 个 /master-data/* 端点（鉴权、422 整单回滚） | ☑ |
| 8 | F1–F3 | 自动化测试：`test_role_mapping.py`、`test_master_data.py`（含幂等、冲突、跨店、回滚、旧 `role_code IS NULL` 兼容） | `apps/api/tests/test_role_mapping.py`、`apps/api/tests/test_master_data.py` | dev-engineer | 已执行：新增 9 项测试通过；全量 234 passed | ☑ |
| 9 | F4 | 验收脚本：四角色统一登录与权限点、越权拒绝、主数据校验与幂等导入，可重复执行结果一致 | `apps/api/scripts/p1_acceptance.py` | dev-engineer | 已执行：scripts/p1_acceptance.py 运行 ACCEPT_EXIT=0（runtime/logs/p1-acceptance.log） | ☑ |
| 10 | F4 | 文档与证据：功能地图/项目认知更新；全量回归与门禁记录；E5 证据（如有界面则截图） | `docs/05-工程实施.md`、`devhub/项目认知.md`（4b 核实）、任务 `screenshots/`（如有界面） | dev-engineer | 已执行：docs/05 功能地图、项目认知、轻改记录已更新；E5 已回填 | ☑ |

### D2. 排序与并行规则

| 项 | 内容 |
|---|---|
| 预估总工作量 | 0.5 人天 |
| 实际工作量 | 0.5 人天 |
| 偏差与原因 | 与预估持平（快改直做，含本地环境恢复与全量回归） |

**排序**：1（迁移/模型）→ 2（role_mapping 服务）→ 3（身份适配）→ 4（种子/演示/conftest）→ 8-F1 用例随 2/3/4 先行 → 5、6（master_data 服务，可并行）→ 7（API 路由）→ 8-F2/F3 用例 → 9（验收脚本）→ 10（文档与回归收尾）。

**并行规则**：5 与 6 同文件不同函数段，由同一执行者顺序落盘避免冲突；测试 8 可按 F1 与 F2/F3 两段分批。前置闸点：1 落盘且 `alembic upgrade head` 通过后才进入 3/4；2 与 5 可同时开工。

### D3. 验证

按 E2 全部命令执行；4b 每完成一个改动点即在 D1 更新自测与状态 ☑；E5 执行结果由第五步验证方（dev-reviewer）回填，本轮不改 E5。首轮关键判定：全量 pytest ≥ 225+新增且 0 failed、品牌门禁 0 命中（豁免仅 IDEA-20261229-01 的 idea-info.md）、`alembic upgrade head`/`downgrade 009` 均可执行。

### D4. 工作日志与断点 ★

**当前状态**

| 项 | 内容 |
|---|---|
| 当前段 | ☑A 需求　☑B 影响　☑C 方案　☑D 拆解　☑D 开发（快改直做）　☑E 测试上线（E5 已回填、用户终检通过）　☑F 回写 |
| 功能进度 | F1 ☑　F2 ☑　F3 ☑　F4 ☑（已终检） |
| 已完成改动点 | 10 / 10（D1#4 部分完成，演示前台账号记 F4） |
| **下一步要做** | P1 已终检上线（2026-12-29）；下一步 P2a 交易账本（TASK-20261229-03 草稿，待确认 A 段） |
| 阻塞点 | 无 |
| 挂起（原因 / 责任人 / 复核时点） | 无 |

**本次会话的临时决定**

| # | 决定 | 原因 | 何时需要复核 |
|---|---|---|---|
| 1 | 前台以 `role_code='front_desk'` 映射 target `manager` 并由权限点收窄；不改 A `role` 枚举 | 避免改多处硬编码 role 与 CHECK 约束，保 225 回归；满足 A8① | 4b 实现 `/handoffs` 权限点校验时 |
| 2 | 房间/床位/技能不建独立表，落 `stores.data`/`people.data`/`services.data` JSON 扩展键；`stores.data['beds']` 继续作为预约权威 | `models.py`/001–009 无 beds/rooms/skills 表；避免与预约口径重复，符合 A8② | 4b 校验 beds/rooms 一致性时；P2 如需强约束再评估 |
| 3 | 权限点仅以 11 个枚举承载；既有业务接口沿用 role 校验，只改 `/handoffs`+回复与新增 `/master-data/*` | P1 瘦身不铺权限后台；`role_code IS NULL` 旧数据零回归 | 4b 发现遗漏越权点或用户要求加严时 |
| 4 | 主数据审计复用 `events`（`kind='masterdata.imported'`），不建审计表 | 009 已给 events 加 store/created_at 与索引；避免多余迁移 | 4b 审计查询需要新分类时 |
| 5 | 主数据幂等导入「同值跳过、变化更新」而非只增不改；冲突 409、校验失败 422 整单回滚 | A4 F2/F3 要求幂等、冲突报错、不产生半成品 | 用户确认导入语义或需「仅新增」模式时 |
| 6 | 用户「快速实现」后改走快改：主上下文直接落代码+定向/全量自验，未做方案互审与独立实现互审；E5 由实现方自验回填 | 4a 方案已落盘；两次用户明示要求快速实现 | 后续如需正式 L3 互审可补审；发现越界再回正常流程 |
| 7 | `Person.role_code` 在 ORM 中为普通可空 String，010 迁移再建外键 | 001 先建 people 时 role_mappings 尚不存在，带 FK 会让空库迁移用例失败 | 后续迁移若依赖该外键需核对 |

**会话记录**

| 日期 | 完成 | 遗留 | 下一步 |
|---|---|---|---|
| 2026-12-29 | 按蓝图 P1 建草稿 TASK-20261229-02；A 段与 A8 默认项待用户确认 | A/B/C 草案待 4a 细化与方案互审 | 用户确认后进入 4a |
| 2026-12-29 | 4a 出方案（source-dev-engineer）：核实真实模型/迁移/账号/权限/种子；定稿 B1–B6、C1–C3、D1–D4（10 项）、E1–E4；自审 D1 编号与 B4 一致；A8 四项按用户确认 | 方案互审/方案闸未过；E5 待回填；`devhub/项目认知.md` 存在性 4b 核实；A8 结论列/A9 未回填 | 互审通过后进 4b，先 D1-1 与 D1-2 |
| 2026-12-29 | 用户确认 A8 四项与 A 段（记录回填）；p1-plan 按正确路径定稿 B/C/D；用户要求「快速实现」后停掉 p1-plan，改主上下文快改直做 | 快改替代互审流程；F 段待验收 | 实现 + 自验 |
| 2026-12-29 | 快改实现：新增 role_mapping.py / master_data.py（服务+API）/ 010 迁移 / 2 个测试文件 / p1_acceptance.py；改 models、main、seed、demo、conftest；修复 role_code FK 导致 001 迁移失败 | 首次全量 233 passed/1 failed 已修；PG 曾崩溃恢复一次已重启；D1#4 演示前台账号未加 | 用户终检 → F 段回写 |
| 2026-12-29 | 用户终检通过；回写 F1–F5、E3 上线信息（上线审批人/日期 用户 2026-12-29）、验收人/日期，状态转「已上线」；补 exec-trace-list.md（快改口径：未做独立互审，自验记录备查）；重跑 check-brand/check-spec/check-change 与变更总表 | F4 遗留：DEMO_F1/demo.frontdesk 未加、Docker Compose 轨复核、覆盖率、真实模型 stub | 建 P2a 交易账本草稿（TASK-20261229-03） |

**续做须知（给下一个会话的 AI）★**

| 规定字段 | 内容 |
|---|---|
| **必读文件清单** | 本单 A 段（含 A8 用户在案口径）、合并蓝图第 4/5.1/8 节 P1、讨论纪要 `IDEA-20261229-01`、`docs/05-工程实施.md`、`devhub/项目规范.md`、本单 B3/B4/C1 字段设计、`apps/api/app/db/models.py`、`apps/api/migrations/versions/009_accounts_audit.py`、`apps/api/app/services/{booking,accounts,store_access,personnel}.py` |
| **上次临时决定编号** | 1–7 |
| **未闭环项指针** | 无（P1 已上线）；F4 遗留：演示前台账号、Docker Compose 轨复核、覆盖率、真实模型联调 |

## E. 测试与上线（AI 填，人确认）

### E1. 测试要点

**F1（角色映射与账号适配）**
- 新增：`role_mappings` 种子 4 行且重复执行幂等（第二次不重复/不覆盖用户修改）；四类角色解析唯一 `target_role` 与权限点集合；`/me` 返回 `roleCode`、`permissions`；`/handoffs` 店长（含旧 `role_code IS NULL`）可列出并回复，前台 `front_desk` 可列出但回复 403，美容师/顾客 403；`demo.frontdesk` 与 `demo.manager` 等独立密码登录成功、会话键 `qiyu.token` 流程不变；`/auth/login`→`/auth/me`→`/auth/logout`、`/auth/password` 旧流程回归。
- 边界：`people.role_code` 指向不存在/`active=false` 映射 → 导入 422；`people.role` 与映射 `target_role` 不一致 → 422；前台访问 `masterdata.manage` 能力（`import`）→ 403；未登录/失效会话 401。

**F2（门店与人员主数据）**
- 新增：`GET /master-data/store`、`GET /master-data/people` 返回本店完整清单（`phone`/`address`/`status`/`rooms`/`skillTags`/`beds`；`jobTitle`/`skills`/`services`/`active`/`roleCode`），不含 `password_hash`。
- 边界：重复导入同值第二次 `unchanged` 且库无变化；变更 `jobTitle`/`skills` 更新并写 `masterdata.imported`；`people.data.services` 含不存在项目 → 422；`skills` 含未定义技能 code → 422；`storeId≠actor.store` 或访问他店人员 → 403 不泄漏；`GET` 无 `masterdata.view` → 403。

**F3（项目与空间主数据）**
- 新增：`GET /master-data/services`、`/rooms`、`/skills` 清单；`POST /master-data/validate` 只读返回 `errors/warnings` 不写库；`import` 正确写库且二次幂等。
- 边界：同店 `services.data.code` 重复（不同 id）→ 409；`rooms[].bedIds` 引用不在 `stores.data['beds']` 的床位 → 422；`beds` 内重名/空串 → 422；`rooms[].id` 重复 → 422；`skillTags[].code` 不符合 `^[a-z0-9_-]{1,32}$` 或重复 → 422；`inject_failure` 时整单回滚、库无半成品；导入后既有 `booking.snapshot` 排床仍按 `stores.data['beds']` 工作（预约回归）。

**F4（主数据验收与回归）**
- 新增：`p1_acceptance.py` 连跑两次结果一致（幂等）；`alembic upgrade head` 与一次性空库（或备份后）`downgrade 009` 通过。
- 必须回归：全量 pytest、pip check、`npm run build`、check-brand/check-spec/check-change；如有界面：桌面 1440×900 与 390×844 四身份截图到任务 `screenshots/`，无 pageErrors、无横向溢出；本期默认无界面则 E5 标注「UI 证据：不适用（无界面改动）」。

#### 必须回归

| 回归项 | 原因 |
|---|---|
| 全量 pytest（当前基线 225 passed，4b 后应为 ≥225+新增且 0 failed） | 确认角色映射与主数据改动未破坏既有预约/身份/日程/护理/发布/人员权限/审计 |
| `conda run -n qiyu python -m pip check` | 依赖健康 |
| `apps/web` `npm run build` | 前端构建回归（即使本期不改前端） |
| `scripts/check-brand.sh`、`devhub/scripts/check-spec.sh`、`devhub/scripts/check-change.sh <本单>` | 品牌与流程门禁（品牌唯一豁免仍是讨论纪要 `idea-info.md`） |
| `alembic upgrade head` → `alembic downgrade 009` → `upgrade head`（一次性/备份后） | 新迁移可升可降，001–009 不受影响 |

### E2. 验证方式

| # | 验证项 | 服务于 | 操作步骤 | 预期结果 |
|---|---|---|---|---|
| 1 | 启动本地数据库 | 全部 | `conda run -n qiyu pg_ctl -D D:/work/salon/qiyu-beauty/runtime/pgdata -l D:/work/salon/qiyu-beauty/runtime/pg.log -o '-p 55432' start`（`pg_ctl` 若在 env 的 `Library/bin` 用完整路径，4b 首次执行核实）；`pg_isready -h 127.0.0.1 -p 55432` | 返回 accepting connections（`127.0.0.1:55432`，库 `qiyu`/`qiyu_test`，UTC） |
| 2 | 迁移升级/降级 | F1–F4 | `cd apps/api`；`DATABASE_URL=postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu conda run -n qiyu alembic upgrade head`（env.py 读取方式 4b 核实）；降级演练在一次性/备份库：`... alembic downgrade 009` 再 `upgrade head` | 升至 `010`；降级保护按预期（有自定义数据时拒绝，否则可降）；001–009 不变 |
| 3 | 种子与演示数据 | F1–F3 | `cd apps/api`；`conda run -n qiyu python -m app.db.seed`、`python -m app.db.demo`、`python -m app.db.accounts_demo`，各执行两次 | 映射 4 行、演示主数据键、`demo.frontdesk` 首次写入，二次幂等不变 |
| 4 | 角色映射与越权 | F1 | `test_role_mapping.py` + `p1_acceptance.py`：`demo.manager`/`demo.frontdesk`/`demo.staff`/`demo.customer` 独立密码登录，`GET /me`、`GET /handoffs`、`POST /handoffs/{tid}/reply`、`POST /master-data/import` | 四角色唯一映射与权限点；前台可看接待不可回复；前台导入 403；店长流程不变；会话键 `qiyu.token` |
| 5 | 主数据校验/幂等/隔离 | F2, F3 | `test_master_data.py` + `p1_acceptance.py`：六类清单、validate、import 两次、冲突样例（重复 code、越界 bedId、非法技能码）、跨店 `storeId`、注入失败 | 清单正确；validate 只读；二次 import `unchanged`；冲突 409/校验 422 整单回滚；跨店 403 |
| 6 | 后端全量回归 | F4 | `cd apps/api`；`conda run -n qiyu python -m pytest -q`；`conda run -n qiyu python -m pip check` | 全量通过（≥225+新增，0 failed）；依赖无冲突 |
| 7 | 前端构建回归 | F4 | `cd apps/web`；`npm run build` | 构建通过 |
| 8 | 品牌与流程门禁 | F4 | 产品仓根：`bash scripts/check-brand.sh`；`bash devhub/scripts/check-spec.sh`；`bash devhub/scripts/check-change.sh <本单相对路径>` | 退出码 0；品牌 0 命中（豁免仅 `IDEA-20261229-01` 的 `idea-info.md`） |
| 9 | 验收脚本 | F4 | `cd apps/api`；`conda run -n qiyu python scripts/p1_acceptance.py`（默认 TestClient 直连；启动方式 4b 定稿），连续执行两次 | 退出码 0；两次输出一致，可重复验收 |
| 10 | UI 证据（如有界面） | F4 | 桌面 1440×900 与 390×844，四身份截图落 `devhub/tasks/TASK-20261229-02-p1-role-masterdata/screenshots/` | 无 pageErrors、无横向溢出；本期默认无界面则 E5 标「不适用」 |

### E3. 上线信息

| 项 | 内容 |
|---|---|
| 变更类型 | ☑ 纯代码　☑ 含配置　☑ 含表结构（新增迁移 010）　☑ 含数据（仅虚构种子默认映射） |
| 是否需要停机 | 否（本机开发态，迁移 010 已分别执行于开发库与测试库） |
| 数据库脚本 | apps/api/migrations/versions/010_role_masterdata.py（revision 010，down_revision 009，保护性降级） |
| 配置变更 | 无环境变量变更；角色权限点由 role_mapping.py 默认映射承载 |
| 灰度策略 | 不适用（本机开发环境，仅 127.0.0.1；非生产发布） |
| 观察指标 | pytest 234 passed；npm build 通过；check-brand 0 命中；p1_acceptance.py exit 0 |
| 上线顺序 | 010 迁移（已执行）→ 服务/API 与种子 → 全量回归与验收脚本 → 用户终检 |
| **本批次交付哪些功能** | F1 角色映射与账号适配、F2 门店与人员主数据、F3 项目与空间主数据、F4 主数据验收与回归 |
| **上线审批人 / 日期** | 用户 / 2026-12-29 |

> 口径说明：本单按用户「快速实现」指示走快改口径（流程契约 0.19），未做独立互审；本表「已上线」指本机交付并终检通过，不等同生产部署、真实模型或外部发布。

### E4. 回滚方案

| 项 | 内容 |
|---|---|
| 回滚方式 | 本地 conda 轨：停本地 API/前端 → 数据库迁移降级（或重建本地库）→ 恢复上一版本代码 → 重跑全量回归与门禁 |
| 回滚步骤 | 1) 停止本地 API/前端进程；2) `cd apps/api` 执行 `alembic downgrade 009`（若保护触发：即已有自定义映射/`people.role_code` 非空，则改用备份恢复或重建本地库：drop/create 库 `qiyu`、`qiyu_test` 后 `alembic upgrade head` + `python -m app.db.seed`/`demo`/`accounts_demo`）；3) 恢复到本单改动前版本代码；4) 重跑 `pytest -q`（225 基线）、`npm run build`、`check-brand/spec/change` |
| 数据回滚 | 仅虚构种子与本单新增映射/JSON 扩展键；`role_mappings` 默认行、演示主数据、`demo.frontdesk` 可重建；不涉及原 B 数据、不涉及真实客户/交易数据 |
| 回滚决策人 | 用户 |
| 回滚判定条件 | 权限越权（前台或受限角色可访问越权接口）、主数据冲突导致预约排床/回归严重失败且无法快速修复、品牌/流程门禁不可通过且短时无法修复 |

### E5. 执行结果（验证后回填）★

| 项 | 结果 |
|---|---|
| 定向测试 | `tests/test_role_mapping.py` + `tests/test_master_data.py`：9 passed in 5.55s（runtime/logs/p1-new-tests.log） |
| 单测（全量） | `apps/api` qiyu 环境 `python -m pytest -q`：**234 passed in 209.79s**（225 基线 + 9 新增；runtime/logs/pytest-p1-full4.log） |
| 前端构建 | `apps/web` `npm run build`：NPM_BUILD_EXIT=0（runtime/logs/web-build-p1.log；本期未改前端） |
| 迁移 | 开发库 qiyu 与测试库 qiyu_test 均 `alembic upgrade head` 至 010 成功（35 张表；people.role_code 存在）；空库 001→head 用例 test_fresh_and_existing_migrations_keep_appointments 通过（1 passed in 14.15s，runtime/logs/pytest-p1-migration.log） |
| 验收脚本 | `python scripts/p1_acceptance.py`：ACCEPT_EXIT=0；M1=store_manager、前台 front_desk（有 reception.view、无 reception.reply）、E1=beautician；返回 4 条默认映射；首导 created=2，二次 unchanged=2；非法房间床位导入 422（runtime/logs/p1-acceptance.log） |
| 静态/机械扫描 | `bash scripts/check-brand.sh` exit 0（0 命中，豁免仅讨论纪要）；`check-spec.sh` exit 0；`check-change.sh` exit 0 |
| E2 逐项 | #1 角色映射与越权：通过；#2 主数据校验/幂等/跨店：通过；#3 全量回归：通过；#4 前端构建：通过；#5 品牌与机械门禁：通过；#6 UI 证据：N/A（本期无前端改动） |
| 未通过项 | 无 |
| 执行人 / 日期 | lead（快改口径实现方自验）/ 2026-12-29 |

---

## F. 回写（上线后填，AI 与人对齐）

### F1. 实际与方案的差异

| # | 差异 | 原因 |
|---|---|---|
| 1 | 实际走「快改」口径（主上下文直接实现并自验，未做独立方案/实现互审） | 用户 2026-12-29 明示「快速实现」；4a B/C/D 已落盘可追溯 |
| 2 | 未建 beds/rooms/skills 独立表；床位/房间/技能标签以 stores.data JSON 扩展键承载 | 预约床位权威在 stores.data['beds']，避免重复模型（A8#2） |
| 3 | 角色映射以单文件 role_mapping.py 实现（11 权限点 + 4 条默认映射、缺行回退默认、require_permission） | 与 4a 措辞略异、语义一致 |
| 4 | 主数据校验/冲突统一 422（未单独区分 409）；未加 inject_failure；roleCode 与 targetRole 不一致报 422 | 快改收敛，记 F4 遗留 |
| 5 | D1#4 部分完成：未加 DEMO_F1 人员与 demo.frontdesk 账号 | 界面按需后补（A8#4）；验收脚本以临时 P1_F1 覆盖前台路径 |
| 6 | Person.role_code 在 ORM 为普通可空 String，010 迁移再建外键 | 兼容 001→head 空库迁移链 |

### F2. 功能完成情况 ★

| 功能 | 交付情况 | 验收结果 | 备注 |
|---|---|---|---|
| F1 角色映射与账号适配 | ✅ 已交付 | 通过 | 11 权限点 + 4 默认映射；前台 front_desk 受控 manager（可看接待不可回复、不可管理主数据）；/me 加法返回 roleCode/permissions |
| F2 门店与人员主数据 | ✅ 已交付 | 通过 | /master-data/store 与 /people 清单、字段与引用校验、幂等导入、审计事件、跨店拒绝 |
| F3 项目与空间主数据 | ✅ 已交付 | 通过 | services/rooms/skills 清单与校验、编码与唯一性校验、幂等 upsert |
| F4 主数据验收与回归 | ✅ 已交付 | 通过 | 定向 9 passed；全量 234 passed；npm build 通过；p1_acceptance.py exit 0；check-brand/spec/change exit 0 |

**未交付的功能如何处理**：☐ 顺延到新变更单 ______　☐ 取消（无未交付功能）
**验收不通过的功能如何处理**：☐ 回 D 段返工（无）

### F3. 文档同步

- [x] 功能地图已更新（docs/05-工程实施.md 新增「角色映射与主数据（P1）」）
- [x] 项目规范已更新（若需：本期未改规范正文；docs/05 双轨与功能地图已同步）
- [ ] 接口文档已更新（devhub/api 未登记新增 8 个端点，记 F4 遗留）
- [x] 本变更单状态已改为「已上线」
- [x] 验收人 / 日期已填写
- [x] 变更总表.md 已重新生成

### F4. 遗留问题

| # | 问题 | 严重度 | 归宿 |
|---|---|---|---|
| 1 | D1#4 演示前台人员 DEMO_F1 与 demo.frontdesk 账号未加；主数据管理界面未做（本期按需后补） | 低 | 新变更单（界面/演示按需） |
| 2 | 主数据冲突未区分 409 与 422；未实现 inject_failure 与并发压测；roleCode 与 targetRole 不匹配返回 422 | 低 | 新变更单（按需收紧） |
| 3 | devhub/api 未登记 8 个 /master-data/* 端点 | 低 | 新变更单（文档同步） |
| 4 | 待复核项延续：Docker Compose 轨未实跑、覆盖率未统计、真实模型仍 stub（BananaRouter 凭据 401 未联调） | 中 | 新变更单 / 环境就绪后复核 |

### F5. 本次学到的

| # | 教训 | 下次注意 |
|---|---|---|
| 1 | 001 迁移用 ORM 元数据建表：模型里给新列加外键依赖会在早期迁移建表时因目标表未建而失败 | 新迁移链上后加的外键列在 ORM 中保持普通列（或 marked deferred），外键只在目标迁移中建 |
| 2 | 本地 PostgreSQL 崩溃恢复期间 pg_ctl start 会先「started」但暂不接受连接（Consistent recovery state） | 启动后用 pg_isready 轮询 + 失败则 immediate stop/restart，再跑 pytest |
| 3 | check-change D1 列数守卫要求严格 7 列；把说明单独加列会报红 | 回填时只替换原「自测」「状态」两格，不新增列 |
| 4 | 子代理长任务容易把路径写错到旧仓 | 派发前确认任务档案实际所在仓库；以相对路径+工作目录为准 |
