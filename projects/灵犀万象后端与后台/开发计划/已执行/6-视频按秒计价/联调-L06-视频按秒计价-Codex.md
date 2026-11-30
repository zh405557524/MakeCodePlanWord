# 联调：L06 视频按秒计价
> 任务：**L06-T009 视频按秒计价** · 类型：开发 · 来源：按秒计价产品需求：后端+后台+网页端+漫剧App+带货App

> 执行者：Codex。状态：**已完成（Codex，11-27 02:16）**（2026-11-26 Claude 写；代码 11-26 写完，11-27 可以交给 Codex）
> 涉及模块：L06
> 本计划的位置：`/Users/soul/work/MakeCodePlanWord/projects/灵犀万象后端与后台/开发计划/待执行/6-视频按秒计价/联调-L06-视频按秒计价-Codex.md`。做完后它会自动移到同级的 `待检验/6-视频按秒计价/`。
> 执行方式：**一口气做完，步骤之间不用停。** 只有四种情况停下问用户：① 步骤 0 的开工问题（全计划只问这一次）；② 必须改第 4 节以外的文件；③ 要花第 3 节额度以外的积分；④ 步骤里写明“停下”的地方。
> **只检查、出报告，不改代码和测试（第 4 节）、不提交、不推送。** 发现的问题记进第 6 节，由 Claude 改；Claude 改完写一份复检计划，你只重验那几项。
> 有额度的生成任务（出图、出视频）**不自动重试**；失败、审核不过、超时都记下来，不重做。

## 改进度（开工、做完都要运行）

本计划属于任务 **L06-T009**（命令里写 `T009` 就行）。任务状态只用下面三条命令改，不手改状态行。

- 开工第一步：`python3 /Users/soul/work/MakeCodePlanWord/scripts/task.py set T009 检测中`
- 做完最后一步：`python3 /Users/soul/work/MakeCodePlanWord/scripts/task.py set T009 待结论`（本文件自动改成“已完成”并移到 `待检验/6-视频按秒计价/`）
- 卡住了、要用户决定：先运行 `python3 /Users/soul/work/MakeCodePlanWord/scripts/task.py set T009 卡住 "要你决定：……"`（写清要决定什么、有哪几个选项；原因里不能有竖线、星号、换行），再问用户；答复后运行 `python3 /Users/soul/work/MakeCodePlanWord/scripts/task.py set T009 继续`，接着做。

## 接口与行为改动总览

本计划只检验，不改接口。

| 编号 | 对象 | 改动类型 | 说明 |
|---|---|---|---|
| C1 | 对外接口、接口约束、表结构、模块之间公开的方法 | 无改动 | 按开发计划应该有、但代码里没有或写错的：记下来，不自己补 |
| C2 | 流程由谁推进 | 无改动 | — |
| C3 | 测试数据 | 新建 | 只在副本库 `lxwx_service_video_pricing` 里：建副本库；在后台把漫剧视频计费项改成按秒（不用改回）；改计价系数（做完改回默认）；1～2 个真实生成任务。不动原库 |

## 1. 背景

- 代码由 Claude 写完并提交在 4 个工作树的分支 `feature/video-per-second-pricing` 上。Claude 的环境里没有运行过的部分，见开发计划 §12“没运行的验证清单”和各任务“结果”。
- 本次目标：① 4 个工作树能编译、相关测试通过；② 开发计划 §8 验收路径 12 步逐步有结论；③ 真实生成 1 个漫剧片段视频，核对冻结、结算、退回的数字；④ 找出计划外的行为变化。
- 要读的文档：

| 文档 | 路径 | 读哪几节 |
|---|---|---|
| 开发计划 | `/Users/soul/work/MakeCodePlanWord/projects/灵犀万象后端与后台/开发计划/待检验/6-视频按秒计价/L06-视频按秒计价-开发计划.md`（还在 `待执行/` 说明代码没写完，停下告诉用户） | 接口改动总览、§4、§5、§6 各任务的“验证”和“结果”、§8、§11、§12 |
| 产品需求 | `/Users/soul/work/MakeCodePlanWord/projects/灵犀万象后端与后台/当前产品文档/视频按秒计价-产品需求.md` | 全部（AC 和默认价格表） |
| 设计图 | `/Users/soul/work/MakeCodePlanWord/projects/灵犀万象后端与后台/design-assets/视频按秒计价/` | 开发计划 §4 写了每个界面对应哪张 |
| 各工作树的 `AGENTS.md` | 第 2 节表里各工作树根目录（后端在 `lxwxservice/` 下） | 全部 |

