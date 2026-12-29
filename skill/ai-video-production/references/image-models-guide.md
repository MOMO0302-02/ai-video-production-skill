# 电商生图模型选型与参数增量

> `last_verified: 2026-12-28`（零静态单价）。模型名仅示例，开工前实拉当日目录/单价/24h 成功率与 Schema
> （落 `live_model_probe.json`，`<=24h` 有效），按期望过审总成本 Top 3 比选，先跑 1 张样图过 QA 再放量。

## 一、按场景选型

| 静图场景 | 推荐家族 | 能力 ID | 切换判据 |
| :--- | :--- | :--- | :--- |
| 白底主图 / 多图锁品 | Nano Banana 3、FLUX.1 Kontext | `image.realism_reflock` | `2×` 验字/抠边不稳切分层像素锁 |
| 透明玻璃 / 反光金属 / 密字包装 | ComfyUI 分层像素锁 | `image.brand_commercial` | 反向蒙版锁原品防变形改字 |
| 无真人脸密字英文 / 信息图 | GPT Image（1.5/2.6）、Ideogram 4.6、NB3 `2K/4K` | `image.dense_text` | NB3 错字升 `GPT Image 2.6`（禁传外部真人脸） |
| 详情长图 / 中文大字 / 微距 | Kling 4.0 Long-Image、Seedream（4.5–5.5） | `image.dense_text` / `image.brand_commercial` | 切片宽 `750/790px`，高 `<=1500px` |
| 多色 SKU / 测款变体 | FLUX 3 Klein、Qwen Image Edit、Ideogram | `image.brand_commercial` | 按单张实扣与一次过审率择优 |
| 氛围大片 / 矢量超分 | MJ v7（`--oref`）、Recraft（SVG/Crisp Upscale） | `image.brand_commercial` | MJ 禁冒充买家秀；超分后 `2×` 验字 |

## 二、静图参数增量与铁律

- **NB3**：`1K/2K`（密字 `2K/4K`），获批 `IMG01` 放 `ref[0]`，`mask_url` 传实底图；**Seedream**：透明底仅 PNG（`5.5` 留意加价）；**FLUX**：`Kontext/Fill` 换景只写环境光位，`Klein` 改字 `enhance_prompt=false`。
- **MJ / Kling / Qwen / ComfyUI**：`MJ v7` `--oref --ow <单整数>`；`Kling Long-Image` 底图零烘焙营销字；`Qwen` 按「保主体→换景→调光」写；`ComfyUI` 免外部费。
- 画幅/分辨率/透明底一律走原生参数不写正文；换色只改指定区域（色名+`#HEX`）锁死其余轮廓与原标；付费前必获预算批准并核幂等账本。
