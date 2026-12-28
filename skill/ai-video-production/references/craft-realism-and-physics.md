# 真实感提示词、物理机械锁与 A 档 2.0 光学引擎

> 工程经验：AI 成片真实感约 70% 取决于首帧底图，30% 取决于单动作微动 + 0 帧硬切 + 真手机光学/混音。

## 一、首帧生图 6 层公式、防白牌与去 AI 假光

### 1. 强制语序（Identity 在 Scene 之前）
`[1. 手机抓拍形态与机位] + [2. 固定身份块/商品视觉锚点] + [3. 手持/穿搭微动作] + [4. 有生活杂物的真实环境] + [5. 实测物理光源 + 防贴纸 4 句] + [6. 洁净留白]`
- **真手机质感词**：`raw unedited iPhone smartphone snapshot, natural deep depth of field, subtle digital sensor noise in shadows, casual slightly off-center framing`。
  - **禁用 `authentic smartphone optics`**；有人物加 `visible skin pores, stray flyaway hairs`；静帧不写 `30fps`。
- **防贴纸融合 4 句（多参考图同框必写）**：
  - ① `strong dark contact shadows directly under shoes/feet/hands where they touch the floor/surface`
  - ② `soft natural ambient occlusion in contact crevices`
  - ③ `subtle environmental color bounce from surrounding walls/floor onto clothing edges and skin`
  - ④ `seamless optical integration with natural depth falloff, matching exact color temperature, exposure, and subtle sensor grain of the background scene`

### 2. 真品保真、可核实源链接、漏标 `2×` 验字与仿标清零
- 商品须真实在售并绑可核实原始电商链（禁虚构）；全 Prompt 禁 `unbranded`/`plain blank`/`无字`/`无Logo`/`logo-free`；全家福裁单 SKU；大标用 `"Brand Name"` 锁死，带字面转 `<=30°`。
- **漏标兜底 + 仿标清零**：即便标 **`has_brand_text=false`**，原图/首帧/终片与超分后仍须目视 + **`2×` 验字**（有标必保禁洗白）；清零鞋履/配饰/背景第三方仿标（虎爪/`N` 标/钩标/三道杠）。
- **I2V 前首帧 6 项硬否决（免费与付费同效）**：严禁把白底抠图、中文尺寸/爆炸图、平台 UI/按钮/播放条、无头假人、畸形手/多余肢体、或配色/扣数/刻字异款图送入图生视频。

### 3. 去 5 类 AI 假光毒词与扁平星型 `K01`
- **UGC/素人禁用（含否定句式如 `zero warm golden cast` 也会触发）**：
  1. `warm golden morning light` / `golden hour glow`；2. `fairy-light bokeh` / `warm string lights`；
  3. `cozy warm glow` / `cinematic soft diffused lighting`；4. `studio fill light` / `ring light beauty glow`；
  5. `8K, masterpiece, ultra sharp, DSLR 85mm f/1.4, flawless skin, porcelain skin, smooth gimbal glide, authentic smartphone optics` 及变形词 `spin`/`360`/`fast zoom`/`morph`（含否定式）。
- **反 AI 素人化**：删光精修词，严守对标真人占比与单一日常房间，尽量用颈部以下/远景全身/手机半挡脸避塑料特写脸；商业微距可用三点光、食品允许 `3800K–4500K` 暖中性窗光。
- **光照与星型锚定**：冷白吸顶锚 `5600K`，暗房保暗影；左右舵与室内制式见 [localization-cn-and-global.md](./localization-cn-and-global.md) §五；后续首帧把已验真 `K01` 放 `ref[0]`（`<=2` 跳）。

## 二、单镜微动作 5 条铁律

1. **单镜只做 1 个连续动作**：纯正向表达兼容 Veo 等字面解析模型。
2. **I2V 只导变化量**：开头写 `Keeping the exact same [subject/outfit/room] from the first frame unchanged...`，80% 写施力轨迹。
3. **稳态 vs 禁区**：✅ 拨刘海/轻拍/移重心 `20°`/单手按键/无字刚体 90° 平转（带字 `<=30°`）；❌ 抱胸/`360°` 转身/单镜套头/徒手翻鞋底/单镜系丝带。
   - 纯配乐露脸写 `strictly closed-mouth silent smile, relaxed sealed lips throughout, at most 1 slow natural blink`（禁 `zero speaking`），手势提前 `>=0.35s` 收势。
4. **动作前置**：`4s` 裁 `1.5–2.5s` 时把核心动作压在 `0–2s`。
5. **路线判断**：精密首尾/机械用 `FL2V`，固定机位多主体用 `R2V`，常规微动用 `首帧 + I2V + 0 帧硬切`（单模型锁见 [capability-routing.md](./capability-routing.md) §二）。

## 三、物理机械锁（FL2V）与状态守恒

- **起手对准**：插拔/拧转/揭贴纸起手距接触点 **`5–8cm` 且轴线对准**。
- **Gate 1 6 查**：① 闭合/承接 `state_out` 与末帧压实 ② 零件数/单轴铰链/手腕角正常 ③ 参照物核比例 ④ 锁真实接口（`USB-A`/`USB-C`）与接地影 ⑤ 逆向动作拆镜 ⑥ 清零禁词与否定句。
- **6 类高频机械双帧（纯正向 + FL2V `4–5s`）**：
  - 折叠铰链锁单圆铆钉并拢（`||`）与固定杆数；旋钮锁 90° 旋转与挡板平移（出料拆镜）；拉链锁 100% 闭合起手单轨拉开；
  - 翻盖锁前后盖等宽等深后轴固定；底部出液锁喷嘴朝下贴台带暗影；软体不压坑、细绳加粗连续；插拔按单一 `{{PORT_TYPE}}` 垂直同轴进/出并拆镜。
- **物理防幻觉与状态守恒**：
  - **禁 AI 卷尺/刻度/仪表当参数铁证**（数值后期叠层）；干吹风机禁写 `mist/spray/stream/water/droplets`；严查镜面穿帮、配件消失、未插电自亮 LED、悬空蒸汽、多手融指及字幕画面矛盾。
  - 状态镜填 `state_delta`（`state_in -> state_out`），后镜承接 `state_out`，构图留白 `>=5%`。

## 四、A 档 2.0 真手机光学还原顺序

UGC 禁人工正锐化，**仅 AI 素人镜跑第 3 步 26mm 柔化**（微距/真录屏/矢量卡/实拍跳过；食品暖光跳第 1 步）：
1. 低饱和中性区白平衡（`Y>200` 亮白保护回落 `1.0`）；
2. Smart-HDR `p01–p99` 分位映射；
3. **26mm 光学退化（`apply_before_overlays=true`）**：轻度高斯 MTF 柔化（`0.25–0.70`）+ `4:2:0` 色度柔化 + `~3px` 微抖 + 轻微高光溢晕/暗角 + 亮度通道时变 CMOS 微颗粒；
4. 字幕叠层与去黑框规则见 [qa-and-postprod.md](./qa-and-postprod.md) §四（披露放正文首行）；
5. 有声片底噪与真实/CC0 Foley 见 [qa-and-postprod.md](./qa-and-postprod.md) §四（禁假风铃音或死静音）。
