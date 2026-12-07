# 喵喵写歌 后端架构

> 线上 v1.4.0 后端的现状，**按我们自己的业务概念来组织**。概念定义见 [业务概念](../当前产品文档/业务概念.md)，厂商细节见 [厂商映射](厂商映射.md)。
> 只写现状，不改逻辑。类名、路径照抄代码，旁边注明对应我们的哪个概念。
> 来源：`lxwxservice` 代码，以及后端自动生成的 `docs/module-interfaces/catsinger.md`、`admin.md`（2026-12-05）。前端模块见第 7 节。

## 1. 先看这个：代码里的词 → 我们的概念

| 代码里看到的 | 我们的概念 | 说明 |
|---|---|---|
| `generation`、`SongGeneration*`、`song.generate`、`SCENE_SONG` / `INSPIRATION_SONG` / `ADVANCED_SONG` | 写歌 | 三个模式分别是情景、简易、自定义写歌；自定义写歌可以带取样和音色 |
| `cover`、`COVER_SONG`、`song.cover.generate`、`/api/song-covers`、`MUSIC_COVER`、注释里的“AI 翻唱” | **改编** | 代码和注释里叫“翻唱”的，大多其实是改编 |
| `voicecover`、`VOICE_COVER`、`song.voice.cover.generate`、`/api/song-voice-covers`、注释里的“翻唱声音克隆”“声音克隆－使用” | **翻唱** | |
| `VoiceTraining*`、`song.voice.train`、`song.voice.create`、`/api/song-voice-training-tasks`、注释里的“声音克隆－训练”“Voice 创建” | **音色提取** | 名字叫 Training，实际同时管两种提取手段（第 3.4 节） |
| `VoiceProfile*`、`/api/song-voices`、`voice_type` = `PERSONAL` / `OFFICIAL` | 音色（本人 / 官方） | |
| `VoiceProviderBinding`、`route_type` = `VOX` / `SOVITS` | 音色的能力 | 决定这个音色能用在哪个业务（第 3.5 节） |
| `SongCoverVoice*`、`coverVoiceCode`、`/api/song-cover/voices`、后台“AI 翻唱音色” | 风格预设 | 不是音色 |
| `vocalGender` | 人声（男声 / 女声） | 不是音色 |
| `referenceAudio*` | 取样（写歌里的参考音频） | |
| `sourceWorkId`、`sourceAudio*` | 原歌（改编、翻唱的输入） | |
| `works` 里的 `SongCoverGeneration*`、`SongCoverRegeneration*`、`song.cover.regenerate`、`cover_url` | **作品封面图（海报）** | 跟改编无关 |
| `SongCoverLyrics*`、`song-cover-lyric-recognition-tasks`、`FETCH_COVER_LYRICS` | 改编时读取 / 识别原歌歌词 | 这里的 cover 指改编 |

**一句话**：看到 `cover`，先分清是改编、封面图还是风格预设；看到 `voice`，先分清是翻唱、音色提取还是音色。

## 2. 整体结构

- 仓库 `lxwxservice`（Java / Spring Boot），多个 App 共用，按请求头 `X-App-Code: catsinger` 区分。
- `app/catsinger/`：喵喵写歌自己的代码，模块见下表。
- `admin/song/`：喵喵写歌的后台接口 `/api/admin/song/...`（功能见 [09-Web后台](../当前产品文档/09-Web后台.md)）。
- `core/`：多个 App 共用的能力。喵喵写歌用到积分与会员（`entitlement`）、模型与报价（`ai/aiconfig`）、提示词（`ai/aiprompt`）、资源存储（`resource`）、内容审核（`moderation`），以及用户、订单、支付、商品。
- `thirdparty/aimodel/music/`：音乐厂商对接，见 [厂商映射](厂商映射.md)。

