# Changelog

All notable changes to `ai-video-production-skill` are documented in this file.

> **Public Beta (`0.x-beta`)**: All releases prior to `1.0.0` use the `0.x-beta` Beta series (preserving every historical iteration in order; `1.0.0` is reserved for GA).

## [0.10.9-beta] - 2026-12-28
### English
- **Darkened Feathered Blur-Pad Cross-Encoder Robustness (`postprod_kit.py`)**: Added a strict high-confidence 2D-splice feathered-pad clause in `_fp_analyze_blur_axis()` (`slice_ok == valid_slices`, `sharp_ratio <= 0.12`, `vvar >= 0.30`, `gain >= 0.25`, `c2d >= 0.45`, `best_corr >= 0.50`, `best_min_corr >= 0.40`) so darkened `20px`-feathered blur-pads remain consistently detected (`0.81–0.94`) across 1-/4-/16-core `libx264` threading and CRF 23–24 encoding without increasing false positives; added 4-thread `f20_darkened_17p` regression coverage in [tools/test_postprod.py](tools/test_postprod.py) (**781/781** strict tests passing, 0 failed, 0 skipped).

### 简体中文
- **压暗羽化模糊垫边跨编码器稳健性加固（`postprod_kit.py`）**：在 `_fp_analyze_blur_axis()` 中补入全切片一致且高置信二维拼接判据（`slice_ok == valid_slices`、`sharp_ratio <= 0.12`、`vvar >= 0.30`、`gain >= 0.25`、`c2d >= 0.45`），使压暗 `20px` 羽化模糊垫边在 1/4/16 核 `libx264` 线程及 CRF 23–24 压缩下稳定检出（`0.81–0.94`）且不增加误杀；在 [tools/test_postprod.py](tools/test_postprod.py) 增补 4 线程 `f20_darkened_17p` 回归用例（**`781/781`** 严格测试全过，0 失败 / 0 跳过）。

## [0.10.8-beta] - 2026-12-28
### English
- **Cross-Platform Dense-Text Black-Bar Halo Fix (`postprod_kit.py`)**: Lowered the interior text-halo mask threshold on pure-black margin rows with bright text spikes (`>=22.0`) in `_fp_analyze_black_axis()` so AREA-downscaled anti-aliased white-text halos (`12–18` luma under fast x264/Linux encoding) never leak into clean black-bar statistics, while preserving smooth dark-vignette protection; added `libx264` `ultrafast` dense-text regression coverage in [tools/test_postprod.py](tools/test_postprod.py) (**774/774** strict tests passing, 0 failed, 0 skipped).

### 简体中文
- **跨平台高密白字黑边灰晕掩码修复（`postprod_kit.py`）**：在 `_fp_analyze_black_axis()` 中针对纯黑左右边缘且中段含亮字峰值的行动态下调文字灰晕阈值，彻底消除 `libx264` 快速档/Linux 缩放后 12–18 灰度文字晕圈渗入纯净黑带统计导致的漏检，同时保持平滑暗角零误杀；在 [tools/test_postprod.py](tools/test_postprod.py) 增补 `ultrafast` 编码回归测试（**`774/774`** 严格测试全过，0 失败 / 0 跳过）。

## [0.10.7-beta] - 2026-12-28
### English
- **Framing & Padding Probe (`probe_framing_padding()`, v1.0.0)**: Added deterministic letterbox, pillarbox, hard-seam blur-pad, and eccentric/single-sided feathered blur-pad detection in [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) (`42%` scan depth, `PASS`/`WARN`/`HARD_FAIL`/`INCOMPLETE` verdicts, white-text overlay masking with shallow single-sided title-bar protection, `rotation`/`SAR` display normalization, 10-bit YUV decoding, true temporal continuity, and truncated-media fail-closed `INCOMPLETE`), integrated into `postprod_kit.py probe` (`framing_padding`).
- **Postprod, Audio & Sourcing Gate Hardening**: Tightened `post_aac` true-peak limit to `<= -2.0 dBTP` (alongside `final_mix <= -3.5 dBTP`) with non-finite audio sample rejection; upgraded `review-sheet` to streaming bicubic chroma decoding, side-by-side benchmark vs final contact cards, monotonic timestamps, and `-200ms` + true final frame coverage; added per-SKU 3-branch `sourcing_verification` in templates & validation; updated [release.yml](.github/workflows/release.yml) CI with Pillow support.
- **40-Capability Whitelist, Semantic Trigger Anchors & Masked Full-Repo Validator**: Expanded [evals/trigger_suite.json](evals/trigger_suite.json) to 16 cases with semantic coverage across all 15 video capabilities and sanitized public anchors; hardened [tools/validate_skill.py](tools/validate_skill.py) with the shared 40-capability public whitelist, decimal-safe prompt hashing, sibling-dir isolation, full-repo leak scanning, and masked diagnostics (zero raw secret/leak echo).
- **Verification**: `tools/validate_skill.py --check-overlap` `0 errors / 0 warnings`, `tools/test_postprod.py --strict` **767/767 passed (0 failed, 0 skipped)**, byte-identical double-build determinism verified.

### 简体中文
- **画幅黑边与羽化模糊垫边探针（`probe_framing_padding()`，v1.0.0）**：在 [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) 新增对称/偏心/单侧黑边与硬边/羽化模糊垫边探测（`42%` 扫描深度、`PASS`/`WARN`/`HARD_FAIL`/`INCOMPLETE` 四态裁决、白字遮罩与单侧浅标题条防误杀、`rotation`/`SAR` 归一化、10-bit YUV 解码、真实时间连续性与截断媒体 `INCOMPLETE` 阻断），并接入 `probe` 输出 `framing_padding`。
- **后期、音频与逐 SKU 货源门禁加固**：收紧 `post_aac` 真峰值上限至 `<= -2.0 dBTP`（`final_mix <= -3.5 dBTP`）并拦截非有限音频样本；升级 `review-sheet` 流式双三次色度解码、左对标右终片核对卡、单调时间戳与尾帧 `-200ms` + 实际末帧覆盖；模板与校验补齐逐 `item_id` 三分支 `sourcing_verification`；CI [release.yml](.github/workflows/release.yml) 补装 Pillow 依赖。
- **40 项公开能力白名单、语义锚点与全仓打码校验器**：[evals/trigger_suite.json](evals/trigger_suite.json) 扩至 16 题并实现 15 项视频能力真实语义覆盖；[tools/validate_skill.py](tools/validate_skill.py) 启用 40 项公开能力白名单、小数点安全哈希、同名兄弟目录隔离、全仓脱敏扫描与零原文回显打码报错。
- **验证结果**：`tools/validate_skill.py --check-overlap` **`0 errors / 0 warnings`**，`tools/test_postprod.py --strict` **`767/767` 全过（0 失败 / 0 跳过）**，双构建哈希字节一致。

## [0.10.6-beta] - 2026-12-24
### English
- **Added ByteDance Seedance 2.6 Flash**: Documented `4–30s`, `720p`/`1080p` only (no `480p`/`4K`; 10-bit HEVC note on tested `1080p` output), non-forced FL2V `aspect_ratio`, and `omni_reference_task_type` multimodal restriction in [model-field-guide.md](skill/ai-video-production/references/model-field-guide.md) and [capability-routing.md](skill/ai-video-production/references/capability-routing.md) (`last_verified: 2026-12-23`).
- **Empirical Blind-Benchmarked Slimming (`-45.0%` core Markdown)**: Trimmed Class 1/2 code-restating prose across `SKILL.md` and `references/` (down from `99,152 B` to `54,486 B`, `SKILL.md` `48L / 3,478C`) validated via 18-trial cross-model blind benchmark with zero quality regression.
- **Voiceover, Source Authenticity, Viral Benchmarking & 1:1 Replica Gates**:
  - Prioritized flagship realistic neural TTS (e.g. ElevenLabs V4 / V4 Turbo / V3 Dialogue with actual-character billing and no 1,000-char minimum) while forbidding free robotic TTS on commercial/selling voiceover.
  - Required real in-stock physical products with verifiable original e-commerce source links (banning AI-fabricated products).
  - Restored full pre-prod social-media high-heat viral benchmark workflow (`>=10k` floor, `>=50k`/1k likes target, same-platform first, login-wall pause, comment pain-point extraction) and added a provider-agnostic 6-point 1:1 replica pre-prod/geometry/frame-by-frame audit gate.
