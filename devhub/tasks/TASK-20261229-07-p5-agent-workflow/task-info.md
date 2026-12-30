# TASK-20261229-07 P5 智能体与工作流画布：规则智能体、画布定义与确定性运行

| 项 | 内容 |
|---|---|
| 变更编号 | TASK-20261229-07 |
| 变更标题 | P5 智能体与工作流画布：规则智能体、画布定义与确定性运行 |
| 提出人 / 日期 | 用户 / 2026-12-29 |
| 优先级 | P1 |
| 变更级别 | L3 |
| 目标迭代 | v3.0 合并 P5 |
| 期望上线 | 待定（本机运行与验收，不等同生产上线） |
| 状态 | 已上线 |
| 关联变更单 | 来源：IDEA-20261229-01 与合并蓝图 P5；前置：TASK-20261229-01/02/03/04/05/06（均已上线）；后续：P6 |
| 验收人 / 日期 | 用户 / 2026-12-29 |
| 所属模块（建议） | 平台 / 智能体与工作流 |
| 模板版本 | V1.18 |

## L0. 当前态

| 项 | 内容 |
|---|---|
| 当前阶段 | 已上线（2026-12-29 用户终检通过；快改口径实现并自验） |
| 执行目标（预算） | 预估 50 min · 估算 token 32 万（量级） · 依据 5 改动点 / 约 15 文件 / C 段已填 · 余量 — · 最省路线：快改直做（规则智能体 + 画布校验 + 确定性运行 + 测试 + 验收脚本） |
| 本次要做 / 下一步 | P6 经营分析与看板已建草稿 TASK-20261229-08（待用户确认 A 段与 A8 默认项） |
| 未完成改动点 | 无（D1 5/5，已终检上线） |
| 最近临时决定 | 见 D4（#1 走快改；#2 规则型智能体档案；#3 画布节点与校验；#4 确定性运行无副作用；#5 权限点 19→23） |
| 阻塞 / 挂起 | 无；F4 遗留：前端画布/智能体管理界面未做、devhub/api 未登记 /agents 与 /workflows、运行仅产出待确认动作清单不执行写操作、Docker Compose 轨复核、覆盖率、真实模型 stub |
| 必读指针 | `devhub/ideas/IDEA-20261229-01-美业合并与品牌重塑/idea-info.md` · 旧归档蓝图第 5.1/8 节 P5（`D:/work/salon/old-archive/a-devhub-refs/`）· `docs/05-工程实施.md` · `devhub/项目认知.md` |

## A. 需求（AI 起草，人确认）

### A0. 需求的来源（人给）

形态：☑ 有结论的需求　☐ 客户的诉求
来源出处：讨论纪要 `IDEA-20261229-01` 与合并蓝图 P5「智能体与工作流画布」；用户 2026-12-29 在 P4 终检通过后选择「通过终检：回写 F1–F5 并转已上线，随后进入 P5 智能体与工作流画布」。

目标与结论：以 A 统一底座补齐智能体与工作流画布：智能体档案（规则/模板型角色设定、动作白名单、启停与版本）；工作流画布定义（节点与连线 JSON、草稿与发布版本、校验）；确定性运行（stub/规则执行，产出步骤轨迹与待人工确认动作清单，不调用真实模型、不产生费用、不自动执行写操作或外发）；保留既有回归。

### A1. 要什么（AI 起草，人确认）

要形成可验收的自动化基线：① 智能体档案接口（创建/列表/详情/更新/启停/归档，幂等、审计、门店隔离）；② 工作流画布定义接口（草稿与发布版本、节点类型 trigger/condition/action/reply、连线校验与环检测，发布后修改需新版本）；③ 工作流运行接口（按已发布版本确定性执行，返回步骤轨迹与待人工确认动作清单，不执行真实写操作，不调用真实模型，幂等，运行记录可查）；④ 权限点 agent.view/agent.manage/workflow.view/workflow.manage 接入 role_mapping（店长全量、前台只读，共 23 权限点）；⑤ 种子/测试/验收脚本/文档；默认不改前端（画布界面按需后补）。

### A2. 为什么（业务价值）（AI 起草，人确认）

A 已有意图契约与默认 stub 的模型适配层，但缺少可配置的智能体档案与可视化工作流定义；不做 P5，P6 看板缺少自动化与运行维度事实源，门店接待、随访、提醒仍靠手工串联。把「智能体」收敛为规则模板、把「运行」收敛为确定性轨迹与待确认清单，可在不接真实模型、不自动写库的前提下先立住可控边界。

### A3. 功能清单 ★

| 功能编号 | 功能名称 | 一句话说明 | 优先级 | 可独立上线 | 依赖功能 | 交付批次 |
|---|---|---|---|---|---|---|
| F1 | 智能体档案 | 规则型智能体角色设定、动作白名单、启停与归档（不接真实模型） | P1 | 否 | — | 批次1 |
| F2 | 工作流画布定义 | 节点/连线 JSON 画布、节点类型与连线校验、环检测、草稿与发布版本 | P1 | 否 | — | 批次1 |
| F3 | 确定性运行与轨迹 | 按已发布版本确定性执行，产出步骤轨迹与待人工确认动作清单，不自动执行写操作、不外发 | P1 | 否 | F1, F2 | 批次1 |
| F4 | 智能体与工作流验收回归 | 专项测试、验收脚本、全量回归与文档证据 | P1 | 否 | F1, F2, F3 | 批次1 |

