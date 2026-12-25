# 自动化探针复核、9:16 录屏、R128 混音与多语字幕

> **两阶段质检顺序**：**Stage A（光学退化前）**先查冻结/重复/伪动态/动作反转（防时变 CMOS 颗粒掩盖静帧）；**Stage B（封装成片后）**运行 `scripts/postprod_kit.py probe <01_final.mp4> --spec assembly_spec.json` 并补看关键帧（有声 `--spec` 禁叠加 `--silent-pdp`）。基础 CFR/黑帧/L15/L16/LUFS/真峰值探针阈值由 `postprod_kit.py` 自动执行，本卡聚焦探针外人工判据、录屏与混音/字幕渲染栈。

## 一、探针外必查客观/视觉判据

- **画幅与编码自洽**：确认 `rotation==0, SAR==1`、SDR `BT.709`（拦截未映射 HDR HLG/PQ）、纯 AI/AI+录屏优先 `24fps` CFR（禁 `24→30` 硬拉）；另须人工核查原镜生成档位与审批记录（不可仅凭成片像素反推）。
- **伪动态、反转、过锐与幽灵人声**：静图缩放平移（Ken Burns）须人工对照首尾帧与原图复核，无真实主体位移即判失败；暗切白防闪白加 `blend_4f_dark_to_light`；单向拍防光流回撤反转；UGC 锐度比 `>2.2x` 报过锐；无口播 AI 切片用 `Faster-Whisper` 扫到幽灵人声置 `keep_audio=false`；同源往返缩放计 0 有效切点。

## 二、人工验片与防“92 分放水” 8 点速核

独立验片仅交无辩解证据包：**连续 6fps 动作帧条（`±0.5s`）、`6px` 间距全时序网格、三方真品对照卡，以及露脸/包装印字（含漏标实物）/非目标配饰仿标的 `2×` 局部放大图**。即便分数 `>=90` 仍必核：
1. 机械关节无跳变、无三手/融指畸变；
2. 局部返修 4 项一致（包装/底座配件/尺码/余件）；
3. 无过锐/假光/暗切白闪；
4. 字幕所述动作肉眼已发生且零跨拍滞后；
5. **反自对标**：验证左右分屏左路为真实独立对标（拦截 RAW vs FX 同源造假），无黑帧/横屏黑边套壳；
6. **实证与算术**：全包文本扫禁词/占位符（仅剔除模板示例自检行），核组合价上下限尾数；
7. **反 Ken Burns 静默降级**：确认全部动态镜无失败后静默换静图缩放；
8. **单模型与双档超分**：含 AI 视频镜成片核模型数 `== 1`（纯实拍/录屏可为 `0`），确认符合 `720p/768P` 或无密字 `480p/540p` + 终剪单次 `1080P` 超分（超分后补 `2×` 验字）。

## 三、Playwright + Chrome CDP 9:16 移动端录屏

- **真实视网膜视口**：设 `viewport = 360×640, device_scale_factor = 3`（或 `540×960 @2x`）直录 `1080×1920`（`390×844 @2x` 仅 `780×1688`），配真实移动 UA、`is_mobile=True, has_touch=True`；严禁 AI 伪造界面或复用低清旧录屏。
- **零白屏与转码**：用 CDP `Page.startScreencast`，等 `domcontentloaded` + 目标元素可见 + 首屏图 `decode()`（勿死等 `networkidle`），预滚防懒加载灰块，余弦缓动滚屏 + 触控波纹，导 `24fps`/`30fps` CFR BT.709 `crf=16`；真机 HDR 录屏先 `zscale/tonemap=hable` 映射 BT.709 SDR。

## 四、广播级音频母带与多语字幕渲染栈

1. **画音同步与 R128**：口播 `1.0x`（上限 `1.10x`），微调 B-roll `dur_s`/`speed`（`0.90–1.10x`）卡词；人声 `75–90Hz` 高通 → 轻压 → **两遍 EBU R128 `loudnorm`（`[-16, -14] LUFS`, `48kHz`）→ `<= -2.0 dBTP` 砖墙限幅**（`target_lufs_i` 与旧 `target_rms_dbfs` 互斥）。
2. **BGM 移交与视频侧音频硬规**：BGM 选曲/版权/冷却/闪避/声学 QA 统一交 **`ai-bgm-production`**，清单同步实际 BGM 文件名与非零偏移。视频侧保留：**V2A 拟音与云端 `video/upscale` 仅在终剪锁帧后单次执行**；非静音片铺 `-56 ~ -48 dBFS` 立体声 Room Tone（`silent_pdp` 跳过）+ 真实/CC0 Foley。
3. **字幕锚定、遮罩与内嵌录屏**：严格绑定视觉拍 `[t_start, t_end]` 零跨拍滞后；逐帧核无词中截断、无动效丢空格、无彩色 Emoji 字体时禁用原生国旗 Emoji；网页录屏叠加标题/尾卡必加半透明暗色遮罩（scrim）且不遮挡商品核心部件与织标；**内嵌录屏逐帧核对目标 SKU、国旗与币种三一致**。
4. **渲染栈与排除工具（先跑 `postprod_kit.py env`）**：简单文字用 `pillow_rgba`/`libass`；复杂排版（阿语 RTL / 泰语声调）按 `pillow_raqm`（泰语+PyThaiNLP+行高 `>=1.35×`）→ `libass` → `chromium_png`/`remotion`（`<div dir="rtl">`+`<bdi>`+等待字体加载）→ 全缺返回 `manual_cue_only` 禁出乱码。对齐实拍需补帧仅在光学柔化前用 `Practical-RIFE v3.9+`（不跨硬切、不跑密字/机械、不超 `1.12x`）。不纳入默认栈：`Pycaps`、`pyautoflip`、本地 `Real-ESRGAN`（易过锐，区别于终剪单次云端 `video/upscale` `1080P`）、`pyJianYingDraft`。