- **Comment Pruning**: Removed `7` non-exempt inline comments from `scripts/postprod_kit.py` (`7 -> 0`, `-7` lines, AST-identical) and extracted design decisions to [docs/ADR_SCRIPTS.md](docs/ADR_SCRIPTS.md).
- **Verification**: `tools/validate_skill.py` `0 errors`, `tools/test_postprod.py --strict` **229/229 passed (0 failed, 0 skipped)**.

### 简体中文
- **新增 ByteDance Seedance 2.6 Flash**：在 [model-field-guide.md](skill/ai-video-production/references/model-field-guide.md) 与 [capability-routing.md](skill/ai-video-production/references/capability-routing.md) 补齐 `4–30s`、仅 `720p`/`1080p`（无 `480p`/`4K`，`1080p` 实测 10-bit HEVC）、FL2V 不强锁 `adaptive` 与 `omni_reference_task_type` 适用边界（`last_verified: 2026-12-23`）。
- **盲测实证瘦身（核心 Markdown `-45.0%`）**：移除 `SKILL.md` 与 `references/` 中复述代码/可机检的赘述（`99,152 B → 54,486 B`，`SKILL.md` `48L / 3,478C`），经 18 次隔离盲测与跨模型盲评验证无质量退化。
- **口播、真品源链、社媒高热对标与 1:1 复刻门禁加固**：
  - 商业/带货口播禁免费机械 TTS，优先拟真神经语音（如 ElevenLabs V4 / V4 Turbo / V3 Dialogue，按实际字符计费无 1,000 字起算门槛）。
  - 明确商品必须为真实在售实物且具可核实的原始电商链接，严禁虚构不存在的商品。
  - 完整保留并强化产前社媒高热爆款对标流程（`>=10k` 底线、`>=50k`/1k 赞目标、同平台优先、登录墙暂停、痛点提取），并新增供应商无关的「1:1 对标复刻逐帧骨架与零穿帮 6 条硬门禁」。
- **脚本注释清理**：清理 `scripts/postprod_kit.py` 中 `7` 条非豁免注释（`7 → 0`，`-7` 行，AST 完全一致），关键决策迁至 [docs/ADR_SCRIPTS.md](docs/ADR_SCRIPTS.md)。
- **验证结果**：`tools/validate_skill.py` **`0 errors`**，`tools/test_postprod.py --strict` **`229/229` 全过（0 失败 / 0 跳过）**。

## [0.10.5-beta] - 2026-12-23
### English
- **Delegated BGM Workflow to `ai-bgm-production` (Zero-Duplication Pointers)**: Replaced duplicated BGM sourcing, licensing, anti-repeat cooldown, chorus hook cut, ducking, and `mono_fold_loss_db` QA rules in [SKILL.md](skill/ai-video-production/SKILL.md), [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) §四.2, and [localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md) §四 with concise pointers to sibling skill `ai-bgm-production` while keeping video-only VO sync, Foley, Room Tone, and post-cut V2A/upscale intact.
- **Verification**: `tools/validate_skill.py` `0 errors`, `tools/test_postprod.py --strict` **229/229 passed (0 failed, 0 skipped)**; zero `>=80`-char duplicate overlap with `ai-bgm-production`.

### 简体中文
- **配乐规范解耦移交 `ai-bgm-production`（零重复引用）**：将 [SKILL.md](skill/ai-video-production/SKILL.md)、[qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) §四.2 与 [localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md) §四 中的通用选曲、授权分流、冷却防重、副歌切点、闪避及 `mono_fold_loss_db` 音频质检细则精简收口为指向姊妹技能 `ai-bgm-production` 的精确引用，同时完整保留视频独有的口播同步、Foley、Room Tone 与终剪后单次 V2A/超分规范。
- **验证结果**：`tools/validate_skill.py` **`0 errors`**，`tools/test_postprod.py --strict` **`229/229` 全过（0 失败 / 0 跳过）**；与 `ai-bgm-production` 零 `>=80` 字重复段落。

## [0.10.4-beta] - 2026-12-22
### English
- **Positive-Only Storyboard Prompt Phrasing**: Replaced negative phrasing (`zero cuts, zero dissolves, zero transitions`, `ZERO extra upper hinge...`) in [storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json) with purely positive continuity and rigid-geometry wording to align with `model-field-guide.md` and `AGENTS.md`.
- **Docs Sync**: Updated the `trigger_suite.json` count in [AGENTS.md](AGENTS.md) from `12` to `14`.
- **Verification**: With local gitignored `.local-blocklist.txt` active — `tools/validate_skill.py` `0 errors`, `tools/test_postprod.py --strict` **229/229 passed (0 failed, 0 skipped)**.

### 简体中文
- **分镜模板正向化表述**：清理 [storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json) 主 Prompt 中的否定词写法（`zero cuts/dissolves/transitions` 与 `ZERO extra upper hinge...`），统一改为纯正向连贯运镜与刚体结构锁句，与 `model-field-guide.md` 和 `AGENTS.md` 保持一致。
- **维护文档同步**：修正 [AGENTS.md](AGENTS.md) 中 `trigger_suite.json` 题目数（`12` → `14` 题）。
- **验证结果**：在启用本地 `.local-blocklist.txt`（已被 `.gitignore` 忽略）条件下，`tools/validate_skill.py` **`0 errors`**，`tools/test_postprod.py --strict` **`229/229` 全过（0 失败 / 0 跳过）**。

## [0.10.3-beta] - 2026-12-22
### English
- **Hardened `tools/validate_skill.py` (`CODE-07`)**:
  - Extended secret/host-path/`.local-blocklist.txt` scanning (raw text + decoded JSON strings) to top-level `evals/evals.json` and `evals/trigger_suite.json` while excluding historical `evals/runs/**` archives.
  - Enforced `>=2` `positive` cases routing to `ai-video-production` (and barred `negative` cases from routing to it) in `_validate_trigger_suite()`.
  - Hardened both-mode and `--mode project` schema checks: `market_context` dict & required 1.1 fields, `benchmark_template` verification & contradiction guards, commercial `ad_disclosure_tag` + unreplaced placeholder check, Latin VO 1-word fix & WPM cap (`145`/`155` for `es-*`), explicit per-shot `est_cost`, concrete `primary_video_model` / `single_model_lock` / native-HD & Flash-FL2V guards, unique `videos[].id`, and `ai_clip` trim-bound cross-checks.
- **Hardened `scripts/postprod_kit.py` (`CODE-08`)** ([qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md)):
  - Preserved 5-positional-arg `_probe_with_pyav` and `_FrameDiffAccumulator` compatibility; `silent_pdp` now measures attached audio tracks (hard-fails non-silent, warns only on pure digital silence, passes cleanly with no audio stream).
  - Added `audio_coverage_sync` (start delay & duration coverage checks), exact planned `frame_count` enforcement, per-segment `web_recording` dup ratio `<=1%`, `390x844` non-9:16 screen-recording warning (keeping `780x1688`/`1170x2532` clean), unconditional `still_card <=3.0s` / terminal / `hard_cut_0f` validation, legacy-safe `source_type` enum, and enabled `dual_layer_cta_card` `backdrop_scrim` validation.