**交付批次**

| 批次 | 包含功能 | 处理方式 |
|---|---|---|
| 批次1（本次上线） | F1、F2、F3、F4 | 本变更单内完成 |

### A4. 验收标准（按功能分组）★

#### F1（智能体档案）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 店长具备 agent.manage | 创建智能体档案（名称、角色设定、动作白名单） | 档案落库为 active 并可列出与查看；幂等（同请求键/同条件不重复）；不调用任何模型、无费用 |
| 2 | 档案已创建 | 更新、停用或归档 | 更新留 revision；停用或归档后不能被工作流引用为运行智能体；重复请求幂等；跨店 404 |
| 3 | 前台、美容师或顾客身份 | 访问智能体档案接口 | 前台只读（可查看）；美容师与顾客 403；写操作仅店长可做 |

#### F2（工作流画布定义）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 合法画布（trigger → condition → action/reply，动作在智能体白名单内） | 校验并发布 | 校验 ok=true；发布产生 published 版本；草稿与已发布版本并存，发布后修改需新草稿版本 |
| 2 | 非法画布（未知节点类型、重复 ID、孤立节点、成环、引用未授权动作） | 校验或发布 | 校验返回 ok=false 与明确错误项；发布被拒绝（422），不产生已发布版本 |
| 3 | 顾客、美容师或跨店身份 | 访问画布接口 | 服务端拒绝（403/404），不泄漏跨店数据 |

#### F3（确定性运行与轨迹）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 已发布工作流与已启用智能体 | 按输入运行 | 返回确定性步骤轨迹与待人工确认动作清单；不执行真实写操作、不写账本、不自动外发、不调用真实模型；同请求键幂等返回同运行记录 |
| 2 | 工作流仅有草稿未发布 | 请求运行 | 服务端拒绝（409）；每次成功运行写审计事件 |
| 3 | 运行输入命中未授权动作或智能体已停用 | 请求运行 | 服务端拒绝并记录失败原因，不产生副作用；跨店或无权身份 403/404 |

#### F4（智能体与工作流验收回归）

| # | Given（前提） | When（操作） | Then（预期结果） |
|---|---|---|---|
| 1 | 本期改动完成 | 跑全量 pytest、pip check、npm run build、check-brand/spec/change | 全部通过；旧品牌扫描 0 命中（豁免仅讨论纪要） |
| 2 | 迁移 015 已执行 | 空库 001→head 迁移与降级保护 | 迁移链兼容，已有记录保留 |

### A5. 明确不做什么

| 不做的事 | 原因 |
|---|---|
| 不接真实模型（保持 stub），不产生模型费用；智能体只用规则与模板 | 模型默认 stub，真实模型调用需另行明确授权与预算 |
| 不自动执行写操作（不创建预约、不登记收款、不生成随访、不发布内容），只产出待人工确认的动作清单 | 写操作必须走服务端事务与人工确认 |
| 不自动外发（微信/短信/平台发帖），不接真实渠道账号 | 重生态能力移出合并范围；外发需单独授权与真实渠道 |
| 不做前端画布拖拽界面与节点可视化渲染 | 用户确认先 API+种子+验收脚本，界面按需后补 |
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
| 1 | 智能体形态 | 外部依赖 / 异步 | 用户 | 已确认：规则/模板型档案（角色设定 + 动作白名单 + 启停），不接真实模型、无费用；存 agent_profiles 表 |
| 2 | 画布节点与校验 | 新增表 / 字段 | 用户 | 已确认：节点类型 trigger / condition / action / reply；连线须从 trigger 可达、无环、无重复 ID、引用动作须在智能体动作白名单内；存 workflows 表 |
| 3 | 运行语义 | 状态流转 · 外部依赖 / 异步 | 用户 | 已确认：确定性规则执行（stub），产出步骤轨迹与待人工确认动作清单；不执行真实写操作、不外发；存 workflow_runs 表，幂等 requestKey |
| 4 | 迁移与权限 | 新增表 / 字段 · 权限 | 用户 | 已确认：新建 agent_profiles / workflows / workflow_runs 三表、迁移 015、001–014 不动；新增 agent.view / agent.manage / workflow.view / workflow.manage（店长全量、前台只读，共 23 权限点）；前端按需后补 |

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
| 智能体档案 | F1 | 规则/模板型档案、动作白名单、启停与归档、幂等与审计 |
| 工作流画布 | F2 | 节点/连线 JSON、校验与环检测、草稿与发布版本 |
| 确定性运行 | F3 | 按已发布版本执行、步骤轨迹、待确认动作清单、幂等与审计 |
| 权限与入口 | F1–F3 | role_mapping 增加 agent.view / agent.manage / workflow.view / workflow.manage；注册路由 |
| 测试与文档 | F4 | 专项测试、验收脚本、全量回归、功能地图/认知更新 |

