# P5 智能体与工作流画布

- 路由：`apps/api/app/api/agent_workflow.py`
- 服务：`app/services/agent_profiles.py`、`app/services/workflows.py`、`app/services/workflow_runs.py`
- 迁移：`apps/api/migrations/versions/015_agent_workflow.py`（`agent_profiles` / `workflows` / `workflow_runs`）
- 权限点：`agent.view` / `agent.manage`；`workflow.view` / `workflow.manage`。默认：店长全部；前台仅 `agent.view` 与 `workflow.view`（只读）；美容师、顾客无。

## 接口一览

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/agents` | `agent.view` | 智能体列表（`status` / `kind` 筛选） |
| POST | `/agents` | `agent.manage` | 创建规则/模板型智能体档案（不接真实模型） |
| GET | `/agents/{aid}` | `agent.view` | 智能体详情 |
| POST | `/agents/{aid}/update` | `agent.manage` | 更新/启停（`active`） |
| POST | `/agents/{aid}/archive` | `agent.manage` | 归档智能体 |
| GET | `/workflows` | `workflow.view` | 工作流列表（`status` 筛选） |
| POST | `/workflows` | `workflow.manage` | 创建画布定义 |
| GET | `/workflows/{wid}` | `workflow.view` | 工作流详情（含发布快照信息） |
| POST | `/workflows/{wid}/update` | `workflow.manage` | 更新画布（发布后修改回草稿） |
| POST | `/workflows/{wid}/validate` | `workflow.view` | 校验画布（只读） |
| POST | `/workflows/{wid}/publish` | `workflow.manage` | 发布当前画布（固化快照、版本递增） |
| POST | `/workflows/{wid}/archive` | `workflow.manage` | 归档工作流 |
| POST | `/workflows/{wid}/runs` | `workflow.manage` | 确定性运行（只产出步骤与待确认动作清单） |
| GET | `/workflows/{wid}/runs` | `workflow.view` | 运行记录列表 |
| GET | `/workflow-runs/{rid}` | `workflow.view` | 运行记录详情 |

## 智能体档案

`AgentInput`：`name`（1–80，必填）、`kind`（`reception` / `followup` / `reminder` / `custom`，默认 `reception`）、`systemPrompt`（≤500）、`actions`（≤10，必填项为白名单子集）、`note`（≤300）、`requestKey`（≤128）。

- 动作白名单五项：`create_appointment_draft`、`send_followup_draft`、`record_publish`、`reply_customer`、`escalate_human`；越界返回 422 `INVALID_AGENT`（如 `transfer_money`）。
- `AgentUpdate`：`name` / `kind` / `systemPrompt` / `actions` / `active` / `note` 均可选；`active: false` 使 `status = disabled`，`active: true` 恢复 `active`；已归档智能体更新 409 `INVALID_STATE`。
- 返回智能体视图：`id`、`store`、`name`、`kind`、`status`（`active` / `disabled` / `archived`）、`systemPrompt`、`actions`、`revision`、`createdAt`、`updatedAt`、`archivedAt`。
- 幂等：同 `requestKey` 重放返回同一档案；跨店 404 `NOT_FOUND`。

## 工作流画布

节点 `NodeInput`：`id`（1–32，必填，画布内唯一）、`type`（`trigger` / `condition` / `action` / `reply`，必填）、`label`（≤80）、`agentId`（≤64）、`action`（≤64，action 节点须在白名单内）、`text`（≤500）、`config`（对象）。

连线 `EdgeInput`：`from`（必填）、`to`（必填）、`label`（≤10）。

`WorkflowInput`：`name`（1–80，必填）、`nodes`（≤50）、`edges`（≤100）、`note`（≤300）、`requestKey`（≤128）。

- 画布校验：重复节点 ID、节点类型、条件字段（`field` / `op` / `value`）、动作白名单、边引用存在、从 trigger 可达、环检测（错误码 `CYCLE`）。
- `validate` 返回 `{valid, errors, warnings}`；校验失败不影响保存（返回 200，`valid: false`）。
- `publish`：固化当前画布为 `data.published` 快照并递增 `version`；校验失败 422 `WORKFLOW_INVALID`；已归档 409 `INVALID_STATE`。
- 发布后 `update`：画布内容更新，`status` 回到 `draft`，`published` 仍为 `true`、`publishedVersion` 保持已发布版本；再次发布 `version` 递增。
- 返回工作流视图：`id`、`store`、`name`、`status`（`draft` / `published` / `archived`）、`version`、`nodes`、`edges`、`published`、`publishedVersion`、`publishedAt`、`createdAt`、`updatedAt`、`archivedAt`。

## 确定性运行

`RunInput`：`input`（对象，默认 `{}`）、`requestKey`（≤128）。

- 只能运行已发布快照：未发布 409 `WORKFLOW_NOT_PUBLISHED`；已归档 409 `WORKFLOW_ARCHIVED`；缺少 trigger 节点 422 `WORKFLOW_INVALID`。
- 智能体不可用 409 `AGENT_UNAVAILABLE`；智能体停用 409 `AGENT_DISABLED`；动作不在智能体白名单 409 `ACTION_NOT_ALLOWED`。
- 不执行任何写操作、不调用模型、不外发；只产出 `steps`（节点轨迹与 `passed` / `failed` 结果）、`pendingActions`（`status = pending_confirmation` 的待人工确认清单）、`outputs`（回复文案）。
- 运行视图：`id`、`store`、`workflowId`、`workflowVersion`、`status`（`completed`）、`input`、`steps`、`pendingActions`、`outputs`、`createdAt`。同 `requestKey` 幂等返回同一运行记录。
- 业务表计数不变（无副作用）；审计事件 `workflow.run.completed`。

## 错误码

| 状态码 | code | 场景 |
|---|---|---|
| 403 | `FORBIDDEN` | 美容师/顾客访问；前台调用写接口（创建/更新/发布/运行） |
| 404 | `NOT_FOUND` | 智能体/工作流/运行记录不存在或跨店 |
| 409 | `INVALID_STATE` | 已归档智能体/工作流更新或发布 |
| 409 | `WORKFLOW_NOT_PUBLISHED` / `WORKFLOW_ARCHIVED` | 运行未发布或已归档的工作流 |
| 409 | `AGENT_UNAVAILABLE` / `AGENT_DISABLED` / `ACTION_NOT_ALLOWED` | 运行期智能体与动作白名单校验 |
| 422 | `INVALID_AGENT` | 动作名不在白名单、动作超限、字段校验失败 |
| 422 | `INVALID_WORKFLOW` / `WORKFLOW_INVALID` | 画布节点/边结构非法；发布校验未通过 |