| 模块 | 装的是什么（按概念） | 自己的表 |
|---|---|---|
| `generation` | 写歌和改编的创建入口（**同一个服务**）、AI 帮写歌词、生成任务表 | `catsinger_song_generation_tasks`（写歌、改编、翻唱三种任务都存这张表） |
| `cover` | 改编接口（只是转给 `generation`）+ 风格预设 | `catsinger_song_cover_voices`（风格预设） |
| `voicecover` | **翻唱 + 音色提取 + 音色，三件事都在这里** | 8 张 `catsinger_song_voice_*` |
| `songworkflow` | 写歌、改编、翻唱共用的分步工作流（第 4 节） | 步骤、事件日志、补偿记录，共 3 张 |
| `works` | 作品：列表、详情、专辑、分享、下载、收藏；封面图 / 时间轴 / 歌名重做；歌词识别；作品审核；15 / 30 天保留期 | 作品、音轨、专辑等 8 张 |
| `asset` | 用户上传的素材（取样、原歌、音色素材、朗读录音、图片），以及查重命中后的绑定 | `catsinger_song_assets` |
| `config` | App 读取的配置：模型、创作参数、计费项、首页海报 / 歌曲区 / 示例 / 情景写歌、新人礼、AI 海报标识 | 7 张 |
| `homecase` | 热门案例、运营操作日志 | 2 张 |
| `resource` | 资源访问地址、存储路径规则 | 无 |
| `skeleton` | 本地测试用的假数据，不上线 | 无 |

## 3. 每个概念在后端怎么走

### 3.1 写歌

- **入口**：`POST /api/song-generations` → `SongGenerationController` → `SongGenerationService.createGeneration`。
- **模式**：`mode` = `scenario`（情景）/ `simple`（简易）/ `custom`（自定义），对应 `SCENE_SONG` / `INSPIRATION_SONG` / `ADVANCED_SONG`。
- **工作流**：情景、简易写歌走 `MUSIC_TEXT_TO_SONG_V1`；自定义写歌走 `MUSIC_ADVANCED_SONG_V1`。
- **计费场景码**：`song.generate`。
- **可选输入**：
  - 取样：`referenceAudio*`，先传到 `/api/song-assets/reference-audios`；
  - 演唱者：人声（`vocalGender`）或音色（`voiceProfileId`），只能选一种（参数校验把人声、音色、风格预设算在一起，最多选一种）。音色必须有 VOX 能力，否则报“AI 写歌仅支持 VOX 音色”；
  - 图片：`imageAssetId`。
- **帮写歌词**：`POST /api/song-lyrics/assist`（`SongLyricAssistService`）。
- **现状**：
  - 情景写歌的后端和 App 页面代码都在，但 App 没有入口。
  - 取样和音色同时给时，实现不符合概念（B-01）。

### 3.2 改编

- **入口**：App 用 `POST /api/song-covers` → `SongCoverController` → 把 `mode` 强制改成 `cover` → 调用**同一个** `SongGenerationService.createGeneration`。
  - 直接 `POST /api/song-generations`（`mode=cover`）效果一样，App 不用这个。
  - 查询 `GET /api/song-covers/{id}` 等同于 `GET /api/song-generations/{id}`。
- **模式和工作流**：`COVER_SONG` → `MUSIC_COVER_SONG_V1`。
- **计费场景码**：`song.cover.generate`。
- **必填输入**：
  - 原歌：从作品库选（`sourceWorkId`），或本地上传（`sourceAudioAssetId`，先传到 `/api/song-assets/cover-source-audios`）；
  - 版权确认：`copyrightConfirmed`。
- **可替换项**：
  - 歌词：`lyrics`。原歌歌词由 `song-cover-lyric-recognition-tasks` 识别得到，代码在 `works` 的 `SongLyricRecognitionTaskService`；
  - 曲风：`styleTags`；
  - 演唱者：音色（VOX 能力）、风格预设、人声三者选一。
- **旧三步改编页的设置**：`preserveOriginalLyrics`（保留原歌词）、`preserveOriginalAccompaniment`（保留原伴奏）、`pitchShift`、`emotionIntensity`、`reverb`。
- **模型参数**：`creativity`、`audioWeight`、`styleWeight`。
- **乱的根源**：写歌和改编共用一个请求结构 `CreateSongGenerationRequest`（取样、原歌、音色、风格预设的字段都在里面），也共用一个服务。`SongGenerationService` 里有十几处 `creationMode == COVER_SONG` 的分支。

### 3.3 翻唱

- **入口**：`POST /api/song-voice-covers` → `SongVoiceCoverController` → `SongVoiceCoverService`。这一步负责校验、报价、记录授权。
- **任务**：任务写进**同一张** `catsinger_song_generation_tasks`（模式 `VOICE_COVER`），走工作流 `MUSIC_VOICE_COVER_V1`。
- **厂商对接**：提交、轮询、截止时间在 `VoiceCoverWorkflowService` 和 `voicecover/workflow/step/` 的 4 个步骤里。
- **计费场景码**：`song.voice.cover.generate`。
- **输入**：
  - 原歌：`sourceWorkId`，或 `sourceAudioAssetId`（先传到 `/api/song-assets/voice-cover-sources`）；
  - 音色：**必须有 SoVITS 能力**；
  - 两个确认：歌曲权利确认、声音授权确认，记入 `catsinger_song_voice_consent_records`。