### B2. 涉及接口

| 接口 | 服务于 | 变更类型 | 是否破坏兼容 | 处理方式 |
|---|---|---|---|---|
| `GET/POST /agents`、`GET /agents/{id}`、`POST /agents/{id}/update`、`POST /agents/{id}/archive` | F1 | 新增 | 否 | 智能体档案列表/创建/详情/更新/归档（加法接口） |
| `GET/POST /workflows`、`GET /workflows/{id}`、`POST /workflows/{id}/update` | F2 | 新增 | 否 | 画布草稿/列表/详情/更新（节点与连线 JSON） |
| `POST /workflows/{id}/validate`、`POST /workflows/{id}/publish` | F2 | 新增 | 否 | 画布校验（节点类型/连通/环/动作白名单）与发布版本 |
| `POST /workflows/{id}/runs`、`GET /workflows/{id}/runs`、`GET /workflow-runs/{rid}` | F3 | 新增 | 否 | 确定性运行、运行列表与详情（步骤轨迹与待确认动作清单） |
| 既有 `POST /quotes`、`/reviews/*`、`/conversations/*` 等 | F4 | 保留 | 否 | 回归验证，不改语义 |
| 现有接口 | F4 | 保留 | 否 | 回归验证，不改语义 |

### B3. 涉及数据表

| 表名 | 服务于 | 变更类型 | 数据量级 | 是否需要迁移 |
|---|---|---|---|---|
| `agent_profiles`（新建） | F1 | 新建表 | 小～中 | 是：015_agent_workflow.py（revision 015 / down_revision 014） |
| `workflows`（新建） | F2 | 新建表 | 小～中 | 是 |
| `workflow_runs`（新建） | F3 | 新建表 | 小～中 | 是 |
| `role_mappings`（现有） | F1–F3 | 新增权限点种子（agent.view / agent.manage / workflow.view / workflow.manage） | 小 | 否（数据种子） |

**字段级设计**（L3 强制，草稿）

| 表 | 字段 | 类型 | 可空 | 默认值 | 注释 | 是否加索引 |
|---|---|---|---|---|---|---|
| agent_profiles | id | varchar | 否 | — | 智能体号（可用幂等键派生） | 主键 |
| agent_profiles | store | varchar | 否 | — | 门店 | 是 |
| agent_profiles | name | varchar | 否 | — | 名称 | 否 |
| agent_profiles | kind | varchar | 否 | — | reception / followup / reminder / custom | 否 |
| agent_profiles | status | varchar | 否 | active | active / disabled / archived | 否 |
| agent_profiles | data | json | 否 | — | 角色设定、动作白名单、操作人、幂等键 | 否 |
| agent_profiles | revision | integer | 否 | 1 | 版本 | 否 |
| agent_profiles | created_at | timestamptz | 否 | now() | 创建时间 | 是 |
| workflows | id | varchar | 否 | — | 工作流号 | 主键 |
| workflows | store | varchar | 否 | — | 门店 | 是 |
| workflows | name | varchar | 否 | — | 名称 | 否 |
| workflows | status | varchar | 否 | draft | draft / published / archived | 否 |
| workflows | version | integer | 否 | 1 | 发布版本 | 否 |
| workflows | nodes | json | 否 | — | 节点数组（id/type/label/agentId/action/config） | 否 |
| workflows | edges | json | 否 | — | 连线数组（from/to） | 否 |
| workflows | data | json | 否 | — | 操作人、幂等键、发布记录 | 否 |
| workflows | created_at | timestamptz | 否 | now() | 创建时间 | 是 |
| workflow_runs | id | varchar | 否 | — | 运行号 | 主键 |
| workflow_runs | store | varchar | 否 | — | 门店 | 是 |
| workflow_runs | workflow_id | varchar | 否 | — | 工作流 | 是 |
| workflow_runs | workflow_version | integer | 否 | — | 运行所用发布版本 | 否 |
| workflow_runs | status | varchar | 否 | completed | completed / rejected | 否 |
| workflow_runs | data | json | 否 | — | 输入、步骤轨迹、待确认动作清单、错误、操作人、幂等键 | 否 |
| workflow_runs | created_at | timestamptz | 否 | now() | 创建时间 | 是 |

### B4. 需同步修改的地方

| # | 位置 | 服务于 | 说明 | 对应改动点 |
|---|---|---|---|---|
| 1 | `apps/api/app/db/models.py`、`migrations/versions/015_agent_workflow.py` | F1–F3 | 三表与 015 迁移（保护性降级） | 1 |
| 2 | `apps/api/app/services/agent_profiles.py`、`app/api/agent_workflow.py`（拟） | F1 | 智能体档案创建/列表/详情/更新/归档、幂等与审计 | 2 |
| 3 | `apps/api/app/services/workflows.py`（拟） | F2 | 画布草稿/发布、节点与连线校验、环检测 | 3 |
| 4 | `apps/api/app/services/workflow_runs.py`（拟） | F3 | 确定性运行、步骤轨迹、待确认动作清单、幂等与审计 | 4 |
| 5 | `apps/api/app/api/agent_workflow.py`、`app/services/role_mapping.py`、`app/main.py`、`tests/conftest.py`、`tests/test_agent_workflow.py`、`scripts/p5_acceptance.py`、`docs/05-工程实施.md`、`devhub/项目认知.md` | F1–F4 | 路由注册、权限点接入、测试、验收脚本与文档 | 5 |

