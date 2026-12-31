# 流程、6 模式、爆款对标与契约

> 轻量直出；复杂 FL2V/高客单(`>=$50/¥300`)/强 IP/跨国母片/批量用三层 JSON（`postprod_kit.py scaffold/plan`）。

## 一、6 模式（缺条件最多问 `<=3` 句开干）

- **`/create`** 判形式→单模/档位→分镜→Prompt→预算；**`/probe`** 获批 1-Shot 核账+3 镜压测定 `采用/绕过/禁用`；**`/fix`** 定根因→优先 `$0` 裁窗/改词/拆镜（换镜横查 4 项+差异复审）；
  **`/digest`** 提 `DO/DON'T`；**`/research`** 只信官方文档/实测标日期；**`/init`** 建骨架与错题台账。

## 二、Step 1：产前定基（视/图共用）

0. **形式先判**：视频 / 纯静图（[ecom-platform-specs.md](./ecom-platform-specs.md)）/ 双发（共享 `hero_refs`）；**无挂链清单干货/养护/尺寸表锁图文**，视频留强动作与录屏。
1. **海外热品+高热对标→在售 1:1 真同款直链**：禁沿用旧排期；外形/反光/刻字/配件 1:1 一致（参考图未确认配件禁入分镜），死链异款即换品；
   原图无水印 `>=600px`（密字 `>=1000px`），提 `visual_lock_anchors`。
2. **账号锚定+动作兼容（`K01`/`IMG01` 前）**：锁真人占比/房景/光影；**精密手工（卡扣/拉链/抽屉/套袋/齿轮）缺实拍换展示对标或转 C 档图文**。
   - 视频抓近 90d（冷门 180d）同平台竖屏实拍 `views>=10k`，落 `bench_norm.mp4` + `benchmark_template.json`；静图验社媒 `>=10k` 或实销写 `benchmark_notes`；登录墙交人工；
     回退国内 100% 重拍清 UI；提 1–3 痛点；双冷设 `cold_sku_swap_candidate=true`。
   - **1:1 复刻**：保画幅裁尾卡；高难动作原生生成（头顶 `<=16px`/鞋底 `<=10px`）；防抖避贴字（`<=2px`）；用 `review-sheet` 左右审。
3. **定级与本地化**：7 维 `market_context`（[localization-cn-and-global.md](./localization-cn-and-global.md)）+ A/B/C + `<=24h` `live_model_probe.json`（[capability-routing.md](./capability-routing.md)）。

## 三、Step 2–3：先图后片、先裁后写、返修与契约

1. **首帧与隔离**：`K01` 放 `ref[0]`（`<=2` 跳）；I2V 前跑 `postprod_kit.py keyframe-gate`，核同房同白平衡、顶空 `>=15%`、相邻禁重底图；
   路径含 `<project>/<video_id>/<shot_id>_<media_sha256>`，出片跑 `clip-triage <clip> --keyframe <kf> --out <png>` 机检 `clip_f0_vs_kf`；单拍 `2–5s` 单动作；复用旧片核同源保 `model_count==1`。
2. **先 `clip-triage` 筛裁+反慢动作→再定字**：带货排「`0–2.5s` 钩子→硬演示→快切→特写→结果」**`>=4` 镜（`1.2–2.8s`/镜，上限 `3.5s`）**，禁 `2–3` 镜慢环绕；
   慢镜 `1.15–1.45x` 提速+0 帧硬切（景别差 `>=15%`）；**对标本身单镜走秀/静机位/移镜严格对齐不强拆**。
  无字 `clip-triage` 验通物理再定字：① `0–2.5s` 抛痛点/结果（禁无字无声或首句只念 `#ad+品名`，披露首帧+带价尾卡可见）
  ② 承诺数 `N` 一致 ③ 文案不越出已证 `state_delta`，清旧轮播词。
3. **后期与返修**：0 帧硬切→AI 镜 26mm 柔化→花字→锁帧单次 V2A/超分→R128 与幽灵人声排查（[qa-and-postprod.md](./qa-and-postprod.md)）。
   重试落 `retry_diagnosis` 禁同输入盲重投；Wave 1 文案→Wave 2 重裁花字→Wave 3 换镜（横查包装/底座/尺码/余件+差异复审），整片 `<=2` 轮止损；升版原子同步 **期号/清单/实播 BGM/链接**。
4. **四层 JSON 联合机检（`$0`）**：离线草案或未实核在售链/热榜数据时**只跑** `postprod_kit.py plan --hero <h> --storyboard <sb> --spec <a> --provider <p> --mode template --json`
   （`hero_refs.updated_at` 填当日 ISO 日期；
   未核 URL/日期留空、互动留 `null`、`suitability_status` 留 `PENDING`、`brand_text_2x_verified`/`in_stock_verified` 留 `false`，**禁编造 URL/播放量/切点或改 `true`/`PASS` 凑 `--mode project`**）；
   `detected_cuts_s` 直取 `probe-pacing` 的 `orig_cut_times_s`；`storyboard.videos[*].duration_s` 记原始源片长、`assembly_spec.segments[*].dur_s` 记剪辑成片长；免品禁商品图/披露/PDP，末段 `still_card<=3.0s`+`hard_cut_0f`。