- **Regression Tests**: Grew `tools/test_postprod.py --strict` from `153` to **229/229 passed (0 failed, 0 skipped)**; `validate_skill.py` `0 errors`.

### 简体中文
- **校验器加固 `tools/validate_skill.py`（`CODE-07`）**：
  - 将密钥/宿主路径/`.local-blocklist.txt` 扫描扩展至顶层 `evals/evals.json` 与 `evals/trigger_suite.json`（保留历史 `evals/runs/**` 不扫描）。
  - `_validate_trigger_suite()` 强制要求 `>=2` 条路由至 `ai-video-production` 的正例，并禁止反例路由至本技能。
  - 强化双模式及 `--mode project` 校验：`market_context` 必填与类型检查、`benchmark_template` 锁标与矛盾拦截、商业帖 `ad_disclosure_tag` 与占位符扫描、英文 1 词计数修复及 WPM 上限（`145` / 西语 `155`）、逐镜显式 `est_cost`、具体 `primary_video_model` / 单模型锁 / 原生高清与 Flash-FL2V 拦截、`videos[].id` 唯一性及 `ai_clip` 裁切越界跨文件校验。
- **探针与规格引擎加固 `scripts/postprod_kit.py`（`CODE-08`）**（[qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md)）：
  - 保持 `_probe_with_pyav` 五位置参数与 `_FrameDiffAccumulator` 兼容；`silent_pdp` 若带音轨仍实测静音（非静音硬拦、纯数字静音仅告警、无音轨直接通过）。
  - 新增 `audio_coverage_sync`（起播延迟与覆盖率）、精确 `frame_count` 对齐、分段 `web_recording` 重复比 `<=1%`、`390x844` 低清非 9:16 录屏告警（不误杀 `780x1688`/`1170x2532`）、无豁免 `still_card <=3.0s`/末段/`hard_cut_0f` 校验、向下兼容 `source_type` 枚举与启用态 CTA `backdrop_scrim` 校验。
- **回归验证**：`tools/test_postprod.py --strict` 由 `153` 扩充至 **`229/229` 全过（0 失败 / 0 跳过）**；`validate_skill.py` `0 errors`。

## [0.10.2-beta] - 2026-12-22
### English
- **Dual-Model Word-by-Word Audit (47 Consensus Edits Across 20 Files)**: Audited all 19 distributable files plus `evals/trigger_suite.json` via two independent models (`Gemini 4 Neon` × `codex/gpt-6.3-astra`) across 2 adversarial review rounds; eliminated dangling internal labels (`Rule 9`), aligned relative references (`75/75` reachable across the suite), and preserved `SKILL.md` within budget (`67` lines / `4,185` chars <= `80L / 4,200C`).
- **Dual-Tier Resolution, Single-Model Lock & Schema-First Billing Guards** ([SKILL.md](skill/ai-video-production/SKILL.md) · [capability-routing.md](skill/ai-video-production/references/capability-routing.md) · [api-adapters.md](skill/ai-video-production/references/api-adapters.md) · [provider_config.template.json](skill/ai-video-production/assets/templates/provider_config.template.json)):
  - Locked default video generation to native `720p` (`768P` for MiniMax H3) or non-dense-text `480p/540p` + single post-cut `video/upscale` `1080P` (no unapproved native `1080p/1440p/2K/4K`), and locked single AI video model per video (pure live-action/screen-recording allows `0` AI models; approved exceptions strictly stay within the cumulative 3-attempt cap per shot).
  - Updated gateway workflow to query `GET /api/v1/models` catalog first and then `GET /api/v1/models/{model}/schema` for field names, types, enums, defaults, and conditional watermark toggling (`enable_watermark=false` only when supported); added `poll_paused` to `allowed_statuses` in `provider_config.template.json`.
- **Benchmark, `silent_pdp`, Compliance & `postprod_kit.py` Surgical Fixes** ([workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) · [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) · [modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md) · [postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py)):
  - Unified known `<10k` views rejection across all platforms (engagement fallback only when view counts are hidden) and unified `silent_pdp` delivery check (no audio track or verified platform-compliant silent track via `ffprobe`/silence check).
  - Fixed `postprod_kit.py` `scaffold` stale path rewrite and explicit 3-line overflow `est_lines` handling; `validate_skill.py` `0 errors`, `test_postprod.py --strict` **153/153 passed**.

### 简体中文
- **双模型逐字对抗审计精修（20 文件 / 47 条共识改写）**：经 `Gemini 4 Neon` × `codex/gpt-6.3-astra` 两轮独立盲审、对抗互挑与 Diff 复审，全面清零悬空内部编号（`Rule 9`）与跨文档冲突，`SKILL.md` 保持在预算内（**67 行 / 4,185 字符** <= `80L / 4,200C`），相对链接全通。
- **双档分辨率上限、单视频单模型锁与 Schema 先查防雷**（[SKILL.md](skill/ai-video-production/SKILL.md) · [capability-routing.md](skill/ai-video-production/references/capability-routing.md) · [api-adapters.md](skill/ai-video-production/references/api-adapters.md) · [provider_config.template.json](skill/ai-video-production/assets/templates/provider_config.template.json)）：
  - 固化默认原生 `720p`（MiniMax H3 `768P`）或无密字 `480p/540p` + 终剪后单次 `video/upscale` `1080P`（未批禁直出 `1080p/1440p/2K/4K`）；固化含 AI 视频镜头的成片锁单一 AI 视频模型（纯实拍/纯真实录屏允许为 `0`），所有异常回退严格限定在累计 3 抽上限内。
  - 明确先查 `GET /api/v1/models` 目录再查 `GET /api/v1/models/{model}/schema` 核对字段类型、枚举、默认值与水印开关（仅 Schema 支持时显式关闭，如 `enable_watermark=false`；不支持时省略）；在 `provider_config.template.json` 的 `allowed_statuses` 补齐 `poll_paused`。
- **对标门禁、`silent_pdp` 与 `postprod_kit.py` 外科修复**（[workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) · [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) · [modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md) · [postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py)）：
  - 统一已知播放量 `<10k` 全平台硬淘汰（仅在平台不公开播放量时才允许用等效互动门槛）；统一 `silent_pdp` 允许无音轨或经 `ffprobe`/静音检测符合目标平台静音要求。
  - 定点修复 `postprod_kit.py` `scaffold` 旧路径与 3 行字幕溢出 `est_lines`；`validate_skill.py` `0 errors`，`test_postprod.py --strict` **`153/153` 全过**。

## [0.10.1-beta] - 2026-12-21
### English
- **Trigger & Exclusion Boundaries** ([SKILL.md](skill/ai-video-production/SKILL.md)): Bumped to `0.10.1-beta`, tightened `description` and added a 1-line scope callout explicitly covering short-form selling videos, keyframes (`K01..Kn`), video covers, and silent dynamic PDP MP4 videos while excluding standalone static e-commerce product image suites and private ops portals/ad-code boxes/internal warehouses.
- **Dynamic PDP Video Disambiguation** ([ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md) · [capability-routing.md](skill/ai-video-production/references/capability-routing.md) · [localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md)): Clarified all "main image" references as dynamic PDP MP4 videos (including `Amazon 1:1 dynamic main-image video`); static image carousels belong to a dedicated static-image workflow.
- **12-Case Routing Suite & Stricter Validator/Tests** ([evals/trigger_suite.json](evals/trigger_suite.json) · [tools/validate_skill.py](tools/validate_skill.py) · [tools/test_postprod.py](tools/test_postprod.py)): Added sanitized 12-case `trigger_suite.json` (`positive`/`negative`/`cross_boundary`/`regression`), aligned `SKILL.md` lean warnings (`>80` lines / `>4200` chars), added description exclusion-clause regex & strict `_validate_trigger_suite()` checks (`>=12` cases, non-empty `must_include_concepts`/`must_avoid`), and grew `test_postprod.py --strict` to **153/153** passing assertions (double-build `0.10.1-beta`, `0%` negative false-trigger rate in blind routing).
- **Docs Synced** ([AGENTS.md](AGENTS.md) · [README.md](README.md) · [README_CN.md](README_CN.md)): Updated eval counts to `8 scenarios / 70 assertions + 12 trigger cases` and `v0.10.1-beta` release notes.

