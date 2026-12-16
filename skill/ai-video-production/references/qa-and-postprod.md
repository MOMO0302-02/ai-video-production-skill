# 自动化 QA 探针阈值、无剧透盲审、真机录屏与广播级音频母带

本手册汇总“生成完成后到交付前”的全部工程验收标准与本地处理规范，不绑定任何特定供应商，可在 Python（PyAV + PIL + NumPy + Playwright）或 FFmpeg 环境中落地。

> **双阶段质检工作流（必须分开，防光学颗粒掩盖技术异常！）**：
> 1. **Stage A｜光学预检（Pre-Optics）**：完成 0 帧硬切与动作窗裁剪后、**施加 26mm 柔化与时变 CMOS 颗粒之前**，针对 AI 生切片重点跑一次 **冻结/重复/伪动态/单向反转** 核验（时变颗粒会伪造虚假帧差并掩盖本该拦截的静帧！）；
> 2. **Stage B｜终版全检（Post-Encode）**：施加光学退化、叠字、混音并按最终格式封装后，运行 `scripts/postprod_kit.py probe <01_final.mp4> --spec assembly_spec.json` 复核成片尺寸/帧率/时长一致性、黑帧、最终冻结/重复帧、响度与真峰值（产前 `plan` 保持 `whisper_phantom_speech_checked=false`；产后 `--spec` 可接受布尔真值并把实检结论写入独立 QA 报告；`probe` 会诚实输出 `checks_run` 与 `checks_missing`，`layer1_coverage_complete=false` 提示的缺口需用专项检测或 Layer 2 补齐）。

---

## 一、Layer 1 确定性技术探针阈值（客观硬门槛与执行载体）

