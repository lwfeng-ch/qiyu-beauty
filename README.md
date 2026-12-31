<div align="center">

<img src="docs/images/qiyu-logo.svg" alt="栖屿 QIYU" width="96" />

# 栖屿美业智能经营系统

**QIYU · Beauty Workspace**

> 让每一次相遇，都有回应。经营有序，服务有温度。

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3.5-4FC08D?style=flat-square&logo=vuedotjs&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.169-009688?style=flat-square&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-19-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Tests](https://img.shields.io/badge/pytest-258%20passed-2E7D32?style=flat-square)
![Mode](https://img.shields.io/badge/model-live%20%7C%20stub-C25B6B?style=flat-square)

</div>

## 简介

栖屿（QIYU）是面向美业门店的智能经营系统，覆盖**经营端、美容师端、顾客端**三类界面与店长、前台、只读同事、美容师、顾客五类身份。系统以「模型只产出通过契约校验的意图与建议，写操作一律走服务端事务与明确核对」为边界，将预约查档、报价核对、人工接待、交易账本、客户经营、获客内容、智能体工作流与经营分析整合到统一工作台。

当前为**本机开发 / 演示态**：仅使用虚构门店数据，未接支付清算、未对外发布、不自动外发；真实模型可按授权切换为免费层调用或保持零费用 `stub`。

下一轮 AI 应用补齐路线记录在 `docs/09-AI应用补齐规划.md`，覆盖任务总线、预约回执、AI 质量、统一设计系统、客服 SLA、增长归因和发布门禁。

本机当前还可体验前台到店、员工准备清单、客服 SLA、复购草稿、多店 AI 策略和隐私治理预览。上述能力只处理虚构数据，复购和隐私操作均为站内草稿或预览，真实删除、支付、OAuth 和平台直发保持关闭。

## 试点操作路径

- **管理门店**。首页直接查看昨日授权门店净收。选择「经营简报」，试问“昨天哪家店净收下降最多？”，预览、复制、下载文本或打印早会简报。切到「交接单」查看接下来需要复核的预约与候补。
- **接待顾客**。点开陆小满的咨询，授权店长在原会话回复，前台只读。用「找功能」或 Ctrl+K 搜索退款、候补、海报等业务。
- **我是顾客**。试选“40 分钟，预算 300 元”，看眼周舒缓护理，查空档后选一个时间进入核对单，只有明确确认才生成预约。游客预览仅开放虚构门店目录。
- **做推广**。选择项目生成四种文案、海报和无声短片。抖音、视频号可继续核对后导出人工发布资料，其他渠道提供备稿。未接入真实平台直发。
- **数据范围**。演示种子仅给虚构经营店长首次配置同租户第二店的汇总读取范围。跨日重跑保留既有账本，初次演示数字可能变化。模型文案由独立开关 `QIYU_DRAFT_ASSIST` 控制，启动脚本默认关闭。

## 多店试点界面

| 经营首页 | 顾客选项目 | 推广制作 |
|---|---|---|
| ![两店汇总](devhub/tasks/TASK-20261231-01-product-pilot/screenshots/desktop-manager.png) | ![顾客项目目录](devhub/tasks/TASK-20261231-01-product-pilot/screenshots/mobile-guest.png) | ![推广制作](devhub/tasks/TASK-20261231-01-product-pilot/screenshots/desktop-promo.png) |

界面参考 [Ant Design 工作台](https://ant.design/docs/spec/research-workbench-cn/)、[Fluent 2 导航](https://fluent2.microsoft.design/components/web/react/core/nav/usage/)和 [Apple 标签栏](https://developer.apple.com/design/human-interface-guidelines/tab-bars) 的组织方式。经营侧优先数据和常用任务，顾客侧先选项目和时间。四渠道资料包保留页面已经预览的素材版本，下载不会发起平台操作。

## 界面预览（改造前基线）

<div align="center">

| 登录页 | 经营端工作台（真实模型对话） |
|---|---|
| <img src="docs/images/01-login.png" alt="登录页" width="440" /> | <img src="docs/images/02-workbench-live.png" alt="经营端工作台" width="440" /> |

| 顾客本人档案 | 经营分析看板 |
|---|---|
| <img src="docs/images/03-customer-profile.png" alt="顾客本人档案" width="440" /> | <img src="docs/images/04-analytics.png" alt="经营分析看板" width="440" /> |

| 前台只读视图（按权限点收敛） |
|---|
| <img src="docs/images/05-frontdesk-readonly.png" alt="前台只读视图" width="440" /> |

</div>

## 一键启动全流程演示版

一键演示启动本地 PostgreSQL、初始化虚构样本并使用离线规则模式。重复生成门店和顾客不会覆盖旧数据。默认的冒烟测试会新增一笔模拟预约，若只需打开界面请加 `-SkipFlow`。需要体验 AI-first 栖屿助手时使用 `-Assistant`，它会启用本机已配置的在线模型，并继续限制在虚构演示数据、服务端确认和本地素材生成范围内。

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-demo.ps1
```

使用脚本最后显示的地址。默认端口运行旧版、已有其他应用或处于真实模型模式时，脚本会检查本机备用端口，避免混用前后端。

- 三端工作台：<http://127.0.0.1:5174/>
- 接口文档：<http://127.0.0.1:8000/docs>
- 备用工作台与 API 文档分别为 <http://127.0.0.1:5180/> 和 <http://127.0.0.1:8013/docs>。

可选参数与单独冒烟：

```powershell
# 仅拉起服务，跳过全流程冒烟
powershell -ExecutionPolicy Bypass -File scripts/start-demo.ps1 -SkipFlow

# AI 栖屿助手模式，跳过全流程冒烟，不自动新增预约
powershell -ExecutionPolicy Bypass -File scripts/start-demo.ps1 -Assistant -SkipFlow

# 单独运行全流程演示（报告落 runtime/e2e/demo-flow-report.json）
conda run -n qiyu python scripts/demo-flow.py
```

演示覆盖：health 与模型模式、五身份权限、配置的会话意图识别、查档→核对→幂等确认预约、经营中心只读聚合、权限边界 403，共 12 步。`-Assistant` 模式优先使用 `http://127.0.0.1:5190/` 与 `http://127.0.0.1:8030/docs`，实际端口以脚本输出为准。默认模式使用本地规则，AI 模式每轮回复会显示“在线模型”或“本地规则”。

### 首次环境准备

若本机尚未创建 Conda 环境与依赖：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
```

日常分别启动：`scripts/start-pg.ps1` / `scripts/start-api.ps1` / `scripts/start-web.ps1`；一体化测试：`scripts/test.ps1`。

### 演示身份

**免密多角色切换**（本机开发演示，`DEV_LOGIN=true` 时开启）：登录页可直接进入「管理门店」「我是顾客」或前台、美容师、只读身份；登录后也可点击右上角角色胶囊按钮，在下拉菜单中免密切换身份（自动注销旧会话、重置页面状态）。后端权限校验保持严格，不绕过任何接口鉴权。

开发体验登录密码 `qiyu-demo`（手动使用「开发体验身份」登录时需要）：

| 身份 | 账号 | 角色映射 | 权限范围 |
|---|---|---|---|
| 林店长 | `DEMO_M1` | `store_manager` | 25 项全量 + 发布授权 |
| 周前台 | `DEMO_F1` | `front_desk` | 15 项，可看接待/经营只读，不可回复或写主数据 |
| 只读同事 | `DEMO_M2` | `readonly` | 13 项只读，无任何写权限 |
| 苏棠（美容师） | `DEMO_E1` | `beautician` | 本人日程与服务记录 |
| 林知夏（顾客） | `DEMO_C1` | `customer` | 本人权益、预约与档案 |

密码账号（密码 `Qiyu-demo-2026!`）：`demo.manager`、`demo.frontdesk`、`demo.staff`、`demo.customer`，定义见 `apps/api/app/db/accounts_demo.py`。

## 技术栈

| 层 | 选型 |
|---|---|
| 前端 | Vue 3.5 · TypeScript 5.9 · Vite 7.3（包名 `qiyu-web`），设计系统 v2 语义令牌，WCAG ≥4.5:1 |
| 后端 | Python 3.12 · FastAPI 0.169 · SQLAlchemy 2.1 · Alembic · LangGraph 1.3（包名 `qiyu-api`） |
| 数据库 | 本地 conda PostgreSQL 19（默认轨，`127.0.0.1:55432`）；Docker Compose 轨 postgres:17（可选、端口相同不可并行） |
| 模型 | 默认 `stub`（零费用确定性规则）；授权后可切 `live`（如 NVIDIA NIM 免费原型层），意图经 `contracts/` JSON Schema 校验 |

## 功能地图

| 域 | 能力 | 代码位置 |
|---|---|---|
| 身份与权限 | 会话、角色映射（25 权限点 / 5 映射）、审计 | `apps/api/app/auth.py`、`services/role_mapping.py`、`apps/web/src/App.vue` |
| 预约与排班 | 查档报价、核对确认（幂等）、生命周期、班次/休假/技能、候补 | `services/booking.py`、`scheduling_rules.py`、`waitlist.py`、`apps/web/src/Schedule.vue` |
| 客户经营 | 画像与历史、联系许可、随访草稿、流失风险与留存建议 | `services/customer_profile.py`、`retention.py`、`apps/web/src/CustomerRetention.vue` |
| 交易账本 | 订单/收款/退款追加式、收银 CSV 对账 | `services/ledger.py`、`reconciliation.py`、`apps/web/src/LedgerPage.vue` |
| 获客内容 | 规则模板草稿、发布前核对、素材库、人工发布记录 | `services/marketing_content.py`、`apps/web/src/MarketingPage.vue` |
| 智能体与工作流 | 规则档案、画布校验与发布快照、确定性运行 | `services/agent_profiles.py`、`workflows.py`、`apps/web/src/AgentWorkflow.vue` |
| 经营分析 | 概览、区间趋势、看板快照、CSV 导出 | `services/analytics.py`、`dashboards.py`、`apps/web/src/AnalyticsPage.vue` |

完整映射与工程约定见 [`docs/05-工程实施.md`](docs/05-工程实施.md)，交付总览见 [`docs/06-合并期交付总览.md`](docs/06-合并期交付总览.md)，当前状态见 [`PROJECT_STATE.md`](PROJECT_STATE.md)。

## 模型配置（可选）

默认 `MODEL_MODE=stub`，不产生任何外部请求与费用。如需启用真实模型，在本机不入库的 `apps/api/.env` 中配置：

```ini
MODEL_MODE=live
MODEL_BASE_URL=https://integrate.api.nvidia.com/v1
MODEL_API_KEY=<你的密钥>
MODEL_NAME=qwen/qwen4-35b-a3b
```

> 请勿提交或公开任何真实 API 密钥。`.env` 已在 `.gitignore` 中排除；模型仅用于意图抽取，写操作仍由服务端核对与事务控制。

## 安全与合规边界

- **仅虚构数据**：门店、人员、预约、账本均为合成演示数据。
- **模型边界**：模型只产出通过 `contracts/` 校验的意图与建议，不能作为身份凭据、代约授权、价格或执行结果；文本「确认」仅显示核对单，唯一写入口是服务端事务。
- **不外发、不发布、不接真实渠道**：营销内容为规则模板，随访仅落站内草稿，工作流只产出待确认动作清单。
- **权限隔离**：前端按 `/me.permissions` 显隐，服务端逐点校验；顾客仅本人、员工仅本人服务、店长仅本店。
- **品牌门禁**：`bash scripts/check-brand.sh` 全仓扫描旧品牌字面，0 命中。

## 验证基线

- 后端全量：`pytest -q` → **258 passed**。
- 前端构建：`npm run build`（vue-tsc + vite）通过。
- 全流程演示：`scripts/demo-flow.py` → 12 步全通过。
- 界面核验：四真实身份 + 顾客档案 + 前台只读视图，Playwright 0 pageErrors、无横向溢出。
- 门禁：`check-brand.sh` 0 命中，`check-spec.sh` 退出 0。

## 维护者

栖屿科技（QIYU） · GitHub：`lwfeng-ch`

## 许可证

本项目为本地开发与演示用途，未附带开源许可证；如需二次分发请联系维护者。

## 本轮 AI 应用实现回写

本轮已经在本机接入 AI 任务卡、基础预约回执、AI 质量观测、增长归因、发布清单和性能 smoke。对应文件包括 `apps/api/app/services/copilot_tasks.py`、`apps/api/app/api/ai_observability.py`、`apps/api/app/api/growth.py`、`apps/web/src/AttributionPanel.vue`、`scripts/release-manifest.py` 和 `scripts/performance-smoke.py`。真实平台回执、真实支付、平台 OAuth 和真实客户资料仍未接入。
