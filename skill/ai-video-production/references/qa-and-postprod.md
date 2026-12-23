# 自动化探针阈值、9:16 录屏、R128 混音与多语字幕

> **两阶段质检顺序**：**Stage A（光学退化前）**在施加 26mm 柔化与 CMOS 颗粒前先查冻结/重复/伪动态/单向反转（防时变颗粒掩盖静帧）；**Stage B（封装成片后）**运行 `scripts/postprod_kit.py probe <01_final.mp4> --spec assembly_spec.json` 并补看关键帧（有声 `--spec` 不能叠加 `--silent-pdp`）。

---

## 一、Layer 1 客观探针阈值

| 检测维度 | 检测逻辑与阈值 | 执行载体 |
| :--- | :--- | :--- |
| **画幅 / CFR / 色域 / 时长** | 9:16 竖屏 `>=720×1280`、`1:1` 商详 `1080×1080`、`3:4` 商详/小红书 `1080×1440`，均与 `--spec` 宽高/FPS/时长一致（另核原始生成档位与审批，不可仅凭成片尺寸反推）；**逐帧 PTS 间隔 CFR 抖动检查**；**色域 SDR 检查**（拦截未映射 BT.709 的 HDR HLG/PQ）；`frame_count >= 2` 且 PTS 严格递增。纯 AI/AI+录屏优先 `24fps` CFR，禁 `24→30` 重帧硬拉 | `postprod_kit.py` 内置 + `ffprobe` 查 `rotation==0, SAR==1` |
| **黑帧（Normal / Strict）** | 4× 下采样灰度均值：`normal` `<5.0` 硬拦 / `<8.0` 告警；`strict` `<8.0` 硬拦 / `<12.0` 告警 | `postprod_kit.py` 内置 |
| **L15 冻结与 L16 重复帧** | L15（4× MAD `<0.35`）：非豁免连续 `>=0.6s` 告警、`>=1.5s` 硬拦（24fps 36 帧=`1.5000s`）。L16（8× MAD `<0.25`）：`active_dup_ratio >2.5%` 留意、`>5%` 告警、`>10%` 硬拦（真网页录屏要求 `<=1%`；禁 `stretch>1.12x`）。两者共用 `static_exempt_ranges`（仅限单个末段独立静态卡 `<=3.0s` + 前接 `hard_cut_0f`，保留上报 `raw_dup_ratio`）；静图缩放平移（Ken Burns 伪动态）须人工对照首尾帧与原图复核，无真实主体位移即判失败 | `postprod_kit.py` 内置 + 人工补看伪动态 |
| **音频峰值、静音与 LUFS** | 重混前原始声道测 `sample_peak` + `ebur128` 响度 + FIR 冲洗 4× 真峰值（`silent_pdp` 若带音轨仍必测：`sample_peak>=1e-6` 或 `LUFS>-70` 硬拦，纯数字静音告警，无音轨直接通过）；含音轨核 `audio_coverage_sync`（起播延迟与覆盖率）；非静音片禁止纯数字静音（`sample_peak<1e-6` 或 `LUFS<=-70`）；`sample_peak >= 0.995`（含 S16 `-32768` 负满幅）或真峰值 `>-1.0 dBTP` 硬拦；目标 `[-16, -14] LUFS`（plan `[-18, -13]`，probe `[-20, -12]`），真峰值 `<= -2.0 dBTP` | `postprod_kit.py` 内置 |
| **闪白、动作反转、锐度与伪正弦音** | 段内亮度骤跳 `>45` 或孤立尖峰 `>35` 拦截（暗切白加 `blend_4f_dark_to_light`）；单向拍 9×9 光流回撤 `>=20px` 且回撤比 `>=20%` 拦截；UGC 锐度比 `>2.2x` 报过锐；`AUDIO_SINE` 窄峰占比 `>75%` 硬拦；无口播 AI 切片用 `Faster-Whisper`（int8 + VAD）扫到幽灵人声则置 `keep_audio=false` | 可选脚本 / 人工核看 |
| **节奏、假切与字幕避让** | 信息流示范拍 `1.2–2.5s`（无新信息 `>3.5s` 告警，商详/微距 `<=4.0s`）；同源往返缩放计 0 有效切点，并核查无后半段机械放大重复前半段动作或时间线倒流；9:16 字幕 `y_px` + 实际行数行高不溢出底边 `y_max_916`，不挡主体主标与眼额 | `postprod_kit.py plan` + 人工核看 |

