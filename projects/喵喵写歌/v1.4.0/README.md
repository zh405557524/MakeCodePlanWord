# v1.4.0 版本说明

| 项 | 值 |
|---|---|
| 状态 | 已归档（迁移时整理的线上基线）：2026-12-06 按新结构搬了目录，原文件内容未改；2026-12-07 补了 `02-设计/设计说明.md`、`06-上线/上线记录.md`；整理后的产品、技术文档在项目的 `当前产品文档/`、`当前技术文档/` |
| 基于 | 旧流程文档版本 `v2.1-model-driven-params`（CHG-0076、CHG-0078～CHG-0087） |
| 创建日期 | 2026-12-06（迁移） |
| 上线日期 | 2026-09 月底（具体日期待补） |
| 归档日期 | 2026-12-06（迁移） |

一句话：翻唱与克隆、写歌/改编/翻唱参数随模型变化、首页改版与新人礼。

> 这里的文档是旧流程原文，没有改过：
> - 文档里的旧路径链接（如 `../01-需求/…`、`05-联调与测试/…`、`CURRENT.md`）还没改，可能打不开；旧流程的入口文件现在在 `../history/v1/`。
> - 业务名称以 `../当前产品文档/业务概念.md` 为准，旧文档里的「翻唱声音克隆」就是「翻唱」。

## 文档在哪

| 阶段 | 文档 | 说明 |
|---|---|---|
| 产品 | `01-产品/`：requirements-list.md、requirements.md、requirements-review.md、detection-feedback.md | 旧流程最后状态 `waiting_review`；功能已随 v1.4.0 上线 |
| 产品素材 | `01-产品/references/`：Figma 快照、飞书资料笔记、原始需求 docx | 放在需求旁边，PRD 里的图片链接不会断 |
| 设计 | `02-设计/设计说明.md`（迁移时补写，和 `../当前技术文档/设计说明.md` 相同） | Figma 快照仍在 `01-产品/references/images/v2.1/` |
| 技术规划 | `03-技术规划/`：tech-plan.md（总技术方案）、flutter-tech.md（前端）、java-tech.md（后端）、effort-estimate.md（工时）、content-moderation-tasks.md（音色头像与昵称审核） | 尚未整理成 architecture.md / api.md / data-model.md |
| 开发计划 | `04-开发计划/前端/`：README.md、flutter-dev-plan.md、开发计划/00～13；`04-开发计划/后端/`：README.md、java-dev-plan.md、开发计划/00～12 | |
| 测试 | `05-测试/`：qa-plan.md、cases/v2.1-model-driven-params/（V2.1 全量用例）、v2.1-*.md 执行记录、20260916-ai-music-capability-split.md、defects/ | 截图和界面结构在 `05-测试/evidence/ui-audit/` |
| 上线 | `06-上线/上线记录.md`（迁移时补写） | 上线日期等查不到的标了 ⚠️ |