### 简体中文
- **触发/排除边界硬化**（[SKILL.md](skill/ai-video-production/SKILL.md)）：版本升至 `0.10.1-beta`，重写 `description` 并新增正文 1 行「适用与排除边界」提示——明确覆盖电商短视频、视频首帧 `K01..Kn`、封面与静音动态商详主图视频，明确排除纯静态商品图套组（纯白底主图/静图商详/纯静图轮播/静态海报）及公司私域后台/取码盒/内部仓库；同时去重压缩二、三节重复表述。
- **动态主图视频消歧**（[ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md) · [capability-routing.md](skill/ai-video-production/references/capability-routing.md) · [localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md)）：统一明确“商详静音主图”为动态 MP4 视频，纯静图轮播图集归独立静态商品图流程；补齐 `Amazon 动态主图视频 1:1` 与 `商详动态视频` 措辞。
- **12 题脱敏触发盲测集 + 校验器与测试升级**（[evals/trigger_suite.json](evals/trigger_suite.json) · [tools/validate_skill.py](tools/validate_skill.py) · [tools/test_postprod.py](tools/test_postprod.py)）：新增通用脱敏 12 题 `trigger_suite.json`（四类路由覆盖，`private-ops` 枚举），`validate_skill.py` 对齐 `>80` 行 / `>4200` 字符告警、排除边界正则与严格校验（`>=12` 题、非空 `must_include_concepts`/`must_avoid`）；`test_postprod.py --strict` 扩充至 **153/153** 全过（双构建 `0.10.1-beta`，盲测反例误触率 `0%`）。
- **仓库文档同步**（[AGENTS.md](AGENTS.md) · [README.md](README.md) · [README_CN.md](README_CN.md)）：更新评测口径为 `8 场景 70 项 + 12 题触发盲测集` 与 `v0.10.1-beta` 发行说明。

## [0.10.0-beta] - 2026-12-20
### Added & Changed
- **产前爆款热度硬门禁与 7 维文化本地化锁死**（[SKILL.md](skill/ai-video-production/SKILL.md) · [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) · [localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md) · [archetypes.md](skill/ai-video-production/references/archetypes.md)）：
  - 在 `K01` 生图前强制完成高热竖屏实拍对标归一化（`bench_norm.mp4` + 评论区 1–2 个真实痛点进 `0–3s` 钩子），禁止事后补凑与 RAW-vs-FX 同源伪对比；撞登录墙走已登录浏览器人工暂停（禁绕过验证码）；双端皆冷标记 `COLD_SKU_SWAP_CANDIDATE` 申请换品；
  - 固化产前 7 维本地化（商品热度、发布日 7–21 天节日/季候窗口与截止日、10 国热梗俚语与假朋友禁忌、BGM 文化匹配/批量去重/非零前奏偏移/节日曲隔离、左右舵 `RHD/LHD` 与单一单位币种/房屋插头、调性克制、独立三轨文案与前置法定商业披露，严禁跨国机翻克隆）；
  - [archetypes.md](skill/ai-video-production/references/archetypes.md) 补齐原型与 F1–F6 BGM 情绪指引及 `promo_requires_card` 纯自然流养号隔离门禁。
- **物理真实性、防自对标、字幕遮罩与 4 处原子同步加固**（[craft-realism-and-physics.md](skill/ai-video-production/references/craft-realism-and-physics.md) · [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) · [ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md) · [compliance_checklist.template.md](skill/ai-video-production/assets/templates/compliance_checklist.template.md)）：
  - 禁用 AI 卷尺/表盘/电子秤读数作参数证明，补齐服饰平铺半宽 vs 全围换算、件数/面料一致性、不可能相机几何/未插电自亮灯/零变化前后对比等物理防线，以及 `K01` 左右舵与国家建筑锚定；
  - 新增合成前 `1:1` 节拍-唯一素材审计、左右分屏反自对标 MAD/相关性校验、字幕节拍 `[t_start, t_end]` 锚定、词中截断/空格/原生国旗 Emoji/小写残片检查、亮底 `>=60%` 暗色胶囊底条与网页录屏尾卡半透明遮罩（backdrop scrim）、内嵌录屏 SKU/国旗/币种对齐核验、合规扫描器剔除模板“禁止宣传”自检行防误报，以及返修 4 处元数据原子同步。
- **模板 Schema 1.1 扩展、校验器、测试与 Eval 8**（[storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json) · [modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md) · [validate_skill.py](tools/validate_skill.py) · [test_postprod.py](tools/test_postprod.py) · [evals.json](evals/evals.json)）：
  - 向下兼容新增 `market_context`、`benchmark_template` 与 `bgm` 产前门禁及 BGM 去重字段（与 `assembly_spec.template.json` 的 `audio_mix.bgm_start_s` 对齐）；
  - [validate_skill.py](tools/validate_skill.py) 扩展上述可选字段类型校验，[test_postprod.py](tools/test_postprod.py) 扩充至 **144 项**严格测试全过（`passed=144, failed=0, skipped=0`），`SKILL.md` 维持 **`60` 行（`3,775` chars）**；
  - 新增 **Eval 8（`pre-shoot-heat-7d-culture-and-postprod-integrity`，8 项断言）** 覆盖全量产前热品/7 维文化/反自对标/字幕遮罩与原子同步要求（全集 `8` 场景、`70` 断言）。

## [0.9.0-beta] - 2026-12-16
### Added & Changed
- **全包瘦身 50.2% 与全面清除免责/防御性样板话术**（保持 19 文件分发结构不变）：
  - [SKILL.md](skill/ai-video-production/SKILL.md) 精简至 **`60` 行（`3,619` chars）**，10 份参考手册由 `86,088` chars 压缩至 **`35,550` chars（`-58.7%`）**，全包 `19` 文件由 `117,122` chars 压缩至 **`58,342` chars（`-50.2%`）**，保留全部硬工艺与按需触发规则的同时移除冗余防御式规则；
  - 彻底清除全部免责条款与防御性样板字段（移除 `[待3镜沙盒自测]`、`PENDING_*` 前缀、`compliance_check` 全 `false` 仪式性占位及法律免责声明，并删去已于 `2026-09-24` 下线的 Sora 2 章节）。
- **`postprod_kit.py` 新增脚手架命令与媒体探针加固**（[postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py)）：
  - 新增 `postprod_kit.py scaffold --video-id <id> --out-dir <dir>` 一键生成三层工程模板骨架；
  - 修复 `int16` / `int32` 负满刻度（如 `-32768`）取绝对值溢出，统一转为 `float64` 计算真峰值；
  - 强化 `--silent-pdp` 与非静音 `--spec` 冲突拦截（exit `2`）、逐帧 VFR 抖动检测（`cfr_timing`）、PyAV 与 FFmpeg 双后端 HDR / BT.709 `color_space_sdr` 检测、必填片段 `path`、9:16 底部字幕溢出检查以及 `room_tone_dbfs` 区间约束 `[-62, -40]`。
