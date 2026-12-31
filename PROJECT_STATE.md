# 栖屿美业智能经营系统 · 当前状态

> 记录时间：2026-12-29。本仓库为 P0「品牌净化与仓库基座」落地后的干净产品仓库（来源：讨论纪要 IDEA-20261229-01 与合并蓝图）。

## 已完成（P0 静态部分）

- 仓库基座：新建独立仓库并从原工程复制后清洗；旧资料、旧原型、旧蓝图、旧文档与旧任务已迁出到仓库外旧归档。
- 品牌：产品全称「栖屿美业智能经营系统」、公司「栖屿科技」、英文 QIYU、代码前缀 qiyu；页面标题、登录页、API 标题、导出文件名、favicon/Logo、主色板已切换。
- 视觉：暖玫瑰 #C25B6B 主色 + 暖沙米白辅助 + 深棕文字；Logo 采用选定 v1「日落半圆 + 水波」细线（`apps/web/src/assets/qiyu-logo.svg`），favicon `public/favicon.svg` 与 16px 版。
- 命名族：包名 qiyu-api / qiyu-web；Conda 环境 qiyu；Compose 项目 qiyu-dev、容器 qiyu-postgres、卷 qiyu-dev_pgdata；库/角色 qiyu、测试库 qiyu_test；开发口令 qiyu_local_only、界面演示密码 qiyu-demo；health application=qiyu。
- 会话键：前端只使用 `qiyu.token`，旧会话键不保留兼容（需重新登录）。
- 净化门禁：`scripts/check-brand.sh` 全仓扫描；除本仓库讨论纪要外 0 命中。
- 机械检查：`devhub/scripts/check-spec.sh` 通过。

## 本地验证（2026-12-29 已补跑）

- 环境：按用户指示走本地 conda 开发路线——Conda 环境 `qiyu`（Python 3.12.16）+ conda-forge PostgreSQL 19 本地实例（`runtime/pgdata`，仅本机 `127.0.0.1:55432`，库 `qiyu` / `qiyu_test`，时区 UTC）；Docker 守护进程仍未运行，`compose.yaml` 待 Docker 就绪后复核双轨一致。
- 迁移与种子：`alembic upgrade head`（开发库与测试库）、`app.db.seed`、`app.db.checkpoints`、`app.db.demo`（42 条虚构预约）、`app.db.access_demo`、`app.db.accounts_demo` 与 `pip check` 全部通过。
- 后端全量回归：`pytest -q` → **225 passed in 145.45s**。
- 前端：`npm ci`（50 包）+ `npm run build`（vue-tsc + vite）通过，`dist/` 已产出。
- UI 证据：四身份 DEMO_M1 / DEMO_E1 / DEMO_C1 / DEMO_M2 在桌面 1440×900 与 390×844 下共 10 张截图（任务 `screenshots/` 与 `ui-evidence.json`）；pageErrors=0、无横向溢出、标题与品牌为「栖屿美业智能经营系统」、主色 `#C25B6B`、会话键仅 `qiyu.token`；`/health` → `application=qiyu`、OpenAPI 标题正确。
- 品牌门禁：`bash scripts/check-brand.sh` 0 命中（仅豁免 `devhub/ideas/` 讨论纪要）。

## P1 已完成（2026-12-29，快改口径，已终检上线）

