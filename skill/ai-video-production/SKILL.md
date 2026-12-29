---
name: ai-video-production
description: >-
  End-to-end, provider-agnostic AI and hybrid e-commerce video production: short-form selling videos
  (including the video branch of hybrid video+carousel suites), video keyframes (K01..Kn), video
  cover/thumbnail, silent dynamic PDP videos (动态商详主图视频), VTON video, live+AI remix,
  multilingual captions/RTL, video screen recording, and postprod QA/revision across global markets
  (TikTok, IG/FB Reels, YT Shorts, Shopee, Lazada, Amazon, Douyin). Covers scripting, storyboarding,
  routing, prompting, budgeting, CFR, framing/padding QA, EBU R128 LUFS, and cultural localization.
  Do NOT use for standalone static e-commerce product image suites (white-background main photos,
  static PDP image galleries, image-only carousels, static posters — use ai-image-production),
  standalone BGM sourcing/licensing/cooldown/music remixing (use ai-bgm-production), or
  internal team admin portals, custom publishing pipelines, and proprietary ops workflows.
metadata:
  version: 0.10.12-beta
  stage: beta
---

# Universal AI Video Production System (Beta)

> **优先级**：`用户本轮要求 > 项目规约 > 私域运维技能 > 本通用默认`。
> 仅管视频及首帧/封面/动态商详 MP4；纯静图转 `ai-image-production`，BGM 全流程转 `ai-bgm-production`。
> 骨架生成与探针见 [scripts/postprod_kit.py](./scripts/postprod_kit.py)。

## 一、冷热导航（按需加载）

| 常用核心 | 专查手册 |
| :--- | :--- |
| [workflow-and-gates.md](./references/workflow-and-gates.md) 流程/爆款/先裁后写/返修 | [archetypes.md](./references/archetypes.md) 5 原型/F1–F6/4 平台原生画幅 |
| [craft-realism-and-physics.md](./references/craft-realism-and-physics.md) 首帧/去假光/FL2V/光学 | [ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) 6 垂类/`silent_pdp`/混剪 |
| [qa-and-postprod.md](./references/qa-and-postprod.md) 探针/画幅/录屏/R128/字幕 | [localization-cn-and-global.md](./references/localization-cn-and-global.md) 全球安全区/节日/语速 |
| [capability-routing.md](./references/capability-routing.md) A/B/C 定级/单模型锁/防雷 | [model-field-guide.md](./references/model-field-guide.md) 在役模型语法与开源栈 |
| 模板：[hero_refs](./assets/templates/hero_refs.template.json) · [storyboard](./assets/templates/storyboard.template.json) · [assembly_spec](./assets/templates/assembly_spec.template.json) · [provider_config](./assets/templates/provider_config.template.json) | [api-adapters.md](./references/api-adapters.md) 通道与账本 · [modes-and-schemas.md](./references/modes-and-schemas.md) 6 模式与契约 |

## 二、独立安全底线（不可降级）

1. **预算审批 + 幂等防双扣 + 零明文密钥**：付费前必报基准+封顶获批；POST 超时锁 `submission_unknown` 禁盲重投；凭据仅走环境变量。
2. **A/B/C 定级 + 双档分辨率 + 单片单模型 + 禁机械 TTS**：
   - `K01` 前按 A/B/C 能力定级并拉 `<=24h` 实时目录做 Top 3 比选；默认原生 `720p`（MiniMax H3 `768P`）或无密字 `480p/540p` + 终剪单次 `1080P` 超分，未批禁直出高清。
   - 终片 AI 镜锁单模型（`model_count == 1`）；首轮硬伤禁同模盲抽，须整片升级或换路；带货口播禁免费机械 TTS，须批走拟真神经配音。
3. **真品保真 + 对标高热 + 广告音频红线**：
   - 真品在售且具原始直链，禁洗白牌并做 `2×` 验字清仿标；`K01` 前锁同平台 `>=10k` 实拍对标、7 维本地化及首帧 6 项洁净门禁。
   - `spark_ads`/`paid_ads` 仅用商用授权音频；自然流留 `clean_mix.wav` 记 `clean_mix_path`。
4. **反假动态 + 原生画幅 + 先剪后配 + 分级盲审**：
   - 禁静默 Ken Burns 与黑边/模糊垫边互转（过 `probe_framing_padding()`）；真 9:16/16:9 录屏核 SKU/国旗/币种三一致；画面禁烧不可搜索内部码。
   - 先逐镜 `clip-triage` 裁黄金窗再看片定字；V2A/超分仅终剪单次执行；按 L1/L2/L3 顺序短接盲审，无视觉能力标 `HUMAN_REVIEW_REQUIRED`。