## 2. 范围

| 仓库 | 工作树绝对路径 | 分支 | 起点提交 |
|---|---|---|---|
| 后端 | `/Users/soul/code/lxwx/worktrees/lxwx_service-video-pricing`（代码在 `lxwxservice/`） | `feature/video-per-second-pricing` | 见开发计划 §12 |
| 后台 | `/Users/soul/code/lxwx/worktrees/lxwx_admin-video-pricing` | 同上 | 同上 |
| 网页端 | `/Users/soul/code/lxwx/worktrees/catdrama-studio-video-pricing` | 同上 | 同上 |
| 漫剧 App | `/Users/soul/code/lxwx/worktrees/catdrama-video-pricing` | 同上 | 同上 |

环境：后端 `http://localhost:8081`，数据库副本 `lxwx_service_video_pricing`，Redis 1 号库；后台网页版 8091、网页端 8092，都连 8081。副本库是从原库复制的，原来的用户和作品都在。
不检验：带货的报价算法（没改）；合并回原工程（开发计划 §13，等用户说）。

## 3. 不准做的

- 不改接口、表结构、流程推进方式；不写新功能；不做整理和重构。
- **不碰 4 个原工程和带货 App、原库 `lxwx_service`、8080 端口。** 后端 `config/` 有密钥：不打开、不打印。
- 花积分的额度：**漫剧片段视频 1 条；带货视频 1 条（用户在步骤 0 说做才做）；图片 0 张。** 超过就停下问。
- 不为了验证“秒数不足退积分”去造短视频。
- 不提交、不推送。

## 4. 只能改哪些文件

| 仓库 | 可以改的文件或目录 |
|---|---|
| 4 个工作树 | **都不改**（代码、测试夹具都不改；编译不过、测试失败都记进第 6 节，由 Claude Code 改） |
| 网页端、漫剧 App | `lib/global.dart` 里指向本机 `http://localhost:8081` 的地址（只为本机运行，不提交） |

其他文件发现问题：记进第 6 节，不改。

## 5. 已知情况（不算本次问题）

| 仓库 | 内容 | 说明 |
|---|---|---|
| 4 个工作树 | 测试基线在 `/Users/soul/work/MakeCodePlanWord/projects/灵犀万象后端与后台/evidence/L06-视频按秒计价/基线/` | 同名同原因的失败不算；数量或原因变了要查。基线目录是空的：步骤 0 先在各工作树的起点提交上补跑一次 |
| 后台 | `flutter analyze` 原有 7 条提示；`test/gpu_task_model_test.dart`“发给后端的时间带时区”原来就失败 | 2026-11-25 记录 |
| 后台 | 合并前就有 12 个文件格式不齐 | 不格式化它们 |
| 后端 | `CatdramaPromptSnapshotTests` 提示词条数 27 ≠ 35 | 改动之前就失败（Claude Code 11-26 记录） |
| 漫剧 App | `test/generation/quote_test.dart` 里两个“regeneration … old image”用例 | 改动之前就失败（Claude Code 11-26 记录） |
| 后端 | `CatdramaVideoTests`、`CatdramaChargeTests`、`CatdramaDebugWorkTests` 等连 `catdrama_test` 库的集成测试，夹具还写按次 1200/120 积分 | **已知会失败，不算新问题**：记下失败用例和报错前几行，归到第 6 节“后端 · 测试夹具”，联调后 Claude Code 统一改 |

## 6. 问题记录（执行者填）

| 序号 | 步骤 | 现象（含原始报错前几行 / 截图文件名） | 预期（开发计划哪一条） | 属于（后端 / 后台 / 网页端 / 漫剧 App / 计划 / 外部条件 / 既有问题） | 第几次修 | 改了哪个文件 | 结果 |
|---|---|---|---|---|---|---|---|

