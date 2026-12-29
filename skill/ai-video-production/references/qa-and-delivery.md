# 静态商品图独立 QA 与洁净交付

> 绝不套用帧率/音频/LUFS/FFmpeg；自动化见 `scripts/image_qa_kit.py`，人工 `2×` 验字不可替代。

## 一、5 大独立 QA 门禁

1. **EXIF 坐标系 + `sRGB` + `375px`**：按 EXIF 纠正坐标系校验尺寸/拼板/`2×`；硬拦 `CMYK_FORBIDDEN`/`NON_SRGB_ICC_PROFILE`（`--strict-delivery` 拦 `CORRUPT_ICC_PROFILE`）；全量含文案图与轮播核 `375px` 可读（`>=4.5:1`）。
2. **白底占比**：`RGB(255,255,255)` 零灰雾透明边；**Amazon `>=85%`（推荐 `85–90%`）、通用 `80–88%`** + 柔接地影。
3. **5 高危区 `2×` 复核**：① 手指 ② 玻璃折射 ③ 金属反射 ④ 接触影抠边 ⑤ 全标牌小字（含 `has_brand_text=false`）；
   `--zoom-crops <qa_dir>` 在交付目录外生无损 `2×` 图（绝不自动置 `logo_2x_verified=true`）；核 1:1 真同款、清仿标、底卡不压件、零内部 SKU 码。
4. **`6px` 拼板与严检**：`6px` 拼板查色温/光位/影向/比例/件数；`--strict-project` 核 `sourcing_verification` 与热度实销；`--verify-delivery --strict-delivery` 强核 1:1 映射与根锚图 `asset_sha256`；
   社媒轮播机检 3 硬门禁：画幅锁定（`tiktok_carousel` 非 `9:16` / `fb_carousel` 非 `4:5` 或 `1:1` 拦 `ASPECT_RATIO_MISMATCH`）、套内 `SHA-256` 查重（`DUPLICATE_SLIDE_IMAGE`）与铺货自爆词拦截（`BANNED_SUPPLIER_JARGON`）。
5. **回执与源清单绑定**：一次性强绑定 `image_suite.json` 摘要、回执、渲染器、页序、每页 `SHA-256`、`qa_grid.jpg` 与 `375px` 预览；禁空页/重页/未登记图，全过后再原子替换。

## 二、分级盲审、止损与洁净目录

- **L1/L2/L3 异构盲审（`Builder`/`Critic A`/`Critic B`）**：L1 须跨模型家族互斥（审稿方与制作方及双审间均异族），顺序短接对照参考图/`6px`/`375px`/`--zoom-crops` 双过放行；
  L2 零上下文独立挑刺+`image_qa_kit.py`；L3 禁代签 `logo_2x_verified`，标 `HUMAN_REVIEW_REQUIRED`；缺陷分 `p0_issues`/`p1_issues`/`minor_notes`（非阻塞不拦 `90+`）。
- 单图 `<=3` 抽/同位 2 连翻改路，整套 `<=2` 轮；双发共享 `hero_refs` 独立验静图（核 TikTok 底 `384px`/右 `15%`/`safe_bottom >= 180px`）。
- **目录（串行升版禁覆写）**：`01_white_bg/` · `02_hero_scenes/` · `03_pdp_gallery/` · `04_overlays_source/`（无字底图、源稿、`image_suite.json`、`qa_grid.jpg`、`mobile_375_preview.jpg`）。
