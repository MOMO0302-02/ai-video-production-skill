# 6 大工作模式与三层 JSON 语义契约

> JSON 字段结构与校验以模板及 `scripts/postprod_kit.py`（`scaffold` / `plan`）为真源，本卡仅保留工作模式分流与模板未展开的语义约束。

## 一、6 大工作模式（自然语言或 `/指令` 触发）

缺关键约束时最多问 `<=3` 个简短问题直接开干：
1. **`/create`**：先做形式先判（纯静图直转 `ai-image-production`），直接给视频方案（单模型与档位 → 分镜 → Prompt → 后期与预算）；批量 JSON 用 `postprod_kit.py scaffold` 生成骨架。
2. **`/probe`**：先获预算批准再按 [sandbox_probe_template.md](../assets/sandbox_probe_template.md) 跑 1-Shot 扣费暗坑核对 + 3 镜压测（含低档+超分 vs 原生档对照），定论 `放量采用 / 有条件绕过 / 直接禁用`。
3. **`/fix`**：
   - ① 定性根因（Prompt/首帧/模型边界/动作超载；停抽/换模规则见 [capability-routing.md](./capability-routing.md) §二）；
   - ② 最快止血（优先 0 成本裁窗，再改 Prompt/拆镜；局部换镜做 4 项横查并按 [qa-and-postprod.md](./qa-and-postprod.md) §二触发差异复审）；
   - ③ 跨任务复发才固化为常驻规则。
4. **`/digest`**：提炼可执行参数与 `DO/DON'T` 并入对应手册，指出与现行规范的冲突。
5. **`/research`**：只采信官方文档、Release Notes、可复现开源实测与实时 Schema，注明来源与验证日期。
6. **`/init`**：用 `postprod_kit.py scaffold` 初始化工程与项目错题台账。

## 二、三层数据契约语义（核心目的：跨片复用参考、断点续传、后期 0 成本重渲）

- **[hero_refs.template.json](../assets/templates/hero_refs.template.json)**：
  - 真品无水印原图（常规 `>=600px`，密字 `>=1000px`）、`visual_lock_anchors` 与人工 `2×` 验字/仿标状态（**模板默认 `false`，未亲眼实测严禁改为 `true`**）。
- **[storyboard.template.json](../assets/templates/storyboard.template.json)**：
  - 片级锁 `primary_video_model`、`single_model_lock`、`upscale_plan` 与真实非负 `budget_summary`。
  - **`sourcing_verification`（`--mode project` 必填）**：支持 `direct_brand_or_store`、`cross_market_same_item`、`non_product_exempt` 三模式；
    - 带品模式逐 SKU 填 `verified_product_source_url` 与 ISO-8601 `verified_at`；跨市场同款另填异链 `overseas_hot_source_url`、`same_item_visual_match_verified: true` 及实体特征 `same_item_match_features`；
    - `non_product_exempt` 严格禁止出现 `featured_items`、商品参考图、商业披露或销售/PDP 证据。
  - `benchmark_template` 核来源平台与主机一致、`views>=10000`（或隐播替代互动），证据齐备才置 `pre_shoot_locked`/`heat_verified` 为 `true`。
  - `market_context` 覆七维本地化（纯自然流 `ad_disclosure_tag` 留空 `""`）；`voiceover` 记有效窗口与词数；`bgm` 记台账 ID 与非零偏移；`videos[]` 记 `state_delta` 与 `clip_f0_vs_kf`。
- **[assembly_spec.template.json](../assets/templates/assembly_spec.template.json)**：
  - 定义 `audio_mode`（含 `silent_pdp`）、可选 `motion_profile`（`standard` | `stop_motion_replica`）、分段与 `static_exempt_ranges`（仅单末段 `still_card <=3.0s` + `hard_cut_0f`）。
  - 含 `optics_profile`、`overlays[]`、`audio_mix` 与联系表；
  - 配套：[provider_config](../assets/templates/provider_config.template.json) · [manual_webui_brief](../assets/templates/manual_webui_brief.template.md) · [compliance_checklist](../assets/templates/compliance_checklist.template.md)。