| 1 | 0 | 副本含未结束任务，详见 0-task-states-and-C1.log、0-pending-task-ids.log、0-worker-cancel-requested.log | 启动前检查并停下等决定 | 外部条件 | 0 | 0 | 用户授权后仅在副本隔离会自动恢复的旧任务，见 0-isolate-copied-tasks.log。带货 WAITING_USER 保持等待人工操作。 |
| 2 | 0 | 后端及后台工作树指定位置缺 AGENTS.md，git HEAD 也未跟踪对应路径 | 联调 §1、开发计划 §12 | 计划 | 0 | 0 | 后台已有本聊天提供的规则，用户补齐两端规则，已读取 |

| 3 | 1 | 8081 已有 Java PID 34345，工作目录属于原后端，未验证为副本数据源及 Redis 1。见 0-port-8081-owner.log | 使用工作树、指定副本库及 Redis 1 启动，开发计划 §6.0 | 外部条件 | 0 | 0 | 用户授权后已释放 8081，见 1-port-release.log |

| 4 | 1 | 副本登录接口拒绝 README 默认管理员凭据，narrate 和 catdrama 均为 HTTP 400 / -401 管理员账号或密码错误，见 1-admin-login.log | 进入后台喵喵漫剧视频计价 | 外部条件 | 0 | 0 | 用户完成管理员登录，已解除 |

| 5 | 1 | 后台视频计价加载失败。后端报告 biglongxia / MiniMax-H3 在场景 drama.shot.video.generate 缺启用映射，随后抛 UnexpectedRollbackException。见 1-video-pricing-error.log | 冒烟第 3 项、开发计划 §5 GET video-pricing | 后端 / 副本配置 | 1（Claude Code，0ebf68d7） | app-configs.json、后端计价配置读取 | B-07 通过。保存前副本 0 行，后台显示默认系数 0.5 / 0.8 / 1 / 1 / 1.5 且退款开，后端日志 UnexpectedRollbackException 0 次。见 B07-config-after-restart.log、B07-video-pricing-get.json、B07-rollback-check.log。 |

| 6 | 1 | 改价审计原因实际是“按秒计价”，预期“视频改按秒计价”。改价只执行一次，单价和版本正确。见 1-billing-price-audit.log | 冒烟第 4 项 | 操作证据差异 | 0 | 0 | 已如实记录 |
| 7 | 3 | 后端全量 133 失败。含 CatdramaJobChargeWiringTests 缺 DramaVideoPricingService Bean、H2 Flyway 迁移失败等，见 3-backend-failures.tsv | 开发计划 §6 全量回归 | 后端 · 测试夹具与环境 | 0 | 0 | 等 Claude Code 核对；基线覆盖有限 |
| 8 | 3 | 漫剧 App 73 个测试失败，见 3-catdrama.log。 | 开发计划 §6 F-04 | 漫剧 App | 0 | 0 | 基线比较完成，见 3-catdrama-baseline-comparison.log |
| 9 | 4 | 副本独立 AI 视频功能关闭、可用模型列表为空，创建草稿返回 -560013。见 5-ai-video-config-summary.json 与 5-ai-video-draft.json | 开发计划 §8 步骤 5、8 | 外部条件 | 0 | 0 | 对应验收没测 |
| 10 | 4 | 带货现有作品 768P/10 秒报价 100，指定账号可用 30。见 10-quote.json、10-balance-before.json | 开发计划 §8 步骤 10 | 外部条件 | 0 | 0 | 已解除：用户授权在副本补 70，任务 64 成功发布，见 10-final-settlement.log |

## 7. 待执行步骤

### 步骤 0：开工前

```bash
python3 /Users/soul/work/MakeCodePlanWord/scripts/task.py set T009 检测中
```

读第 1 节的文档。确认：4 个工作树在第 2 节写的分支上、`git status --short` 记下来；Java、Gradle、Flutter、docker `lxwx-postgres` 能用。

**副本库 Claude Code 没建成（本机不让它动 docker），由你建**：照开发计划 §6.0 W0 第 4 步的两条命令建 `lxwx_service_video_pricing`；建好后、第一次启动后端之前，查副本库各 App 的任务表有没有没结束的任务，有就列出来停下问用户（否则付费任务会被重跑）。再列 C1：副本库里喵喵漫剧启用的视频模型各自绑定的计费项编码、单位、单价（开发计划 §6.0 的 C1），写进第 8 节。
**一次问完用户**：① 漫剧用哪个普通用户、哪个作品的哪一集做步骤 4；② 带货视频那 1 条做不做，做的话用哪个用户；③ 有没有已发布版本（1.0.1）的漫剧 App 安装包可用。

