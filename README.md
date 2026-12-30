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

## 界面预览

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

一条命令自动完成「本地 PostgreSQL → 迁移与虚构种子 → 后端（live 模型）→ 前端 → 12 步全流程冒烟」，幂等可重复执行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start-demo.ps1
```

启动后访问：

- 三端工作台：<http://127.0.0.1:5174/>
- 接口文档：<http://127.0.0.1:8000/docs>

可选参数与单独冒烟：

```powershell
# 仅拉起服务，跳过全流程冒烟
powershell -ExecutionPolicy Bypass -File scripts/start-demo.ps1 -SkipFlow

# 单独运行全流程演示（报告落 runtime/e2e/demo-flow-report.json）
conda run -n qiyu python scripts/demo-flow.py
```

演示覆盖：health 与模型模式、五身份权限、真实模型意图抽取、查档→核对→幂等确认预约、经营中心只读聚合、权限边界 403，共 12 步。

### 首次环境准备

若本机尚未创建 Conda 环境与依赖：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
```

日常分别启动：`scripts/start-pg.ps1` / `scripts/start-api.ps1` / `scripts/start-web.ps1`；一体化测试：`scripts/test.ps1`。

### 演示身份

**免密多角色切换**（本机开发演示，`DEV_LOGIN=true` 时开启）：登录页提供 5 张「免密一键体验」角色卡片，点击即直接进入对应工作台；登录后也可点击右上角角色胶囊按钮，在下拉菜单中免密切换身份（自动注销旧会话、重置页面状态）。后端权限校验保持严格，不绕过任何接口鉴权。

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
