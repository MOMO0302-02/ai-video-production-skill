# 探针、录屏、R128、字幕与统一 L1–L3 盲审

> Stage A（光学前）查冻结/重复/反转；Stage B（成片后）跑 `scripts/postprod_kit.py probe <final.mp4> --spec assembly_spec.json`（有声禁叠 `--silent-pdp`）与 `review-sheet`。

## 一、探针判据、画幅与 3 档动态

- 核 `rotation==0, SAR==1`、SDR `BT.709`（拦 HLG/PQ）、`24fps` CFR（仅原生 30/60fps 不可降帧实拍用 30fps）；**PyAV `yuv420p` 禁直转 `rgb24`**，分离 Y/U/V 对 U/V 双三次上采样转 BT.709 RGB。
- **`probe_framing_padding()`**：按 `rotation`/`SAR` 还原显示尺寸，扫黑边与模糊垫边并遮罩白字（缺依赖/损坏拦 `FRAMING_PROBE_INCOMPLETE`）；绿幕 float32 双三次去溢 `CRF<=15`；滤 `.bak`/`_bak`/`r1bak`/`.old`/`.orig`。
- **3 档动态与静态豁免**：`standard`(`active_dup_ratio<=10%`、冻结 `<1.5s`，`static_exempt_ranges` 同覆冻结与重复帧并按 `active_dup_ratio` 判定)；
  `stop_motion_replica`(定格 `<3.0s`、重复 `<=96%`、`>=max(2,floor(0.5×s))` 跳变、`>=3` 状态)；`screen_rec`(允滚动停顿与 0 帧硬切，禁呼吸缩放，拦闪烁)。暗切白用 `blend_4f_dark_to_light`；
  UGC 锐度 `>2.2x` 过锐；AI 无口播镜扫幽灵人声置 `keep_audio=false`。

## 二、产前 CLI 与统一 L1–L3 异构盲审（视/图/音共用）

- **CLI**：`plan --hero/--storyboard/--spec/--provider [--mode template|project]`；`keyframe-gate`；`clip-triage --keyframe <kf>`（5-FPS+`clip_f0_vs_kf`）；
  `probe-pacing <final> [--benchmark <bench>]`；`review-sheet <final> --benchmark <bench> --out-dir <dir> --interval 1.0 --json`（常规 `<=1.0s`+尾帧 `-200ms`，复刻 `0.2s`、`<=6` 对/页）；
  有声片同步跑 `bgm_kit.py mix-check --audio <mp4> --stage post_aac`；`review-gate <critic_a.json> [--critic-b <b.json>] --builder-family <fam> [--layer1-failed]`（Layer 1 硬失败时既有 `APPROVE` 作废）。
- **天然两阶段因果举证（一票否决总分）**：① **选材无字先审** `clip-triage <clip> --storyboard <sb> --video-id <id>`（`causal` 镜出始/中/终+`2×` 放大+`0.2s` 帧条与 F1 警示，早拦废片）；
  ② **成片带字终审** `review-sheet <final> --spec <a> --storyboard <sb> --out-dir <dir>` 置顶因果镜 `0.2s` 帧条并绑成片 SHA-256，经 `review-gate --review-manifest <manifest.json> --final <mp4>`
  核验 `causal_proofs`（四阶段帧秒数单调在镜内+4 项判定）与 `display_audit`（防漏标）；任一失败或偷标即否决（覆盖 `>=80`），遮挡转 `HUMAN_REVIEW_REQUIRED`。
- **L1/L2/L3 异构盲审**：只喂主题、`FORMAT NOTE`、实交文案与参考/审片证据经 `review-gate` 裁决：
  - **L1** `Critic A` 异于 `Builder` 家族，`<80` 或 `p0/p1>0` 短接止损；双过需三方互斥（`minor_notes`/AI 微距公差不拦 `>=80`）；**L2** 零上下文新会话+探针；
    **L3** 标 `HUMAN_REVIEW_REQUIRED`/`HUMAN_LISTENING_REQUIRED`；动价/SKU/链/字/音/轴/尾卡/披露必差异复审重绑哈希。
- **80 分实战标尺与分级**：面向手机端买家，`90–100` 精品可投流、`80–89` 合格可发片（均须 `0 P0 / 0 P1`）、`70–79` 需返修、`<70` 拦截打回；
  **P0**（0 容忍一票否决）=货不对板/多指融指/假物理/虚假实测/乱码/黑边音画硬败；**P1**（70–79）=肉眼出戏的连续性断裂或字画矛盾；
  **Minor**（不降到 80 下、不升格 P1）=AI 微距纹路深浅/密度轻微公差、小五金端帽/挂扣透视微差、合理跳切与文案微调。
- **7 否决、节奏机检与 `>=80` 8 点**：7 否决=异款/假光融指/偏离对标/丑黑框/假音效死静音超峰/死链仿标/无 `0–3s` 钩或 `2–3` 镜慢环绕；
  `probe-pacing` 机检 `PACING_TOO_STATIC`/`SLOW_MOTION_PACING_ALERT`/`SHOT_TOO_LONG_DRAG`（单镜对标加 `--benchmark-single-take`）/`OPENING_HOOK_TOO_STATIC`；
  8 点=无跳变多手/返修 4 项一致/无过锐白闪/字不滞后/真独立对标/无禁词算术对/反 Ken Burns/`model_count==1` 且超分 `2×` 验字。

## 三、CDP 录屏、R128 混音与字幕栈

- **录屏**：9:16 `360×640 @3x`（`540×960 @2x`）`is_mobile=True`；16:9 `1920×1080`（`y<=920`）；核 SKU/国旗/币种三一致；导 `24/30fps` CFR BT.709 `crf=16`。
  7 规：0 帧硬切、主体 `[y=285..1635]` 正文 `>=36px` 避吸顶栏、隐客服窗、零 `...` 且步骤一致、总结卡置末仅真品图、`screen_rec` 关烧录字、报价带时间戳。
- **R128 音频**：VO `<=1.10x`，`75–90Hz` 高通+`ebur128_2pass`（`[-16,-14] LUFS`、`48kHz`，与 `target_rms_dbfs` 互斥）；编码前 `<= -3.5 dBTP`，`.mp4` 复测 `<= -2.0 dBTP`（严档原 PCM 微降重封 `<=3` 轮）；
  非静音铺 `-56~-48 dBFS` Room Tone（`silent_pdp` 跳过）+真/CC0 Foley（`cinema_sfx_only`/`zero_vo_pure_asmr` 禁 BGM）；配乐详规见 [anti-repeat-and-cooldown.md](./anti-repeat-and-cooldown.md)。
- **字幕与渲染**：帧边界吸附消空闪重叠，双行防孤字，禁内部码；非 CTA `full_line_backing: false` 走 `none`/`native_outline`（`auto_wrap: true`）；补时/PDP 尾卡 `<=2.5s`。
  跑 `postprod_kit.py env`：简单字 `pillow_rgba`/`libass`，RTL/泰语/动效 `$0` HTML/CSS+无头 Chromium（`chromium_png`）+PyAV（全缺 `manual_cue_only` 熔断）；
  补帧仅光学前单镜 `<=1.12x`（禁跨切/密字/机械），禁 `Pycaps`/`pyautoflip`/`Real-ESRGAN`/`pyJianYingDraft`。