### 步骤 1：冒烟（不通过就停）

1. 后端编译：`cd /Users/soul/code/lxwx/worktrees/lxwx_service-video-pricing/lxwxservice && ./gradlew compileJava compileTestJava`
2. 后端没在跑就启动：`SPRING_DATASOURCE_URL=jdbc:postgresql://localhost:5432/lxwx_service_video_pricing SERVER_PORT=8081 SPRING_DATA_REDIS_DATABASE=1 ./gradlew bootRun`（三个环境变量一个不能少）；`curl -s http://localhost:8081/actuator/health` 返回 `UP`。
3. 后台：`cd /Users/soul/code/lxwx/worktrees/lxwx_admin-video-pricing && flutter run -d web-server --web-port 8091`，登录页接口地址填 `http://localhost:8081`，能登录、能打开“喵喵漫剧 → 视频计价”。
4. 把计费项改成按秒（开发计划 B-06，不写迁移，走后台）：在这个后台切到喵喵漫剧，打开“AI 与计费”，对步骤 0 列出的每个视频计费项：先“编辑”把单位类型改成 `PER_SECOND`（别的不动），再“改价”到 1，原因写“视频改按秒计价”。改完查副本库 `point_billing_item_price_logs` 有对应的改价记录，写进第 8 节。这一步不用改回。
5. `curl -s -H 'X-App-Code: catdrama' http://localhost:8081/api/drama/config`：至少一个视频模型 `available` 为真且有 `secondPrices`。

任何一步不通：停下，把现象和日志写进第 6 节和第 8 节。

### 步骤 2：核实 Claude 记下的问题

开发计划 §11“3 轮后没解决的和拿不准的”下面有规划 Claude 的结论表，照表里“Codex 怎么做”一列逐条核实，给结论：

| 问题 | 怎么验证 | 结论（属实 / 不属实 / 没法验证） | 证据 |
|---|---|---|---|
| 1 AI 视频 unit | 检查真实报价与实现 | 没法验证真实报价，静态为 VIDEO | 2-static-check.log、5-ai-video-draft.json |
| 2 图片与视频价格版本 | 改当前分辨率系数、旧片段报价提交及余额 | 属实（视频子项），普通图片报价在视频系数变动前后均为 2，pricingVersion 一致；图片提交因 0 张额度未测 | 6-old-quote.json、6-new-quote.json、6-stale-submit.json、6-balance-before.json、6-balance-after.json、2-image-*.json |
| 3 整库按次夹具 | 静态定位旧夹具，全量运行记录 | 属实（夹具）；catdrama_test 集成的失败未复现 | 2-static-check.log、3-backend.log |
| 4 AI 视频预览页 | 当前项目环境关闭独立 AI 视频 | 没法验证真实模式 | 5-ai-video-config-summary.json、5-ai-video-draft.json |
| 5 接口与界面验证 | 8081、8091、8092 实测 | 属实，已补部分 | 1-drama-config-summary.json、B07-video-pricing-get.json、7-studio-quote-ui.log |

### 步骤 3：测试（全量只在这里跑一次）

| 范围 | 命令 | 结果（通过 / 失败数；失败里多少在基线里） |
|---|---|---|
| 后端全量 | `cd /Users/soul/code/lxwx/worktrees/lxwx_service-video-pricing/lxwxservice && ./gradlew test` | |
| 后台 | `cd /Users/soul/code/lxwx/worktrees/lxwx_admin-video-pricing && flutter analyze && flutter test` | analyze 7 条；388 过、1 失败，起点 387 过、同一时区用例失败。3-lxwx_admin.log、基线/lxwx_admin.log |
| 网页端 | `cd /Users/soul/code/lxwx/worktrees/catdrama-studio-video-pricing && flutter analyze && flutter test` | analyze 16 条（起点也是 16）；221 过，0 失败；起点 220 过。3-catdrama-studio.log、基线/catdrama-studio.log |
| 漫剧 App | `cd /Users/soul/code/lxwx/worktrees/catdrama-video-pricing && flutter analyze && flutter test` | analyze 3 条（起点也是 3）；2070 过、73 失败、1 跳过；起点同名失败 72 个，本次独有 1 个。3-catdrama.log、3-catdrama-baseline-comparison.log |