| 检测维度 | 精确检测逻辑 | 告警 / 硬拦截阈值 | 执行载体 |
| :--- | :--- | :--- | :--- |
| **画幅、帧率、规格一致与最短帧数** | `[postprod_kit.py 内置]` 9:16 `>=720×1280`、`--spec` 宽高/FPS/时长一致、`frame_count >= 2`、PTS 严格递增（缺失报 `INCOMPLETE`）；`[ffprobe/人工补检]` `rotation == 0` 与 `SAR == 1` | 纯 AI/AI+录屏优先 **`24fps` CFR**，仅无法降帧的 30/60fps 实拍主线用 `30fps` CFR，BT.709 `yuv420p`；**禁对 24fps 源重帧强拉 30fps**；9:16 低于 `720×1280`、非单调 PTS、`<2` 帧或与 `--spec` 偏差超容差 **硬拦截** | `[postprod_kit.py 内置 + ffprobe/人工补检]` |
| **黑帧检测（Normal / Strict）** | 逐帧 4× 下采样灰度均值（支持 `--black-profile normal` / `strict`） | `normal`：均值 `< 5.0` 硬拦截、`< 8.0` 告警；`strict`：`< 8.0` 硬拦截、`< 12.0` 告警（两项独立报告） | `[postprod_kit.py 内置]` |
| **L1-FREEZE (`L15`) 冻结帧与伪动态探针** | 4× 下采样相邻帧 L1 MAD `< 0.35` 连续冻结时长（**含起冻首帧自身显示时长**，故 24fps 连续 36 帧静止恰好等于 `1.5000s`；**`L15` 与 `L16` 共用 `static_exempt_ranges` 掩码，仅限单个末段独立静态卡 `still_card <= 3.0s`、对齐段边界、前接 `hard_cut_0f`，禁全片或正文动作段豁免，`--spec` 禁叠加 `--exempt`**）+ 前 3s / 尾段扣除相机运动后前景位移 | 非豁免冻结 `>= 0.6s` 告警、`>= 1.5s` **硬拦截**；100% 豁免导致 `active_pairs == 0` 报 `INSUFFICIENT_ACTIVE_FRAMES` **硬拦截**；前 3s 或尾段 `>= 1.5s` 仅靠像素微噪/漂移且无手物位移报 `PSEUDO_STATIC`（在 `checks_missing` 中列为 `ransac_pseudo_static`，须专项/人工复核） | `[postprod_kit.py 内置]`（冻结与末卡豁免）；`PSEUDO_STATIC` `[可选脚本/人工]` |
| **L1-DUP (`L16`) 重复帧与卡顿探针** | 8× 下采样相邻帧 L1 MAD `< 0.25` 占比（计算 `active_dup_ratio` 时剔除 `static_exempt_ranges` 内部帧对，并**固定同时保留上报 `raw_dup_ratio` 与 `active_dup_ratio`**） | `active_dup_ratio > 2.5%` 留意、`> 5%` 告警、`> 10%` **硬拦截**（仅以剔除豁免后数据判硬拦截；`24→30` 重帧约 `20%` 必拦）；真 APP 录屏要求 `<= 1%`；禁止 `stretch > 1.12x` | `[postprod_kit.py 内置]` |
| **单帧闪白与计划外跳切** | 避开已在 `assembly_spec` 声明切点的前 1 帧→后 1 帧边界（仅在段内检测），监测跨帧 MAD 突增且迅速回落或亮度骤跳 | 非计划切点处亮度骤跳 `> 25` 告警、`> 45` 或单帧孤立 MAD 尖峰 `> 35` **硬拦截**（暗景切纯白网页前在段间加 `blend_4f_dark_to_light` 过渡） | `[可选脚本/人工]` |
| **单向物理动作反转** | 对开合/抽出/撕拉等单向拍做 9×9 块匹配光流主轴投影回撤检测 | 回撤帧 `>= 5`（或占比 `>= 25%`）且位移 `>= 20px` 且回撤比 `>= 20%` **硬拦截** | `[可选脚本/人工]` |
| **光学锐度与雪花颗粒** | 对比真机基准拉普拉斯方差锐度比 + 平滑区 3×3 高通残差归一化噪声 `grain_std = std(R) / sqrt(8/9)`（或 8 邻域中心残差正交归一化因子） | UGC 锐度比 `> 2.2x` 报 `AI_OVERSHARP`（塑料过锐 `2.3x+` 打回）；RGB 均值偏移 `> 28` 报色偏；`grain_std > 3.5` 告警（推荐 `<= 1.5`） | `[可选脚本/人工]` |
| **音频完整性、削波、纯数字静音与 LUFS** | **重混前在原始声道布局算 `sample_peak`**；全长 `ebur128` 综合响度 + 尾段静音脉冲冲洗 FIR 后 4× 过采样真峰值（并强制 `true_peak_dbtp >= 20*log10(sample_peak)`）；指标缺失报错不静默吞异常；`audio_mode="silent_pdp"` 跳过 | 非静音片必含音轨且非纯数字静音（`sample_peak >= 1e-6` 且 `LUFS > -70`）；`sample_peak >= 0.995` 或真峰值 `> -1.0 dBTP` **硬拦截**（目标 `-16.0 ~ -14.0 LUFS`，计划 `[-18, -13]`，探针 `[-20, -12]` 告警，真峰值 `<= -2.0 dBTP`）；禁混用 RMS 与 LUFS | `[postprod_kit.py 内置]` |
| **伪正弦合成音 / 电流哼声检测** | 100–500ms 窗频谱平坦度 `SFM < 0.015` 且 Top-5 窄峰占比 `> 0.82`；扫 `<80Hz` 轰鸣、`50/60Hz` 及 `100/120Hz` 二次谐波哼声、`>4kHz` 嘶声 | 窄峰合成音（`AUDIO_SINE`）占比 `> 45%` 告警、`> 75%` **硬拦截**；交流哼声或 `sub80Hz > 25%` / `HF > 18%` 告警 | `[可选脚本/人工]` |
| **幽灵人声排雷（Whisper）** | 对“无口播/纯环境音/ASMR” AI 切片用 `Faster-Whisper`（CPU int8 + **Silero/自带 VAD 过滤防空镜误报**）扫描 | 检出非预期语音即置 `keep_audio=false` 静音该切片 | `[可选本地脚本 Faster-Whisper]` |
| **双正交节奏、假切与纯净度** | 保留 `bench_norm.mp4` 参考切点（**无 `75%` 机械下限**）；查驻留时长、有效切点与跨市场水印残留 | 信息流示范拍 `1.2–2.5s`（无新信息驻留 `>3.5s` 告警，商详/微距放宽 `<=4.0s`）；**同源往返缩放计 `0` 有效切点**；跨市场检出原水印/原 UI **硬拦截** | `[可选脚本/人工]` |
| **动态构图与字幕主体避让** | 按最终输出画幅检查关键轮廓、施力点与眼额留白（`>= 5%–8%`），校验实际渲染字幕框不压人脸眼额/主标 | 主体被裁切或字幕压脸/挡标告警 | `[可选脚本/人工]` |
| **字幕与文案合规静态 Lint** | 按 [localization-cn-and-global.md](./localization-cn-and-global.md) 扫描 `text`/`headline`/`button_text`（区分 `L1–L3` 与 `T1–T3`，不做整句跳过） | 拦 `TBD/TODO/待补充`、样板套话与未核 `T3` 标签；禁止对阿拉伯语/泰语强指 `pillow_rgba` | `[独立包: postprod_kit.py plan + 人工核对；源码仓追加 validate_skill.py]` |

