# 真实感提示词、物理锁与 A 档 2.0 光学

> AI 真实感约 70% 靠首帧底图，30% 靠单动作微动 + 0 帧硬切 + 真手机光学/混音。

## 一、首帧 6 层公式、防白牌与去假光

- **语序（Identity 在 Scene 前）**：`[1. 手机机位] + [2. 身份/商品锚点] + [3. 手持/穿搭微动] + [4. 生活杂物实景] + [5. 物理光源 + 防贴纸 4 句] + [6. 留白]`。
- **真手机质感词**：`raw unedited iPhone smartphone snapshot, natural deep depth of field, subtle digital sensor noise in shadows, casual slightly off-center framing`
  （禁 `authentic smartphone optics`；有人物补 `visible skin pores, stray flyaway hairs`；静帧不写 `30fps`）。
- **防贴纸 4 句（多图必写）**：
  - `strong dark contact shadows directly under shoes/feet/hands where they touch the floor/surface`
  - `soft natural ambient occlusion in contact crevices`
  - `subtle environmental color bounce from surrounding walls/floor onto clothing edges and skin`
  - `seamless optical integration with natural depth falloff, matching exact color temperature, exposure, and subtle sensor grain of the background scene`
- **保标与 6 项硬否决**：禁 `unbranded`/`plain blank`/`无字`/`logo-free`；全家福先裁单 SKU；大标 `"Brand Name"` 锁死，带字面转 `<=30°`；即便 `has_brand_text=false` 亦须 `2×` 验字并清第三方仿标。
  I2V 前硬拦白底抠图、中文尺寸图、平台 UI、无头假人、畸形手、异款。
- **UGC 禁用 5 类假光毒词（否定句同触）**：`warm golden`/`golden hour glow`、`fairy-light`/`warm string lights`、`cozy warm glow`/`cinematic soft diffused`、`studio fill`/`ring light beauty glow`、
  `8K/masterpiece/ultra sharp/DSLR/flawless skin/porcelain skin/smooth gimbal glide/spin/360/fast zoom/morph`。
  优先颈下/远景/手机半挡脸避塑料脸（食品允 `3800K–4500K` 暖窗光）；冷白吸顶 `5600K`，`K01` 放 `ref[0]`（`<=2` 跳）。

## 二、真实用途动作、反慢动作提示词与 3 类模板

- **用途前置 + 反慢动作正向词**：前 `1.0s` 内须有真人手部操作或视觉痛点/机关反馈（严禁静态产品环绕/空转摆拍）；
  AI 视频模型默认借慢动作保一致性，且正向 Prompt 写 `no slow motion` 会反触发慢动作——须改用**正向常速词**
  （`brisk real-time 1x handheld action, crisp natural hand speed, immediate physical feedback`）+ 动作量匹配生成时长，后期可 `1.15–1.45x` 提速。
- **单动作边界**：每镜聚焦 1 个清晰用途动作，`Keeping the exact same [subject/outfit/room] from the first frame unchanged...`，80% 写施力与结果反馈，核心动作压 `0–2s`。
- ✅ 拧螺钉/一撸去毛/捏口塞线/推挂卡槽/开磁吸门摆件/单手按键；❌ 360° 静物环绕/空手慢推拉/抱胸/徒手翻鞋底/系丝带；
  露脸纯乐写 `strictly closed-mouth silent smile, relaxed sealed lips throughout, at most 1 slow natural blink`，手势提前 `0.35s` 收势。
- **3 类高过审模板**：① **穿搭 Lookbook**（同房同白平衡 `2–3` 搭快切，顶空 `>=15%`，禁拉拉链/多扣）
  ② **强用途带货 5 镜**（`0–2.5s` 痛点/奇观钩子 → 核心功能常速演示 → 升级/多用途快切 → 细节铁证特写 → 整洁结果定格，每镜 `1.2–2.8s` + `1.15–1.45x` 提速）
  ③ **网页录屏+科普卡**（正文 `>=36px`、0 帧硬切、避吸顶栏、零 `...`、卡内仅真商品图）。

## 三、物理机械锁（FL2V）与 2.0 光学

- 插拔/拧转起手距接触点 `5–8cm` 轴线对准；精密双帧走 `FL2V`，固定机位多主体走 `R2V`；Gate 1 核末帧压实、铰链/杆数、参照比例、真实接口（`USB-A/C`）、逆向拆镜、清否定词。
- 折叠锁单铆钉；旋钮 `90°`（出料拆镜）；拉链闭合起手单轨拉；翻盖后轴固定；底部出液贴台；禁 AI 卷尺/刻度当铁证，干吹风机禁写 `mist/spray/water`；状态镜填 `state_delta` 留白 `>=5%`。
- **A 档 2.0 光学（仅 AI 素人镜跑第 3 步，录屏/实拍/矢量卡跳过；食品跳第 1 步）**：① 低饱和中性白平衡（`Y>200` 保护）
  ② Smart-HDR `p01–p99` ③ **26mm 退化（`apply_before_overlays=true`）**：MTF 柔化 `0.25–0.70` + `4:2:0` 色度柔化 + `~3px` 微抖 + 轻高光暗角 + 亮度时变 CMOS 颗粒。