- **校验器、自动化测试与 CI 加固**（[validate_skill.py](tools/validate_skill.py) · [test_postprod.py](tools/test_postprod.py) · [release.yml](.github/workflows/release.yml) · [evals.json](evals/evals.json)）：
  - [validate_skill.py](tools/validate_skill.py) 新增能力白名单、分镜/提示词必填字段、禁用音频时 `est_cost == 0`、`web_recording` 切片窗口与路径跨文件校验、多文件项目包联合校验及 `evals.json` 基线守卫（`>=7` 场景、每场景 `>=5` 断言），并同步移除免责/仪式字段强制检查；
  - [test_postprod.py](tools/test_postprod.py) 扩充至 **127 项**严格测试（`passed=127, failed=0, skipped=0`），CI（[release.yml](.github/workflows/release.yml)）补充安装 `av numpy` 并以 `--strict` 模式执行全量回归。

## [0.8.0-beta] - 2026-12-16
### Added & Changed
- **GPT 6.3 Astra ⇄ Gemini 双模型两轮逐字符审计与双向交叉仲裁升级**（全仓 19 个分发文件 + `tools/` + `.github/workflows/release.yml`）：
  - **零膨胀保持 19 文件分发边界与 Fast Track 轻重分流**：保持 `19` 个分发文件，将 [SKILL.md](skill/ai-video-production/SKILL.md) 精简收敛至 **`117` 行（`6,983` chars）**（补齐中英双语高频触发词，修正第 114 行目录树连线与 Step 7/8 先盲审再交付顺序），并以 [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) 为唯一真源收敛 [SKILL.md](skill/ai-video-production/SKILL.md) 与 [modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md) 的 **Fast Track（快车道｜顶部 3 行市场/合规/预算简报 + 5 条不可妥协底线 + 全片 `probe` 与人工补检，急单不豁免付费审批与安全区）vs Full Pipeline（工业全量）** 2 档自动分流开关。
  - **SSOT 单一真源收敛**：将服饰 VTON 互锁与平铺↔对镜手性闭环统一迁入 [ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md)；将 5 类错误分级优先级唯一真源统一收敛至 [api-adapters.md](skill/ai-video-production/references/api-adapters.md)；将 Faster-Whisper VAD、离线字体与 Remotion `useDelayRender()` 细节收敛至 [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md)；在 [modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md) 内联 `LESSONS_DB.json` 最小 Schema（区分独立跨任务 `occurrence_count` 与同位连抽计数）及 `assembly_spec.json` 可选 `delivery_meta` 四处同源字段。
- **核心工具与 CI 工作流深度硬化**（[postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) · [validate_skill.py](tools/validate_skill.py) · [build_release.py](tools/build_release.py) · [test_postprod.py](tools/test_postprod.py) · [release.yml](.github/workflows/release.yml)）：
  - **`postprod_kit.py`**：强制严格 JSON（拒绝重复键与 `NaN/Infinity`）及唯一 `schema_version`；`env` 严格返回合法 `VALID_CAPTION_RENDERERS` 词汇并轻量核验 Playwright 浏览器（不冷启动 Chromium）；`plan` 改用 `Fraction` 精确累计帧边界、校核 `fps_policy↔fps` 配对、禁止 `web_recording` 走 `rife_quarantine`、禁止全片 `static_exempt_ranges` 及非 `hard_cut_0f` 过渡切入静态尾卡、禁止阿拉伯/泰语强指 `pillow_rgba`；`probe` 提取共享 `_FrameDiffAccumulator`（修正 24fps 36 帧静止恰好 `1.5000s` 边界、起始非零 PTS 归一化、独立 `black_warn` 与 `--black-profile`、`--backend`、`--spec` 规格对齐），修复 PyAV 无 NumPy 行拷贝与**重混前原始声道 `sample_peak` + 100ms 静音脉冲冲洗真峰值 FIR + 禁纯数字静音 + 诚实输出 `checks_run`/`checks_missing`/`layer1_coverage_complete=false`**，并加固 FFmpeg CLI 流式解码与 stderr/exit-code 错误暴露。
  - **`validate_skill.py`**：通过动态加载单一真源复用 `postprod_kit.analyze_assembly_spec()`（消除 115 行重复校验），新增 `--storyboard/--hero/--provider/--mode` 校验，拦截 `compliance_check._*` 下划线键、空 `provider_config`、缺 `last_frame` 的 FL2V 及 `PENDING* + timely_trend_hook` 矛盾，区分 `porcelain skin`（硬报错）与瓷器商品名（软告警），拓展密钥/Unix+Windows 宿主机路径/防目录逃逸与 `file://` 检查、脱敏掩码 `.local-blocklist.txt` 输出，并增加仓库 4 份配套示例模板内部一致性校验。
  - **`build_release.py` & `.github/workflows/release.yml`**：强制顶层目录白名单与软链/敏感文件拦截，使用固定时间戳 `ZipInfo` + 显式 `ZIP_DEFLATED compresslevel=9` + 原子 `os.replace` 生成字节级确定性压缩包并核验全链路 SHA-256；修复 `release.yml` 打历史版本 Tag 时可能误检出 `main` 的隐患，并在构建前运行 `test_postprod.py`。
  - **核心工具、模板与 Round-2 红队加固**：`postprod_kit.py` 新增 9:16 最低 `720×1280` 与安全区 `y_px`/启用态 CTA 宽度校验、`silent_pdp` 3:4 宽度比例、`--spec` 产后 Whisper 布尔允许、严格 `raw_dt <= 0` 与缺失 PTS `INCOMPLETE`、`rotation_sar` 缺项提示、`probe --help` Python 3.13 崩溃修复，以及末段独立 `still_card <= 3.0s` 静态豁免白名单锁（防正文冻结绕过）；`validate_skill.py` 新增 `budget_guard.require_user_approval_before_paid_run` 与 `require_approval_before_paid_overflow` 强制开启校验；`test_postprod.py` 扩充至 **108 项**严格断言（`passed=108, failed=0, skipped=0`）；修复英国母亲节历法（复活节前 3 周）、Eval 5/6/7 本地化及逐缺陷证据回归与 `hero_refs.template.json` 示例归因参数清理。
- **全部 7 份模板、2 处 Eval 勘误与 10 份参考手册精确校准**：
  - 统一 `V01_product_demo_9x16` 模板为 `24fps` / `5.5s` / 统一展开动作方向 / `SEG_02 speed=1.0` / 非假按钮 CTA / 安全示例 `job_ledger` / 移除过宽 `"ip"` 敏感关键词；修正 `evals.json` 中 Eval 2（`390×844 @2x` → `540×960 @2x`）与 Eval 5（移除虚构 `promptExpansionMode`）。
  - 模型与法规光学全校准：[model-field-guide.md](skill/ai-video-production/references/model-field-guide.md) 标注 OpenAI Sora 2 已于 `2026-09-24` 下线，核实 Runway `Gen-4/4.5` 白名单、`Kling 4.0` 720p HDR 限制与双鉴权、`MiniMax H3` 9 图上限与开源权重标记、`NB3` 10+4 上限、`Seedream` 14/10 分版本、`Seedance` 互斥与 6 要素、`Veo 3.1 / Omni 1.2` 参数、`Wan 2.2 TI2V-5B` 24GB offload 参数与 `LTX-2` 管线倍数；[localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md) 新增产前 VO 语速配额公式、双行字幕信息增量规则、安全区几何中心 `x=470px`、`pt-BR` `125–145 WPM`、`parcelamento` 非默认免息、日本 `ステマ規制`（隐性广告）、合理 BCP 47 标签（`es-419/es-MX`）与合规历法陷阱；[qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) 新增 Stage A 光学前 + Stage B 终版双阶段 QA、`zscale` 线性→`tonemap=hable` 链路、严序 2-pass `loudnorm`、`Practical-RIFE` 分数时间步 $u_j = \operatorname{frac}(j \cdot 24 / 30)$ 及 Playwright `domcontentloaded + img.decode()` 规范。