> **动作窗自动裁剪技巧**：合片前若 AI 切片首尾有静止或轻微回拉，用块匹配光流搜索最优单向区间输出 `in_s / dur_s / speed`，可 0 成本救活边缘瑕疵片。

---

## 二、Layer 2 无剧透对抗盲审与防“92 分高分放水”

### 1. 审剪分离 + 先盲述后对撞
严禁把制作者的自夸说明或修正辩解喂给评审。标准盲审证据包包含：
1. **客观探针报告**（响应全部 Layer 1 告警与缺失检查项的补充验证）；
2. **连续帧动作条与防串边全时序网格**：高风险动作与切点前后 **`±0.5s` 抽 `6fps` 连续 `7` 帧条（`1s` 区间共 `~6–7` 帧，单帧宽 `>= 320px`）**；全时序网格设 **`tile_gap_px: 6` 暗灰分隔线** + 格内时间戳，疑似跨格融合必须回看原始单帧；
3. **1:1 局部特写与参考图对照卡**：第 1 排真品清晰参考图，第 2–3 排抓核心动作与发力瞬间；
4. **露脸必附 `2×` 人脸局部放大拼图**；
5. **批量交付异构模型独立审计（按需）**：使用与主生产不同的多模态评审，在**离线只读隔离目录 + 严格 `--output-schema`（`additionalProperties: false`）**下独立打分，**每条缺陷必填 `timestamp_s`、`severity`、`defect_type`、`evidence` 并附可定位帧证据（疑似误报亦须逐帧核验），禁止仅给总分**（显式声明离线模式不惩罚 URL 联网核验，明确 `T1` vs `T3` 合规边界）。

### 2. 防“高分放水”5 项专项复查清单
即便综合分 `>= 90/100`，主控终审前仍须肉眼复检：① 连续帧机械耦合无中途跳变；② 局部返修后 4 项跨镜一致；③ UGC 无 `2.3x+` 过锐/假光/暗切白闪；④ 字幕所述动作在对应时段**肉眼真实发生**且完成四处同源同步；⑤ 产品片左路对标为真实当期最热 `bench_norm.mp4`，100% 替换我方真品零像素搬运。

---

## 三、Playwright + Chrome CDP 原生 9:16 移动端真机录屏规范

凡视频涉及网站/APP 浏览与操作，**严禁 AI 乱码假界面**，使用隔离配置的真实无头浏览器录制原生 **`1080×1920`** 竖屏素材：
1. **精准视网膜视口算术（非低清放大）**：设 **`viewport = 360×640` 配 `device_scale_factor = 3`**（或 **`540×960` 配 `2`**——注意 `390×844 @2x` 仅为 `780×1688` 并不能凑成 `1080×1920`！），配真实移动端 UA、`is_mobile=True, has_touch=True`。
2. **零白屏、确定性就绪与时间戳重映射**：
   - 使用 Chrome CDP `Page.startScreencast` 采帧；
   - 等待就绪用 **`domcontentloaded` + 目标元素可见 + 首屏图 `img.complete && img.naturalWidth > 0 && img.decode()`**（勿死等在分析打点/广告轮询页面上极易超时的 `networkidle`）；
   - **仅把显式标记的“等待/跳转加载空白区间”设为 `paused=True` 并在时间轴合并时压缩折叠，同时记录重映射时间戳**（禁止不加区分把正常阅读停顿也粗暴缩掉）；
   - 保持 `1.0x` 原生速度录制与导出 **`24fps` 或 `30fps` CFR** BT.709 `crf=16`（纯 AI+录屏优先 `24fps` 消混帧，勿做 `rife_quarantine` 补帧）。
