# 产前对标、静态本地化与 Wave 1–3 返修

> 跨国节点、RHD/LHD、单制式与披露见 [localization-cn-and-global.md](./localization-cn-and-global.md)。

## 一、热品真同款对标（`IMG01` 前）

- 禁照搬旧排期；先找目标国近期热品与高热对标（社媒 `>=10k`/电商实销），再反找今日在售 **1:1 真同款直链**（外形/反光/刻字位/配件一致）；死链异款即换品。
- 评论提炼 2–3 顾虑落入辅图 2–4 或轮播；汰水印与低分图（常规 `<600px`/密字 `<1000px`）；遇登录墙交人工扫码；双端无需求证置 `cold_sku_swap_candidate=true` 换品。

## 二、静态本地化与 Wave 1–3 返修

- `benchmark_notes` 记 URL 与痛点；上架日 `+7–21` 天核截单，过日清零圣诞装饰；非美全公制、单图单币种、车载锁 RHD/LHD、商业海报显眼披露。
- 用 `$0` **HTML/CSS + Chromium + Pillow** 渲多语图文：`DE/RU/FR/ES` 预留 `+20–35%` 膨胀、`AR` `dir="rtl"`+`<bdi>`、`TH` 行高 `>=1.35`；无 Raqm 且无 Chromium 返 `fail_closed_refuse`。
- **Wave 1（`$0`）**：改文案/价格/披露重跑算术与 `375px`；**Wave 2（`$0`）**：重裁/白底修至 `RGB(255,255,255)`/调色；
  **Wave 3**：辅图锁获批 `IMG01` 放 `ref[0]`，`IMG01` 损须回 `product_refs` 重出（禁 `@shot:IMG01`）并横查下游。
- 高曝光低 CTR 改主图（占比 `>=85%`/光影），高 CTR 低 CVR 改辅图（尺度/差评反杀/图价一致），A/B 每次仅改 1 变量。
