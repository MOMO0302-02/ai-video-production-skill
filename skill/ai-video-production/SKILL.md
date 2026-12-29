---
name: ai-video-production
description: >-
  Unified, provider-agnostic e-commerce AI & hybrid content production system covering:
  (1) Short-form selling videos, video keyframes (K01..Kn), covers, silent dynamic PDP MP4s
  (动态商详主图视频), VTON, live+AI remix, web screen recording, multilingual captions/RTL,
  CFR/framing/padding QA; (2) Static product image suites — white-background main photos (纯白底主图),
  scene hero images, PDP detail galleries, social carousels (小红书/IG/TikTok/Facebook 纯静图图文轮播
  and video+carousel companions), promo posters, multi-SKU color lock, sRGB/2x QA; (3) BGM sourcing,
  3-tier licensing, per-account no-repeat & 336h cross-account cooldowns, hook detection, vocal
  ducking, and EBU R128 mastering. Do NOT use for internal team admin portals, custom back-office
  publishing pipelines, cloud-phone ops, or proprietary ops workflows (use your private ops skill),
  nor for non-e-commerce general software/text tasks.
metadata:
  version: 0.11.0-beta
  stage: beta
---

# Universal AI E-Commerce Studio (`ai-video-production`, Beta)

> **优先级**：`用户本轮要求 > 项目规约 > 私域运维技能 > 本通用默认`。
> 本技能统一覆盖电商 **视频（含首帧/封面/静音商详 MP4）· 静图与社媒图文轮播 · 配乐授权与混音**；按需只加载对应分支参考卡。

## 一、按需参考导航（三分支按需加载，切勿一次全读）

| 分支 | 常用核心参考卡 | 专查手册 |
| :--- | :--- | :--- |
| **视频与后期** | [workflow-and-gates.md](./references/workflow-and-gates.md) 流程/爆款/先裁后写 · [craft-realism-and-physics.md](./references/craft-realism-and-physics.md) 首帧/去假光/FL2V/光学 · [qa-and-postprod.md](./references/qa-and-postprod.md) 探针/画幅/录屏/R128/盲审 · [capability-routing.md](./references/capability-routing.md) A/B/C/单模型/防雷 | [archetypes.md](./references/archetypes.md) 5 原型/F1–F6/4 平台 · [ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) 6 垂类/`silent_pdp`/混剪 · [localization-cn-and-global.md](./references/localization-cn-and-global.md) 全球安全区/节日/语速 · [model-field-guide.md](./references/model-field-guide.md) 模型语法 · [api-adapters.md](./references/api-adapters.md) 通道账本 · [modes-and-schemas.md](./references/modes-and-schemas.md) 6 模式/契约 |
| **静图与图文** | [composition-and-typography.md](./references/composition-and-typography.md) 构图/去模板/分层像素锁/锁色 · [ecom-platform-specs.md](./references/ecom-platform-specs.md) Amazon/淘天/小红书/IG/FB/TK 规格 · [qa-and-delivery.md](./references/qa-and-delivery.md) 静图 QA/`6px`/`375px`/`2×` | [verticals-and-realism.md](./references/verticals-and-realism.md) 6 静态垂类/图价算术 · [localization-and-benchmark.md](./references/localization-and-benchmark.md) 产前对标/静态本地化/Wave 1–3 · [image-models-guide.md](./references/image-models-guide.md) 生图选型增量 |
| **配乐与音频** | [trending-sourcing-and-licensing.md](./references/trending-sourcing-and-licensing.md) 三级曲库/`168h`/投流硬拦 · [anti-repeat-and-cooldown.md](./references/anti-repeat-and-cooldown.md) 同号禁重/`336h` 冷却/并发锁 · [chorus-cut-ducking-and-qa.md](./references/chorus-cut-ducking-and-qa.md) 副歌/闪避/三段音频 QA | [genre-mood-and-localization.md](./references/genre-mood-and-localization.md) 市场曲风/显式 `role`/节日隔离 · [catalog-and-ledger-schemas.md](./references/catalog-and-ledger-schemas.md) 目录台账契约与错误码 |

- **零依赖 CLI 工具**：[postprod_kit.py](./scripts/postprod_kit.py)（视频规划/探针/画幅/审片图/快筛）、
  [image_qa_kit.py](./scripts/image_qa_kit.py)（静图规划/sRGB/白底/轮播门禁/对账）、[bgm_kit.py](./scripts/bgm_kit.py)（曲库/冷却/副歌/混音）。
- **视频模板**：[hero_refs](./assets/templates/hero_refs.template.json) · [storyboard](./assets/templates/storyboard.template.json) ·
  [assembly_spec](./assets/templates/assembly_spec.template.json) · [provider_config](./assets/templates/provider_config.template.json)。
- **静图与配乐模板**：[image_suite](./assets/templates/image_suite.template.json) · [bgm_catalog](./assets/templates/bgm_catalog.template.json) · [bgm_allocation](./assets/templates/bgm_allocation.template.json)。

## 二、统一安全底线（不可降级）

1. **预算审批 + 幂等防双扣 + 零明文密钥**：一切付费生图/视频/超分/配音/生曲先报基准与封顶获批；POST 超时锁 `submission_unknown` 禁盲重投；凭据仅走环境变量，零落盘。
2. **真品保真 + A/B/C 分级 + 单模型锁 + 静图隔离**：商品必在售且具原始直链，禁洗白牌与假光毒词并做 `2×` 验字清仿标；
   视频 `K01` 前拉 `<=24h` 实时目录做 A/B/C 定级，默认 `720p/768P`（或 `480p/540p`+终剪单次 `1080P`），终片 `model_count == 1`，口播禁机械 TTS；
   纯静图绝不套用帧率/音频/LUFS 探针，必核纯白 `#FFFFFF`、`sRGB`、`375px` 与 `6px` 拼板，营销字走 `$0` 矢量层，禁烧内部码。
3. **版权硬闸 + 防撞冷却 + 分段音频 QA**：`spark_ads`/`paid_ads` 仅放 `commercial_cleared` + `spark_ads_eligible: true`（永不放宽）；
   自然流直混 `organic_trending` 必留 `clean_mix_path`；多键并集去重（`track_id`/`sha256`/`reuse_family_id`/文件名），同号禁重、跨号默认 `336h` 冷却；
   `silent_pdp`/纯 ASMR/无乐口播禁塞 BGM；母带 `<= -3.5 dBTP`，AAC 后 `<= -2.0 dBTP`。
4. **反假动态 + 原生画幅 + 跨模型 L1–L3 盲审**：禁静默 Ken Burns 与黑边/模糊垫边互转（过 `probe_framing_padding()`），先裁黄金窗再定字幕且按对标运镜分流；
   真 9:16/16:9 录屏核 SKU/国旗/币种三一致；L1 顺序短接盲审须制作方与双审方均跨模型家族互斥，
   无视觉/听音能力标 `HUMAN_REVIEW_REQUIRED` / `HUMAN_LISTENING_REQUIRED`。
