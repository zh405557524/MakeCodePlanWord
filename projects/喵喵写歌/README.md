# 喵喵写歌 工作区

> 流程规则：工作台 `/Users/soul/work/MakeCodePlanWord/workflow/00-总流程.md`；每个阶段用哪个提示词见工作台 `工作说明.md`。
> 本文件保持一页，只放"现在的状态"和"去哪里找"。

## 当前状态

| 项 | 值 |
|---|---|
| 线上版本 | v1.4.0 |
| 开发中版本 | 无 |
| App 仓库 | `/Users/soul/code/lxwx/catsinger` |
| 后端仓库 | `/Users/soul/code/lxwx/lxwx_service/lxwxservice`（多 App 共用，App Code `catsinger`）；后台 `/Users/soul/code/lxwx/lxwx_admin`；另有 `/Users/soul/code/lxwx/lxwx_ai_service`、`/Users/soul/code/lxwx/lxwx_music_factory` |
| 目标商店 / 地区 | ⚠️ 待填 |

## 版本列表

> 上线并归档的版本不在这个文件夹里：文字文档在工作台 git 的 tag 里，整个文件夹在 `/Users/soul/work/MakeCodePlanWord-旧版本/喵喵写歌/`。

| 版本 | 类型 | 状态 | 上线日期 | 一句话 | git tag |
|---|---|---|---|---|---|
| v1.4.0 | minor | 已归档（2026-12 迁移整理的线上基线；当前产品文档、当前技术文档、回归用例已整理） | 2026-09 月底（⚠️ 具体日期待确认） | 翻唱与音色提取；写歌、改编、翻唱参数随模型变化；首页改版与新人礼 | `catsinger-v1.4.0`（⚠️ 待你确认后打） |

更早版本（v1.0.1、v1.1.0、v1.2.0 等）按旧流程管理，资料在 `history/v1/`，只读。

## 去哪里找

| 想知道 | 看哪里 |
|---|---|
| 线上产品是什么样（已完成的功能） | `当前产品文档/00-总纲.md`，再看模块分册；业务概念看 `当前产品文档/业务概念.md` |
| 现在有哪些后端模块、接口、表、核心方法 | `当前技术文档/`：`architecture.md` 看有哪些模块（先看第 1 节“代码里的词 → 概念”），`api.md` 接口，`data-model.md` 表，`核心方法.md` 关键业务怎么走，`厂商映射.md` 概念用哪家厂商实现，`设计说明.md` 设计稿在哪 |
| 开发中的版本做完后是什么样 | 全量当前产品文档 + 本版 `01-产品/requirements.md`；设计、技术看本版对应目录 |
| 给用户看的产品评审材料 | 开发中版本 → `01-产品/requirements-review.md`：本版变化、受影响的完整链路及涉及页面 |
| 独立检测结论与问题 | 开发中版本 → `01-产品/detection-feedback.md`，检测通过和用户批准分开记录 |
| 这一版改了什么 | 开发中版本 → `01-产品/requirements-list.md` 的 R / AC 和 `requirements.md` 正文、产品评审版的变化标记、`03-技术规划/技术方案.md` |
| 做到哪一步了 | 开发中版本 → `README.md` 顶部的状态 |
| 回归用例、高风险清单 | `testing/` |
| 以后想做什么 | `backlog.md` |
| 编码规范 | 代码仓库根 `AGENTS.md` → 规范目录（如 `.cursor/rules/`） |

## 目录

| 位置 | 内容 |
|---|---|
| `当前产品文档/` | 线上已完成的功能；版本归档时逐条合入已交付增量，未改内容保留 |
| `当前技术文档/` | 线上的技术是什么样，只写现在的样子；版本归档时整理 |
| `vX.Y.Z/` | 正在做的版本的文件夹（上线归档后挪出工作台）：`README.md`（版本说明）、`01-产品` `02-设计` `03-技术规划` `04-开发计划` `05-测试` `06-上线` |
| `vX.Y.Z/修复单.md` | patch 版本只有这一份 |
| `testing/` | 跨版本累积的回归用例和高风险清单 |
| `backlog.md` | 想法池 |
| `design-assets/` | 出图、切图等大文件（按版本分子目录） |
| `history/v1/` | 迁移前的旧流程资料（`CURRENT.md`、`workflow.md`、`change-plan.md`、`change-log.md`、`archive/`、旧版本用例与测试记录），只读，不作为依据 |