### B5. 风险点

| # | 风险 | 影响功能 | 影响 | 应对 |
|---|---|---|---|---|
| 1 | 工作流运行被误解为真实模型或自动写库 | F3 | 费用与越权风险 | A5 明确 stub 与不执行写操作；运行只产出轨迹与待确认清单；测试断言无副作用 |
| 2 | 画布成环或引用未授权动作导致死循环/越权 | F2, F3 | 运行异常与权限越界 | 校验阶段检测环、孤立节点与动作白名单；运行前复核智能体启用与动作授权 |
| 3 | 新迁移影响既有迁移链 | F4 | 空库迁移用例失败 | 三表在 015 用 ORM checkfirst 创建，不塞进 001 ORIGINAL；跑空库 001→head 用例 |
| 4 | 权限点增加未同步默认映射 | F1–F3 | 旧默认行缺新权限 | 沿用 seed_defaults 同步逻辑并更新测试断言（19→23） |
| 5 | 范围膨胀为真实模型接入或前端画布 | F1–F4 | 周期与合规失控 | A5 明确不做；界面与真实模型另行立项授权 |

### B6. 回归范围

| 需回归的功能 | 原因 |
|---|---|
| 现有意图契约与 stub 适配层、对话与任务 | 确认新增智能体与工作流改动未破坏既有对话/任务链路 |
| 现有预约/身份/日程/护理/发布/人员权限/角色主数据/交易账本/排班候补/客户经营/获客内容 | 确认改动无副作用 |
| 全量 pytest（当前基线 250 passed）、pip check、npm run build | 回归证据 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

---

## C. 技术方案（AI 填，人确认）★

### C1. 方案要点

1) 智能体档案：新增 agent_profiles 表并在 015 迁移创建（不依赖 001 ORIGINAL）；kind 取 reception / followup / reminder / custom；data 存角色设定（systemPrompt 文本，仅作展示与规则模板引用）与动作白名单（actions 数组，取值限定为既有动作名，如 create_appointment_draft / send_followup_draft / record_publish 等只作为待确认动作名，不执行）；启停与归档用 status；幂等（requestKey 派生 ID + 同条件去重）；审计复用 events。
2) 工作流画布：新增 workflows 表；nodes 为数组（id/type/label/agentId/action/config），type 限 trigger / condition / action / reply；edges 为数组（from/to）；校验函数 workflow_validate：节点 ID 非空且唯一、type 合法、trigger 至少 1 个且为起点、所有节点从 trigger 可达（无孤立节点）、无环（DFS 或拓扑排序）、action 节点的 agentId 必须指向本店 active 智能体且 action 在其实 actions 白名单内、reply 节点须有文本；草稿（draft）可更新，发布（publish）把当前草稿固化为 published 版本（version 递增）；发布后更新产生新草稿（status 回 draft + version 保留），历史发布版本仅保留当前发布版（如需多版本另立单）。
3) 确定性运行：新增 workflow_runs 表；运行只接受已发布工作流（未发布 409），按 nodes/edges 做确定性遍历：从 trigger 开始，condition 用输入字段做相等/包含判断，action 节点不执行真实写操作而是记入 pendingActions 清单（含 agentId/action/params），reply 节点产出文本；输出 {steps, pendingActions, outputs}；同 requestKey 幂等返回同记录；运行写审计事件 workflow.run.completed；不调用模型、不外发、不写业务表。
4) 权限点：新增 agent.view / agent.manage / workflow.view / workflow.manage，接入 role_mapping DEFAULTS 并同步默认行；店长全部，前台只读（agent.view / workflow.view），美容师与顾客拒绝；共 23 权限点。
5) 测试 + 验收脚本 + 文档；默认不改前端；不接真实模型、不自动写库、不外发。

### C2. 为什么不选其他方案

| 被否决方案 | 否决原因 |
|---|---|
| 接真实模型驱动智能体 | 未授权预算与凭据；默认 stub；需独立变更单 |
| 工作流运行直接执行写操作（自动建预约/发随访） | 违反写操作须人工确认与服务端事务原则；风险高 |
| 把原 B 的工作流/智能体规则作为 Node 边车保留 | 违反 D 混合（纯规则当期内迁 Python） |
| 前端拖拽画布与后端同批做 | 用户确认先 API+种子+验收脚本，界面按需后补 |
| 画布允许多版本并行发布 | 增加复杂度；本期只保留当前发布版本，历史版本按需另立单 |

### C3. 新增 / 修改的文件清单（草稿，实现前核实）

