# 自动化探针复核、9:16 录屏、R128 混音与多语字幕

> **两阶段质检顺序**：**Stage A（光学退化前）**先查冻结/重复/伪动态/动作反转（防 CMOS 颗粒掩盖静帧）。
> **Stage B（封装成片后）**运行 `scripts/postprod_kit.py probe <01_final.mp4> --spec assembly_spec.json` 并生成逐帧审查图（有声 `--spec` 禁叠加 `--silent-pdp`）。
> 基础 CFR/黑帧/L15/L16/LUFS/真峰值由 `postprod_kit.py` 执行；本卡是 PyAV 色度、审查图、录屏、混音与字幕栈单一真源。

## 一、探针外客观判据、PyAV 色度避坑与分片型动态档位

- **画幅、编码与 PyAV `yuv420p` 2×2 色度陷阱**：
  - 核 `rotation==0, SAR==1`、SDR `BT.709`（拦 HDR HLG/PQ）、纯 AI/AI+录屏优先 `24fps` CFR（禁 `24→30` 硬拉），核原镜档位审批。
  - **PyAV `yuv420p` 2×2 色度陷阱**：禁直接 `to_ndarray(format="rgb24")` 或最近邻上采样；**必分离 Y/U/V 平面**，对 U/V 做**双三次（bicubic）**上采样转 BT.709 RGB。
- **画幅黑边与模糊垫边探针（`probe_framing_padding()`，`v1.0.0`，`probe` 输出 `framing_padding` 字段）**：
  - 4 种裁决：`PASS` / `WARN` / `HARD_FAIL` / `INCOMPLETE`（缺依赖、损坏、全黑、全豁免或截断流返 `INCOMPLETE` + `FRAMING_PROBE_INCOMPLETE` 硬阻断）。
  - 扫描深度 `42%`，先按 `rotation`/`SAR` 还原显示尺寸并正确解码 10-bit YUV，覆盖对称/偏心/单侧黑边（含 2.39:1）与硬边/羽化模糊垫边。
  - 自动遮罩白字叠加像素以防高密白字漏检，同时保护单侧浅标题条（带白字）及自然渐离焦纹理不误杀，严守真实时间连续性（清洁帧与黑场均断段）。
- **纯白舞台与绿幕精抠**：纯白舞台优先直出/实拍 `#FFFFFF` 底免绿溢，仅脚底补软遮罩。
  - 绿幕禁硬切与无门控去绿；须 float32 Y/U/V 双三次解帧 + 软抠像（`birefnet-general-lite`）+ 仅门控绿溢像素（`g_ex > 12`）消色，合成 `CRF<=15`。
- **分片型动态探针档位（`standard` vs `stop_motion_replica`）**：
  - 默认 **`standard`** 守 `active_dup_ratio <= 10%` 与冻结 `< 1.5s`，硬拦静态 PPT 与 Ken Burns。
  - 定格/节拍复刻用 **`--motion-profile stop_motion_replica`**（拍内定格 `< 3.0s`、重复 `<= 96%`），合并变化帧验 `>= max(2, floor(0.5×秒数))` 次结构跳变与 `>= 3` 个视觉状态。
  - 硬拦单次渐变、双图往返与纯亮度闪烁，缺结构证据 Fail-Closed 转人工；永不放宽录屏 `>1%` 重复红线。
- **伪动态、反转、过锐与幽灵人声**：
  - 核首尾帧防静图缩放；暗切白加 `blend_4f_dark_to_light`；单向拍防反转；UGC 锐度比 `>2.2x` 报过锐；无口播 AI 切片用 `Faster-Whisper` 扫幽灵人声置 `keep_audio=false`；同源往返缩放计 0 切点。

## 二、逐帧审查图（`review-sheet`）、盲审、差异快审与 8 点速核

- **流式逐帧审查图命令（禁 4 格缩略图糊弄）**：
  - 运行 `scripts/postprod_kit.py review-sheet <final.mp4> --benchmark <bench.mp4> --out-dir <dir> --interval 1.0 --json`。
  - **严格左对标右终片**（`layout="left_benchmark_right_final"`，`<=1.0s` 采样、`<=6` 对/页、`<=600` 样本上限），按时间严格递增合并常规采样 + 尾帧锚点（`max(0, duration-200ms)`）+ 实际最后可解码帧。
  - 产分页 `review_page_*.png` 与 `review_sheet_manifest.json`（含 `manual_review_required: true`、`coverage_complete`、未舍入 `max_sample_gap_s <= 1.0` 与 SHA-256），另配 6fps 条、`6px` 网格与 `2×` 放大图。
  - **退出码**：`0` 覆盖完整；`1` 覆盖不完整（终片/对标缺 PTS、非单调 PTS 或间隔 `>1.0s`）；`2` 非法参数/损坏/0 帧/HDR/超 600 上限/缺依赖或目录提交失败（保留旧版完整证据）。
- **独立双模型逐帧盲审（1 帧硬穿帮即一票否决）**：两组独立视觉模型逐帧挑刺，双方 0 阻塞才放行：
  - ① 异款差异 ② AI 假感（塑料脸/假暖光/融指）③ 偏离对标结构 ④ 丑黑框压主体 ⑤ 音频失真（假音效/死静音/封前超 `-3.5 dBTP` 或封后超 `-2.0 dBTP`）⑥ 死链或文字仿标畸变。
