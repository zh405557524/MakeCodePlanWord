# 喵喵写歌 接口（App 端）

> 线上 v1.4.0 的 App 端接口，**按业务概念分组**（概念见 [业务概念](../当前产品文档/业务概念.md)，模块见 [architecture](architecture.md)）。只写现状，接口一律不改名。
> 来源：后端自动生成的 `docs/module-interfaces/catsinger.md`（2026-12-05）、请求 / 返回结构的代码，以及 App `lib/apis/` 的调用情况。
> 后台接口（`/api/admin/song/...`）见后端 `docs/module-interfaces/admin.md`，功能见 [09-Web后台](../当前产品文档/09-Web后台.md)。账号、会员、积分、订单、邀请等多个 App 共用的接口不在这里。

## 0. 通用约定

- **请求头**：所有接口都要带 `X-App-Code: catsinger`。除了标“匿名”的接口，其余都要登录。
- **返回格式**：统一包在 `ApiResponse { code, message, data, traceId }` 里，下面只写 `data` 的内容。
- **创建类接口**（会扣积分的那些）都要带三个字段：
  - `idempotencyKey`：防止重复提交；
  - `modelOptionId`：用户选的模型；
  - `pricingVersion`：用户看到的那版报价。服务端提交时重新校验报价，对不上就拒绝。
- **状态列**的写法：
  - “在用”：App 线上在调；
  - “App 不调”：后端有接口，App 没有调用；
  - “无入口”：App 有调用代码，但页面进不去；
  - “本地测试”：只在本地测试环境有。

## 1. 写歌

| 方法 | 路径 | 做什么 | 状态 |
|---|---|---|---|
| POST | `/api/song-generations` | 创建写歌任务（`mode` = `simple` / `custom` / `scenario`） | 在用；`scenario` 无入口 |
| GET | `/api/song-generations/{id}` | 查询任务进度（写歌、改编共用） | 在用 |
| POST | `/api/song-lyrics/assist` | AI 帮写 / 优化歌词，不建任务 | 在用 |

### 1.1 `CreateSongGenerationRequest`：写歌和改编共用的请求

这是现状里最乱的一个结构：写歌和改编的字段全在里面。下表标出每个字段属于哪个概念、哪个业务会用。

| 字段 | 概念 | 写歌 | 改编 | 说明 |
|---|---|---|---|---|
| `mode` | — | `simple` / `custom` / `scenario` | `cover`（走 `/api/song-covers` 时由服务端强制设置） | |
| `modelOptionId`、`pricingVersion`、`idempotencyKey`、`contractVersion` | 通用 | ✓ | ✓ | `provider`、`model` 只为兼容旧客户端保留 |
| `prompt` | 灵感 / 描述 | ✓ | ✓ | 结构化：`text`、`musicStyle`、`musicScene`、`songTarget` |
| `lyrics` | 歌词 | ✓ | ✓（换歌词） | |
| `lyricsOptimizer` | 歌词 | ✓ | | 改编强制关闭 |
| `title`、`titleExplicit` | 歌名 | ✓ | ✓ | |
| `styleTags` | 曲风 | ✓ | ✓（换曲风） | |
| `instrumental` | 纯音乐 | ✓ | | 改编强制关闭 |
| `language`、`durationMinutes` | 高级设置 | ✓ | `language` ✓ | |
| `vocalGender` | 人声 | ✓ | ✓ | 和 `voiceProfileId`、`coverVoiceCode` 最多选一个 |
| `voiceProfileId` | **音色** | ✓ | ✓ | 只接受有 VOX 能力的音色 |
| `coverVoiceCode` | **风格预设** | | ✓ | 和 `voiceProfileId` 不能同时给 |
| `referenceAudioAssetId`、`referenceAudioUrl`、`referenceAudioDurationMs`、`referenceAudioFilename` | **取样** | ✓（自定义） | 忽略 | 改编时任务表的 `reference_audio_asset_id` 改存原歌素材（见 [data-model](data-model.md) 第 2 节） |
| `sourceWorkId`、`sourceAudioAssetId`、`sourceAudioUrl`、`sourceAudioDurationMs`、`sourceAudioFilename` | **原歌** | | ✓ 必填其一 | |
| `copyrightConfirmed` | 原歌版权确认 | | ✓ | |
| `preserveOriginalLyrics`、`preserveOriginalAccompaniment`、`pitchShift`、`emotionIntensity`、`reverb` | 旧三步改编页的设置 | | ✓ | |
| `creativity`、`audioWeight`、`styleWeight` | 模型参数 | | ✓ | 只有模型声明支持时才生效 |
| `sceneCode`、`sceneAnswers` | 情景写歌 | `scenario` | | 无入口 |
| `imageAssetId` | 图片 | ✓ | | |
| `coverAssetId` | **作品封面图** | ✓ | ✓ | 为空时自动生成封面图 |