| # | 文件 | 服务于 | 操作 | 说明 |
|---|---|---|---|---|
| 1 | `apps/api/app/db/models.py`、`apps/api/migrations/versions/015_agent_workflow.py` | F1–F3 | 修改/新增 | 三表与 015 迁移 |
| 2 | `apps/api/app/services/agent_profiles.py`、`apps/api/app/api/agent_workflow.py` | F1 | 新增 | 智能体档案服务与接口 |
| 3 | `apps/api/app/services/workflows.py` | F2 | 新增 | 画布校验与发布版本 |
| 4 | `apps/api/app/services/workflow_runs.py` | F3 | 新增 | 确定性运行与轨迹 |
| 5 | `apps/api/app/api/agent_workflow.py`、`apps/api/app/services/role_mapping.py`、`apps/api/app/main.py`、`apps/api/tests/conftest.py` | F1–F4 | 新增/修改 | 路由、权限点 19→23、TRUNCATE |
| 6 | `apps/api/tests/test_agent_workflow.py`、`apps/api/scripts/p5_acceptance.py` | F4 | 新增 | 专项测试与可重复验收脚本 |
| 7 | `docs/05-工程实施.md`、`devhub/项目认知.md` | F4 | 修改 | 功能地图与术语更新 |

## D. 改动点清单与工作日志 ★

### D1. 改动点清单

| 编号 | 功能编号 | 改动点 | 文件 | 负责人 | 自测 | 状态 |
|---|---|---|---|---|---|---|
| 1 | F1–F3 | 智能体/工作流/运行三表与 015 迁移（保护性降级，不依赖 001 列表） | `apps/api/app/db/models.py`、`apps/api/migrations/versions/015_agent_workflow.py` | dev-engineer | 已执行：AgentProfile/Workflow/WorkflowRun 模型 + 015 迁移（47 表，三表与索引，保护性降级） | ☑ |
| 2 | F1 | 智能体档案服务与接口：创建/列表/详情/更新/归档、幂等、审计 | `apps/api/app/services/agent_profiles.py`、`apps/api/app/api/agent_workflow.py` | dev-engineer | 已执行：agent_profiles.py 创建/列表/详情/更新/归档、动作白名单、幂等、审计；/agents 端点 | ☑ |
| 3 | F2 | 工作流画布服务与接口：草稿/发布、节点与连线校验、环检测、动作白名单 | `apps/api/app/services/workflows.py` | dev-engineer | 已执行：workflows.py 画布校验（节点类型、重复 ID、可达、环、动作白名单）与发布快照版本；发布后修改回草稿但仍可运行已发布快照 | ☑ |
| 4 | F3 | 确定性运行服务与接口：步骤轨迹、待确认动作清单、幂等、审计、无副作用 | `apps/api/app/services/workflow_runs.py` | dev-engineer | 已执行：workflow_runs.py 确定性运行，产出步骤轨迹与待确认动作清单（pendingActions），不执行写操作；未发布 409；按已发布快照版本运行 | ☑ |
| 5 | F4 | 权限点接入、专项测试、验收脚本、文档与证据 | `apps/api/app/services/role_mapping.py`、`apps/api/app/main.py`、`apps/api/tests/conftest.py`、`apps/api/tests/test_agent_workflow.py`、`apps/api/scripts/p5_acceptance.py`、`docs/05-工程实施.md`、`devhub/项目认知.md` | dev-engineer | 已执行：role_mapping 增 agent.view/agent.manage/workflow.view/workflow.manage（共 23 权限点，店长全量、前台只读）；main 注册路由；conftest TRUNCATE 加三表；test_agent_workflow.py 4 项；p5_acceptance.py exit 0；docs/05 与项目认知已更新 | ☑ |

### D2. 排序与并行规则

| 项 | 内容 |
|---|---|
| 预估总工作量 | 0.5 人天 |
| 实际工作量 | 0.5 人天 |
| 偏差与原因 | 与预估持平（快改直做，含 015 迁移、验收脚本与全量回归） |

**排序**：模型与迁移（1）→ 智能体档案（2）与工作流画布（3）→ 确定性运行（4）→ 权限/测试/文档（5）。共享模型先行；2、3 在模型确定后可并行。

### D3. 验证

按 E2 执行；E5 由验证方回填。

### D4. 工作日志与断点 ★

**当前状态**

| 项 | 内容 |
|---|---|
| 当前段 | ☑A 需求　☑B 影响　☑C 方案　☑D 拆解　☑D 开发（快改直做）　☑E 测试上线（E5 已回填、用户终检通过）　☑F 回写 |
| 功能进度 | F1 ☑　F2 ☑　F3 ☑　F4 ☑（已终检） |
| 已完成改动点 | 5 / 5（已终检上线） |
| **下一步要做** | P5 已终检上线（2026-12-29）；下一步 P6 经营分析与看板（TASK-20261229-08 草稿，待确认 A 段） |
| 阻塞点 | 无 |
| 挂起（原因 / 责任人 / 复核时点） | 无 |

**本次会话的临时决定**

