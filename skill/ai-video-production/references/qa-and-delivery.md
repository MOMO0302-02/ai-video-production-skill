# 静图独立 QA、漏斗返修与洁净交付

> 禁套帧率/LUFS/FFmpeg；机检由 `scripts/image_qa_kit.py` 执行，`2×` 验字不可替代。L1/L2/L3 异构盲审见 [qa-and-postprod.md](./qa-and-postprod.md) §二（L3 禁代签 `logo_2x_verified`）。

## 一、5 门禁与核心错误码

1. **EXIF+`sRGB`+`375px`**：EXIF 纠坐标；拦 `CMYK_FORBIDDEN`/`NON_SRGB_ICC_PROFILE`（`--strict-delivery` 拦 `CORRUPT_ICC_PROFILE`）；核 `375px` 可读（`>=4.5:1`）。
2. **纯白底与变体一致**：`RGB(255,255,255)` 拦 `WHITE_BG_IMPURE`；Amazon `>=85%`(`BELOW_AMAZON_85_FLOOR`，推荐 `85–90%`)、通用 `80–88%`；多色尺寸一致（拦 `SIBLING_DIMENSION_MISMATCH`）。
3. **5 区 `2×` 复核**：手指/玻璃折射/金属反射/接触影抠边/全标牌小字；`--zoom-crops`、`--grid`、`--mobile-preview` 须输出交付目录外防自吞（绝不自动置 `logo_2x_verified=true`）。
4. **`6px` 拼板与严检**：`--strict-project` 核溯源实销；`plan`/`--verify-delivery --strict-delivery` 核 1:1 映射、根锚 `asset_sha256`
   及轮播 4 闸（`ASPECT_RATIO_MISMATCH`/`TIKTOK_SAFE_BOTTOM_VIOLATION`/`DUPLICATE_SLIDE_IMAGE`/`BANNED_SUPPLIER_JARGON`）。
5. **回执强绑定**：绑 `image_suite.json` 摘要、渲染器、页序、每页 `SHA-256`、`qa_grid.jpg` 与 `375px` 预览，全过原子替换。

## 二、Wave 1–3、漏斗与目录

- **Wave 1(`$0`)** 改文案/价/披露重算 `375px`；**Wave 2(`$0`)** 转 `sRGB`/修 `#FFFFFF`/重裁；**Wave 3** 辅图锁 `IMG01` 放 `ref[0]`，`IMG01` 损回 `product_refs` 重出（禁 `@shot:IMG01`）横查下游；
  单图 `<=3` 抽/同位 2 连败改路，整套 `<=2` 轮止损。
- **漏斗（单变量 A/B，如 Manage Your Experiments）**：高曝光低 CTR 改主图（占比/角度/套装）；高 CTR 低 CVR 改辅图（尺度/差评反杀/图价一致）。
- **洁净目录（串行升版）**：`01_white_bg/`·`02_hero_scenes/`·`03_pdp_gallery/`·`04_overlays_source/`（无字底图、源稿、`image_suite.json`、`qa_grid.jpg`、`mobile_375_preview.jpg`）。
