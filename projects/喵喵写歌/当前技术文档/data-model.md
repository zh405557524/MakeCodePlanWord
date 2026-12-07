# 喵喵写歌 数据表

> 线上 v1.4.0 的表，**按业务概念分组**（模块见 [architecture](architecture.md)）。只写现状，只列关键字段；完整字段以 `lxwxservice` 的 `*Entity.java` 和数据库迁移脚本为准。
> 表名都以 `catsinger_` 开头，下文省略这个前缀。积分、会员、用户、订单、资源存储、内容审核用的是多个 App 共用的表，不在这里。

## 1. 总览

| 概念 | 表 | 模块 |
|---|---|---|
| 写歌、改编、翻唱的任务 | `song_generation_tasks`（三种业务共用一张表） | `generation` |
| 工作流过程 | `song_workflow_steps`、`song_task_event_logs`、`song_compensation_records` | `songworkflow` |
| 作品 | `song_works`、`song_work_tracks`、`song_albums`、`song_album_items`、`song_share_records` | `works` |
| 作品后处理 | `song_cover_regeneration_tasks`（封面图）、`song_timeline_regeneration_tasks`（时间轴）、`song_lyric_recognition_tasks`（歌词识别） | `works` |
| 音色提取 | `song_voice_training_tasks` | `voicecover` |
| 音色 | `song_voice_profiles`、`song_voice_profile_versions`、`song_voice_materials`、`song_voice_model_versions`、`song_voice_provider_bindings` | `voicecover` |
| 授权与验证 | `song_voice_consent_records`、`song_voice_verifications` | `voicecover` |
| 风格预设 | `song_cover_voices` | `cover` |
| 用户上传的素材 | `song_assets` | `asset` |
| 首页与运营配置 | `home_song_items`、`home_song_tags`、`song_home_lists`、`song_examples`、`song_scenarios`、`song_scenario_questions`、`new_user_gift_states` | `config` |
| 热门案例、运营日志 | `song_cases`、`song_operation_logs` | `homecase` |

## 2. 任务：`song_generation_tasks`

写歌、改编、翻唱三种业务的任务都存在这里。用下面几个字段区分业务：

| 字段 | 写歌 | 改编 | 翻唱 |
|---|---|---|---|
| `creation_mode` | `SCENE_SONG` / `INSPIRATION_SONG` / `ADVANCED_SONG` | `COVER_SONG` | `VOICE_COVER` |
| `workflow_code` | `MUSIC_TEXT_TO_SONG_V1` / `MUSIC_ADVANCED_SONG_V1` | `MUSIC_COVER_SONG_V1` | `MUSIC_VOICE_COVER_V1` |
| `song_type` | `ORIGINAL`，纯音乐为 `INSTRUMENTAL` | `COVER` | `VOICE_COVER` |
| `business_operation` | `MUSIC_GENERATION` | `MUSIC_COVER` | `VOICE_COVER` |

其余字段按概念分组：

| 概念 | 字段 |
|---|---|
| 请求原文 | `mode`（App 传的 `simple` / `custom` / `scenario` / `cover`）、`normalized_request_json`（服务端整理后的完整请求） |
| 灵感、歌词、歌名、曲风 | `prompt`、`lyrics`、`timeline_reference_lyrics`、`title`、`style_tags_json`、`instrumental`、`lyrics_optimizer`、`ai_lyrics_meta_json` |
| 情景写歌 | `scene_code`、`scene_answers_json` |
| 图片 | `image_asset_id` |
| 取样 | `reference_audio_asset_id`、`reference_audio_url`、`reference_audio_duration_ms`、`reference_audio_filename` |
| 原歌 | `source_work_id`、`source_audio_asset_id`、`source_audio_url`、`copyright_confirmed` |
| 风格预设 | `cover_voice_code`、`cover_voice_name` |
| 改编 / 翻唱设置 | `cover_settings_json` |
| 音色 | `voice_profile_id`、`voice_profile_version_id`、`voice_model_version_id`、`voice_provider_binding_id`；翻唱的授权记录 `consent_record_id` |
| 模型与积分 | `provider`、`model`、`model_option_id`、`pricing_version`、`charge_item_code`、`charge_unit_type`、`price_points`、`charge_order_no` |
| 厂商 | `provider_task`、`provider_task_id`、`provider_accepted_at`、`deadline_at`、`result_json` |
| 进度与执行 | `status`、`current_step`、`progress_percent`、`stage_text`、`estimated_remaining_seconds`、`next_run_at`、`lease_owner`、`lease_until`、`started_at`、`finished_at`、`failure_reason` |
| 结果 | `work_id` |