| # | 决定 | 原因 | 何时需要复核 |
|---|---|---|---|
| 1 | 用户 2026-12-29 确认 A 段与四项默认并选择继续走快改；主上下文直接实现并自验，未做独立互审 | 用户要求快速实现 | 后续如需正式互审可补审 |
| 2 | 智能体只做规则/模板型档案（角色设定 + 动作白名单 ALLOWED_ACTIONS 五项 + 启停），不接真实模型、不产生费用 | A8#1 确认口径与预算边界 | 后续接真实模型需独立授权与专项 |
| 3 | 画布节点类型 trigger/condition/action/reply；condition 支持 eq/contains；连线标签限 true/false；校验含重复 ID、类型、条件字段、动作白名单、可达性（从 trigger）与环检测（Kahn）；无回复/无动作只给 warning | A8#2 确认口径 | 节点类型扩容需同步校验与运行器 |
| 4 | 运行只基于已发布快照（data.published.nodes/edges）确定性遍历，产出 steps / pendingActions / outputs；不写业务表、不外发、不调用模型；未发布 409 WORKFLOW_NOT_PUBLISHED，智能体停用 409 AGENT_DISABLED，动作越界 409 ACTION_NOT_ALLOWED；requestKey 幂等 | A8#3 确认口径与无副作用边界 | 后续接自动执行需另立专项（写操作仍须人工确认） |
| 5 | 权限点 19→23：新增 agent.view / agent.manage / workflow.view / workflow.manage；店长全量，前台只读（agent.view / workflow.view），美容师与顾客无权限 | A8#4 确认口径 | 如前台需编辑画布可再调权限点 |

**会话记录**

| 日期 | 完成 | 遗留 | 下一步 |
|---|---|---|---|
| 2026-12-29 | 按蓝图 P5 建草稿 TASK-20261229-07；A 段与 A8 默认项待确认 | A/B/C/D 草案待细化 | 用户确认后进入实现 |
| 2026-12-29 | 用户确认 P5 A 段与四项默认并要求快速实现；快改直做：新增 agent_profiles.py / workflows.py / workflow_runs.py（服务）/ api/agent_workflow.py / 015 迁移 / test_agent_workflow.py / p5_acceptance.py；改 models、role_mapping（23 权限点）、main、conftest、test_role_mapping 断言 | 首次定向 1 failed（validate warnings 为字符串而测试按字典取 message，已统一为 {code,message} 后 8 passed）；全量 254 passed；待用户终检 | 用户终检 → F 段回写 → 进入 P6 |
| 2026-12-29 | 用户终检通过；回写 F1–F5、E3 上线信息（上线审批人/日期 用户 2026-12-29）、验收人/日期，状态转「已上线」；补 exec-trace-list.md（快改口径：未做独立互审，自验记录备查）；重跑 check-brand/check-spec/check-change 与变更总表 | F4 遗留：前端画布/智能体界面、devhub/api 登记、运行仅待确认清单、Docker Compose 轨复核、覆盖率、真实模型 stub | 建 P6 经营分析与看板草稿（TASK-20261229-08） |

**续做须知（给下一个会话的 AI）★**

| 规定字段 | 内容 |
|---|---|
| **必读文件清单** | 本单 A 段、讨论纪要 `IDEA-20261229-01`、蓝图 P5、`docs/05-工程实施.md`、`devhub/项目认知.md` |
| **上次临时决定编号** | 1–5 |
| **未闭环项指针** | 无（P5 已上线） |

## E. 测试与上线（AI 填，人确认）

### E1. 测试要点

- F1：智能体档案创建/更新/归档幂等、动作白名单、启停后不可被引用、权限与审计、无模型调用。
- F2：画布合法/非法（未知类型、重复 ID、孤立、成环、未授权动作）、草稿与发布版本、发布后修改需新草稿。
- F3：已发布运行产出确定性轨迹与待确认动作清单、无副作用（不写业务表、不外发）、幂等、未发布 409、审计。
- F4：全量 pytest、pip check、npm build、check-brand/spec/change、空库 001→head 迁移。

#### 必须回归

| 回归项 | 原因 |
|---|---|
| 全量 pytest（当前基线 250 passed，以最新为准） | 确认智能体与工作流改动未破坏既有业务 |
| `npm run build` | 前端构建回归 |
| check-brand / check-spec / check-change | 品牌与流程门禁 |

### E2. 验证方式

| # | 验证项 | 服务于 | 操作步骤 | 预期结果 |
|---|---|---|---|---|
| 1 | 智能体档案 | F1 | 启动本地 PG19（runtime/pgdata）→ 015 迁移 → 跑 tests/test_agent_workflow.py | 创建/更新/归档幂等；停用后不可引用；权限正确 |
| 2 | 画布校验与发布 | F2 | 跑同测试与 p5_acceptance.py | 合法通过并发布；非法（未知类型/重复 ID/孤立/成环/未授权动作）校验失败且发布 422 |
| 3 | 确定性运行 | F3 | 跑同测试与 p5_acceptance.py | 轨迹与待确认清单正确；无副作用；幂等；未发布 409；审计 |
| 4 | 后端全量回归 | F4 | `apps/api` qiyu 环境 `python -m pytest -q` | 全量通过（基线 250+，0 failed） |
| 5 | 前端构建 | F4 | `apps/web` `npm run build` | 通过 |
| 6 | 品牌与机械门禁 | F4 | check-brand / check-spec / check-change | 退出码 0 |