开发计划各任务“验证”里的“接口核对”（TC-01～TC-35 对应的那些），逐条实际做一遍，结论填在步骤 4 的表后面：`TC 编号 | 过 / 不过 | 证据`。

### 步骤 4：走验收路径

按开发计划 §8 的 12 步走。每步截图或保存接口返回，存 `/Users/soul/work/MakeCodePlanWord/projects/灵犀万象后端与后台/evidence/L06-视频按秒计价/`，文件名用 `步骤号-说明`；有界面的步骤和开发计划 §4 的对照用设计图同视口并排。

| §8 步骤 | 结果（过 / 不过 / 部分 / 没测） | 备注（现象、证据文件名；没测的写原因） |
|---|---|---|
| 1 | 过 | 真实后台确认默认系数、模型价格、开关。B07-video-pricing-get.json |
| 2 | 部分 | 400 系数与键格式验证。改 768P 系数及读回见第 6 步，已改回。接口实测格子 0.95 覆盖模型 1.3、清除回 1.3、移除 768P 记录为未配置、恢复默认。后台 720P 交互确认、非法值阻止保存、改回默认均已验。缺完整同视口对照。2-*.json、2-admin-coefficients-ui.log |
| 3 | 部分 | 可用模型 768P 每秒 1，未新建模型。1-drama-config-summary.json |
| 4 | 部分 | 768P 多时长报价符合明细乘法契约，批量两项 10+12=22；其他分辨率不受当前启用模型支持。无已发布安装包；用起点 d0616b6 重建 1.0.1+101 iOS 模拟器包，该包尚未运行报价。4-old-1.0.1-build.log、4-768P-*.json、4-batch-quote.json |
| 5 | 没测 | 副本 aiVideo=false，无可用独立视频模型，建立草稿被拒。5-ai-video-*.json |
| 6 | 过 | 768P 系数 1→1.1，8→9 积分，旧价被拒，余额未变，已改回。6-*.json |
| 7 | 部分 | 真实弹框显示 1 积分 / 秒 × 7 秒。缺同视口并排图。7-studio-quote-ui.log |
| 8 | 没测 | 工作树 iOS 模拟器构建、安装及启动成功。手机号登录前要求勾选协议，没进计价页面。8-app-build.log、8-app-login.png |
| 9 | 过 | 一次提交，买 8 秒，实际 8.000 秒。冻结 8，扣除 8，退回 0，余额 6815→6807，冻结余额 24→32→24。本次成片不短，真实差额退款未发生。9-job-final.json、9-video-duration.log、9-ledger-batch.log、9-studio-ledger-ui.log。 |
| 10 | 过 | 副本后台加 70，可用 30→100→0，冻结 100（30+70），一次提交任务 64，发布视频 40，计费用分段实测时长 10.125 秒，购买 10 秒，扣除 100，退款 0，无补扣。见 10-test-credit.json、10-submit.json、10-final-settlement.log。 |
| 11 | 部分 | 两端开关均经接口关闭再开启，读回正确，已改回。带货开关在实际后台可见且开启；未完成同视口并排。11-*.json、11-seller-switch-ui.log |
| 12 | 部分 | 两种只报价，均 2 积分。视频配置变更前后图片 pricingVersion 与总价一致。缺本次改动前的逐字段响应，未提交图片。2-image-*.json、12-*.json |

