# 栖屿美业智能经营系统 · 协作说明

本仓库是「栖屿美业智能经营系统」的产品仓库。统一品牌「栖屿」（英文 QIYU，代码前缀 qiyu，公司「栖屿科技」）。收到开发任务时先读下面文件，按 devhub 流程推进。

## 先读什么

1. `devhub/项目规范.md`（项目事实层）与 `devhub/流程契约.md`（流程层）。
2. `docs/05-工程实施.md`（技术栈、目录、功能地图、环境与禁止项）。
3. `devhub/项目认知.md`（业务背景 / 主流程 / 术语）。
4. 当前任务的 `task-info.md`（在 `devhub/tasks/` 下）的 L0 与 D4。

## 工程约定

- 后端：Python 3.12（Conda 环境 qiyu）+ FastAPI + SQLAlchemy + Alembic + LangGraph；数据库 PostgreSQL 17（Docker Compose 项目 qiyu-dev，容器 qiyu-postgres，卷 qiyu-dev_pgdata）；开发库/角色 qiyu，测试库 qiyu_test。
- 前端：Vue 3 + TypeScript + Vite（包名 qiyu-web），三端界面在 `apps/web/src/`。
- 品牌：页面与接口标题、导出文件名、Logo、favicon、主色一律使用栖屿；禁止旧品牌字面回流（提交前跑 `bash scripts/check-brand.sh`，除讨论纪要外应 0 命中）。
- 会话键只使用 `qiyu.token`；不保留旧会话键兼容。
- 用户可见功能名不带「AI」；模型只产出意图与建议，写操作必须走服务端事务和明确核对。
- 仅使用虚构数据；模型默认 stub，真实模型调用需另行明确授权与预算；未授权不外发、不发布、不收费。

## 开发标准

改动代码前：读 `devhub/项目规范.md` 与 `devhub/流程契约.md` 相关节、当前变更单 D4；开工先跑 `bash devhub/scripts/check-spec.sh`；一次改动 = 一份变更单（`devhub/tasks/TASK-…/task-info.md`）；收口跑 `bash devhub/scripts/check-change.sh <变更单>` 并更新 D4；每次收口重生成 `devhub/变更总表.md`。