- **其他接口**：
  - `GET /api/song-voice-covers/active`：恢复未结束的任务；
  - `GET /api/song-config/voice-cover`：页面规则；
  - `GET /api/song-config/models`（带 `sceneCode`）：模型列表。这三个接口在 `SongVoiceConfigController`。
- **现状**：厂商只有 SoVITS 一条路。算道已不对外开放 SoVITS，但线上仍可用；迁移见 B-07。

### 3.4 音色提取

对业务来说只有一件事：**提取出一个音色**。后端有两种实现手段，共用一张任务表 `catsinger_song_voice_training_tasks`。两种都由 `VoiceTrainingExecutionScheduler` → `VoiceTrainingExecutionService` 执行，**不走**第 4 节的歌曲工作流。

| | 手段 A：创建 | 手段 B：克隆训练 |
|---|---|---|
| App 上 | 页面标题“创建音色”；入口在写歌、改编的音色库里，**线上关闭** | 翻唱页“定制新音色”进入，页面标题“声音克隆训练”；**线上在用** |
| 计费场景码 | `song.voice.create` | `song.voice.train` |
| 厂商模型 | `chirp-crow` / `chirp-fenix`（Suno voice） | `sovits_train` |
| 接口顺序 | `prepare` → `read-phrase`（拿短句）→ `creation-quote`（看报价）→ `read`（提交朗读）；中途可 `discard` 丢弃 | `POST /api/song-voice-training-tasks` 一步提交 |
| 用户提供 | 声音样本，再按厂家给的短句朗读一段 | 声音素材 |
| 什么时候冻结积分 | 最后提交朗读时（任务标 `deferred_charge`） | 提交时 |
| 产出 | VOX 绑定（厂家的 `persona_id`） | SoVITS 绑定（模型文件 + 配置文件） |
| **产出的音色能做什么** | **写歌、改编**（翻唱接口目前拒绝这种音色，报“Voice 音色不能用于声音克隆使用任务”；厂商其实支持，见 B-07） | **翻唱** |

- **两种手段共用的部分**：
  - 素材上传：`/api/song-assets/voice-materials`；朗读录音：`/api/song-assets/voice-verifications`；
  - 授权记录：`VoiceConsentService`；
  - 恢复未完成的任务：`GET .../active`；
  - 任务状态：`QUEUED` → `REVIEWING_MATERIAL` → `SUBMITTING` →（手段 A 多一步 `AWAITING_READ`）→ `TRAINING` → `SAVING_MODEL` → `REVIEWING_AUDITION` → `AVAILABLE`；失败为 `REJECTED` / `FAILED`。
- **结果存哪**：提取完成后写入音色的「模型版本」和「厂家绑定」（第 3.5 节）。
- **清理**：每天清理过期的提取素材（`VoiceMaterialCleanup*`）；SoVITS 模型文件有 15 天保留期（`VoiceModelArtifact*`、`VoiceArtifactRetentionService`）。
- **历史遗留**：
  - `vox-read`：旧任务提交朗读的接口，App 只在旧任务分支调用。
  - 随机短句人工验证（`/api/song-voices/{id}/verification-challenges`、`SongVoiceVerificationService`、表 `catsinger_song_voice_verifications`）：前后端代码都在，App 没有入口。

> 两种手段产出的音色能力不同，这符合“能力不是类型，由系统推断”：用户和业务只需要知道“提取出了一个音色”，这个音色能用在哪，后端看它的厂家绑定自动判断。

### 3.5 音色

- **入口**：`/api/song-voices`（列表、详情、新建、修改、软删除、素材）→ `SongVoiceController` → `SongVoiceProfileService`。
- **数据结构**：

```
音色 catsinger_song_voice_profiles（本人 PERSONAL / 官方 OFFICIAL，发布状态）
 ├─ 资料版本 voice_profile_versions（名称、头像、审核状态；每次修改生成新版本）
 ├─ 素材 voice_materials（提取用的音频片段，有过期时间）
 └─ 模型版本 voice_model_versions（一次提取的结果，含试听）
      └─ 厂家绑定 voice_provider_bindings（route_type：VOX 存 persona_id；SOVITS 存模型和配置文件。有状态和过期时间）
```