### 1.2 返回 `SongGenerationTaskResponse`（写歌、改编共用）

- `id`、`status`、`progressPercent`、`stageText`、`estimatedRemainingSeconds`：进度显示。
- `creationMode`、`workflowCode`、`currentStep`、`songType`：属于哪种业务、走到哪一步。
- `workId`：成功后的作品 ID。
- `pricePoints`：本次积分。
- `failureReason`：失败原因。
- 改编多返回原歌（`sourceWorkId`、`sourceAudio*`）和风格预设（`coverVoiceCode`、`coverVoiceName`）。

## 2. 改编

| 方法 | 路径 | 做什么 | 状态 |
|---|---|---|---|
| POST | `/api/song-covers` | 创建改编任务。服务端把 `mode` 改成 `cover`，再转给写歌的同一个服务 | 在用 |
| GET | `/api/song-covers/{id}` | 查询改编任务，等同于 `GET /api/song-generations/{id}` | 在用 |
| POST | `/api/song-generations`（`mode=cover`） | 同上，另一个入口 | App 不调 |
| GET | `/api/song-cover/voices` | 风格预设列表（代码里叫“翻唱音色”） | 在用（旧三步改编页） |
| POST | `/api/song-cover-lyric-recognition-tasks` | 识别原歌歌词，用来换歌词；作品和本地素材二选一 | 在用 |
| GET | `/api/song-cover-lyric-recognition-tasks/latest`、`/{taskId}` | 恢复 / 查询原歌歌词识别 | 在用 |

请求字段见 1.1 的“改编”列。

## 3. 翻唱

| 方法 | 路径 | 做什么 | 状态 |
|---|---|---|---|
| POST | `/api/song-voice-covers` | 创建翻唱任务 | 在用 |
| GET | `/api/song-voice-covers/{id}` | 查询翻唱任务 | 在用 |
| GET | `/api/song-voice-covers/active` | 恢复未结束的翻唱任务 | 在用 |
| GET | `/api/song-config/voice-cover` | 翻唱页规则（时长、格式等） | 在用 |
| GET | `/api/song-config/models?sceneCode=…` | 带 `sceneCode` 时返回翻唱 / 音色提取的模型和报价（不带时是写歌模型，见第 8 节） | 在用 |

**请求 `CreateSongVoiceCoverRequest`**：

| 字段 | 概念 | 说明 |
|---|---|---|
| `sourceWorkId` / `sourceAudioAssetId` / `sourceAudioResource` | 原歌 | 三选一：作品库、上传的素材、查重命中的资源 |
| `voiceProfileId`（或 `voiceModelVersionId`） | 音色 | 必须有 SoVITS 能力 |
| `coverSettings`：`transpose`（-12～12）、`vocalGain`、`accompanimentGain`（0～2） | 翻唱设置 | 升降调、人声 / 伴奏音量 |
| `songRightsConfirmed`、`voiceConsentConfirmed` | 确认 | 歌曲权利、声音授权，都必填 |
| `modelOptionId`、`pricingVersion`、`idempotencyKey`、`contractVersion` | 通用 | |

**返回 `SongVoiceCoverTaskResponse`**：
- 状态与进度：`id`、`status`、`stage`、`progressPercent`、`estimatedRemainingSeconds`；
- 时间：`queuedAt`（排队）、`providerAcceptedAt`（厂商接单）、`deadlineAt`（截止）；
- 积分：`pricePoints`；
- 用到的原歌和音色版本：`sourceWorkId`、`sourceAudioAssetId`、`voiceProfileVersionId`、`voiceModelVersionId`；
- 结果：`workId`、`failureReason`。

## 4. 音色提取

两种手段共用一组接口（见 [architecture](architecture.md) 第 3.4 节）。

