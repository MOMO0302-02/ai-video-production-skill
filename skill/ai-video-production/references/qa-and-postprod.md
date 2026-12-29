# 探针复核、录屏、R128 混音与字幕栈

> **两阶段**：Stage A（光学前）查冻结/重复/反转；Stage B（成片后）跑 `scripts/postprod_kit.py probe <01_final.mp4> --spec assembly_spec.json` 与 `review-sheet`（有声 `--spec` 禁叠 `--silent-pdp`）。

## 一、探针判据、PyAV 色度与 3 档动态

- 核 `rotation==0, SAR==1`、SDR `BT.709`（拦 HLG/PQ）、`24fps` CFR；**PyAV `yuv420p` 禁直转 `rgb24`**，须分离 Y/U/V 对 U/V 做 **bicubic** 上采样转 BT.709 RGB。
- **画幅垫边探针（`probe_framing_padding()`）**：`PASS`/`WARN`/`HARD_FAIL`/`INCOMPLETE`（缺依赖/损坏/截断硬拦 `FRAMING_PROBE_INCOMPLETE`）；
  按 `rotation`/`SAR` 还原显示尺寸（含 10-bit），扫 `42%` 捕黑边与模糊垫边并遮罩白字防误杀。
- 绿幕用 float32 双三次解帧 + `birefnet-general-lite` + 仅门控绿溢（`g_ex > 12`），`CRF<=15`；源目录滤 `.bak`/`_bak`/`r1bak`/`.old`/`.orig`。
- **3 档动态**：`standard`（`active_dup <= 10%`、冻结 `<1.5s`）；`stop_motion_replica`（定格 `<3.0s`、重复 `<=96%`、`>= max(2, floor(0.5×s))` 跳变、`>=3` 状态）；
  `screen_rec`（允停顿滚动与 0 帧硬切，禁加呼吸缩放，拦静止闪烁）。
- 暗切白用 `blend_4f_dark_to_light`；UGC 锐度 `>2.2x` 报过锐；无口播 AI 切片用 `Faster-Whisper` 扫幽灵人声置 `keep_audio=false`。

## 二、快筛、逐帧审片与顺序短接盲审

- **产前工具**：`keyframe-gate <img_or_dir> --aspect 9:16 --strip-out <strip.png>` 拦脏首帧；`clip-triage <clip.mp4> --out <triage.png>` 出 5-FPS 条图与 `trim_start_frames`/`trim_end_frames`。
- **流式逐帧审片**：`scripts/postprod_kit.py review-sheet <final.mp4> --benchmark <bench.mp4> --out-dir <dir> --interval 1.0 --json`
  （常规 `<=1.0s` + 切点/尾帧 `-200ms`/末帧，1:1 复刻/抠图/高动态改 `--interval 0.2` 5-FPS；`<=6` 对/页、`<=600` 样本，`review_sheet_manifest.json` 验哈希）。
- **L1/L2/L3 盲审（`Builder`/`Independent Critic A`/`Optional Cross-Model Critic B`）**：仅喂 `video_topic`、`FORMAT NOTE`、实交字幕与参考图。
  - **L1 异构顺序短接**：`Critic A` 须与 `Builder` 异模型家族，拒稿止损；仅 `APPROVE>=90` 且 `p0/p1==0` 调与前两者均异族的 `Critic B`，双过放行；
    **L2**：零上下文异族/独立新会话+探针；**L3**：标 `HUMAN_REVIEW_REQUIRED`。
  - **7 硬否决**：异款 / 塑料脸假光融指 / 偏离对标 / 丑黑框 / 假音效死静音超峰 / 死链仿标 / 无 `0–3s` 钩子或 `2–3` 镜慢动作静物环绕；
    缺陷分 `p0_issues`、`p1_issues`、`minor_notes`（非阻塞不拦 `90+`）。
- **物理节奏与反慢动作门禁**：交付前须跑物理切镜与动态速度探针，硬拦 `PACING_TOO_STATIC`（覆盖 `<65%` 或 `<4` 镜）、
  `SLOW_MOTION_PACING_ALERT`（`<55%` 对标）、`SHOT_TOO_LONG_DRAG`（单镜 `>3.5s`，对标本身单镜豁免）与 `OPENING_HOOK_TOO_STATIC`（前 `3s` 过静）。
- **差异复审**：动价格/SKU/链/字幕/口播/BGM/配音/时间轴/尾卡/披露的 `$0` 改动一律重跑专项复核并重绑哈希。
- **`>=90` 必核 8 点**：① 无关节跳变/多手 ② 局部返修 4 项一致 ③ 无过锐/白闪 ④ 字幕不滞后 ⑤ 左路真独立对标 ⑥ 无禁词占位且算术无误 ⑦ 反 Ken Burns ⑧ `model_count==1` 且超分 `2×` 验字。

## 三、Chrome CDP 录屏、R128 混音与字幕栈

- **录屏**：9:16 `360×640 @3x`（`540×960 @2x`）`is_mobile=True`；16:9 `1920×1080` `is_mobile=False`（字幕 `y<=920`）；禁互转垫边，核 SKU/国旗/币种三一致；导 `24/30fps` CFR BT.709 `crf=16`。
  网页 7 规：0 帧硬切、主体落 4:5 `[y=285..1635]` 正文 `>=36px` 避吸顶栏、隐客服窗、零 `...` 且步骤一致、总结卡置末仅贴真商品图、`screen_rec` 关烧录字、报价绑时间戳。
- **音频母带**：口播 `<=1.10x`，`75–90Hz` 高通 + 两遍 `loudnorm`（`[-16, -14] LUFS`, `48kHz`，`target_lufs_i` 与 `target_rms_dbfs` 互斥）；
  编码前砖墙 **`<= -3.5 dBTP`**，封 `.mp4` 后 4× 复测（通用 `<= -2.0 dBTP`，严档过冲从原 PCM 微降无损重封 `<=3` 轮）。
  BGM 见 [trending-sourcing-and-licensing.md](./trending-sourcing-and-licensing.md)（独立使用时投流仅商用曲，自然流留 `clean_mix_path`）；非静音铺 `-56 ~ -48 dBFS` Room Tone（`silent_pdp` 跳过）+ 真/CC0 Foley。
- **字幕与渲染栈**：帧边界吸附消空闪重叠，双行防孤字，禁烧内部 SKU 码；非 CTA 设 **`full_line_backing: false`** 走 `none`/`native_outline`（`auto_wrap: true`）；补时/PDP 尾卡均 `<=2.5s`。
  先跑 `postprod_kit.py env`：简单字 `pillow_rgba`/`libass`，RTL/泰语/动效首选 `$0` HTML/CSS + 无头 Chromium（`chromium_png`）+ PyAV（全缺 `manual_cue_only`）；
  补帧仅光学前 `Practical-RIFE v3.9+`（`<=1.12x`），禁 `Pycaps`/`pyautoflip`/`Real-ESRGAN`/`pyJianYingDraft`。
