# 真实感提示词、物理机械锁与 A 档 2.0 光学引擎

> 工程经验：AI 成片真实感约 70% 取决于首帧底图，30% 取决于单动作微动 + 0 帧硬切 + 真手机光学/混音。

## 一、首帧生图 6 层公式、防白牌与去 AI 假光

### 1. 强制语序（Identity 在 Scene 之前）
`[1. 手机抓拍形态与机位] + [2. 固定身份块/商品视觉锚点] + [3. 手持/穿搭微动作] + [4. 有生活杂物的真实环境] + [5. 实测物理光源 + 防贴纸 4 句] + [6. 洁净留白]`
- **真手机质感词**：`raw unedited iPhone smartphone snapshot, natural deep depth of field, subtle digital sensor noise in shadows, casual slightly off-center framing, candid handheld smartphone framing`（**禁用 `authentic smartphone optics`**；有人物加 `visible skin pores, stray flyaway hairs`；静帧不写 `30fps`）。
- **防贴纸融合 4 句（多参考图同框必写）**：① `strong dark contact shadows directly under shoes/feet/hands where they touch the floor/surface` ② `soft natural ambient occlusion in contact crevices` ③ `subtle environmental color bounce from surrounding walls/floor onto clothing edges and skin` ④ `seamless optical integration with natural depth falloff, matching exact color temperature, exposure, and subtle sensor grain of the background scene`。

### 2. 真品保真、可核实源链接、漏标 `2×` 验字与仿标清零
- **真实在售实物与可核实电商源链接**：所有商品必须为真实在售实物并绑定可核实的原始电商商品链接，**严禁 AI 虚构商品或无货源/无链接单品**。
- 全 Prompt 禁写 `unbranded`/`plain blank`/`无字`/`无Logo`/`logo-free`；确无标识改用纯正向材质描述。全家福原图先裁单 SKU；正面大标用直双引号 `"Brand Name"` 锁死，带字面旋转控 `<=30°`。
- **漏标兜底 + 仿标清零**：即便清单标 **`has_brand_text=false`**，开拍前核原图、首帧及终片/超分后均须目视并 **`2×` 放大验字**（有实标一律锁定禁洗白）；严查鞋履、非目标配饰与背景随机长出的第三方仿标（虎爪、`N` 标、钩标、三道杠），发现即仅重绘非目标区域为素面。

### 3. 去 5 类 AI 假光毒词与扁平星型 `K01`
- **UGC/素人禁用（含否定句式，如 `zero warm golden cast` 也会字面触发！）**：
  1. `warm golden morning light` / `golden hour glow`
  2. `fairy-light bokeh` / `warm string lights`
  3. `cozy warm glow` / `cinematic soft diffused lighting`
  4. `studio fill light` / `ring light beauty glow`
  5. `8K, masterpiece, ultra sharp, DSLR 85mm f/1.4, flawless skin, porcelain skin, smooth gimbal glide, authentic smartphone optics`；变形词 `spin`/`360`/`fast zoom`/`morph`（含否定式）亦禁写，改用正向物理描述。
- **两项例外**：商业微距大片可用明确色温光位受控三点光；食品允许 `3800K–4500K` 暖中性食拍窗光。
- **光照与星型锚定**：冷白吸顶锚 `5600K`，暗房保暗影；左右舵与室内制式见 [localization-cn-and-global.md](./localization-cn-and-global.md) §五；同场景后续首帧把已验真 `K01` 放 `ref[0]`（`<=2` 跳防色温漂移）。

## 二、单镜微动作 5 条铁律

1. **单镜只做 1 个连续动作**：默认纯正向表达兼容 Veo 等字面解析模型。
2. **I2V 只导变化量（Delta）**：开头写 `Keeping the exact same [subject/outfit/room] from the first frame unchanged...`，80% 篇幅写施力轨迹。
3. **稳态 vs 禁区**：✅ 拨刘海、指腹轻拍、移重心 `20°`、单手按键、无字刚体 90° 平转（带字面 `<=30°`）；❌ 双臂抱胸、`360°` 转身、单镜套头、徒手翻鞋底（拆正侧+去手静物鞋底）、单镜系细丝带；纯配乐露脸写 `strictly closed-mouth silent smile, relaxed sealed lips throughout, at most 1 slow natural blink`（禁写 `zero speaking`），手势提前 `>=0.35s` 收势。
4. **动作前置**：`4s` 裁 `1.5–2.5s` 时把核心动作压在 `0–2s`。
5. **路线判断**：精密首尾状态/机械路径用 `FL2V`，固定机位多主体用 `R2V`，常规微动用 `首帧 + I2V + 0 帧硬切`（整片锁单模型）。

## 三、物理机械锁（FL2V）与状态守恒

- **起手对准与 Gate 1 6 查**：插拔/拧转/揭贴纸起手手指或插头距接触点 **`5–8cm` 且轴线对准**。烧视频前核：① 闭合/承接 `state_out` 与末帧压实 ② 零件数、单轴铰链与手腕角无畸变 ③ 对照桌面参照物核高宽比 ④ 锁死实际出液口、真实接口型号（`USB-A`/`USB-C`）与接地影 ⑤ 逆向复合动作（刮净→舀起、插入→拔出）必拆镜 ⑥ 清零禁用词与否定句。
- **6 类高频机械双帧写法要点（纯正向配合 FL2V `4–5s`）**：折叠铰链锁单圆铆钉并行并拢（`||`）与固定杆数；旋钮联动锁 90° 旋转与挡板同步平移（出料另拆镜）；拉链锁 100% 闭合起手单轨拉开、翻盖锁前后盖等宽等深后轴固定；底部出液锁喷嘴朝下底座贴台面带连续暗接触影；软体保绒面不压坑、细绳加粗连续；插拔按单一 `{{PORT_TYPE}}` 垂直同轴进/出并拆镜。
- **物理防幻觉与状态守恒**：**禁用 AI 卷尺/刻度/仪表当参数铁证**（数值由后期代码据实测叠层）；干吹风机湿→干禁写 `mist/spray/stream/water/droplets`；严查不可能的镜面/相机几何、零变化对比、配件凭空消失、未插电自亮 LED、悬空蒸汽、多手/融指/断腕及字幕与画面矛盾；状态变化镜填 `state_delta`（`state_in -> state_out`），后镜承接前镜 `state_out`，构图留白 `>=5%`。

## 四、A 档 2.0 真手机光学还原顺序

UGC 片段禁人工正锐化，**仅 AI 素人镜跑第 3 步 26mm 柔化**（商业微距、真网页录屏、矢量卡、真实实拍跳过；食品暖光跳过第 1 步冷白中和）：
1. 低饱和中性区白平衡（`Y>200` 亮白保护回落 `1.0`）；
2. Smart-HDR `p01–p99` 分位映射；
3. **26mm 光学退化（必在叠字前 `apply_before_overlays=true`）**：轻度高斯 MTF 柔化（`0.25–0.70`）+ `4:2:0` 色度柔化 + `~3px` 微抖 + 轻微高光溢晕/暗角 + 亮度通道时变 CMOS 微颗粒；
4. 顶层叠加像素级锐利数字花字；
5. 有声片铺室内 Room Tone 与真实/CC0 Foley（`silent_pdp` 跳过）。