**容易看错的地方**：
- 改编任务的原歌素材 ID **同时**写在 `source_audio_asset_id` 和 `reference_audio_asset_id` 两列。所以改编任务的 `reference_audio_asset_id` 不是取样。
- `cover_settings_json` 名字里的 cover 指改编 / 翻唱设置，不是封面图。作品的封面图是 `song_works.cover_url`。

## 3. 工作流过程

| 表 | 存什么 |
|---|---|
| `song_workflow_steps` | 每个任务每一步的执行记录：`task_id`、`step_code`、`sort_order`、状态、重试次数、请求 / 返回、错误、起止时间 |
| `song_task_event_logs` | 任务事件日志：`task_id`、`event_type`、`step_code`、`data_json` |
| `song_compensation_records` | 失败补偿：`task_id`、`step_code`、`compensation_type`（退积分、取消厂商任务、标记作品失败、标记资源待清理）、重试次数 |

## 4. 作品

| 表 | 关键字段 |
|---|---|
| `song_works` | 归属与来源：`user_id`、`generation_task_id`、`song_type`；内容：`title`、`prompt`、`lyrics`、`style_tags_json`、`creation_params_json`；音频：`audio_url`、`audio_urls_json`、`original_audio_url`、存储字段、`duration_ms`；**封面图**：`cover_url`、`cover_generation_status`、`cover_failure_reason`；原歌：`source_work_id`、`source_audio_*`；风格预设：`cover_voice_code`、`cover_voice_name`、`cover_settings_json`；音色：`voice_profile_version_id`、`voice_model_version_id`；歌词时间轴：`lyric_timeline_json`、`timeline_source`；审核：`review_status` 等；用户操作：`favorite`、`disabled`；积分：`price_points`、`charge_order_no` |
| `song_work_tracks` | 一个作品的多条音轨：`work_id`、`track_order`、厂商音频 ID、存储状态、音频地址、`lyrics_status`、`lyric_timeline_json`、`review_status` |
| `song_albums`、`song_album_items` | 专辑和专辑里的作品 |
| `song_share_records` | 分享记录：`share_token`、`share_url`、`poster_url` |

**作品页分类**：App 的“翻唱”分类取 `song_type = VOICE_COVER`；“歌曲”分类是其余全部，包括写歌（`ORIGINAL`、`INSTRUMENTAL`）和改编（`COVER`）。

## 5. 作品后处理任务

| 表 | 存什么 |
|---|---|
| `song_cover_regeneration_tasks` | 重做**封面图**：`work_id`、`active_slot`（同一作品同时只能有一个进行中的任务）、`cover_url` |
| `song_timeline_regeneration_tasks` | 重做歌词时间轴：`work_id`、`timeline_source`、`timeline_json` |
| `song_lyric_recognition_tasks` | 歌词识别，有两种用途：成品缺词音轨的识别（`work_id`、`track_id`），和**改编时识别原歌歌词**（`source_work_id` / `source_audio_asset_id`）。字段还有 `result_lyrics`、`charge_order_no`、`price_points` |

## 6. 音色提取：`song_voice_training_tasks`

两种提取手段共用这张表（见 [architecture](architecture.md) 第 3.4 节）。

| 概念 | 字段 |
|---|---|
| 用哪种手段 | `model`（`sovits_train` = 声音克隆训练；`chirp-crow` / `chirp-fenix` = 创建音色）、`deferred_charge`（创建音色为 true，提交朗读时才冻结积分）、`training_mode` |
| 结果放到哪个音色下 | `voice_profile_id`、`voice_profile_version_id`、`output_model_version_id` |
| 素材 | `material_asset_ids_json` |
| 创建音色的朗读 | `provider_phrase_id`、`provider_phrase_text`、`read_revision`、`read_submission_key`、`vox_read_asset_id`、`vox_clip_start_seconds`、`vox_clip_end_seconds`、`vox_language`、`provider_root_task_id` |
| 克隆训练的产物去向 | `transfer_model_artifacts_to_oss`；对应的翻唱模型 `target_cover_provider`、`target_cover_model` |
| 模型与积分 | `provider`、`model_option_id`、`pricing_version`、`price_points`、`charge_item_code`、`charge_order_no` |
| 授权 | `consent_record_id` |
| 进度与执行 | `status`、`stage`、`progress_percent`、`provider_task_id`、`provider_accepted_at`、`next_run_at`、`lease_*`、`failure_reason`、`result_json` |

