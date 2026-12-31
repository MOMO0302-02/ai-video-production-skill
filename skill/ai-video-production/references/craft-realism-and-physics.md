# 真实感提示词、物理锁与 A 档 2.0 光学

> 真实感 70% 靠首帧底图，30% 靠单动作微动 + 0 帧硬切 + 真手机光学/混音。

## 一、首帧 6 层、保标与反假光

- **语序（Identity 在 Scene 前）**：`[1.手机机位]+[2.身份/商品锚]+[3.手持/穿搭微动]+[4.生活杂物实景]+[5.物理光+防贴纸4句]+[6.留白]`。
- **真手机质感词**：`raw unedited iPhone smartphone snapshot, natural deep depth of field, subtle digital sensor noise in shadows, casual slightly off-center framing`（禁 `authentic smartphone optics`；
  人物补 `visible skin pores, stray flyaway hairs`；静帧禁 `30fps`）。
- **防贴纸 4 句（多图必写）**：
  - `strong dark contact shadows directly under shoes/feet/hands where they touch the floor/surface`
  - `soft natural ambient occlusion in contact crevices`
  - `subtle environmental color bounce from surrounding walls/floor onto clothing edges and skin`
  - `seamless optical integration with natural depth falloff, matching exact color temperature, exposure, and subtle sensor grain of the background scene`
- **保标**：禁 `unbranded`/`plain blank`/`无字`/`logo-free`；全家福裁单 SKU；大标 `"Brand Name"` 锁死，带字面转 `<=30°`；`has_brand_text=false` 亦 `2×` 验字清仿标。
- **UGC 禁 5 类假光毒词（否定句同触）**：`warm golden`/`golden hour glow`、`fairy-light`/`warm string lights`、`cozy warm glow`/`cinematic soft diffused`、`studio fill`/`ring light beauty glow`、
  `8K/masterpiece/ultra sharp/DSLR/flawless skin/porcelain skin/smooth gimbal glide/spin/360/fast zoom/morph`。优先颈下/远景/手机半挡脸；吸顶 `5600K`（食品暖窗光见 [archetypes.md](./archetypes.md)）。

## 二、用途动作、反慢动作与 FL2V 物理锁

- **用途前置+反慢动作**：前 `1.0s` 内真人操作或机关反馈；禁写 `no slow motion`，写 `brisk real-time 1x handheld action, crisp natural hand speed, immediate physical feedback`；
  每镜 1 动作，`Keeping the exact same [subject/outfit/room] from the first frame unchanged...`，80% 施力压 `0–2s`。
- ✅ 拧螺钉/一撸去毛/捏口塞线/推挂卡槽/开磁吸门/单手按键；❌ 360° 环绕/空手慢推拉/抱胸/徒手翻鞋底/系丝带；
  露脸纯乐写 `strictly closed-mouth silent smile, relaxed sealed lips throughout, at most 1 slow natural blink`，手势提前 `0.35s` 收势。
- **FL2V 物理锁**：插拔/拧转距接触点 `5–8cm` 轴线对准，充电口/按键位置严按参考图锁定（审旧草稿必核端口错位）；双帧精密 `FL2V`，多主体 `R2V`；
  Gate 1 核末帧压实、铰链杆数、比例锚、真 `USB-A/C`、逆向拆镜、清否定词。
- 折叠锁单圆铆钉（禁凭空多支撑杆/橡胶弯曲）；旋钮 `90°`（出料拆镜）；拉链闭合起手单轨拉；翻盖后轴固定；底出液贴台；禁 AI 卷尺，干吹风禁 `mist/spray/water`；
  状态变填 `state_delta` 留白 `>=5%`。
- **因果分流与物理四不变量**：`storyboard.videos[]` 必标 `proof_mode: causal | display`（`project` 模式缺省禁交付、绝不默认 `display`）；
  `causal` 镜必填 `action`、`state_delta`（`被作用物前态 -> 后态`，禁只写工具转动）与 `invariants`（核心部件守恒），且禁拿静图推拉充当动作证明。
  动作演示优先 FL2V、单镜 `<=3s`；抽真空/蒸汽除重油/打印出纸等高危连续物理拆「操作前 → 遮挡/硬切 → 真结果」，同类物理连败 `2` 次止损转实拍或对比图。
  逐镜按具体帧秒数验四不变量：同轴对准、施力方向与运动一致、被作用物不可逆变化、核心部件全程守恒。
- **A 档 2.0 光学（仅 AI 素人镜跑第 3 步，录屏/实拍/矢量卡跳过；食品跳第 1 步）**：① 低饱和中性白平衡（`Y>200` 保护）② Smart-HDR `p01–p99`
  ③ **26mm 退化（`apply_before_overlays=true`）**：MTF `0.25–0.70`+`4:2:0` 色度柔化+`~2–3px` 微抖+轻暗角+时变 CMOS 颗粒（`sigma ~1.0–1.5`，禁设为 `0`）。