---

## 二、验片与防“92 分放水”要点

- 送审前先完成逐镜 12–16 帧快筛排雷；需要独立验片时，仅给评审看无制作者辩解的证据包：**连续 6fps 动作帧条（`±0.5s` 共 ~7 帧）、全时序网格（`tile_gap_px: 6` 防串边）、三方真品对照卡，以及露脸、包装/机身印字（含漏标实物）与非目标配饰仿标的 `2×` 局部放大图**。
- 哪怕分数 `>=90` 仍一眼复核 8 点：① 机械关节无跳变、无三手/融指畸变；② 局部返修 4 项一致；③ 无过锐/假光/暗切白闪；④ 字幕所述动作肉眼已发生且未跨拍滞后；⑤ **反自对标与结构对齐**：左右分屏对比片验证左路对标与右路成片画面独立（拦截同源裸片 vs 后期片造假），排查对标黑帧与横屏黑边套壳，确认动作链确按爆款骨架演进；⑥ **合规扫描与事实/算术复核**：扫描覆盖真实发帖文案、标题、口播与画面字幕（仅剔除模板示例自检行），实证声明、占位符与组合价尾数核验按 `localization-cn-and-global.md` §七执行；⑦ **反 Ken Burns 静默降级**：核查全部动态镜头均无失败后静默替换为静态图片缩放平移（遇失败须按流程改路或审批）；⑧ **单模型锁与双档超分核验**：仅对含 AI 生成视频镜头的成片核实 AI 视频模型数 `== 1`（或存有合规例外审批留档；纯实拍或纯真实录屏允许模型数为 `0`），并核实原镜生成档位符合 `720p/768P` 或无密字 `480p/540p` + 终剪后单次 `1080P` 超分（未批无原生 `1080p+`），超分后补做 `2×` 印字与材质复核。

---

## 三、Playwright + Chrome CDP 9:16 移动端录屏

1. **视网膜视口与真实录屏验收**：设 `viewport = 360×640, device_scale_factor = 3`（或 `540×960 @2x`）直接录出 `1080×1920`（注意 `390×844 @2x` 只有 `780×1688`），配真实移动端 UA、`is_mobile=True, has_touch=True`；交付前实测采集文件满足目标画幅与清晰度（不复用低清旧录屏，严禁 AI 伪造网页/APP 界面）。
2. **零白屏与帧率**：用 CDP `Page.startScreencast` 采帧；等 `domcontentloaded` + 目标元素可见 + 首屏图片 `img.complete && img.naturalWidth > 0 && img.decode()`（勿死等 `networkidle`）；预滚列表防懒加载灰块，用余弦缓动滚屏 + 触控波纹，导出 `24fps` 或 `30fps` CFR BT.709 `crf=16`（纯 AI+录屏优先 `24fps`）。
3. **真机 HDR 录屏转码**：手机 HDR（HLG/PQ）先用 `zscale=t=linear:npl=100,tonemap=hable:desat=0,zscale=p=709:t=709:m=709` 映射至 `BT.709 SDR` 再定为 CFR。

---

## 四、广播级音频母带与多语字幕渲染栈