| 方法 | 路径 | 做什么 | 手段 | 状态 |
|---|---|---|---|---|
| POST | `/api/song-voice-training-tasks` | 一步提交提取任务，冻结积分 | 声音克隆训练 | 在用 |
| POST | `/api/song-voice-training-tasks/prepare` | 准备：校验资料和样本，不冻结积分 | 创建音色 | 无入口 |
| POST | `/api/song-voice-training-tasks/{id}/read-phrase` | 拿 / 刷新厂商给的朗读短句 | 创建音色 | 无入口 |
| GET | `/api/song-voice-training-tasks/{id}/creation-quote` | 看报价，只读 | 创建音色 | 无入口 |
| POST | `/api/song-voice-training-tasks/{id}/read` | 提交朗读，冻结积分，正式开始提取 | 创建音色 | 无入口 |
| POST | `/api/song-voice-training-tasks/{id}/discard` | 丢弃还没提交朗读的准备 | 创建音色 | 无入口 |
| POST | `/api/song-voice-training-tasks/{id}/vox-read` | 旧任务的朗读提交 | 创建音色（旧） | 只在旧任务分支调用 |
| GET | `/api/song-voice-training-tasks/creation-models` | 创建音色可用的模型 | 创建音色 | 无入口 |
| GET | `/api/song-voice-training-tasks/{id}` | 查询提取任务 | 两种 | 在用 |
| GET | `/api/song-voice-training-tasks/active` | 恢复未完成的提取任务 | 两种 | 在用 |
| GET | `/api/song-config/voice-models?sceneCode=…` | 按能力返回模型和报价 | 两种 | App 不调（App 用 `/api/song-config/models?sceneCode=…`） |

**请求 `CreateVoiceTrainingRequest`**（`/api/song-voice-training-tasks` 和 `prepare` 共用）：

| 字段 | 说明 |
|---|---|
| `voiceProfileId` | 提取结果放到哪个音色下（先用第 5 节建好音色资料） |
| `materialAssetIds` | 声音素材（先上传，第 7 节） |
| `rightsConfirmed`、`riskConsentConfirmed`、`qualityWarningConfirmed` | 本人权利、风险、质量提示确认 |
| `voxClipStartSeconds`、`voxClipEndSeconds` | 创建音色：截取样本的哪一段 |
| `trainingMode`、`transferModelArtifactsToOss` | 克隆训练的方式、模型文件是否转存到我们的存储 |
| `provider`、`model`、`modelOptionId`、`pricingVersion`、`idempotencyKey`、`contractVersion` | 通用 |

**提交朗读 `SubmitVoiceCreationReadRequest`**：
- 朗读录音：`assetId` 或 `readResource`，二选一；
- `readRevision`：对应哪一版短句；
- `pricingVersion`：报价版本。

**返回 `VoiceTrainingTaskResponse`**：
- 任务：`id`、`sceneCode`（`song.voice.train` 或 `song.voice.create`，即哪种手段）；
- 状态与进度：`status`、`stage`、`progressPercent`；
- 产出：`voiceProfileId`、`modelVersionId`；
- 创建音色用：`readPhrase`（短句）、`readAssetId`、`creationPending`；
- 积分与结果：`pricePoints`、`failureReason`。

## 5. 音色

| 方法 | 路径 | 做什么 | 状态 |
|---|---|---|---|
| GET | `/api/song-voices?sceneCode=&modelOptionId=` | 我的音色 + 已发布的官方音色。带 `sceneCode` 时按能力筛选 | 在用 |
| POST | `/api/song-voices` | 新建本人音色资料（名称、描述、头像） | 在用 |
| GET | `/api/song-voices/{id}` | 音色详情 | 在用 |
| PATCH | `/api/song-voices/{id}` | 修改本人音色，生成新的资料版本 | 在用 |
| DELETE | `/api/song-voices/{id}` | 软删除本人音色 | 在用 |
| GET / POST / DELETE | `/api/song-voices/{id}/materials`、`/{materialId}` | 音色素材的查询、绑定、解绑 | App 不调（素材随提取请求提交） |
| POST | `/api/song-voices/{id}/verification-challenges` | 获取随机短句（本人声音人工验证） | 无入口 |
| GET | `/api/song-voices/{id}/verification-challenges/latest` | 查询最近一次验证 | 无入口 |
| POST | `/api/song-voices/{id}/verification-challenges/{verificationId}/submit` | 提交验证录音 | 无入口 |

**新建请求 `CreateVoiceProfileRequest`**：`displayName`（必填，≤100 字）、`description`、`avatarAssetId`，以及头像、名称的送审任务 ID。

**返回 `VoiceProfileResponse` 的关键字段**：

| 字段 | 含义 |
|---|---|
| `voiceType` | `PERSONAL` 本人 / `OFFICIAL` 官方 |
| `status`、`availability`、`selectable`、`unavailableReason` | 能不能用、为什么不能用 |
| `routeBindings` | 厂家绑定列表，也就是音色的**能力**来源（VOX / SOVITS） |
| `auditionUrl` | 试听 |
| `latestTraining*` | 最近一次提取的状态和进度 |
| `artifactsExpireAt` | SoVITS 模型文件到期时间 |

## 6. 作品