### E3. 上线信息

| 项 | 内容 |
|---|---|
| 变更类型 | ☑ 纯代码　☑ 含配置　☑ 含表结构（新增迁移 015）　☑ 含数据（仅权限点默认映射补 agent.view/agent.manage/workflow.view/workflow.manage） |
| 是否需要停机 | 否（本机开发态，迁移 015 已分别执行于开发库与测试库） |
| 数据库脚本 | apps/api/migrations/versions/015_agent_workflow.py（revision 015，down_revision 014，保护性降级：有智能体/工作流/运行数据时拒绝） |
| 配置变更 | 无环境变量变更；role_mapping 默认映射新增 agent.view / agent.manage / workflow.view / workflow.manage（共 23 个权限点） |
| 灰度策略 | 不适用（本机开发环境，仅 127.0.0.1；非生产发布） |
| 观察指标 | pytest 254 passed；npm build 通过；check-brand 0 命中；p5_acceptance.py exit 0 |
| 上线顺序 | 015 迁移（已执行）→ 智能体/画布/运行服务与 API、权限点 → 全量回归与验收脚本 → 用户终检 |
| **本批次交付哪些功能** | F1 智能体档案、F2 工作流画布定义、F3 确定性运行与轨迹、F4 智能体与工作流验收回归 |
| **上线审批人 / 日期** | 用户 / 2026-12-29 |

> 口径说明：本单按用户「快速实现」指示走快改口径（流程契约 0.19），未做独立互审；本表「已上线」指本机交付并终检通过，不等同生产部署、真实模型或外部发布。

### E4. 回滚方案

| 项 | 内容 |
|---|---|
| 回滚方式 | 停本地 API/前端；015 迁移 downgrade（保护性：有智能体/工作流/运行数据时拒绝并要求备份）；恢复上一版本代码 |
| 回滚步骤 | 停服务 → alembic downgrade 014 或从备份恢复 → 恢复代码 → 重跑回归 |
| 数据回滚 | 仅虚构数据；三表可重建；不涉及原 B 数据 |
| 回滚决策人 | 用户 |
| 回滚判定条件 | 运行产生非预期副作用、既有回归大面积失败且无法快速修复 |

### E5. 执行结果（验证后回填）★

| 项 | 结果 |
|---|---|
| 定向测试 | tests/test_role_mapping.py + tests/test_agent_workflow.py：8 passed in 5.10s（runtime/logs/p5-targeted.log） |
| 单测（全量） | apps/api qiyu 环境 python -m pytest -q：254 passed in 193.68s（250 基线 + 4 新增；runtime/logs/pytest-p5-full.log） |
| 前端构建 | apps/web npm run build：NPM_BUILD_EXIT=0（runtime/logs/web-build-p5.log；本期未改前端） |
| 迁移 | 开发库 qiyu 与测试库 qiyu_test 均 alembic upgrade head 至 015 成功（47 张表；agent_profiles / workflows / workflow_runs 已建）；空库 001→head 用例含在全量 254 项中 |
| 验收脚本 | python scripts/p5_acceptance.py：ACCEPT_EXIT=0（runtime/logs/p5-acceptance.log）：智能体 AG-17ebbc27fb6ac76773bcef73 创建并停用为 disabled；工作流 WF-2ce0bc1dff193c8ee35aee1a 发布 version=3；运行 RUN-156195ef0822b20b556b484d 步骤 t1:started → c1:passed → a1:pending_confirmation → r1:replied，pendingActions 含 create_appointment_draft（pending_confirmation），outputs 含回复文本；条件不满足分支 t1:started → c1:failed → r1:replied；成环校验 CYCLE；未发布 409 WORKFLOW_NOT_PUBLISHED；智能体停用后运行 409 AGENT_DISABLED；顾客/美容师 403、前台查看 200 但创建与运行 403、跨店 404；业务表计数不变（无副作用） |
| 静态/机械扫描 | bash scripts/check-brand.sh exit 0（0 命中，豁免仅讨论纪要）；check-spec.sh exit 0；check-change.sh exit 0 |
| E2 逐项 | #1 智能体档案：通过；#2 画布校验与发布：通过；#3 确定性运行：通过；#4 后端全量回归：通过；#5 前端构建：通过；#6 品牌与机械门禁：通过 |
| 未通过项 | 无 |
| 执行人 / 日期 | lead（快改口径实现方自验）/ 2026-12-29 |

说明：定向首跑 7 passed / 1 failed，因 workflows.validate_canvas 的 warnings 原为字符串数组而测试按字典取 message，已统一为 {code, message} 结构（与 /marketing/precheck 一致）后 8 passed；非产品逻辑缺陷。

---

## F. 回写（上线后填，AI 与人对齐）