- **补齐 6 项脱敏通用实战升级**（[archetypes.md](skill/ai-video-production/references/archetypes.md) · [ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md) · [compliance_checklist.template.md](skill/ai-video-production/assets/templates/compliance_checklist.template.md)）：
  - 区分“纯娱乐/氛围自然流”与“带货转化流”，转化片硬控 **`0–3s` 痛点钩子 + `3–6s` 效果对比/结果前置**（教程/机理放 `6s+` 后段）；
  - 新增轻小百货混合流捷径（真手机单手动作实拍 + AI 多语原生口音配音）、升级美妆“口播+花字+文案+商详页”四端联动禁词审查与服饰版型/面料/透光度防过度美化红线；
  - 新增第 6 大高难垂类 **POD 按需定制**（定制过程 / 多图快切轮播 / 情感送礼 3 类结构 + 明示 Mockup/Preview 预览 + 图案/IP/肖像零侵权 + 工艺保真边界）、**48–72h 自然流分组 80/20 筛片机制**（含样本量前提、禁单看完播率），以及可选 **3–5 人同 SKU A/B/C 配对验证协议**（明确 3 项书面授权与 `省工时 >=30% & 有效访问 >=80%` 晋级门槛）。
- **验证与 Iteration 6 严格匿名盲评实绩**：
  - **`validate_skill.py`**：`0 errors, 0 warnings`；`test_postprod.py --strict` **`passed=108, failed=0, skipped=0`**；确定性打包两次构建 SHA-256 100% 字节一致。
  - Eval 7 零提示纯净复测经 **`codex/gpt-6.3-astra`** 更严匿名盲评实测 **`8/9 (88.9%)`**（`validate_skill.py` 与 `postprod_kit.py plan` 全 `0` 错误、0 违禁词、彻底消除 `v0.7.0-beta` 巴葡同义重复与 259 WPM 超密；仅剩 1 处严格母语表达措辞扣分）。详见 [iteration-6/benchmark.md](evals/runs/iteration-6/benchmark.md)。

## [0.7.0-beta] - 2026-12-15
### Added & Changed
- **C-Lite 确定性后期基座 `scripts/postprod_kit.py`（`env | plan | probe`，0 第三方必装依赖）**（[postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) · [SKILL.md](skill/ai-video-production/SKILL.md)）：
  - `SKILL.md` 扩充至 `121` 行 / `7,066` chars（保持 `<= 7,200` chars 精简预算），分发边界增至 `19` 个文件（`SKILL.md` + `10` references + `7` assets + `scripts/postprod_kit.py`）；
  - `env` 探测本机 FFmpeg/ffprobe、PyAV 滤镜（实机发现精简 Windows 常缺 FFmpeg `ass/subtitles/drawtext` 及 Pillow `raqm`）、Playwright、Node 并输出安全字幕路由矩阵；
  - `plan` 确定性校验 `assembly_spec`（`1.0` 向下兼容 & `1.1`）并计算精确累计帧边界与源素材消耗；
  - `probe` 支持 PyAV ⇄ FFmpeg 双后端运行 Layer 1 黑帧、冻结帧、重复帧、`ebur128` 综合响度与真实 `20*log10` dBTP 真峰值体检。
- **修复对抗+实测揪出的 6 处契约与后期暗伤**（[assembly_spec.template.json](skill/ai-video-production/assets/templates/assembly_spec.template.json) · [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) · [model-field-guide.md](skill/ai-video-production/references/model-field-guide.md) · [modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md)）：
  - **消除 `24→30fps` 自相矛盾**：纯 AI 与 AI+CDP 录屏优先原生 `24fps` CFR（消灭 `~20%` 强插重复帧卡顿），仅无法降帧的 `30/60fps` 实拍主线才锁 `30fps`；确立 `Practical-RIFE` `[待3镜沙盒自测]` 四重隔离护栏；
  - **修复 `silent_pdp` 静态尾卡误杀**：`assembly_spec` 升级 **Schema `1.1`** 新增顶层 `audio_mode` 与 `static_exempt_ranges[]`，静态尾卡前强制 `hard_cut_0f`，L15 冻结与 L16 重复帧共用豁免掩码（同步上报 `raw_dup_ratio` 并以剔除豁免后 `active_dup_ratio` 判硬拦截）；
  - **消除时间轴与转场歧义**：明确 `dur_s` 为成片输出时长（源消耗 = `dur_s × speed`），统一单侧 `transition_in`；
  - **EBU R128 LUFS 与互备字母探针梯队**：`audio_mix` 新增 `loudness_mode: "ebur128_2pass"` + `target_lufs_i`（显式 `aresample=48000`、`<= -2.0 dBTP`）并与 `target_rms_dbfs` 严格互斥防 `~5 dB` 差异与双重归一化；拉丁/CJK/NFC 越语默认 `Pillow RGBA`，阿语 RTL/泰语按探针走 `Pillow+raqm` → `libass(HarfBuzz)` → `Headless Chromium/Remotion HTML/CSS Alpha`（`<div dir="rtl">` + `<bdi>` 隔离数字币种）→ **Fail-Closed 硬熔断**；
  - **三层极简开源路由与永久淘汰清单**：拒绝在默认栈引入高依赖或破坏光学顺序的 `Pycaps`、`pyautoflip`/AutoFlip、`ClearerVoice-Studio`、`TransNetV2`、`ffmpeg-normalize`、`Auto-Editor`、`librosa`、`pyJianYingDraft`/`pyCapCut` 核心渲染及 UGC `Real-ESRGAN`。
- **每片必检「目标市场 5 维文化、地道口语、习俗禁忌与实时热点」协议**（[localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md) · [storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json) · [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md)）：
  - `storyboard.template.json` 同步升 **Schema `1.1`** 新增 `market_context`（国家×平台双维调性、南北半球季节反转与居家支付适配、去翻译腔与母语动宾短句重写、多国手势/礼赠/宗教/数字禁忌、`<=10` 汉字商详逐行控幅、以及 `PENDING_LIVE_TREND_CHECK` 防离线脑补 + `<=2s` 桥接/三不碰/贴片时效隔离三闸门）。
- **自动化回归、GitHub Release 工作流与 Iteration 5 评测**（[validate_skill.py](tools/validate_skill.py) · [test_postprod.py](tools/test_postprod.py) · [release.yml](.github/workflows/release.yml) · [evals.json](evals/evals.json) · [iteration-5/benchmark.md](evals/runs/iteration-5/benchmark.md)）：
  - 硬化 `validate_skill.py`（`--spec` 复用校验、严格 `fps`/转场/时间边界/RMS-LUFS 互斥/`-2.0 dBTP`/`market_context` 校验）并新增零二进制自合成媒体回归测试 `tools/test_postprod.py`（Suite A + Suite B 全通过）；
  - 新增 `.github/workflows/release.yml` 支持 tag 触发与 `workflow_dispatch` 回补历代版本 Tags 与 GitHub Releases（附 `.zip` 与 `.skill` 资产）；
  - 修正 Eval 5 变速下限为 `0.90x–1.10x`，新增 **Eval 7（9 项高密断言）**：`codex exec -m group/gpt` 匿名盲评实测 `with_skill`（R8）达 **`8/9 (88.9%)`**（Python 契约审计 **`0` 错误**、0 违禁词干；唯一扣分为巴葡同义重复字幕与过密 VO），对比 `without_skill` 基线 **`0/9 (0.0%)`**（`30` 项契约错误 + `1` 项违禁词干 `360`）；累计 Iterations 2–5（7 场景 63 项加严断言）达 **`62/63 (98.4%)` vs `6/63 (9.5%)`**。

