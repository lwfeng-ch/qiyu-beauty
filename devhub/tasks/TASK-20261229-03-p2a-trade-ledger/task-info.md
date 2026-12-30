# TASK-20261229-03 P2a 交易账本：门店订单、收款、退款与对账

| 项 | 内容 |
|---|---|
| 变更编号 | TASK-20261229-03 |
| 变更标题 | P2a 交易账本：门店订单、收款、退款与对账 |
| 提出人 / 日期 | 用户 / 2026-12-29 |
| 优先级 | P1 |
| 变更级别 | L3 |
| 目标迭代 | v3.0 合并 P2a |
| 期望上线 | 待定（本机运行与验收，不等同生产上线） |
| 状态 | 已上线 |
| 关联变更单 | 来源：IDEA-20261229-01 与合并蓝图 P2a；前置：TASK-20261229-01、TASK-20261229-02（均已上线）；后续：P2b 预约排班、P3–P6 |
| 验收人 / 日期 | 用户 / 2026-12-29 |
| 所属模块（建议） | 交易 / 门店交易账本 |
| 模板版本 | V1.18 |

## L0. 当前态

| 项 | 内容 |
|---|---|
| 当前阶段 | 已上线（2026-12-29 用户终检通过；快改口径实现并自验） |
| 执行目标（预算） | 预估 50 min · 估算 token 35 万（量级） · 依据 5 改动点 / 约 14 文件 / C 段已填 · 余量 — · 最省路线：快改直做（模型 + 服务 + 接口 + 测试 + 验收脚本） |
| 本次要做 / 下一步 | P2b 预约排班已建草稿 TASK-20261229-04（待用户确认 A 段与 A8 默认项） |
| 未完成改动点 | 无（D1 5/5，已终检上线） |
| 最近临时决定 | 见 D4（#1 走快改；#2 表名 ledger_*；#3 前台只读 ledger.view；#4 422/409 口径；#5 对账按 voucher 比对） |
| 阻塞 / 挂起 | 无；F4 遗留：前端收银对账界面未做、devhub/api 未登记 /ledger/*、对账 CSV 列名固定、Docker Compose 轨复核、覆盖率、真实模型 stub |
| 必读指针 | `devhub/ideas/IDEA-20261229-01-美业合并与品牌重塑/idea-info.md` · 旧归档蓝图第 5.1/8 节 P2a（`D:/work/salon/old-archive/a-devhub-refs/`）· `docs/05-工程实施.md` · `devhub/项目认知.md` |

## A. 需求（AI 起草，人确认）

### A0. 需求的来源（人给）

形态：☑ 有结论的需求　☐ 客户的诉求
来源出处：讨论纪要 `IDEA-20261229-01` 与合并蓝图 P2a「门店交易账本」；用户 2026-12-29 在 P1 终检通过后选择「通过终检：回写 F1–F5 并转已上线，随后进入 P2a 交易账本」。

目标与结论：以 A 统一底座建立门店交易账本（订单、收款、退款、对账），把原 B 的营业/收银口径按 D 混合迁成 Python 规则与测试；只登记真实收付事实（收款与退款在原收银系统实际完成后登记），不做支付清算、储值划卡、真实微信外发或自动扣款；不迁原 B SQLite 数据；保留 A 既有预约/权限/日程/护理/发布/角色主数据回归。

### A1. 要什么（AI 起草，人确认）

要形成统一交易账本：按门店记录订单（关联项目与顾客，原单快照价）、一笔全额或多笔部分退款（不得超过原单实收）、收银对账 CSV 导入与差异/缺失报告、凭证去重与审计；金额整数分、状态流转与权限点服务端校验；提供只读/写入 API、虚构种子、测试与可重复验收脚本；不改前端（界面按需后补）。

### A2. 为什么（业务价值）（AI 起草，人确认）

A 已有预约与主数据但无真实收款/退款/对账账本，经营数据无法落地；P2a 是门店闭环「能收钱能对账」的核心，也为 P6 经营分析提供唯一事实源。不建立账本，后续看板只能拿预约预估金额冒充收入。

### A3. 功能清单 ★

| 功能编号 | 功能名称 | 一句话说明 | 优先级 | 可独立上线 | 依赖功能 | 交付批次 |
|---|---|---|---|---|---|---|
| F1 | 交易账本核心 | 订单、收款、退款（原单全额/部分退款）持久化与状态流转；追加式记录不改写历史 | P1 | 否 | — | 批次1 |
| F2 | 收银对账 | CSV 导入与校验、凭证去重、缺失与金额差异报告 | P1 | 否 | F1 | 批次1 |
| F3 | 账本验收与回归 | 幂等防重、金额边界、跨店隔离、权限与审计测试；全量回归与文档证据 | P1 | 否 | F1, F2 | 批次1 |

**交付批次**

| 批次 | 包含功能 | 处理方式 |
|---|---|---|
| 批次1（本次上线） | F1、F2、F3 | 本变更单内完成 |

### A4. 验收标准（按功能分组）★

#### F1（交易账本核心）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本店店长/前台具备 ledger.write | 登记一笔订单与全额收款 | 订单与收款追加落库，金额为整数分；未扣款扣次；重复请求幂等不重复入账 |
| 2 | 原单已实收 10000 分 | 登记 4000 分部分退款，再登记 6000 分部分退款 | 两次均成功且累计不超过实收；若再登记 1 分则被拒绝（不得超额退款） |
| 3 | 非本店身份或美容师/顾客 | 读取或写入交易账本 | 服务端拒绝（403），不泄漏跨店数据 |

#### F2（收银对账）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 已导入当日收银 CSV | 查看对账结果 | 列出已匹配、缺失与金额差异；同凭证重复导入被去重不重复计数 |
| 2 | 非法/损坏 CSV 或超限行数 | 提交导入 | 整单拒绝并回滚，给出明确错误信息；不产生半成品 |

#### F3（账本验收与回归）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本期改动完成 | 跑全量 pytest、pip check、npm run build、check-brand/spec/change | 全部通过；旧品牌扫描 0 命中（豁免仅讨论纪要） |
| 2 | 迁移 011 已执行 | 空库 001→head 迁移与降级保护 | 迁移链兼容，已有记录保留 |

### A5. 明确不做什么

| 不做的事 | 原因 |
|---|---|
| 不做支付清算、储值划卡、扣次扣款、真实微信/短信外发 | 仅登记实际收付；A 既有「预约不扣款不扣次」不变 |
| 不做排班候补、预约改期/取消新规则 | 属 P2b |
| 不做客户经营、获客发布、工作流画布、经营看板 | 属 P3–P6 |
| 不迁原 B SQLite 账本/客户数据、不引入 Node 运行 | 蓝图数据边界；纯规则迁 Python |
| 不改变 A 既有预约/身份/日程/护理/发布接口语义 | 只回归验证 |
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
| 1 | 金额与退款口径 | 金额 / 计价 | 用户 | 已确认：金额整数分、订单金额取服务项目快照价、收款/退款追加式不改写历史、部分退款累计不超原单实收（超额 422）、凭证重复 409、不自动冲抵权益或次数 |
| 2 | 新增表与迁移 | 新增表 / 字段 | 用户 | 已确认：新增四表 ledger_orders / ledger_payments / ledger_refunds / ledger_reconciliations，迁移 011，001–010 不动 |
| 3 | 权限点 | 权限 | 用户 | 已确认：新增 ledger.view / ledger.write 接入 role_mapping（店长读写；前台只读；美容师与顾客无权限） |
| 4 | 落地形态 | 界面 / 呈现 | 用户 | 已确认：先 API + 种子 + 验收脚本、前端按需后补；用户选择继续走快改快速实现 |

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
| 交易账本模型与迁移 | F1 | 新增 orders/payments/refunds 表，011 迁移（保护性降级） |
| 交易服务与状态机 | F1 | 订单/收款/退款追加式写入、幂等键、金额校验、审计事件 |
| 收银对账 | F2 | CSV 导入与校验、凭证去重、差异/缺失报告 |
| 权限与入口 | F1, F2 | role_mapping 增加 ledger.view/ledger.write；注册 ledger 路由 |
| 测试与文档 | F3 | 新增专项测试、验收脚本、全量回归、功能地图/认知更新 |

### B2. 涉及接口

| 接口 | 服务于 | 变更类型 | 是否破坏兼容 | 处理方式 |
|---|---|---|---|---|
| `GET/POST /ledger/orders` | F1 | 新增 | 否 | 加法接口；须已登录且具 ledger.view/ledger.write |
| `POST /ledger/orders/{id}/payments` | F1 | 新增 | 否 | 仅登记收款事实；幂等键防重 |
| `POST /ledger/orders/{id}/refunds` | F1 | 新增 | 否 | 部分/全额退款登记；不得超过原单实收 |
| `POST /ledger/reconciliations/import` | F2 | 新增 | 否 | 导入收银 CSV；校验失败 422 整单回滚 |
| `GET /ledger/reconciliations/{id}`、`GET /ledger/summary` | F2 | 新增 | 否 | 对账报告与只读汇总 |
| 现有接口 | F3 | 保留 | 否 | 回归验证，不改语义 |

### B3. 涉及数据表

| 表名 | 服务于 | 变更类型 | 数据量级 | 是否需要迁移 |
|---|---|---|---|---|
| orders（新建） | F1 | 新建表 | 小～中 | 是：011_trade_ledger.py（revision 011 / down_revision 010） |
| payments（新建） | F1 | 新建表 | 小～中 | 是 |
| refunds（新建） | F1 | 新建表 | 小 | 是 |
| reconciliations（新建） | F2 | 新建表 | 小～中 | 是 |
| role_mappings（现有） | F1, F2 | 新增权限点种子（ledger.view/ledger.write 写入映射权限列表） | 小 | 否（数据种子） |

**字段级设计**（L3 强制，草稿）

| 表 | 字段 | 类型 | 可空 | 默认值 | 注释 | 是否加索引 |
|---|---|---|---|---|---|---|
| orders | id | varchar | 否 | — | 订单号（业务主键） | 主键 |
| orders | store | varchar | 否 | — | 门店 | 是 |
| orders | customer | varchar | 可选 | — | 顾客 | 是 |
| orders | data | json | 否 | — | 快照价、项目、状态、审计字段 | 否 |
| payments | id | varchar | 否 | — | 收款登记号 | 主键 |
| payments | order | varchar | 否 | — | 所属订单 | 是 |
| payments | amount_fen | integer | 否 | — | 实收金额（分） | 否 |
| refunds | id | varchar | 否 | — | 退款登记号 | 主键 |
| refunds | order | varchar | 否 | — | 原订单 | 是 |
| refunds | amount_fen | integer | 否 | — | 退款金额（分） | 否 |
| refunds | reason | varchar | 否 | — | 退款原因 | 否 |
| reconciliations | id | varchar | 否 | — | 对账批次 | 主键 |
| reconciliations | store | varchar | 否 | — | 门店 | 是 |
| reconciliations | data | json | 否 | — | 来源行数、凭证去重、差异与缺失 | 否 |

### B4. 需同步修改的地方

| # | 位置 | 服务于 | 说明 | 对应改动点 |
|---|---|---|---|---|
| 1 | `apps/api/app/db/models.py`、`migrations/versions/011_trade_ledger.py` | F1, F2 | 四表与迁移（保护性降级） | 1 |
| 2 | `apps/api/app/services/ledger.py` | F1 | 订单/收款/退款服务：追加式、幂等、金额校验、审计 | 2 |
| 3 | `apps/api/app/services/reconciliation.py` | F2 | CSV 导入校验、凭证去重、差异缺失报告 | 3 |
| 4 | `apps/api/app/api/ledger.py`、`app/services/role_mapping.py`、`app/main.py` | F1, F2 | 路由与权限点 ledger.view/ledger.write | 4 |
| 5 | `apps/api/tests/test_ledger.py`、`tests/test_reconciliation.py`、`scripts/p2a_acceptance.py`、`docs/05-工程实施.md` | F3 | 专项测试、验收脚本、文档更新 | 5 |

### B5. 风险点

| # | 风险 | 影响功能 | 影响 | 应对 |
|---|---|---|---|---|
| 1 | 把预约预估金额当实际收入 | F1, F3 | 经营数据失真 | 账本只记实收/实退；不读预约金额；文档口径写明 |
| 2 | 拆分退款超额 | F1 | 退款总额超过实收 | 服务端按原单实收与已退累计校验，事务行锁；超限拒绝 |
| 3 | 重复请求/重复导入 | F1, F2 | 重复入账 | 幂等键 + 凭证去重 + 同值跳过；专项测试 |
| 4 | 新迁移影响既有迁移链 | F3 | 空库迁移用例失败 | 新表独立于 001 ORIGINAL 列表在 011 创建；用 001→head 用例回归 |

### B6. 回归范围

| 需回归的功能 | 原因 |
|---|---|
| 现有预约/身份/日程/护理/发布/人员权限/角色主数据 | 确认账本与权限点改动未破坏既有业务 |
| 全量 pytest（当前基线 234 passed）、pip check、npm run build | 回归证据 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

---

## C. 技术方案（AI 填，人确认）★

### C1. 方案要点

1) 四张新表以 ORM 定义并在 011 迁移中创建（不依赖 001 的 ORIGINAL 列表），001–010 不动；2) 金额整数分、追加式记录（收款/退款只新增行，不改写历史），部分退款累计不得超原单实收，事务行锁+幂等键防重；3) 状态由服务端校验（订单状态由收款与退款汇总推导或显式存）；4) 收银 CSV 解析为纯 Python 规则（列校验、金额解析、凭证号去重、缺失/差异报告），校验失败整单回滚；5) 权限点 ledger.view/ledger.write 加入 role_mapping 默认映射（店长全量、前台按需、美容师/顾客无）；6) 审计复用 events；7) 测试 + 验收脚本 + 文档；默认不改前端。

### C2. 为什么不选其他方案

| 被否决方案 | 否决原因 |
|---|---|
| 直接把原 B 的 store-ledger 迁为 Node 边车 | 违反 D 混合（纯规则当期内迁 Python）；多技术栈与鉴权负担 |
| 用预约金额生成收款记录 | 预约金额是预估，不等于真实收款；会造成虚增收入 |
| 直接整体导入原 B SQLite 账本 | 含演示数据与旧品牌；蓝图禁止；主数据/交易需白名单 |
| 允许改写/删除历史收款退款行 | 审计与对账不可回溯；违反追加式与凭证去重原则 |
| 本期先做前端收银界面 | 用户已确认先 API+种子+验收脚本，界面按需后补 |

### C3. 新增 / 修改的文件清单（草稿，实现前核实）

| # | 文件 | 服务于 | 操作 | 说明 |
|---|---|---|---|---|
| 1 | `apps/api/app/db/models.py`、`migrations/versions/011_trade_ledger.py` | F1, F2 | 新增/修改 | 四表与 011 迁移 |
| 2 | `apps/api/app/services/ledger.py` | F1 | 新增 | 订单/收款/退款服务 |
| 3 | `apps/api/app/services/reconciliation.py` | F2 | 新增 | 收银对账 |
| 4 | `apps/api/app/api/ledger.py`、`app/main.py` | F1, F2 | 新增/修改 | 路由与注册 |
| 5 | `apps/api/app/services/role_mapping.py` | F1 | 修改 | ledger.view / ledger.write 权限点与默认映射 |
| 6 | `apps/api/tests/test_ledger.py`、`tests/test_reconciliation.py` | F3 | 新增 | 专项测试 |
| 7 | `apps/api/scripts/p2a_acceptance.py` | F3 | 新增 | 可重复验收脚本 |
| 8 | `docs/05-工程实施.md`、`devhub/项目认知.md` | F3 | 修改 | 功能地图与术语更新 |

## D. 改动点清单与工作日志 ★

### D1. 改动点清单

| 编号 | 功能编号 | 改动点 | 文件 | 负责人 | 自测 | 状态 |
|---|---|---|---|---|---|---|
| 1 | F1, F2 | 交易账本四表与 011 迁移（保护性降级，不依赖 001 列表） | `apps/api/app/db/models.py`、`apps/api/migrations/versions/011_trade_ledger.py` | dev-engineer | 已执行：011 迁移（ledger_orders/payments/refunds/reconciliations 四表 + 索引，保护性降级）；开发库与测试库升级成功（39 表） | ☑ |
| 2 | F1 | 订单/收款/退款服务：追加式、幂等键、部分退款累计校验、审计事件 | `apps/api/app/services/ledger.py` | dev-engineer | 已执行：ledger.py 订单/收款/退款追加式 + 幂等键 + 部分退款累计校验 + 凭证重复 409 + 审计事件 | ☑ |
| 3 | F2 | 收银对账服务：CSV 校验、凭证去重、差异/缺失报告、失败回滚 | `apps/api/app/services/reconciliation.py` | dev-engineer | 已执行：reconciliation.py CSV 解析校验（空/非整数/越界/缺列/超行数 422 整单回滚）、凭证去重、匹配/差异/缺失报告、幂等 | ☑ |
| 4 | F1, F2 | 账本 API 与权限：ledger.view/ledger.write 接入 role_mapping；路由注册 | `apps/api/app/api/ledger.py`、`apps/api/app/services/role_mapping.py`、`apps/api/app/main.py` | dev-engineer | 已执行：/ledger/* 9 端点；role_mapping 增 ledger.view/ledger.write（店长读写、前台只读、美容师与顾客拒绝）；main 注册路由 | ☑ |
| 5 | F3 | 专项测试、验收脚本、文档与证据 | `apps/api/tests/test_ledger.py`、`tests/test_reconciliation.py`、`scripts/p2a_acceptance.py`、`docs/05-工程实施.md`、`devhub/项目认知.md` | dev-engineer | 已执行：test_ledger.py 3 项 + test_reconciliation.py 2 项；p2a_acceptance.py exit 0；docs/05 与项目认知已更新 | ☑ |

### D2. 排序与并行规则

| 项 | 内容 |
|---|---|
| 预估总工作量 | 0.5 人天 |
| 实际工作量 | 0.5 人天 |
| 偏差与原因 | 与预估持平（快改直做，含 011 迁移、验收脚本与全量回归） |

**排序**：模型与迁移（1）→ 交易服务（2）与对账服务（3）→ API 与权限（4）→ 测试/脚本/文档（5）。共享模型先行；2、3 在模型确定后可并行。

### D3. 验证

按 E2 执行；E5 由验证方回填。

### D4. 工作日志与断点 ★

**当前状态**

| 项 | 内容 |
|---|---|
| 当前段 | ☑A 需求　☑B 影响　☑C 方案　☑D 拆解　☑D 开发（快改直做）　☑E 测试上线（E5 已回填、用户终检通过）　☑F 回写 |
| 功能进度 | F1 ☑　F2 ☑　F3 ☑（已终检） |
| 已完成改动点 | 5 / 5（已终检上线） |
| **下一步要做** | P2a 已终检上线（2026-12-29）；下一步 P2b 预约排班（TASK-20261229-04 草稿，待确认 A 段） |
| 阻塞点 | 无 |
| 挂起（原因 / 责任人 / 复核时点） | 无 |

**本次会话的临时决定**

| # | 决定 | 原因 | 何时需要复核 |
|---|---|---|---|
| 1 | 用户 2026-12-29 确认 A 段与四项默认并选择继续走快改；主上下文直接实现并自验，未做独立互审 | 用户要求快速实现 | 后续如需正式互审可补审 |
| 2 | 表名 ledger_orders / ledger_payments / ledger_refunds / ledger_reconciliations（草稿写作 orders/payments/refunds/reconciliations） | 按账本域统一前缀，避免与既有语义冲突 | 后续 P2b/P6 引用以本名为准 |
| 3 | 前台 front_desk 仅 ledger.view（只读），无 ledger.write；美容师与顾客无 ledger 权限 | 前台可查账、登记收付由店长操作 | 如前台需登记收款可再调权限点 |
| 4 | 业务/金额校验统一 422（含收款超订单、退款超实收、非法 CSV）；同店凭证号重复 409 | 与既有 fail(code,message,status) 口径一致 | 后续如需细分错误码再收紧 |
| 5 | 对账以 CSV voucher 列与 ledger_payments.voucher 比对；重复 voucher 行去重并计入 duplicates | 与原 B 收银对账口径一致（纯规则迁 Python） | 收银 CSV 列名不同时需适配 |

**会话记录**

| 日期 | 完成 | 遗留 | 下一步 |
|---|---|---|---|
| 2026-12-29 | 按蓝图 P2a 建草稿 TASK-20261229-03；A 段与 A8 默认项待确认 | A/B/C/D 草案待细化 | 用户确认后进入实现 |
| 2026-12-29 | 用户确认 P2a A 段与四项默认并要求快速实现；快改直做：新增 ledger.py / reconciliation.py / api/ledger.py / 011 迁移 / test_ledger.py / test_reconciliation.py / p2a_acceptance.py；改 models、role_mapping（13 权限点）、main、conftest、test_role_mapping 断言 | 全量 239 passed；待用户终检；F 段待验收后回写 | 用户终检 → F 段回写 → 进入 P2b |
| 2026-12-29 | 用户终检通过；回写 F1–F5、E3 上线信息（上线审批人/日期 用户 2026-12-29）、验收人/日期，状态转「已上线」；补 exec-trace-list.md（快改口径：未做独立互审，自验记录备查）；重跑 check-brand/check-spec/check-change 与变更总表 | F4 遗留：前端界面、devhub/api 登记、CSV 列名适配、Docker Compose 轨复核、覆盖率、真实模型 stub | 建 P2b 预约排班草稿（TASK-20261229-04） |

**续做须知（给下一个会话的 AI）★**

| 规定字段 | 内容 |
|---|---|
| **必读文件清单** | 本单 A 段、讨论纪要 `IDEA-20261229-01`、蓝图 P2a、`docs/05-工程实施.md`、`devhub/项目认知.md` |
| **上次临时决定编号** | 1–5 |
| **未闭环项指针** | 无（P2a 已上线） |

## E. 测试与上线（AI 填，人确认）

### E1. 测试要点

- F1：订单/收款/全额与部分退款、超额拒绝、幂等、跨店/非授权拒绝、审计事件。
- F2：CSV 校验、凭证去重、缺失与金额差异、失败整单回滚。
- F3：全量 pytest、pip check、npm build、check-brand/spec/change、空库 001→head 迁移。

#### 必须回归

| 回归项 | 原因 |
|---|---|
| 全量 pytest（当前基线 234 passed，以最新为准） | 确认账本改动未破坏既有业务 |
| `npm run build` | 前端构建回归 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

### E2. 验证方式

| # | 验证项 | 服务于 | 操作步骤 | 预期结果 |
|---|---|---|---|---|
| 1 | 交易账本核心 | F1 | 启动本地 PG19（runtime/pgdata）→ 011 迁移 → 跑 tests/test_ledger.py | 订单/收款/退款/超额拒绝/幂等/跨店/审计通过 |
| 2 | 收银对账 | F2 | 跑 tests/test_reconciliation.py（含非法 CSV） | 去重正确、差异缺失正确、失败回滚 |
| 3 | 后端全量回归 | F3 | `apps/api` qiyu 环境 `python -m pytest -q` | 全量通过（基线 234+，0 failed） |
| 4 | 前端构建 | F3 | `apps/web` `npm run build` | 通过 |
| 5 | 品牌与机械门禁 | F3 | check-brand / check-spec / check-change | 退出码 0 |
| 6 | 迁移链 | F3 | 空库 001→head 迁移用例 | 通过，已有记录保留 |

### E3. 上线信息

| 项 | 内容 |
|---|---|
| 变更类型 | ☑ 纯代码　☑ 含配置　☑ 含表结构（新增迁移 011）　☑ 含数据（仅权限点默认映射补 ledger.view/ledger.write） |
| 是否需要停机 | 否（本机开发态，迁移 011 已分别执行于开发库与测试库） |
| 数据库脚本 | apps/api/migrations/versions/011_trade_ledger.py（revision 011，down_revision 010，保护性降级：有账本数据时拒绝） |
| 配置变更 | 无环境变量变更；role_mapping 默认映射新增 ledger.view / ledger.write（共 13 个权限点） |
| 灰度策略 | 不适用（本机开发环境，仅 127.0.0.1；非生产发布） |
| 观察指标 | pytest 239 passed；npm build 通过；check-brand 0 命中；p2a_acceptance.py exit 0 |
| 上线顺序 | 011 迁移（已执行）→ 账本/对账服务与 API、权限点 → 全量回归与验收脚本 → 用户终检 |
| **本批次交付哪些功能** | F1 交易账本核心、F2 收银对账、F3 账本验收与回归 |
| **上线审批人 / 日期** | 用户 / 2026-12-29 |

> 口径说明：本单按用户「快速实现」指示走快改口径（流程契约 0.19），未做独立互审；本表「已上线」指本机交付并终检通过，不等同生产部署、真实模型或外部发布。

### E4. 回滚方案

| 项 | 内容 |
|---|---|
| 回滚方式 | 停本地 API/前端；011 迁移 downgrade（保护性：有交易数据时拒绝并要求备份）；恢复上一版本代码 |
| 回滚步骤 | 停服务 → alembic downgrade 010 或从备份恢复 → 恢复代码 → 重跑回归 |
| 数据回滚 | 仅虚构数据；账本表可新建并重迁；不涉及原 B 数据 |
| 回滚决策人 | 用户 |
| 回滚判定条件 | 金额/退款越界、重复入账、回归严重失败且无法快速修复 |

### E5. 执行结果（验证后回填）★

| 项 | 结果 |
|---|---|
| 定向测试 | tests/test_ledger.py + tests/test_reconciliation.py + tests/test_role_mapping.py + tests/test_master_data.py：14 passed in 7.14s（runtime/logs/p2a-targeted.log） |
| 单测（全量） | apps/api qiyu 环境 python -m pytest -q：239 passed in 167.24s（234 基线 + 5 新增；runtime/logs/pytest-p2a-full.log） |
| 前端构建 | apps/web npm run build：NPM_BUILD_EXIT=0（runtime/logs/web-build-p2a.log；本期未改前端） |
| 迁移 | 开发库 qiyu 与测试库 qiyu_test 均 alembic upgrade head 至 011 成功（39 张表；ledger_orders 与 ledger_reconciliations 已建） |
| 验收脚本 | python scripts/p2a_acceptance.py：ACCEPT_EXIT=0（runtime/logs/p2a-acceptance.log）：订单 39800 分；收款 10000+5000 幂等重放；凭证重复 409；退款 4000+11000 后 refunded；超额退款 422；顾客/美容师 403；前台只读 200、写 403；跨店 404；对账 4 行去重 1（P2A-V1）、matched P2A-V1、mismatched P2A-V2（4000 vs 5000）、missingInLedger P2A-VX；非法 CSV 422；summary paid 15000 / refunded 15000 / net 0 |
| 静态/机械扫描 | bash scripts/check-brand.sh exit 0（0 命中，豁免仅讨论纪要）；check-spec.sh exit 0；check-change.sh exit 0 |
| E2 逐项 | #1 交易账本核心：通过；#2 收银对账：通过；#3 后端全量回归：通过；#4 前端构建：通过；#5 品牌与机械门禁：通过；#6 迁移链：通过（空库 001→head 用例在全量 239 中通过） |
| 未通过项 | 无 |
| 执行人 / 日期 | lead（快改口径实现方自验）/ 2026-12-29 |

---

## F. 回写（上线后填，AI 与人对齐）

### F1. 实际与方案的差异

| # | 差异 | 原因 |
|---|---|---|
| 1 | 表名统一 ledger_ 前缀：ledger_orders / ledger_payments / ledger_refunds / ledger_reconciliations（草稿写作 orders/payments/refunds/reconciliations） | 按账本域统一前缀，避免与既有语义冲突（D4#2） |
| 2 | 前台 front_desk 仅 ledger.view（只读），无 ledger.write；美容师与顾客无 ledger 权限 | 前台可查账、登记收付由店长操作（D4#3） |
| 3 | 业务/金额校验统一 422（收款超订单、退款超实收、非法 CSV）；同店凭证号重复 409 | 与既有 fail(code,message,status) 口径一致（D4#4） |
| 4 | 对账以 CSV voucher 列与 ledger_payments.voucher 比对；重复 voucher 去重并计入 duplicates；缺失与差异只报告不改账 | 按蓝图 D 混合将原 B 对账口径迁 Python（D4#5） |
| 5 | 未改前端；未做收银对账界面 | 用户确认 A8#4 先 API+种子+验收脚本，界面按需后补 |

### F2. 功能完成情况 ★

| 功能 | 交付情况 | 验收结果 | 备注 |
|---|---|---|---|
| F1 交易账本核心 | ✅ 已交付 | 通过 | 订单取项目快照价；收款/退款追加式（整数分、requestKey 幂等）；部分退款累计不超原单实收（超额 422）；凭证重复 409；跨店 404；审计复用 events |
| F2 收银对账 | ✅ 已交付 | 通过 | CSV 校验 422 整单回滚；去重；matched / mismatched / missingInLedger / missingInStatement；幂等；9 个 /ledger/* 端点与权限点 |
| F3 账本验收与回归 | ✅ 已交付 | 通过 | 定向 14 passed；全量 239 passed in 167.24s；npm build 通过；p2a_acceptance.py exit 0；check-brand/spec/change exit 0 |

**未交付的功能如何处理**：☐ 顺延到新变更单 ______　☐ 取消（无未交付功能）
**验收不通过的功能如何处理**：☐ 回 D 段返工（无）

### F3. 文档同步

- [x] 功能地图已更新（docs/05-工程实施.md 新增「交易账本与对账（P2a）」与当前状态）
- [x] 项目规范已更新（若需：本期未改规范正文；docs/05 已同步）
- [ ] 接口文档已更新（devhub/api 未登记新增 /ledger/* 端点，记 F4 遗留）
- [x] 本变更单状态已改为「已上线」
- [x] 验收人 / 日期已填写
- [x] 变更总表.md 已重新生成

### F4. 遗留问题

| # | 问题 | 严重度 | 归宿 |
|---|---|---|---|
| 1 | 前端收银对账/账本界面未做（A8#4 界面按需后补） | 低 | 新变更单（界面按需） |
| 2 | devhub/api 未登记 /ledger/* 9 个端点 | 低 | 新变更单（文档同步） |
| 3 | 对账 CSV 列名固定为 voucher / amountFen，其他收银系统列名需适配；缺失与差异只报告不改账 | 低 | 新变更单（按需适配） |
| 4 | 待复核项延续：Docker Compose 轨未实跑、覆盖率未统计、真实模型仍 stub（BananaRouter 凭据 401 未联调） | 中 | 新变更单 / 环境就绪后复核 |

### F5. 本次学到的

| # | 教训 | 下次注意 |
|---|---|---|
| 1 | 001 迁移用 ORM 元数据按 ORIGINAL 列表建表：新模型若给既有表加列/改定义需保持向后兼容；新表放各自迁移创建（checkfirst）即可 | 新表不塞进 001 ORIGINAL；改既有表前先跑空库 001→head 用例 |
| 2 | 迁移 downgrade 保护：有账本数据时拒绝降级并要求先备份 | 新表降级前先查行数，不静默丢账 |
| 3 | 默认角色映射行不会自动获得后续新增的权限点：seed_defaults 必须对 data.default=true 的行补齐/同步默认权限（同时保留自定义映射不被覆盖） | 每次新增权限点，同步更新 DEFAULTS 与 seed_defaults 同步逻辑及测试断言 |
| 4 | check-change 的 D1 表严格 7 列：回填只能替换「自测」「状态」两格，不可加列 | 回填前先看列数守卫 |
| 5 | 本地 PostgreSQL 崩溃恢复期间 pg_ctl start 会先报 started 但不接受连接 | 启动后用 pg_isready 轮询，必要时 immediate stop/restart 再跑 pytest |