### F1. 实际与方案的差异

| # | 差异 | 原因 |
|---|---|---|
| 1 | 智能体为规则/模板型档案（角色设定仅展示与模板引用、动作白名单五项、启停与归档），不接真实模型、无费用 | A8#1 确认口径与预算边界 |
| 2 | 画布节点四类 trigger/condition/action/reply；condition 支持 eq/contains；连线标签限 true/false；校验重复 ID、类型、动作白名单、从 trigger 可达与环检测；无回复/无动作仅给 warning | A8#2 确认口径 |
| 3 | 运行只基于已发布快照确定性遍历，产出 steps/pendingActions/outputs；不写业务表、不外发、不调用模型；未发布 409 WORKFLOW_NOT_PUBLISHED、智能体停用 409 AGENT_DISABLED、动作越界 409 ACTION_NOT_ALLOWED；requestKey 幂等 | A8#3 确认口径与无副作用边界（D4#4） |
| 4 | 权限点 19→23：新增 agent.view / agent.manage / workflow.view / workflow.manage；店长全量、前台只读（agent.view/workflow.view）、美容师与顾客拒绝 | A8#4 确认口径（D4#5） |
| 5 | 未改前端；未做画布/智能体管理界面 | 用户确认 A8#4 先 API+种子+验收脚本，界面按需后补 |
| 6 | validate 的 warnings 统一为 {code, message} 结构（与 /marketing/precheck 一致） | 首跑定向 1 failed 为此契约不一致，已修 |

### F2. 功能完成情况 ★

| 功能 | 交付情况 | 验收结果 | 备注 |
|---|---|---|---|
| F1 智能体档案 | ✅ 已交付 | 通过 | /agents 创建/列表/详情/更新/归档；动作白名单校验、幂等、审计；不接模型 |
| F2 工作流画布定义 | ✅ 已交付 | 通过 | /workflows 草稿/校验/发布快照/归档；重复 ID、动作白名单、可达性与环检测；发布后修改回草稿但仍可运行已发布快照 |
| F3 确定性运行与轨迹 | ✅ 已交付 | 通过 | /workflows/{id}/runs 与 /workflow-runs/{id}；steps/pendingActions/outputs；未发布、停用、越界均 409；无副作用；审计 |
| F4 智能体与工作流验收回归 | ✅ 已交付 | 通过 | 定向 8 passed；全量 254 passed in 193.68s；npm build 通过；p5_acceptance.py exit 0；check-brand/spec/change exit 0 |

**未交付的功能如何处理**：☐ 顺延到新变更单 ______　☐ 取消（无未交付功能）
**验收不通过的功能如何处理**：☐ 回 D 段返工（无）

### F3. 文档同步

- [x] 功能地图已更新（docs/05-工程实施.md 新增「智能体与工作流画布（P5）」与当前状态）
- [x] 项目规范已更新（若需：本期未改规范正文；docs/05 已同步）
- [ ] 接口文档已更新（devhub/api 未登记 /agents 与 /workflows 端点，记 F4 遗留）
- [x] 本变更单状态已改为「已上线」
- [x] 验收人 / 日期已填写
- [x] 变更总表.md 已重新生成

### F4. 遗留问题

| # | 问题 | 严重度 | 归宿 |
|---|---|---|---|
| 1 | 前端画布/智能体管理界面未做（A8#4 界面按需后补） | 低 | 新变更单（界面按需） |
| 2 | devhub/api 未登记 /agents 与 /workflows 端点 | 低 | 新变更单（文档同步） |
| 3 | 运行只产出待确认动作清单、不执行写操作；动作白名单为固定五项常量；画布不支持多版本并行发布 | 低 | 新变更单（按需扩展） |
| 4 | 待复核项延续：Docker Compose 轨未实跑、覆盖率未统计、真实模型仍 stub（BananaRouter 凭据 401 未联调） | 中 | 新变更单 / 环境就绪后复核 |

### F5. 本次学到的

| # | 教训 | 下次注意 |
|---|---|---|
| 1 | 校验接口的 warnings 需与既有 /marketing/precheck 保持同一结构（{code, message}）；本次因字符串数组导致测试按字典取 message 失败 | 新接口输出结构先对齐既有契约并用测试断言 |
| 2 | 画布校验必须同时覆盖重复 ID、节点类型、动作白名单、从 trigger 可达与环检测；无回复/无动作只 warning 不阻断 | 校验规则清单化并逐项写测试 |
| 3 | 已发布快照与草稿分离：修改草稿不得影响已发布版本运行（快照存 data.published.nodes/edges） | 发布类对象一律快照 + 版本号 |
| 4 | 只产出待确认清单、不执行写操作必须用业务表计数断言固化（Appointment/Task/FollowUpTask/LedgerOrder/MarketingContent 不变） | 合规与风险边界用断言守住 |
| 5 | 每次新增权限点都要同步 PERMISSIONS、DEFAULTS、seed_defaults 同步逻辑与测试断言（本次 19→23） | 权限点变更当作跨模块事项检查清单逐项核对 |