- **能力**：后端看厂家绑定推断。有 VOX 绑定 → 能用于写歌、改编；有 SoVITS 绑定 → 能用于翻唱。没有对应的绑定，就不能用于那个业务。
- **官方音色**：同一套表，后台导入、发布、停用（`/api/admin/song/voice-profiles`）。
- **删除**：软删除；删除后触发 SoVITS 模型文件清理；历史作品保留。

### 3.6 风格预设

- **存储和接口**：表 `catsinger_song_cover_voices`；App 读取 `GET /api/song-cover/voices`；后台在 `/api/admin/song/cover-voices` 管理。
- **本质**：带一段 `prompt_template`（提示词模板），改编时拼进请求。它不是音色。
- **使用范围**：只有旧三步改编页用到（B-09）。

### 3.7 作品

| 功能 | 接口（`/api/` 下） | 主要类 |
|---|---|---|
| 列表、最近、详情、隐藏 | `song-works`、`song-works/recent`、`song-works/{id}`、`song-works/disable` | `SongWorkService` |
| 重新生成（同参数再来一次） | `song-works/{id}/regenerate` | 新建一个生成任务；生成期间原作品的状态由 `generation` 的 `SongRegenerationWorkStateService` 管 |
| 封面图重做 | `song-works/{id}/cover-regeneration-tasks`（场景码 `song.cover.regenerate`） | `SongCoverRegenerationTaskService` + 调度器 |
| 歌词时间轴重做 | `song-works/{id}/timeline-regeneration-tasks`（场景码 `song.timeline.regenerate`） | `SongTimelineRegenerationTaskService` + 调度器 |
| 歌名重做 | `song-works/{id}/regenerate-title`（场景码 `song.title.regenerate`） | App 未调用 |
| 缺词音轨识别 | `song-works/{id}/lyric-recognition-tasks` | `SongLyricRecognitionTaskService` + 调度器 |
| 下载、收藏、分享 | `download-url`、`favorite`、`share`；公开页 `public/song-shares/{token}` | `SongWorkService` |
| 专辑 | `song-albums...` | `SongAlbumService` |
| 审核、保留期 | 无对外接口 | `SongWorkModerationService`、`SongWorkLifecycleService`（15 / 30 天） |

- 一个作品可以有多条音轨（`catsinger_song_work_tracks`），每条音轨有自己的歌词、时间轴和审核状态。

### 3.8 首页运营和新用户权益

| 功能 | App 接口（`/api/` 下） | 模块 |
|---|---|---|
| 首页海报 | `song-config/home-banners` | `config`（`SongHomeBannerService`） |
| 首页歌曲区 | `song-config/home-lists`、`home-lists/{tagCode}/songs`、`home-modules`、`home-songs/{idOrCode}`、`examples` | `config`（`SongHomeModuleService`） |
| 热门案例 | `song-cases`、`song-cases/{id}` | `homecase` |
| 新人礼弹窗 | `song-config/new-user-gift`（查询 / 领取 / 稍后 / 曝光） | `config`（`SongNewUserGiftService`，领取不发积分） |
| 注册赠积分 | 建号时发放，没有单独的 App 接口 | 共用的用户 / 积分模块；后台配置在 `admin/song/new-user-points` |
| 灵感速递、情景写歌、创作参数 | `song-config/inspiration`、`scenarios`、`generation-options` | `config` |

> `SongHomeBenefitSkeletonController` 声明了和正式接口相同的路径（海报、新人礼），只在本地测试环境使用。读接口清单时看到重复路径属于正常现象。

### 3.9 素材、资源和审核

- **上传接口按用途分开**（`/api/song-assets/...`）：

| 接口 | 用途 |
|---|---|
| `reference-audios` | 取样 |
| `cover-source-audios` | 改编原歌 |
| `voice-cover-sources` | 翻唱原歌 |
| `voice-materials` | 音色素材 |
| `voice-verifications` | 朗读录音 |
| `images` | 图片 |

- **查重**：命中查重或直传完成后，用 `resource-bindings` 把资源绑定成素材。
- **存储和审核**：都用共用的 `core/resource` 和 `core/moderation`。
- **生成过程中的审核步骤**（第 4 节）：
  - 创建前的文字和图片：`PRE_CREATE_CONTENT_REVIEW`；
  - 输入音频（取样 / 原歌）：`SUBMIT_SOURCE_MEDIA_REVIEW` / `WAIT_SOURCE_MEDIA_REVIEW`；
  - 成品音频：`SUBMIT_OUTPUT_MEDIA_REVIEW`；
  - 作品整体：`CONTENT_REVIEW`；
  - 翻唱多一步等待最终审核：`WAIT_VOICE_COVER_FINAL_REVIEW`。