1. **画音同步与 R128 总线**：口播保持 `1.0x`（上限 `1.10x`），留辅音安全余量；微调 B-roll `dur_s` 与 `speed`（`0.90–1.10x`）卡词。人声走 `75–90Hz` 高通 → 轻压 → **EBU R128 两遍 `loudnorm`（第 1 遍测 `measured_*`，第 2 遍 `linear=true` 锁 `[-16, -14] LUFS`、`aresample=48000`）→ `<= -2.0 dBTP` 砖墙限幅**（`target_lufs_i` 与旧 `target_rms_dbfs` 互斥，两套口径不可混用）。
2. **BGM 移交与视频侧音频硬规（先剪后配 V2A/超分 + Room Tone）**：BGM 选曲、版权门禁（自然流直混 vs 付费广告硬拦）、同号永久防重/跨号冷却、副歌切点、人声闪避（含带唱词深压与避让）及单声道叠减/相位 QA 统一转 **`ai-bgm-production`**（`references/anti-repeat-and-cooldown.md`、`references/chorus-cut-ducking-and-qa.md`、`references/trending-sourcing-and-licensing.md`），清单同步实际 BGM 文件名与非零跳过偏移。**视频侧保留**：**AI 画面拟音（V2A）与云端视频超分（`video/upscale`）必须在终剪锁帧后按需单次执行**，绝不对未裁切废片先付费；非静音成片铺 `-56 ~ -48 dBFS`（硬容限 `[-62, -40]`）带通立体声空气底噪防死寂（`silent_pdp` 跳过）；前景配真实/CC0 Foley 与触屏轻响。
3. **字幕锚定、防爆框、遮罩与内嵌录屏硬规**：
   - **节拍锚定**：每条字幕严格绑定所属视觉拍的 `[t_start, t_end]`，**零 `1–3s` 跨拍滚动滞后**；
   - **溢出/空格/字形检查**：零词中截断（如丢尾字母）、逐词动效保留词间空格、**缺乏彩色 Emoji 支持的渲染器禁用原生国旗 Emoji**（改用文字/矢量徽标），禁止出现句中小写残片；
   - **可读性、遮罩与防遮挡**：亮/杂背景加 `>=60%` 不透明度深色半透明底条或强描边；网页录屏上的 CTA/尾卡叠加**必须带半透明暗色遮罩（backdrop scrim）**防撞底层页面标题，并复核底卡与角标不遮挡商品核心部件与织标；
   - **内嵌录屏与标注核对**：逐帧确认目标 **SKU 完全一致、国旗正确、币种与标题一致**，多宫格对比图各象限编号与标签精准对齐。
4. **开源字幕与工具栈选择（先跑 `scripts/postprod_kit.py env`）**：
   - **简单文字（拉丁/CJK/NFC 越语）**：`pillow_rgba`（配离线字体，越语 `NFC` + 行高 `>=1.30×`）或 `libass`。
   - **复杂排版（阿语 RTL / 泰语双层声调）**：① `pillow_raqm`（泰语配合 PyThaiNLP 分词 + 行高 `>=1.35×`）→ ② `libass`（HarfBuzz+FriBidi）→ ③ `chromium_png` / `remotion`（`omit_background=True` + `<div dir="rtl">` + `<bdi>` 隔离数字币种 + `document.fonts.ready`/`useDelayRender()`）→ 全缺返回时间码清单 `manual_cue_only`，不静默降级无 `raqm` 渲染。
   - **补帧护栏（仅在对齐 30/60fps 实拍且有 GPU 时）**：`Practical-RIFE v3.9+` 按单镜、在光学柔化前、用任意浮点 `timestep` 采样目标帧（不跨硬切、不跑在密字/UI/精密机械上、不拉 `>1.12x` 慢放）。
   - **不纳入默认栈的工具**：`Pycaps`（破坏先柔后字光学顺序）、`pyautoflip`（易误裁铭牌/手部）、本地通用超分 `Real-ESRGAN`（易引发 UGC 过锐与塑料感；区别于 `capability-routing.md` §二允许的终剪后单次云端 `video/upscale` `1080P` 路线，超分后仍须复核锐度与 `2×` 印字）、`pyJianYingDraft`（绑定私有草稿格式易失效）及冗余大依赖 `ClearerVoice-Studio / TransNetV2 / librosa`。
