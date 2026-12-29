# 6 工作模式与三层 JSON 契约

> JSON 结构与校验以模板及 `scripts/postprod_kit.py`（`scaffold` / `plan`）为真源。

## 一、6 大模式（缺约束最多问 `<=3` 句直接开干）

1. **`/create`**：先判形式（纯静图转静图分支（见 [ecom-platform-specs.md](./ecom-platform-specs.md)）），直接给视频方案（单模型/档位 → 分镜 → Prompt → 后期预算）；批量骨架用 `postprod_kit.py scaffold`。
2. **`/probe`**：获批后跑 1-Shot 扣费核账 + 3 镜压测（低档+超分 vs 原生档），定论 `放量采用 / 有条件绕过 / 直接禁用`。
3. **`/fix`**：先定根因 → 优先 0 成本裁窗/改词/拆镜（局部换镜做 4 项横查并按差异触发复审）→ 跨任务复发才固化规则。
4. **`/digest`**：提炼参数与 `DO/DON'T` 并入手册，标出与现规冲突。
5. **`/research`**：只采信官方文档、Release Notes、可复现开源实测与实时 Schema，标日期。
6. **`/init`**：用 `postprod_kit.py scaffold` 初始化工程与错题台账。

## 二、三层数据契约（跨片复用、断点续传、后期 `$0` 重渲）

- **[hero_refs.template.json](../assets/templates/hero_refs.template.json)**：真品无水印原图（`>=600px`，密字 `>=1000px`）、`visual_lock_anchors` 与 `2×` 验字/清仿标（默认 `false`，未实测禁改 `true`）。
- **[storyboard.template.json](../assets/templates/storyboard.template.json)**：
  - 锁 `primary_video_model`、`single_model_lock`、`upscale_plan` 与真实非负 `budget_summary`。
  - **`sourcing_verification`（`--mode project` 必填）**：`direct_brand_or_store` / `cross_market_same_item` / `non_product_exempt`；
    带品填 `verified_product_source_url` 与 ISO-8601 `verified_at`（跨市场同款补异链 `overseas_hot_source_url`、`same_item_visual_match_verified: true` 及实体特征）；
    `non_product_exempt` 禁带 `featured_items`/商品图/商业披露/PDP。
  - `benchmark_template` 核平台主域一致、`views>=10000`（或隐播替代互动）后才置 `pre_shoot_locked`/`heat_verified` 为 `true`；
    `market_context` 覆七维（自然流 `ad_disclosure_tag` 留空 `""`）；`voiceover`/`bgm`/`videos[]` 记词数、非零偏移、`state_delta` 与 `clip_f0_vs_kf`。
- **[assembly_spec.template.json](../assets/templates/assembly_spec.template.json)**：定义 `audio_mode`（含 `silent_pdp`）、`motion_profile`（`standard` | `stop_motion_replica`）、
  分段与 `static_exempt_ranges`（仅单末段 `still_card <=3.0s` + `hard_cut_0f`）、`optics_profile`、`overlays[]`、`audio_mix`；
  配套 [provider_config.template.json](../assets/templates/provider_config.template.json)。