### 3.10 模型、报价、积分、会员（共用模块）

- **模型**：`core/ai/aiconfig` 负责“场景码 → 可用模型”（`AiSceneModelMappingService`），以及模型声明支持哪些参数（`AiMusicContractResponse`）。App 通过 `GET /api/song-config/models` 读取。
- **报价**：报价对象是 `BillingQuote`；App 通过 `GET /api/song-config/billing-items` 读取计费项。
- **积分**：生成时冻结（`RESERVE_POINTS`）→ 成功后结算（`SETTLE_POINTS`）；失败时由补偿 `ReleasePointsCompensation` 退回。音色提取不走工作流，冻结、结算在 `SongVoiceTrainingService` / `VoiceTrainingExecutionService` 里。
- **会员**：`MembershipService`。

## 4. 歌曲工作流（写歌、改编、翻唱共用）

**执行方式**：
1. 创建接口只把任务落库。
2. `SongGenerationExecutionScheduler` 定时捞取任务，交给 `SongWorkflowEngine`，按 `SongWorkflowDefinitionProvider` 里的步骤表一步一步执行。
3. 每一步的执行情况记入 `catsinger_song_workflow_steps`，事件记入 `catsinger_song_task_event_logs`。
4. 失败时执行补偿（`compensation/`）：退回积分、取消厂商任务、把作品标为失败、把资源标为待清理。补偿记入 `catsinger_song_compensation_records`。

**每种业务走哪些步骤**（✓ 表示走这一步）：

| 步骤 | 做什么 | 写歌（情景 / 简易） | 写歌（自定义） | 改编 | 翻唱 |
|---|---|---|---|---|---|
| `CHECK_REQUEST` | 校验参数 | ✓ | ✓ | ✓ | ✓ |
| `PRE_CREATE_CONTENT_REVIEW` | 创建前文字、图片审核 | ✓ | ✓ | ✓ | ✓ |
| `BUILD_SCENE_PROMPT` / `EXPAND_INSPIRATION` / `NORMALIZE_ADVANCED_PARAMS` | 整理创作参数 | 情景 / 简易 | 自定义 | | |
| `PREPARE_COVER_SONG` | 准备改编 | | | ✓ | |
| `PREPARE_VOICE_COVER` | 准备翻唱 | | | | ✓ |
| `ESTIMATE_POINTS` → `RESERVE_POINTS` | 报价、冻结积分 | ✓ | ✓ | ✓ | ✓ |
| `SUBMIT_SOURCE_MEDIA_REVIEW` → `WAIT_SOURCE_MEDIA_REVIEW` | 输入音频审核（取样 / 原歌） | ✓ | ✓ | ✓ | ✓ |
| `GENERATE_LYRICS` / `OPTIONAL_GENERATE_LYRICS` | 生成歌词 | 必做 | 没给歌词才做 | | |
| `GENERATE_SONG` | 调厂商写歌 | ✓ | ✓ | | |
| `PREPROCESS_COVER_FEATURE` → `CALL_COVER_VENDOR` → `POLL_VENDOR_RESULT` | 调厂商改编 | | | ✓ | |
| `SUBMIT_VOICE_COVER_VENDOR` → `POLL_VOICE_COVER_VENDOR` | 调厂商翻唱 | | | | ✓ |
| `UPLOAD_OSS` | 保存成品音频 | ✓ | ✓ | ✓ | ✓ |
| `SUBMIT_OUTPUT_MEDIA_REVIEW` | 成品音频审核 | ✓ | ✓ | ✓ | ✓ |
| `FETCH_COVER_LYRICS` | 读取改编结果的歌词 | | | ✓ | |
| `RECOGNIZE_MISSING_LYRICS` | 确认缺词 | | | ✓ | ✓ |
| `GENERATE_TITLE` | 生成歌名 | ✓ | ✓ | ✓ | ✓ |
| `GENERATE_COVER` | 生成封面图 | ✓ | ✓ | ✓ | ✓ |
| `ALIGN_PROVIDER_LYRICS` → `GENERATE_TIMELINE` | 对齐歌词、生成时间轴 | ✓ | ✓ | ✓ | |
| `CONTENT_REVIEW` | 作品审核 | ✓ | ✓ | ✓ | ✓ |
| `WAIT_VOICE_COVER_FINAL_REVIEW` | 等待最终审核通过 | | | | ✓ |
| `SETTLE_POINTS` → `SAVE_WORK` → `COMPLETE_TASK` | 结算积分、保存作品、完成 | ✓ | ✓ | ✓ | ✓ |

