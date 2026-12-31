# 栖屿多店经营与顾客接待试点

工作台按身份展示功能。所有需登录的接口都复用服务端会话，不能从客户端选择所属门店。正式模型文案默认关闭。

| 方法 | 路径 | 适用范围 | 行为 |
|---|---|---|---|
| POST | /business-brief | analytics.view | 经营概览、问答、早会简报与交接单。scope 为 home 或 all，只有符合条件的店长能读获授权同租户门店。金额为整数分，按上海日计算账本实收减实退。 |
| POST | /concierge/preview | 仅启用开发体验且为预置虚构门店 | 返回公开示例项目，无个人身份、档案、预约或内部备注。 |
| POST | /concierge/guide | 顾客本人 | 按 text 中出现的时间、预算、部位筛选，提供分流提示。 |
| POST | /concierge/slots | 顾客本人 | service 为本店项目，day 是日期，earliest 和 latest 是时分，返回至多三个可选时段，不占位。 |
| GET | /publishing/studio/catalog | 本店制作授权 | 读取在售项目与价格快照。 |
| POST | /publishing/studio/generate | 本店制作授权 | 按 serviceId、theme 生成四版文案、PNG 与可播放的无声 MP4。出片失败保留可用部分并返回 warning。 |
| GET | /draft-assist/availability | 本店制作授权 | 仅返回是否可用。 |
| POST | /draft-assist | 本店制作授权且单独启用 | 仅受控渠道和主题参与文案建议，价格、时长、店名始终由本店数据填充。 |

## 事务与权限

- 原报价、核对、确认链路保持独立。聊天中的确认文本不能提交预约。顾客提出转人工后由本店有回复权的员工在原会话回复。读取他人转人工消息还需 reception.view。
- 店长跨店读需 store_manager、analytics.manage、analytics.view 及运维指定的 Person.data.briefReadStores。仅读同租户门店汇总。缺失店停止计算合计，响应不暴露越权店名。没有新增通用跨店写权限。
- 发布作品新增可选 offer 项目快照。生成内容从编辑器到服务端保存、生成核对单和确认交接逐次检查。旧手工作品保持兼容。抖音、视频号交接仅用于人工上传，资料包和人工登记不能作为平台成功证明。
- /draft-assist 要求 QIYU_DRAFT_ASSIST 显式启用、MODEL_MODE 为 live 且服务配置齐备。仅在另行授权供应方和预算后使用。demo 启动器强制关闭模型文案。未存储真实客户资料、模型凭据或发布账号。