## 7. 音色

```
song_voice_profiles               音色
 ├─ song_voice_profile_versions   资料版本（每次修改生成一条）
 ├─ song_voice_materials          提取素材
 └─ song_voice_model_versions     模型版本（每次提取成功生成一条）
      └─ song_voice_provider_bindings   厂家绑定 = 音色的能力
```

| 表 | 关键字段 |
|---|---|
| `song_voice_profiles` | `owner_user_id`、`voice_type`（`PERSONAL` 本人 / `OFFICIAL` 官方）、`current_profile_version_id`、`current_model_version_id`、`status`、`publish_status`（官方音色发布状态）、`verification_status`、`deleted_at`（软删除） |
| `song_voice_profile_versions` | `display_name`、`avatar_asset_id`、`avatar_url`、`moderation_status`（名称、头像审核） |
| `song_voice_materials` | `asset_id`、`clip_start_ms`、`clip_end_ms`、`duration_ms`、`expires_at`（到期后每天清理） |
| `song_voice_model_versions` | 试听：`audition_url` 等；SoVITS 模型文件：`model_resource_id`、`config_resource_id` |
| `song_voice_provider_bindings` | `route_type`（`VOX` / `SOVITS`）、`provider_code`、`model_code`、`status`、`expires_at`。VOX 存 `persona_id`、`root_task_id`、`artist_clip_id`；SOVITS 存 `provider_model_id`，以及厂家地址（`provider_model_url`、`provider_config_url`）或我们存储里的文件（`model_resource_id`、`config_resource_id`），两者二选一 |

**能力怎么来的**：
- 有 `route_type = VOX` 的可用绑定，就能用于写歌、改编；
- 有 `route_type = SOVITS` 的可用绑定，就能用于翻唱。

## 8. 授权与验证

| 表 | 存什么 |
|---|---|
| `song_voice_consent_records` | 每次音色提取或翻唱时的确认记录，写入后不能改：`business_type`（`VOICE_TRAINING` / `VOICE_COVER`）、`business_id`、歌曲权利、声音权利、风险确认、`consent_version`、`consent_snapshot_json` |
| `song_voice_verifications` | 随机短句人工验证：`challenge_text`、`challenge_expires_at`、`asset_id`、`reviewer_id`。App 没有入口 |

## 9. 风格预设：`song_cover_voices`

`voice_code`、`group_code`、`display_name`、`icon_url`、`audition_audio_url`、`tags_json`、`prompt_template`、`sort_order`。表名里有 voice，但存的不是音色，而是一段改编用的提示词模板。

## 10. 素材：`song_assets`

| 字段 | 说明 |
|---|---|
| `asset_type` | `REFERENCE_AUDIO` 取样、`COVER_SOURCE_AUDIO` 改编原歌、`VOICE_COVER_SOURCE` 翻唱原歌、`VOICE_MATERIAL` 音色素材、`VOICE_VERIFICATION` 朗读录音、`IMAGE_PROMPT` 图片 |
| `resource_id`、存储字段、`url` | 指向共用资源表里的文件 |
| `source_type`、`original_filename`、`mime_type`、`file_size`、`duration_ms`、`meta_json`、`status` | 来源、文件信息、状态 |

## 11. 首页与运营配置

| 表 | 存什么 |
|---|---|
| `home_song_tags` | 首页歌曲区的标签（含封面、展示方式） |
| `song_home_lists` | 每个标签下的歌曲编排：`tag_code`、`display_count`、`item_codes_json` |
| `home_song_items` | 首页歌曲条目：音频、封面、歌词时间轴、`source_type`、`source_work_id` |
| `song_examples` | 首页示例歌曲 |
| `song_scenarios`、`song_scenario_questions` | 情景写歌的配置和问题（App 无入口） |
| `new_user_gift_states` | 每个用户的新人礼弹窗状态（主键是 `user_id`） |
| `song_cases` | 热门案例：`case_code`、封面、曲风、情绪、时长、场景、`example_work_id` |
| `song_operation_logs` | 运营操作日志 |

首页海报、新人礼配置、注册赠积分的配置存在共用的配置表里，不在上面这些表中。
