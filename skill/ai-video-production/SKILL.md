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
  version: 0.12.0-beta
  stage: beta
---

# Universal AI E-Commerce Studio (`ai-video-production`, Beta)

> **优先级**：`本轮要求 > 项目规约 > 私域技能 > 本默认`。按任务只读对应分支卡；
> **CLI 仅跑 `--help`/子命令（禁读 `scripts/*.py` 源码），JSON 必过 `plan`（未实核外链/数据只跑 `--mode template` 留空/`false`，禁编造凑 `--mode project`）**。

## 一、11 卡按需导航与内置工具

| 分支 | 参考卡（唯一真源） | CLI 与模板 |
| :--- | :--- | :--- |
| **视频与共通** | [workflow-and-gates.md](./references/workflow-and-gates.md) 流程/6模式/爆款/契约 · [craft-realism-and-physics.md](./references/craft-realism-and-physics.md) 首帧/防假光/FL2V/光学 · [qa-and-postprod.md](./references/qa-and-postprod.md) 探针/录屏/R128/统一L1–L3 · [capability-routing.md](./references/capability-routing.md) 11能力/A-B-C/计费/API · [model-field-guide.md](./references/model-field-guide.md) 图视模型语法 · [archetypes.md](./references/archetypes.md) 原型/4平台/6垂类/`silent_pdp` · [localization-cn-and-global.md](./references/localization-cn-and-global.md) 全球本地化/RTL/WPM | [postprod_kit.py](./scripts/postprod_kit.py) (`plan`/`probe`/`probe-pacing`/`clip-triage`/`keyframe-gate`/`review-sheet`/`review-gate`) · [hero_refs](./assets/templates/hero_refs.template.json) / [storyboard](./assets/templates/storyboard.template.json) / [assembly_spec](./assets/templates/assembly_spec.template.json) / [provider_config](./assets/templates/provider_config.template.json) |
| **静图与图文** | [ecom-platform-specs.md](./references/ecom-platform-specs.md) 平台规格/去模板/分层锁/锁色 · [qa-and-delivery.md](./references/qa-and-delivery.md) 静图5门禁/漏斗/目录 | [image_qa_kit.py](./scripts/image_qa_kit.py) · [image_suite](./assets/templates/image_suite.template.json) |
| **配乐与音频** | [anti-repeat-and-cooldown.md](./references/anti-repeat-and-cooldown.md) 三级曲库/`168h`/投流硬拦/`336h`/锁 · [chorus-cut-ducking-and-qa.md](./references/chorus-cut-ducking-and-qa.md) 副歌/闪避/三段音频QA/7市场 | [bgm_kit.py](./scripts/bgm_kit.py) · [bgm_catalog](./assets/templates/bgm_catalog.template.json) / [bgm_allocation](./assets/templates/bgm_allocation.template.json) |

## 二、4 条不可降级底线

1. **先批预算 + 幂等 + 零明文**：付费先报封顶获批；POST 超时锁 `submission_unknown` 禁重投；凭据仅走环境变量。
2. **真品单模 + 静图隔离**：在售实物直链+`2×` 验字清仿标；视频 `<=24h` 目录定 A/B/C、默认 `720p/768P`、`model_count==1`、禁机械 TTS；静图禁套帧率/LUFS，核 `#FFFFFF`/`sRGB`/`375px`/`6px`，字走矢量层。
3. **版权硬闸 + 防撞**：投流仅 `commercial_cleared`+`spark_ads_eligible:true`；自然流 `organic_trending` 留 `clean_mix_path`；多键去重+同号禁重+`336h`；`silent_pdp`/ASMR/无乐口播禁 BGM；`-3.5/-2.0 dBTP`。
4. **原生画幅 + 异构盲审**：禁 Ken Burns 与垫边（过 `probe_framing_padding()`），先裁窗再定字并按对标运镜分流；录屏核三一致；
  L1 三方跨模型家族互斥，缺感知标 `HUMAN_REVIEW_REQUIRED`/`HUMAN_LISTENING_REQUIRED`。