3. **防懒加载灰块与拟人化交互**：长列表先预滚动预热解码 → 回起点用余弦缓动滚屏 → 点击前 DOM 注入清晰触控波纹、平滑居中停靠与清理首发遮罩 → 输出 **6 帧 QA 抽帧条** 目检零灰块与零窄屏截断。
4. **真机 HDR 录屏归一化**：若手头是真机录屏 HDR/VFR，先经 `zscale=t=linear:npl=100,tonemap=hable:desat=0,zscale=p=709:t=709:m=709` 转 `BT.709 yuv420p` SDR 并单独定帧率为目标 CFR。

---

## 四、广播级本地音频母带与画音同步规范

1. **画音同步黄金法则**：口播保留辅音安全余量（consonant-safe release padding）防切掉句尾 `-s / -t / -ngs`；**口播保持 `1.0x`（迫不得已 `<= 1.10x` 走 WSOLA `atempo`），优先微调 B-roll 画面 `dur_s` 与 `speed`（`0.90–1.10x`）卡准语义关键词**。
2. **五段广播级音频总线**：
   - **人声与严格顺序 2-Pass R128**：`75–90Hz` 高通 → 活性语音块对齐 → 轻压 → **EBU R128 两遍 `loudnorm`（第 1 遍测 `measured_I / TP / LRA / thresh`，第 2 遍传完整 `measured_*` + `linear=true` 并锁目标 `[-16.0, -14.0] LUFS`、`aresample=48000`）→ 5ms 前瞻砖墙限幅（`<= -2.0 dBTP`）→ 最终封装 AAC 后再跑一次 `ebur128` 实测真峰值与响度过关**（`target_lufs_i` 与旧版 `target_rms_dbfs` 严格互斥；RMS 与 LUFS 在部分素材可相差约 `5 dB` 且随频谱/动态/门控变化，不可固定换算或双重归一化）；
   - **BGM 智能侧链闪避**：20ms RMS 包络非对称压低 `-5.5 ~ -6.0 dB`（起音 `0.65` / 释音 `0.14`）；可设 `bgm_intro_duck_until_s` 在前奏后高光瞬间 Drop 释放；选曲跳过纯音前奏；
   - **Room Tone 防死寂层**：全片极低电平（**`-48 ~ -56 dBFS`**）带通立体声房间底噪（可轻度铺入人声缝隙防完全数字零静音，**不要在全片混入 `-62 dBFS` 以下几乎无效的底噪**，并保持纯空气底噪不含人声或窄峰干扰）；
   - **真实 Foley 与触屏微音**：前景物理声必取零配乐真实/CC0 Foley（`foley_inserts`），录屏点击可加按时间戳（`soft_tap_times_s`）对齐的低频阻尼轻响；
   - **三档 LUFS 窗与静音豁免**：成片目标 `[-16.0, -14.0] LUFS`（`plan` 允许范围 `[-18.0, -13.0]`，探针软告警宽松窗 `[-20.0, -12.0]`），`sample_peak < 0.995` 且真峰值 `<= -2.0 dBTP`（`> -1.0 dBTP` 硬拦截）；`silent_pdp` 全跳音频检验。
3. **双轨验证（若交付纯声版+配乐版）**：时长差 `<= 0.12s`、音频非雷同、配乐残余为真立体声。

---

## 五、开源剪辑分层路由、多语字幕能力探针与反模式红线

先跑 `scripts/postprod_kit.py env`（Probe 能力、验证渲染器词汇与 Playwright 可用性），再按问题分级启用工具（仅 Tier 1/2 未实测扩展标 `[待3镜沙盒自测]`）：