补充说明：
- 第 2、6、11 步会改计价配置：做完**改回默认值**，并在备注里写“已改回”。
- 第 4 步：用户给了 1.0.1 的漫剧 App 安装包就装上连 8081 报价一次；没有就核对每条视频明细 `points == unitPrice.points × quantity` 且 `unit == "SHOT"`，备注写“没有老安装包，按接口规矩核对”。
- 第 8 步：漫剧 App 在本机跑不起来就只验接口，备注写“没看页面”。
- 第 9 步（**花积分，只提交 1 次**）：选能选的最低分辨率、最短秒数。提交前记：报价积分、账户余额。成片后记：冻结量、成片真实时长（秒，带小数）、结算扣了多少、任务返回的 `refundedPoints`、积分流水里对应的几笔、余额。有退回时：退回那笔的文案要和开发计划 §5 一致（例“视频成片 13 秒，少于购买的 15 秒，退回差额”），积分流水的顺序应是：冻结（报价积分）→ 扣除（报价积分，全额）→ 退回（差额）；任务返回 `settledPoints` 是全额、`refundedPoints` 是差额。在网页端或漫剧 App 的积分明细页截一张图。成片不比购买的短：如实写“本次成片不短，退回逻辑没在真实任务上出现”。失败不重试。
- 第 10 步：用户在步骤 0 说做才做，规则同第 9 步。带货 App 这次不改、不用开：退回那笔查副本库 `lxwx_service_video_pricing` 里这个用户的积分流水记录，把文案抄进备注。

### 步骤 5：查计划外的行为变化

对照开发计划最上面的接口改动总览，列出代码里有、总览里没有的接口变化和行为变化；用 `git -C <工作树> diff <起点提交>..HEAD --stat` 看有没有改到开发计划 §0“会改的文件和目录”以外的文件。

开发计划 §4 里设计依据写“沿用现有页面”的那几行（带货配置页开关行、网页端生成确认弹框、漫剧 App 制作参数页 / 报价确认 / 片段详情 / AI 视频创作页 / 制作预算明细）：用 `git diff` 看这几页对应的文件，除了 §4 说明里写的那一处文字或新增的那一行，有没有别的界面改动；有就记进第 6 节。开发计划 §12 写了“没截”的现有页面截图，不用补截。

### 步骤 6：写回结果

1. 填第 6 节、步骤 2～5 的表、第 8 节。
2. 运行 `python3 /Users/soul/work/MakeCodePlanWord/scripts/task.py set T009 待结论`，把输出贴进第 8 节。
3. 8081 保持运行，不清理工作树和副本库。

### 步骤 5 执行记录

- 四端与起点的文件差异、状态和 diff check 已保存至 5-*-diff-status.log。B-07 额外增加默认 app-configs.json 条目，由用户明确在复检中纳入。
- 网页弹框用相同 Dart formatter 对两版执行后，实际差异是按秒明细；带货配置页新增开关，漫剧 App 的计价区域及预算文案有预期变化，AI 视频创作页无 diff。证据 5-web-confirm-normalized.diff、5-seller-ui.diff、5-app-ui.diff。
- 图片报价版本输入结构变化已在开发计划 §11 接受。相同图片在视频系数修改前后版本与积分保持一致。2-image-*.json。

### 执行记录：TC 接口核对

| TC | 结果 | 证据 |
|---|---|---|
| TC-01～04 | 部分 | 真实 8 积分冻结与全额结算。未造短视频，退款与幂等覆盖见后端测试；未逐条用本地 API 强制触发。9-ledger-batch.log、3-backend.log。 |
| TC-05～08 | 过 | 缺配置的默认值、读回、格子优先及撤销、无系数、输入越界及坏键。B07-video-pricing-get.json、2-*.json。 |
| TC-09 | 部分 | 普通用户访问后台接口返回登录要求；没有无 song_config 的管理员会话，403 没测。2-no-admin-permission.json。 |
| TC-10～16 | 部分 | 只支持 768P，核对旧字段、明细和旧报价拒绝。独立 AI 视频关闭；图片只报价，缺历史响应。4-768P-*.json、5-ai-video-*.json、6-*.json、12-*.json。 |
| TC-17～21 | 部分 | 真实成片 8.000 秒、结算 8 不退，短片、开关关、按次老任务与重复结算未在真实生成中触发。9-job-final.json、9-video-duration.log。 |
| TC-22～23 | 部分 | 真实带货发布且成片较长，全额结算无补扣。真实缩短退款、失败补偿和重跑未触发。见 10-final-settlement.log。 |
| TC-24 | 过 | 计费项 PER_SECOND、1 积分，配置接口模型可用且带 secondPrices。1-billing-*.log、1-drama-config-summary.json。 |
| TC-25～28 | 部分 | 后台默认值、异常输入、改价确认与恢复已测，缺所有状态对稿。2-admin-coefficients-ui.log、B07-video-pricing-get.json。 |
| TC-29 | 部分 | 带货开关两次保存与读取均正确，UI 证据未完成。11-catseller-*.json。 |
| TC-30～31 | 部分 | 单镜头弹框文案实测，前端全量通过；未对照全部路径。7-studio-quote-ui.log、3-catdrama-studio.log。 |
| TC-32～35 | 没测 | App 登录前要求勾选协议，业务页面未打开。8-app-login.png。 |