## 5. 模块之间谁调谁

```mermaid
flowchart LR
  App --> generation & cover & voicecover & works & asset & config & homecase
  cover -->|转发改编| generation
  generation --> songworkflow
  voicecover -->|翻唱任务| songworkflow
  songworkflow --> works
  songworkflow --> vendor[thirdparty/aimodel/music]
  voicecover -->|音色提取| vendor
  generation & voicecover & works --> core[core: 积分/会员/模型报价/资源/审核]
```

自动生成的接口清单里，“已知越界”（一个模块直接读写别的模块的表）共 48 处，最多的是 `generation` 12 处、`works` 11 处、`songworkflow` 10 处。这些都是现状，不借机清理，新代码不再增加。

## 6. 已知的乱处（只记录，不改）

现状和概念对齐不一步到位，按 backlog 一项一项来。

| # | 现状 | 对应概念的说法 | 处理 |
|---|---|---|---|
| 1 | 写歌和改编共用一个请求结构、一个服务，靠 `creationMode` 分支 | 写歌和改编是两个业务 | B-10 |
| 2 | 翻唱有自己的入口，但任务存在写歌的任务表、走同一个工作流引擎 | 翻唱是独立业务；共用引擎本身没问题 | B-10 |
| 3 | 音色提取、音色和翻唱的代码都放在 `voicecover`（翻唱）目录下 | 音色提取不产出歌曲，和翻唱是两回事 | B-10 |
| 4 | `cover` 一个词三种意思：改编、封面图、风格预设 | 见第 1 节对照表 | B-10 |
| 5 | 场景码和代码注释用旧名：改编叫“AI 翻唱”，音色提取叫“声音克隆－训练”，翻唱叫“声音克隆－使用” | 见第 1 节对照表 | B-10 |
| 6 | 写歌取样 + 音色的实现不符合概念 | — | B-01 |
| 7 | 翻唱、音色提取（克隆训练）依赖已不对外开放的 SoVITS | — | B-07、B-06 |
| 8 | 风格预设隐藏，且改编时会自动选第一个预设 | — | B-09 |
| 9 | 随机短句人工验证：前后端代码都在，没有入口 | — | 记录 |
| 10 | 改编任务把原歌素材 ID 同时写进任务表的“参考音频”（`reference_audio_asset_id`）和“原歌”两列 | 原歌和取样是两回事 | B-10 |

## 7. 前端（Flutter App `catsinger`）页面模块

| 目录 `lib/pages/` | 概念 | 主要调用的后端 |
|---|---|---|
| `home`（含 `case_detail`、`scenario`、`song_list`） | 首页、热门案例、首页歌曲区、新人礼；`scenario` 是情景写歌，无入口 | `config`、`homecase` |
| `song_create`（简易 / 自定义 / 改编三个 Tab；`audio_reference` 是取样；`generating` 是生成等待页） | 写歌、改编 | `generation`、`cover`、`asset` |
| `song_cover` | 旧三步改编页（含风格预设） | `cover` |
| `song_voice_cover`（`profile` 音色资料和素材、`training` 提取过程、`library` 写歌 / 改编用的音色库、`verification` 短句验证；`flow=clone-train` 是声音克隆训练，`flow=voice-create` 是创建音色） | 翻唱、音色提取、音色 | `voicecover`、`asset` |
| `song_works`（`work_detail`、`player`、`album_detail`） | 作品、播放器、专辑 | `works` |
| `account`、`auth`、`settings`、`points`、`payment`、`invite`、`privacy_consent`、`main`、`webview` | 账号、会员积分、邀请、设置等 | 共用模块 |
| `creation`、`works` | **模板遗留**（视频创作），没有入口 | 登录后仍会请求 `/api/config/styles`、`/api/config/voices` |

- **指定音色的入口**：开关 `AppConstants.showSongSpecifiedVoiceEntry = false`，“写歌、改编时指定音色”的入口在 App 里是隐藏的。