1. **三层极简开源路由（Tier 0 已实证零新依赖不标沙盒标签）**：
   - **Tier 0**：`FFmpeg/ffprobe ⇄ PyAV` + `Python stdlib/NumPy/Pillow` + `Faster-Whisper`（CPU int8 + VAD 防无声静段误报）；
   - **Tier 1**：`Playwright + Chromium`（9:16 录屏已实证；HTML/CSS Alpha 字幕 `[待3镜沙盒自测]`；**渲染透明字幕切记开 `omit_background=True`、`background: transparent` 与 `await page.evaluate("() => document.fonts.ready")`**）、`PySceneDetect` `[待3镜沙盒自测]`、`Remotion`（完整项目须含 **`Remotion Composition + @remotion/captions + renderer`、全离线字体并通过 `useDelayRender()` 锁加载完成再渲染帧** `[待3镜沙盒自测]`）；
   - **Tier 2**：`WhisperX` `[待3镜沙盒自测]`、`Practical-RIFE` `[待3镜沙盒自测]`、`DeepFilterNet / Demucs` `[待3镜沙盒自测]`、`OpenTimelineIO` `[待3镜沙盒自测]`。
2. **多语字幕能力探针与 Fail-Closed 阶梯（死守 `apply_before_overlays=true`）**：
   - **简单文字（拉丁/CJK/NFC 越南语）**：默认 `pillow_rgba`（离线字体覆盖目标码位，越语锁 `NFC` + 行高 `>= 1.30×`）；`libass` 作备选；
   - **复杂整形文字（阿语 RTL / 泰语双层声调）**：① `pillow_raqm`（`raqm=true`，泰语配合 PyThaiNLP 分词、行高 `>= 1.35×`）→ ② `libass`（确认 HarfBuzz+FriBidi，阿语实渲染验连写/混排数字顺序）→ ③ **`chromium_png` / `remotion` HTML/CSS Alpha 透明层 `[待3镜沙盒自测]`（整句 `<div dir="rtl">` + `<bdi>` 隔离数字/币种/型号，加载本地离线字体并验证无豆腐块）** → ④ **Fail-Closed 硬熔断**：全链路缺失直接报错返回时间码清单（`manual_cue_only`），**严禁静默降级至无 `raqm` 的 Pillow 或裸 `drawtext`**。
3. **`Practical-RIFE` 任意时刻点补帧与四重隔离护栏 `[待3镜沙盒自测]`**：
   - 仅当迫不得已对齐 30/60fps 实拍且具 GPU 时按 4 护栏单镜独立前置：① 仅按单镜（严禁跨硬切）；② 位于光学柔化与叠字之前；③ 禁跑在密字包装/Logo/UI 录屏/精密机械件上；④ **使用支持任意浮点时间步 `timestep` 的 `Practical-RIFE v3.9+` 模型（在相邻源帧之间以分数偏移 $u_j = \operatorname{frac}(j \cdot 24 / 30) \in [0, 1)$ 采样目标 30fps 时刻，而非靠固定 2× 插值后再用 `--fps` 封装改慢播放速度，并保持 `stretch <= 1.12x`）**，补后重过 L16 与 6fps 验字。
4. **永久淘汰清单（Anti-Pattern Kill List，附明确工程淘汰理由）**：
   - 严禁纳入默认栈：`Pycaps`（黑盒渲染会破坏 `apply_before_overlays=true` 先柔化再叠锐字光学顺序）、`pyautoflip` / `AutoFlip`（年久失修、重依赖膨胀且显著性裁切极易误裁品牌铭牌与手部施力点）、`ClearerVoice-Studio`（GB 级冗余依赖）、`TransNetV2` / `ffmpeg-normalize` / `Auto-Editor` / `librosa`（作为默认强依赖冗余）、`pyJianYingDraft / pyCapCut` 作为核心渲染器（绑定私有封闭草稿格式，随客户端版本易失效）、以及对素人 UGC 使用 `Real-ESRGAN` 等超分模型（引发 `2.3x+` `AI_OVERSHARP` 塑料过锐）。