## [0.6.0-beta] - 2026-12-14
### Added & Changed
- **SSOT 瘦身与披露收敛（120 行主入口 + 全量精简）**（[SKILL.md](skill/ai-video-production/SKILL.md) · `references/*.md`）：
  - 经 2 轮 8 席异构对抗辩论与多轮真实盲评收口，消除重复长段落与跨文件口径冲突：`SKILL.md` 从 `v0.5.0-beta` 的 `133` 行（`8,546` chars）精简至 **`120` 行（`7,153` chars，减少 `16.3%`）**，`SKILL.md + 10 refs` 从对抗重构前初稿压缩至 **`78,072` chars**（低于 `78,602` chars 初稿基线），保持分发边界严格 `18` 个文件。
- **声明-证据三级裁决（`L1/L2/L3`）与商标三层边界（`T1/T2/T3`）**（[localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md) · [compliance_checklist.template.md](skill/ai-video-production/assets/templates/compliance_checklist.template.md) · [modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md)）：
  - 废弃对 `*-free`/`zero-*`/`*-proof` 的一刀切误杀，改用独立正交编号：`L1` 有证放行（核实 `BPA-free`/`sugar-free`/测试条件下 `IP68`）、`L2` 缺证待核（`L2_PENDING`，严禁产前自定义核验字段提前标 `VERIFIED`/`L1_VERIFIED`）、`L3` 夸大拦截并改写为肉眼可证物理描述；
  - 确立 `T1` 授权带标主体 1:1 保真（`2×` 验字禁洗白）、`T2` 限定兼容声明（`compatible with MagSafe`）、`T3` 禁蹭 `#magsafe`/`#applewatch` 等标签及无关背景杂标，并补齐多规格起价（`from $X.XX`）与无来源高价对比价禁用。
- **双正交节奏、相机补偿伪动态、终幅留边与跨镜 `state_delta` 守恒**（[qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) · [craft-realism-and-physics.md](skill/ai-video-production/references/craft-realism-and-physics.md) · [storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json)）：
  - **废除 `>= 对标切数 × 75%` 机械下限**，改用双正交节奏（示范拍 `1.2–2.5s`、无新信息驻留 `>3.5s` 告警、`同源往返缩放` 计 `0` 有效切点）；新增降噪并扣除相机运动后的前景位移 `PSEUDO_STATIC` 探针（**显式豁免计划内静态尾卡与读价停留**）；新增最终画幅 `>=5%–8%` 主体留白与避标/避眼字幕校验；
  - 在 `storyboard.template.json` 引入**仅状态变化镜可选的 `state_delta`**（`N -> N-1` 守恒与单向推进锁），删除 `compliance_check` 内 `_note` 保证纯布尔全 `false` 卫生，并移除仅首帧的 `minimax_h3_i2v` 以防误入 `video.fl2v_physics` 回退链。
- **关键路径并发突发、严控 `480p` 无文字边界、Wave 1–3 漏斗与异构离线质检**（[capability-routing.md](skill/ai-video-production/references/capability-routing.md) · [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) · [provider_config.template.json](skill/ai-video-production/assets/templates/provider_config.template.json) · [assembly_spec.template.json](skill/ai-video-production/assets/templates/assembly_spec.template.json)）：
  - 规范关键路径生图并发突发调度（`max_concurrency >= 4`）、单位合格有效秒成本选优（允许单模型全面胜出不强行混流）、**1-Shot 扣费探针 vs 3 镜 `/probe`** 分工，以及严格限定 `480p` **仅无文字（`non-text`）**、无精细纹理的低客单 UGC 辅助镜试投且必按最终画幅核验；
  - 固化爆款 3 项适配筛查（`suitability_status: "PASS" | "FAIL"`，与未拉取时的 `benchmark_template.status: "PENDING_*"` 区分）与登录墙人工协同，固化 **Wave 1（4 处同源版本/日期/规格同步）→ Wave 2（0 成本裁窗复核完整动作）→ Wave 3（单镜重制 + 横向 4 项扫表）** 漏斗，多格拼图**推荐默认 `tile_gap_px: 6`**（`==0` 仅软告警不强报错）及异构离线只读 `--output-schema` 全检协议。
- **校验器硬化（10/10 变异自测）与 Iteration 4 盲评收敛（`9/9` vs `0/9`）**（[tools/validate_skill.py](tools/validate_skill.py) · [evals/evals.json](evals/evals.json) · [evals/runs/iteration-4/benchmark.md](evals/runs/iteration-4/benchmark.md)）：
  - 重写 `validate_skill.py`（严格布尔/数字/预算加和校验、`@keyframe` 循环与 2-hop 检测、词边界禁用词干与窄匹配 `#` 标签拦截修补 `tripod`/`gallego` 误报、秘密信息脱敏显示），10/10 负例与正例边界全部通过；
  - 新增高密度 **Eval 6（`global-batch-benchmark-compliance-and-repair`，9 项断言）**，经 `codex exec -m group/gpt` 匿名盲评与 Python 审计实测 `with_skill` **`9/9 (100.0%, 0 findings)`** vs `without_skill` **`0/9 (0.0%, 8 findings)`**（累计 6 场景 54 项断言达 **`54/54 (100.0%)`**）。

## [0.5.0-beta] - 2026-12-14
### Changed & Added
- **产品为主视频升级为「内外网全平台最热同款/同类爆款模板先找后做」**（[SKILL.md](skill/ai-video-production/SKILL.md) · [references/workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) · [references/ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md) · [references/modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md) · [references/qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) · [storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json)）：
  - 确立**双轨分流**：产品带货视频废弃“跨品类复用账号历史原片”，改为开工前先检索 **TikTok、Instagram Reels、抖音、小红书（辅以 YouTube Shorts）** 热度最高的实拍爆款作为唯一结构模板；纯人设起号 / IP 连续剧维持原有模板轨道，软带货期保留人设并嫁接该单品爆款动作骨架；
  - 确立**两级匹配阶梯**（`exact_same_sku` 同款最热首选 > `same_category_mechanism` 同品类同机理降级兜底，严禁跨品类硬套）；
  - 在 `storyboard.template.json` 与 `assets/benchmarks/<video_id>/` 新增 `benchmark_template` 契约与 `no_unauthorized_pixel_copy` 合规检查，明确国内爆款（抖音/小红书）转海外成片时必须全量去水印、去中文 UI 并做目标市场语种/场景本地化重构。

## [0.4.1-beta] - 2026-12-11
### Added
- **「新模型发布 / 关键参数变化 / 同价汰旧」自动联网探新与进化补丁机制**（[SKILL.md](skill/ai-video-production/SKILL.md) · [references/capability-routing.md](skill/ai-video-production/references/capability-routing.md) · [references/model-field-guide.md](skill/ai-video-production/references/model-field-guide.md)）：明确手册只沉淀“官方文档不写的实盘暗坑”与已核语法边界，开工查池遇到新模型发布、参数/计费变化、同价汰旧、老模型下线或超 60 天未核验时，自动联网核查官方定价页与 API Schema（拒信无参数软文，老避坑须经 `/probe` 实测才摘除），并在任务末尾附 3 行新增/修改/删旧补丁建议供决策者一键迭代 Skill。