| 方法 | 路径 | 做什么 | 状态 |
|---|---|---|---|
| GET | `/api/song-works?songType=` | 我的作品列表（按类型筛选：歌曲 / 翻唱） | 在用 |
| GET | `/api/song-works/recent` | 最近作品（首页） | 在用 |
| GET | `/api/song-works/{id}` | 作品详情 | 在用 |
| POST | `/api/song-works/disable` | 隐藏（删除）作品 | 在用 |
| POST | `/api/song-works/{id}/regenerate` | 同参数重新生成，返回新任务 | 在用 |
| POST | `/api/song-works/{id}/cover-regeneration-tasks`；GET `.../latest`、`/api/song-works/cover-regeneration-tasks/{taskId}` | 重做作品封面图（异步） | 在用 |
| POST | `/api/song-works/{id}/regenerate-cover` | 重做作品封面图（同步旧接口） | 在用 |
| POST | `/api/song-works/{id}/timeline-regeneration-tasks`；GET `.../latest`、`/api/song-works/timeline-regeneration-tasks/{taskId}` | 重做歌词时间轴（异步） | 在用 |
| POST | `/api/song-works/{id}/regenerate-timeline` | 重做歌词时间轴（同步旧接口） | 在用 |
| POST | `/api/song-works/{id}/regenerate-title` | 重做歌名 | App 不调 |
| POST | `/api/song-works/{id}/lyric-recognition-tasks`；GET `.../latest`、`/api/song-works/lyric-recognition-tasks/{taskId}` | 识别缺词音轨的歌词 | 在用 |
| POST | `/api/song-works/{id}/download-url` | 下载地址 | 在用 |
| POST | `/api/song-works/{id}/favorite` | 收藏 / 取消收藏 | 在用 |
| POST | `/api/song-works/{id}/share` | 生成分享信息 | 在用 |
| GET | `/api/public/song-shares/{token}` | 分享页读取作品（匿名，给分享出去的网页用） | 不是 App 调用 |
| GET / POST | `/api/song-albums`、`/{id}`、`/disable`、`/{id}/songs`、`/{id}/songs/{songId}` | 专辑：列表、新建、详情、隐藏、加歌、移歌 | 在用 |

## 7. 素材上传（`/api/song-assets/...`）

| 方法 | 路径 | 概念 | 状态 |
|---|---|---|---|
| POST | `reference-audios` | 取样 | 在用 |
| POST | `cover-source-audios` | 改编原歌 | 在用 |
| POST | `voice-cover-sources` | 翻唱原歌 | 在用 |
| POST | `voice-materials` | 音色素材 | 在用 |
| POST | `voice-verifications` | 朗读录音（创建音色、人工验证） | 随创建音色无入口 |
| POST | `images` | 图片 | 在用 |
| POST | `resource-bindings` | 查重命中或直传完成后，把资源绑定成素材 | 在用 |
| GET | `{id}` | 查询素材的审核和资源状态 | 在用 |

## 8. 配置、首页与新用户权益

| 方法 | 路径 | 做什么 | 状态 |
|---|---|---|---|
| GET | `/api/song-config/models` | 写歌、改编可用的模型（不带 `sceneCode`） | 在用 |
| GET | `/api/song-config/billing-items` | 计费项（匿名） | 在用 |
| GET | `/api/song-config/generation-options` | 写歌页的动态参数 | 在用 |
| GET | `/api/song-config/inspiration` | 随机一条灵感 | 在用 |
| GET | `/api/song-config/scenarios` | 情景写歌配置 | 无入口 |
| GET | `/api/song-config/home-banners` | 首页海报（匿名） | 在用 |
| GET | `/api/song-config/home-modules`、`home-lists`、`home-lists/{tagCode}/songs`、`home-songs/{idOrCode}`、`examples` | 首页歌曲区（匿名） | 在用 |
| GET | `/api/song-cases`、`/api/song-cases/{id}` | 热门案例 | 在用 |
| GET | `/api/song-config/new-user-gift` | 新人礼弹窗资格 | 在用 |
| POST | `/api/song-config/new-user-gift/claim`、`/dismiss`、`/impressions` | 领取（不发积分）、稍后、曝光 | 在用 |

> 接口清单里海报和新人礼的路径各出现两次，多出来的那份属于 `SongHomeBenefitSkeletonController`，是本地测试用的（第 0 节“本地测试”）。

## 9. App 还在请求的模板遗留接口

登录后，App 的 `CreationConfigService` 会请求 `/api/config/styles` 和 `/api/config/voices`。这两个接口来自视频创作模板，喵喵写歌的页面用不到（见 [architecture](architecture.md) 第 7 节）。这里只记录，不改。