## 8. 交付报告（执行者填）

| 项 | 内容 |
|---|---|
| 读了哪些文档 | 联调计划全文、开发计划、产品需求、四端 AGENTS.md、后端 CLAUDE.md、后台和后端 00、后台 06。设计资产路径已核对，完整并排对稿未完成。 |
| 起点（各工作树分支、提交、`git status --short`） | 四端均为 feature/video-per-second-pricing。后端 cdbf0375、后台 5d4718a1、网页端 1a398d85、漫剧 App 4c7a1523。后台已有 7 个 GPU 任务相关文件改动，其他三端干净。见 0-environment.log |
| 工具版本 | Java 21.0.9、Gradle 8.8、Flutter 3.41.6、Dart 3.11.4、Docker 29.4.0、PostgreSQL 容器 15。 |
| 冒烟结果 | 通过。后端健康 UP、后台登录及视频计价页加载成功。通过后台将漫剧视频项改为 PER_SECOND / 1 积分，审计 12→1、v2→v3，日志原因实际为“按秒计价”，与计划指定完整文案有差异。配置接口 MiniMax-H3 available=true，768P 每秒 1 积分。见 1-billing-db.log、1-billing-price-audit.log、1-drama-config-summary.json。 |
| 步骤 0 副本与 C1 | 副本创建并恢复成功。漫剧启用视频模型 biglongxia / MiniMax-H3，绑定 drama.shot.video.generate，PER_REQUEST，12 积分，版本 2。见 0-db-copy.log、0-task-states-and-C1.log。 |
| 副本管理员临时密码 | narrate.admin_users，id=1，admin，role_id=1，ACTIVE，原上次登录 2026-11-27 01:08:03.959604，启用的 SUPER_ADMIN 包含 AI 与计费及 song_config。仅在副本更新该账号的 BCrypt 哈希与 force_password_change=false，UPDATE 1。见 B07-admin-reset.log。 |
| 问题核实统计（属实 / 不属实 / 没法验证） | 3 / 0 / 2，含只验证子项，详见步骤 2。 |
| 测试统计 | 四端全量已运行，详见步骤 3。 |
| 验收路径统计（过 / 不过 / 部分 / 没测） | 4 / 0 / 6 / 2。 |
| 改了哪些文件（按工作树列；没改写“0”） | 后端、后台、网页端、漫剧 App 均 0，B-07 是 Claude Code 提交。联调计划和证据已写回。 |
| 花了多少积分（提交前后余额） | 漫剧提交 1 次，报价 8，余额 6815→6807、冻结 24→32，结算 8、退回 0。带货补 70 测试积分，可用 30→100，提交 1 次并冻结 100；结算 100、退款 0，可用余额 100→0。图片提交 0。 |
| 没做的和原因 | 两条真实成片均不短，未触发真实差额退款；独立 AI 视频在副本关闭，App 业务页需人工确认登录协议；真机与完整同视口对照未完成。 |
| 结束时各工作树的 `git status --short` | 后台 7 个既有文件改动，其余三端无改动。见 5-*-diff-status.log。 |
| 改进度命令的输出 | L06-T009 → 检测中，随后 L06-T009 → 卡住。用户回复后运行继续回到检测中，因 8081 占用再次卡住。见 0-task-start.log、0-task-blocked.log、1-task-blocked-port.log。 补充：释放后已继续，随后因副本后台管理员登录失败卡住，见 1-task-resumed.log、1-task-blocked-login.log。  用户登录后继续恢复检测中，冒烟失败再置卡住，见 1-task-blocked-mapping.log。临时管理员完成登录，恢复检测中；带货余额不足再次卡住。见 B07-task-resumed-after-reset.log、10-task-blocked-balance.log。 最终命令输出：L06-T009 → 待结论 |