## [0.4.0-beta] - 2026-12-11
### Added
- **全球全市场本地化无死角**（[references/localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md)）：升级为覆盖中国大陆、欧美澳新、东南亚（TikTok Shop SEA / Shopee / Lazada 六国字形排版、Halal 红线、热带场景、多国插头与 COD 留白）、日韩（《景品表示法》/《药机法》）、中东（阿语 RTL 连字与文化规范）与拉美（pt-BR / 拉美西语）的全球市场矩阵。
- **全形态制作与潮玩收藏品类补全**（[references/ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md)）：新增 **手办/潮玩/盲盒收藏品** 专项（强 IP 路由热回退、漆面/透明件防融化、拆盒状态隔离）以及 **纯真人实拍电商规范** 与 **合规二创/授权混剪结构重构**，使 Skill 完整覆盖 AIGC / 二创 / 真人实拍 / 半 AI 混合全电商视频形态。
- **模型实战手册扩充至 12 大模型家族**（[references/model-field-guide.md](skill/ai-video-production/references/model-field-guide.md)）：新增 **Alibaba HappyWan / Prime**（2s 短镜攻坚、≤50 图、`edit` 强制 `duration=-1` + `aspect_ratio="adaptive"`、首尾帧与参考图互斥、输入视频双边计费）、**PixVerse v6 / Vidu Q4 / Wan 3.0 商业云端**、**FLUX 3 Klein**（精准编辑必关 `enhance_prompt=false`）、**Kling 4.0 Flash 仅首帧无尾帧红线**、**Seedream 5.5** 透明 PNG 与输入图逐张计费避坑，所有未实测新项均标注 `[待3镜沙盒自测]`。
- **通用实盘物理与剪辑新坑固化**（[references/craft-realism-and-physics.md](skill/ai-video-production/references/craft-realism-and-physics.md) · [references/workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md)）：单 SKU 纯净裁剪防克隆副瓶、衬衫平铺↔对镜镜像手性闭环、纯配乐露脸闭口微笑防无声对口型与高频眨眼、硬切前手势提前 `>=0.35s` 收势、跨拍时间窗 `0.00s` 零重叠防同景别跳切、返修前清空旧自检包缓存及 `top 22%` 顶部安全留白。

### Changed
- **四级选型裁决优先级 + 同价汰旧 + 量化动态溢流**（[SKILL.md](skill/ai-video-production/SKILL.md) · [references/capability-routing.md](skill/ai-video-production/references/capability-routing.md)）：确立 `① 本片/单镜物理与合规需求 + 同价新模型淘汰老模型 > ② 动态算力通道避让（优先同宗跨通道） > ③ 同号同类尽量沿用 > ④ 性价比微调` 唯一裁决顺序，淘汰同价老版 `NB 2.1` 默认推荐；补齐共享池忙态阈值（P0 批量在跑或排队 `>=6`）、非急单双方案报价与 `0` 成本池报备直跑边界；单镜时长下限放宽至 `2–5s` 适配 `2s` 精准短镜控费。

## [0.3.0-beta] - 2026-12-11
### Added
- 扩展 [references/model-field-guide.md](skill/ai-video-production/references/model-field-guide.md) 至 **10 大模型家族**：基于官方文档新增 **Runway Gen-4 Turbo / Gen-4.5**（`POST /v1/image_to_video` 固定 `ratio` 像素比白名单、`0.5–2.0` 输入宽高比、`<=1000` 字符纯变化量 4 轨道、`promptExpansionMode` 与单首帧机械边界），并升级本地开源栈至 **Wan 2.2**（`TI2V-5B` / `MoE A14B` 显存档位）与 **LTX-2 / LTX-2.3**（原生音画联合、FL2V、`8n+1` 帧数硬约束、`32/64` 宽高倍数、4–8 句现在时段落语法）；所有未实盘压测条目统一标注 `[待3镜沙盒自测]`。
- 新增 **Iteration 3 专项对照评测**（[evals/evals.json](evals/evals.json) 扩展 Eval 4 国内多平台实拍混剪/静音主图/《广告法》/投后归因 + Eval 5 食品食欲暖光/大件尺度防微缩/英德泰多语出海/Runway 规范，新增 18 项断言，累计 5 用例 45 项断言）：实测 `with_skill` **`18/18 (100.0%)`** vs `without_skill` **`3/18 (16.7%)`**（`+83.3%`），结果归档至 [evals/runs/iteration-3/benchmark.md](evals/runs/iteration-3/benchmark.md)。

### Changed
- 根据 Iteration 3 对照复盘，在 [references/localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md) 补充泰语/阿拉伯语等复杂字形 **HarfBuzz/raqm** 渲染与词边界断行避坑，以及多语 TTS 发单前模型语种覆盖前置核验。
- 更新 [skill/ai-video-production/SKILL.md](skill/ai-video-production/SKILL.md) 模型手册导航摘要（仍严格保持 133 行）与 [AGENTS.md](AGENTS.md)。
- 强化 [tools/validate_skill.py](tools/validate_skill.py) 面向开源公开仓库的脱敏校验：改为通用密钥与本机绝对路径扫描，并支持通过 gitignored 的 `.local-blocklist.txt` 按需加载本地私有黑名单。

## [0.2.0-beta] - 2026-12-11
### Added
- 独立立项为 `ai-video-production-skill` 仓库，分离纯净分发真源（`skill/ai-video-production/`）、回归评估区（`evals/`）与工程工具区（`tools/`、`dist/`）。
- 新增 [references/ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md)：补齐电商 4 大难点品类（服饰 VTON、食品食欲感暖光例外、美妆试色与审核红线、大件家居尺度锚定）、客单价分层、商详 1:1 & 3:4 静音主图规范、投后指标（3s 留存/完播/CTR/CVR）0 成本改片归因矩阵，以及商家实拍丑素材 + AI 混合流。
- 新增 [references/localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md)：补齐国内主流电商平台（抖音/千川、小红书 3:4、淘宝/天猫、视频号、《广告法》红线与中文折行）及多语出海防膨胀爆框本地化规范。
- 新增零第三方依赖全自动校验器 [tools/validate_skill.py](tools/validate_skill.py) 与一键发版打包脚本 [tools/build_release.py](tools/build_release.py)。
- 新增项目接棒总规 [AGENTS.md](AGENTS.md) 与 [README.md](README.md)。

### Changed
- 更新 [skill/ai-video-production/SKILL.md](skill/ai-video-production/SKILL.md) 的描述、按需加载导航表及铁律 5 光影例外说明（纳入食品食欲感受控暖光例外），仍保持精简可控行数。

## [0.1.0-beta] - 2026-12-10
### Changed (Iteration 2 — 27/27 断言实测 100% 通过 vs 基线 3/27)
- **预执行状态卫生**：所有模板中的核验状态字段改为默认 `"PENDING_LIVE_CHECK"` / `false`，防未实测提前置真。
- **防否定句字面泄露**：明确 5 类 AI 假光毒词与变形诱导词连否定式（如 `zero morphing`）也须清零，同步清除模板自身残留。
- **扁平星型母图锚定**：明确同场景首帧固定直连主母图 `K01`（`<=1` 跳，FL2V 尾帧最多 `2` 跳），消除 3–4 跳色温漂移。
- **`provider_config` 自洽与优先级**：禁止悬空未定义后端前缀，新增 `error_classification_precedence` 确保 `safety_policy` 优先于 HTTP `400/422` `invalid_input`，未探雷接口隔离在 `video.sandbox_probe`。
- **9:16 字幕自动折行与诚实计数**：模板新增 `max_width_px: 868` 与 `auto_wrap: true`；错题飞轮明确区分首次观察（`occurrence_count: 1`）与二次固化（`>=2`）。

## [0.0.1-beta] - 2026-12-10
### Added (Iteration 1 — 21/21 断言实测 100% 通过 vs 基线 2/21)
- 从多套真实海外电商短视频与品牌宣传实战体系提炼并完全去业务化，建立 `SKILL.md` + 8 份按需手册 + 7 份标准 JSON/Markdown 模板。
- 建立工具无关的 5 原语 API 适配规范（支持聚合网关、官方 API、MCP、本地 ComfyUI、自定义 REST 及零 API 网页手工交接模式）。