- 角色映射：role_mappings 表 + people.role_code（迁移 010，保护性降级）；11 个权限点与 4 条默认映射（store_manager / front_desk / beautician / customer）；前台为受控 manager（可看接待、不可回复、不可管理主数据）；/me 加法返回 roleCode 与 permissions；/handoffs 及回复改权限点校验。
- 主数据：8 个 /master-data/* 端点（role-mappings/store/people/services/rooms/skills/validate/import）；门店/人员/项目/房间床位/技能以现有表 + JSON 扩展键承载，未建 beds/rooms/skills 独立表；导入幂等（同值跳过/变化更新）、校验失败 422 整单回滚、跨店拒绝、审计复用 events。
- 验证：定向 9 passed；全量 234 passed in 209.79s；npm run build 通过；p1_acceptance.py exit 0；check-brand 0 命中、check-spec/check-change 通过。
- 如实说明：按用户「快速实现」走快改，未做独立互审，E5 为实现方自验；D1#4 演示前台账号与主数据界面按需后补；409/422 细分与 inject_failure 未做。

## P2a 已完成（2026-12-29，快改口径，已终检上线）

- 交易账本：新增 ledger_orders / ledger_payments / ledger_refunds / ledger_reconciliations 四表与迁移 011（保护性降级）；订单金额取服务项目快照价，收款与退款追加式（整数分、幂等键 requestKey）；部分退款累计不得超过原单实收（超额 422）；同店凭证号重复 409；审计复用 events。
- 对账：收银 CSV 导入（voucher + amountFen 列，格式/金额/缺列/超 1000 行 422 整单回滚）；重复凭证去重并计入 duplicates；报告含 matched / mismatched / missingInLedger / missingInStatement 与金额合计。
- 权限：role_mapping 增 ledger.view / ledger.write（共 13 权限点）；店长读写、前台只读、美容师与顾客拒绝；/ledger/* 共 9 个端点。
- 验证：定向 14 passed；全量 239 passed in 167.24s；npm run build 通过；p2a_acceptance.py exit 0；check-brand 0 命中、check-spec/check-change 通过。
- 如实说明：按用户要求走快改，未做独立互审，E5 为实现方自验；本期未改前端（界面按需后补）。

## P2b 已完成（2026-12-29，快改口径，已终检上线）

- 排班与技能：新增 scheduling_rules.py（班次覆盖、休假、技能标签匹配），booking.snapshot 改走该规则（UNAVAILABLE 与原有「指定美容师不在班」同码同文案）；技能仅在双方均配置时生效，避免误伤存量；休假用 people.data.leaveDates。
- 候补：新增 appointment_waitlist 表与 012 迁移（保护性降级）；/waitlist 4 个端点（登记/列表/取消/匹配提示）；幂等（requestKey 派生 ID + 同条件去重）、跨店隔离、审计事件；匹配提示区分指定时间（按班次/技能/占用/床位判定）与未指定时间（有取消/改期释放才提示）；只提示不占位、不外发。
- 权限：role_mapping 增 waitlist.view / waitlist.manage（共 15 权限点）；店长与前台拥有，美容师与顾客拒绝。
- 验证：定向 8 passed；全量 243 passed in 150.19s；npm run build 通过；p2b_acceptance.py exit 0；check-brand 0 命中、check-spec/check-change 通过。
- 如实说明：按用户要求走快改，未做独立互审，E5 为实现方自验；本期未改前端。

## P3 已完成（2026-12-29，快改口径，已终检上线）

- 画像与历史：新增 customer_profile.py（GET /customers、/{id}/profile、/{id}/history）；只读聚合预约、已发布护理记录、账本实收实退与 people.data；店长与前台看本店、顾客仅本人、美容师与跨店拒绝；不含内部护理备注。
- 联系许可与随访：people.data.contactPrefs（默认不允许营销；拒联 409 CONTACT_DENIED 阻止草稿创建与确认）；follow_up_tasks 表与 013 迁移（保护性降级）；/follow-ups 创建/列表/确认/取消（幂等、审计、仅站内不外发）。
- 流失风险与留存建议：按最近到店或完成服务日与今天（上海日）差值分层 watch ≥45 / risk ≥60 / churn ≥90 天；/retention/risks 与 /retention/suggestions 只提示，拒联条目 canAutoDraft=false。
- 权限：role_mapping 增至 17 权限点（新增 customer.manage / retention.view，店长与前台）。
- 验证：定向 7 passed；全量 246 passed in 163.34s；npm run build 通过；p3_acceptance.py exit 0；check-brand 0 命中、check-spec/check-change 通过。
- 如实说明：按用户要求走快改，未做独立互审，E5 为实现方自验；本期未改前端。

## P4 已完成（2026-12-29，快改口径，已终检上线）

- 内容草稿：新增 marketing_content.py（纯模板规则，不调用任何模型）；/marketing/contents 创建/列表/详情/审批/归档（幂等、审计、站内草稿，审批后才可人工复制）；/marketing/precheck 本地核对旧品牌字面、绝对化用语与渠道长度。
- 素材库：marketing_assets 表与 /marketing/assets 登记/筛选/更新/归档；拒绝绝对路径与 .. 路径；只存元数据与本地相对路径。
- 人工发布记录：publish_records 表与 /marketing/publish-records 登记/列表/作废；只登记人工发布事实，不外发、不接真实渠道账号；作废留痕。
- 三表与迁移 014（保护性降级，44 表）；权限点 17→19（content.view/content.manage，店长与前台；美容师与顾客拒绝）。
- 验证：定向 8 passed；全量 250 passed in 173.01s；npm run build 通过；p4_acceptance.py exit 0；check-brand 0 命中、check-spec/check-change 通过。
- 如实说明：按用户要求走快改，未做独立互审，E5 为实现方自验；本期未改前端。

## P5 已完成（2026-12-29，快改口径，已终检上线）

- 智能体档案：新增 agent_profiles.py 与 /agents 端点（创建/列表/详情/更新/归档；动作白名单白名单校验五项、启停、幂等、审计；不接真实模型）。
- 工作流画布：新增 workflows.py 与 /workflows 端点；节点类型 trigger/condition/action/reply；校验重复 ID、类型、条件字段、动作白名单、从 trigger 可达与环检测；发布生成快照并递增 version；发布后修改回草稿但仍可运行已发布快照。
- 确定性运行：新增 workflow_runs.py 与 /workflows/{id}/runs、/workflow-runs/{id}；产出 steps / pendingActions / outputs，不执行写操作、不外发、不调用模型；未发布 409、智能体停用 409、动作越界 409；requestKey 幂等；审计事件 workflow.run.completed。
- 三表与 014/015 迁移（agent_profiles / workflows / workflow_runs，保护性降级，47 表）；权限点 19→23（agent.view / agent.manage / workflow.view / workflow.manage；店长全量、前台只读）。
- 验证：定向 8 passed；全量 254 passed in 193.68s；npm run build 通过；p5_acceptance.py exit 0；check-brand 0 命中、check-spec/check-change 通过。
- 如实说明：按用户要求走快改，未做独立互审，E5 为实现方自验；本期未改前端；运行只产出待人工确认动作清单。

## P6 已完成（2026-12-30，快改口径，已终检上线）

- 经营概览：GET /analytics/overview 只读聚合本店账本实收实退（不读预约预估）、预约状态计数、顾客风险分布（沿用 P3 规则）、内容/发布计数、工作流运行数；严格按门店隔离。
- 区间趋势：GET /analytics/trends 按上海日分组，from/to 闭区间，缺省最近 30 天、最长 90 天，缺失日补零；倒置/非法 422 INVALID_RANGE，超限 422 TOO_LONG。
- 看板与导出：dashboards 单表与 016 迁移（保护性降级，48 表）；/dashboards 草稿/发布快照版本；POST /analytics/export 返回 text/csv（UTF-8 BOM，不落盘、不外发）并写 analytics.exported 审计事件。
- 权限：role_mapping 增至 25 权限点（新增 analytics.view / analytics.manage；店长全部、前台仅 view、美容师与顾客拒绝）。
- 验证：定向 8 passed；全量 258 passed in 341.77s；npm run build 通过；p6_acceptance.py exit 0；check-brand 0 命中、check-spec/check-change 通过。
- 如实说明：按用户要求走快改，未做独立互审，E5 为实现方自验；本期未改前端；首次全量因本地 PG 被终止中断，改后台常驻实例后重跑通过。

## 合并期总收尾（2026-12-30）

- 蓝图七期（P0–P6）全部上线（本机交付口径）；P0 走完整方案+实现互审，P1–P6 走用户确认的快改口径（如实记录，未做独立互审，E5 为实现方自验）。
- 当前基线：pytest **258 passed**（`runtime/logs/pytest-p6-full2.log`）、npm run build 通过、迁移 001–016 共 48 张表、权限点 25 个、check-brand 0 命中、check-spec 与各单 check-change 通过、《变更总表》7 张单。
- 交付总览与遗留项清单见 `docs/06-合并期交付总览.md`。
- 未完成/遗留（不阻塞本机交付）：各期前端界面按需后补；devhub/api 端点登记待补；Docker Compose 轨待 Docker 就绪后复核；覆盖率未统计；P1 演示前台账号 DEMO_F1 等细节 —— 以上均已在合并期收口（见下）；真实模型原为 stub（BananaRouter 凭据 401），已在用户明确授权下改用 NVIDIA 免费模型 live（见下）。

## 合并期收尾与全系统优化（2026-12-30，快改口径）

- 三端按权限补齐（Q-20261230-07）：`App.vue` 导航/页面挂载由 `role==='manager'` 改为 `/me.permissions` 权限点驱动，入口 AND 校验与权限变化回退工作台守卫；新增顾客本人档案 `CustomerProfile.vue`；补齐真实前台身份 `DEMO_F1`（front_desk，15 权限）与只读映射 `readonly`（13 只读权限，`DEMO_M2` 归位），密码账号 `demo.frontdesk`。
- 设计系统 v2（Q-20261230-08）：按 `frontend-design` 方法论收敛颜色与字体，WCAG 对比度实测正文 14.53:1、次要 5.29:1、CTA 白字 5.15:1、档案行 15.40:1 达标；根治列表行按钮被全局 CTA 底色染红；收敛常用业务四色平均分配。
- 全系统优化（Q-20261230-09）：修复权限/死入口与错误解析（`Workbench` 营销/接待入口门控、`refresh()` 单点 403 降级、`AgentWorkflow` 拆分 agent/workflow.manage、`api.ts`/`App.vue` 统一 `errorMessage`）；收敛全站 46 处低对比浅灰文字与 3 处语义色并补窄屏断点；本地 conda 轨成为唯一默认启动路径（新增 `start-pg.ps1`、改写 `setup.ps1`/`test.ps1`/`environment.yml`/`README.md`，Docker Compose 降为可选且补 `qiyu_test` 初始化），修复 `package-project.py` 与 `check-accounts-migration.py`。
- 验证基线：全量 pytest 见 `runtime/logs/pytest-final-20261230.log`；`npm run build` 通过；四真实身份（店长/前台/只读/美容师/顾客）+ 顾客档案 + 前台只读写操作 Playwright 核验 0 pageErrors、无横向溢出（`runtime/e2e/perm-check-report.json`）；`check-brand` 0 命中、`check-spec` 退出 0、`package-project.py` 241 文件校验通过、`check-accounts-migration.py` 10 项通过。

## 真实模型接入（2026-12-30，用户明确授权）

- BananaRouter 凭据实测 401 `invalid_api_key`（已排除代理与抄写误差），弃用。
- 用户提供 NVIDIA API 凭据（`build.nvidia.com` 免费原型层：无按 token 计费，仅 ~40 RPM 限流），实测有效（33 模型，`/v1/models` 200）；清单无 DeepSeek，选定 `qwen/qwen4-35b-a3b`（中文意图抽取字段拆分最贴合契约、reasoning_tokens=0、响应最快）。
- 修复 `app/agents/adapter.py`：新增 `parse_model_json()` 剥离模型输出的 Markdown 代码围栏、传输异常 3 次重试、`trust_env=False` 规避环境代理干扰；不改 `contracts/` 语义。
- `apps/api/.env`（`.gitignore` 忽略、不入库）设 `MODEL_MODE=live`、`MODEL_BASE_URL=https://integrate.api.nvidia.com/v1`、`MODEL_NAME=qwen/qwen4-35b-a3b`；本地后端已重启，`/health` 返回 `mode=live`。
- 验证：真实契约 3 用例（店长权益/预约、顾客余额）经 live 模型抽取全部通过 schema 与字面支撑校验；端到端对话 `/conversations/.../messages` 返回本店权益 200；全量 pytest 258 passed（conftest 强制 stub，stub 路径无回归）；品牌门禁 0 命中，打包产物无密钥。
- 安全边界不变：模型仅产出意图与建议，写操作仍走服务端事务与明确核对；仅虚构门店数据，不外发、不发布。

## 尚未完成 / 未验证

- 实现互审第 2 轮 ✅ 通过（I1/I2 闭环、C1–C4 对齐），E5 已回填；用户验收通过，P0 状态「已上线」（本机交付口径，2026-12-29）；F1–F5 已回写。
- Docker Compose 轨（`compose.yaml` / `qiyu-postgres` / `qiyu-dev_pgdata`）仍因 Docker 守护进程未运行而未实跑；已消除与本地 conda 轨的文档启动冲突，Docker 就绪后按 README 切换复核。
- 覆盖率未统计；真实模型已按授权接入 NVIDIA 免费层（0 费用、仅意图抽取、写操作仍走服务端事务）；未对外发布或外发；P1–P6 快改口径未做独立互审（如实记录）。
- 各期 F4 中的设计约束（固定 CSV 列名、内置指标/阈值常量、不接真实渠道与 BI、工作流只产出待确认清单）保持稳定，非缺陷；如需配置化另立变更单。

## AI-first 体验与预约改造（2027-01-01，本机待用户评估）

- `CopilotHome` 作为登录后的默认工作台入口，覆盖经营店长、顾客、美容师三类任务。在线模型只在 `QIYU_COPILOT_MODE=live` 且使用虚构演示数据时开启，模型只能产出结构化建议和待确认动作，派单、素材生成、护理记录等写入仍需服务端确认。
- 顾客路径已收敛为项目顾问 → 项目详情 → 查空档 → 选择时段 → 预约核对单 → 明确确认。核对单展示门店、项目、时间、美容师、床位、次卡与预计另付。预约页面新增日期条、下一次护理主卡和七日 agenda，移动端保留 4 项主导航。
- 新增本机记录 `docs/08-栖屿助手体验.md`、任务单 `devhub/tasks/TASK-20270101-01-complete/task-info.md`，并同步 `README.md` 的 `-Assistant -SkipFlow` 启动方式。
- 验证证据：后端回归日志记录 355 passed，AI 助手专项日志、三端在线模型流程、确认闭环与经营洞察流程均已留存，前端 `npm run build` 通过。
- 仍未接入真实支付、平台 OAuth、平台直发或真实客户资料。低频历史页面保留原业务结构，当前重点是助手、预约、顾客咨询、经营和推广高频路径。
- 本轮 AI 应用补齐已提交为 `2e59e5e`、`8f47488` 和 `34ec075` 并推送到 GitHub `origin/main`。工作区已清洁，远端 main 与本机 HEAD 一致。
- 五智能体下一轮规划已记录在 `docs/09-AI应用补齐规划.md`，当前推荐顺序为 AI 任务总线、预约回执与提醒、AI 质量控制面板、设计系统收敛、统一 E2E 与发布门禁，再进入前台到店、员工准备、增长归因和真实渠道接入。
- P1/P2/P3 继续实施已完成本机闭环，包括前台到店与员工准备、客服 SLA、营销许可复购草稿、fake channel policy 和隐私治理预览。定向回归 11 passed，P1 完整回归 404 passed，浏览器报告覆盖策略页、隐私页、前台到店、客服 SLA 和顾客预约。

## 下一步

1. 本机交付口径：蓝图七期（P0–P6）+ 三端权限补齐 + 设计系统 v2 + 全系统优化全部完成，详见 `docs/06-合并期交付总览.md` 与 `devhub/轻改记录.md`。
2. Docker Desktop 可用后按 README 切至容器轨复核，必要时把本地 `runtime/pgdata` dump/restore 至 `qiyu-dev_pgdata`。
3. 如需真实模型/渠道接入、覆盖率统计或正式 L3 互审，须另行明确授权与预算并单独立项。
