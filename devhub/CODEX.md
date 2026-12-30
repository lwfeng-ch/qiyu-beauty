# Codex 适配说明

本目录基于 source-dev 2.25.0 内含的 devhub V1.30.0；保留流程、模板和机械门禁。
Codex 发行版将项目入口改为 AGENTS.md，本机配置改为 .codex/conventions/dev-profile.md。
`.codex/rules/` 只是按需阅读的资料目录，不具有 Claude 的 rules 自动注入语义；
规则必须由《项目规范》§0 的指针引导读取。

使用 Codex 原生工具、浏览器能力和当前会话授权；不使用 Claude 的 Skill/Agent API。
批处理默认同一会话逐单执行，不提供 Claude headless 后台启动器。
同会话的复查只能记为自审；无法获得独立审查时如实保留该验收项，不伪造互审。
人确认、提交、部署和“已上线”分别记录；只改完本地代码不能标记已上线。