- **差异类型驱动快审（废除“凡 `$0` 微调即免审”）**：
  - 凡动 **价格、SKU、链接、字幕/口播、BGM、配音、时间轴、尾卡或披露** 的 `$0` 改动，**一律重跑对应专项复核**并重绑终片/图卡哈希。
  - 仅经脚本核实上述零变更的纯画质微调（如色温微调/2px 羽化）可走公域快检直呈（核裁剪不切标、无色偏）；**私域/严审管线可对色温与色彩类改动加严为专项复核**。
- **即便分数 `>=90` 仍必核 8 点**：
  1. 机械关节无跳变、无三手/融指；
  2. 局部返修 4 项一致（包装/底座配件/尺码/余件）；
  3. 无过锐/假光/暗切白闪；
  4. 字幕所述动作已发生且零跨拍滞后；
  5. **反自对标**：左路为真实独立对标（禁 RAW vs FX 造假），无黑帧/黑边套壳；
  6. **实证与算术**：全包扫禁词/占位符（仅剔自检行），核组合价尾数；
  7. **反 Ken Burns**：确认全部动态镜无静图缩放冒充；
  8. **单模型与超分**：按 [capability-routing.md](./capability-routing.md) §二核模型数 `== 1`（实拍/录屏可 `0`）与双档超分，超分后按 [craft-realism-and-physics.md](./craft-realism-and-physics.md) §一 `2×` 验字。

## 三、Playwright + Chrome CDP 移动端（9:16）与桌面（16:9）录屏

- **9:16 移动端录屏**：设 `360×640 @3x`（或 `540×960 @2x`）直录 `1080×1920`（`390×844 @2x` 仅 `780×1688`），配移动 UA 与 `is_mobile=True, has_touch=True`；禁 AI 假界面或旧录屏。
- **16:9 桌面录屏**：设 **`1920×1080`**（`@1x` 或 `1280×720 @1.5x`，桌面 UA、`is_mobile=False`），只录单品详情页或演示区，收起无关栏与大促横幅。
- **画幅隔离与三一致**：禁 9:16 与 16:9 垫边/压扁/砍头互转；16:9 字幕避底栏进度条（`y <= 920px`），全画幅录屏核 **SKU/国旗/币种三一致**。
- **零白屏与转码**：CDP `Page.startScreencast` 等 `domcontentloaded` + 目标可见 + 首屏图 `decode()`，预滚防灰块，余弦缓动 + 触控波纹；导 `24/30fps` CFR BT.709 `crf=16`（HDR 先 `zscale/tonemap=hable`）。

## 四、广播级音频母带与多语字幕渲染栈

1. **画音同步、R128 与 `-3.5 dBTP` 编码前压峰余量**：
   - 口播 `1.0x`（上限 `1.10x`），微调 B-roll `dur_s`/`speed`（`0.90–1.10x`）；人声 `75–90Hz` 高通 → 轻压 → **两遍 EBU R128 `loudnorm`（`[-16, -14] LUFS`, `48kHz`）**（`target_lufs_i` 与旧 `target_rms_dbfs` 互斥）。
   - **编码前压峰防 AAC 过冲**：清单声明 **`pre_encode_true_peak_ceiling_dbtp <= -3.5`**，编码前砖墙限幅 `-3.5 dBTP`；封装后对 `.mp4` 内嵌 AAC 复测稳在 `<= -2.0 dBTP`（未舍入有限值，拒 `NaN`/`Inf`）。
2. **BGM 移交与独立商用底线**：
   - BGM 全流程交 **`ai-bgm-production`**，清单同步实际 BGM 文件名与非零偏移；独立使用时 `spark_ads`/`paid_ads` 仅用商用授权曲（硬拦热曲/未知授权），自然流留 `clean_mix.wav` 记 `clean_mix_path`。
   - V2A 与超分仅终剪后单次执行（见 [capability-routing.md](./capability-routing.md) §三）；非静音片铺 `-56 ~ -48 dBFS` Room Tone（`silent_pdp` 跳过）+ 真实/CC0 Foley。
3. **字幕安全区、去黑框与禁内部编码**：
   - 字幕严绑视觉拍 `[t_start, t_end]` 零滞后；核无词中截断/丢空格、无彩色 Emoji 字体时禁原生国旗 Emoji；**严禁烧录不可搜索内部 SKU 编码**（用 `link in bio` 或自然词）。
   - **废除默认丑黑底框**：非 CTA 字幕设 **`full_line_backing: false`**，随对标走 `none` 或 `native_outline`（`auto_wrap: true` + 全画幅纵横安全区含折行底部溢出校验）；仅录屏尾卡按需加轻遮罩不压主体。
4. **渲染栈（零授权风险优先，先跑 `postprod_kit.py env`）**：
   - 简单文字用 `pillow_rgba`/`libass`；阿语 RTL/泰语与动效图文**首选 `$0` HTML/CSS + 无头 Chromium（`chromium_png`）+ PyAV/Pillow**（`<div dir="rtl">`+`<bdi>`+等字体加载）。
   - Remotion 对 `>3` 人商用团队涉商用许可，仅作存量兼容备选；复杂排版工具全缺返回 `manual_cue_only` 禁出乱码。
   - 补帧仅在光学柔化前用 `Practical-RIFE v3.9+`（不跨硬切、不跑密字/机械、`<=1.12x`）；禁用 `Pycaps`、`pyautoflip`、本地 `Real-ESRGAN`、`pyJianYingDraft`。
