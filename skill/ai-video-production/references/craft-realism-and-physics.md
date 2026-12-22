# 真实感提示词、物理机械锁与 A 档 2.0 光学引擎

> **经验权重参考**：工程实践中 AI 成片真实感约 **70%** 取决于首帧底图，约 **30%** 取决于单动作微动 + 0 帧硬切 + 真手机光学/混音（经验分配，供投入优先级参考）。

---

## 一、首帧生图 6 层公式与防贴纸融合

### 1. 强制语序（Identity 在 Scene 之前）
将主体身份/商品锚点置于背景光照之前，防止背景光色温污染人脸或导致换脸失败：
```text
[1. 手机抓拍形态与机位] + [2. 固定身份块/商品视觉锚点] + [3. 手持/穿搭与放松微动作] + [4. 有生活杂物的真实环境] + [5. 实测物理光源 + 防贴纸 4 句] + [6. 洁净留白约束]
```
- **真手机质感词**：`raw unedited iPhone smartphone snapshot, natural deep depth of field, subtle digital sensor noise in shadows, casual slightly off-center framing, candid handheld smartphone framing`（**禁用旧词 `authentic smartphone optics`**；有人物皮肤发丝时追加 `visible skin pores, stray flyaway hairs`；静帧不写 `30fps` 等视频词）。
- **防“抠图浮空/贴纸感”融合 4 句（多参考图同框必写）**：
  1. `strong dark contact shadows directly under shoes/feet/hands where they touch the floor/surface`
  2. `soft natural ambient occlusion in contact crevices`
  3. `subtle environmental color bounce from surrounding walls/floor onto clothing edges and skin`
  4. `seamless optical integration with natural depth falloff, matching exact color temperature, exposure, and subtle sensor grain of the background scene`

### 2. 真品保真与防白牌锁
- **全 Prompt 禁写 `unbranded`、`plain blank`、`无字`、`无Logo`、`logo-free`**（包括通用款与背景道具），确无品牌标识的素面材质改用纯正向材质描述（如 `smooth matte black anodized aluminum surface`）。
- 商家原图是套装/多瓶合影时，**先裁出单 SKU 纯净锚图**再进 AI 防背景克隆；前景放大主体约 40% 画面高度；用直双引号 `"Brand Name"` 锁死正面大标，首帧放大 `2×` 验字，视频阶段带字面旋转控 `<=30°`；`visual_lock_anchors` 同步锁死连接件、背面结构与初始件数。
- **库存漏标兜底 `2×` 验字 + 第三方仿标清零**：即便元数据标 `has_brand_text=false`，开拍前（核原图）、首帧及终片/超分后均须目视并 `2×` 核验领标/机身蚀刻，发现真实印字一律锁定严禁重绘洗标；同时严查模特球鞋、非目标配饰与背景道具是否随机长出第三方大牌仿标（如虎爪条纹、`N` 标、钩标、三道杠），发现即仅对非目标配件/背景重绘为素面（不误伤目标商品真标）。

### 3. 去“AI 假光”与扁平星型锚定
- **UGC / 素人带货拉黑 5 类词（含否定句式，如 `zero warm golden cast`、`zero morphing` 也会被字面抓取触发！）**：
  1. `warm golden morning light` / `golden hour glow`
  2. `fairy-light bokeh` / `warm string lights`
  3. `cozy warm glow` / `cinematic soft diffused lighting`
  4. `studio fill light` / `ring light beauty glow`
  5. `8K, masterpiece, ultra sharp, DSLR 85mm f/1.4, flawless skin, porcelain skin, smooth gimbal glide, authentic smartphone optics`
  - **变形词同理禁写（含否定式）**：`spin`、`360`、`fast zoom`、`morph`（含 `morphing`），一律改用正向物理描述（如 `5600K flat neutral indoor overhead LED light`、`rigid continuous metallic geometry holding exact rivet shape`）。
- **两项例外**：商业微距大片可用明确色温光位的受控三点光（如 `4200K directional soft key light + 6500K crisp rim light`）；食品允许 `3800K–4500K` 暖中性食拍窗光。
- **实测光照、地理/左右舵锚定与星型 `K01`**：冷白吸顶锚 `5600K`；暗房保留低亮度暗影不自动提亮。车内左右舵（RHD/LHD）与各国室内建筑/暖气片/插座制式按 [localization-cn-and-global.md](./localization-cn-and-global.md) §五逐市场核定（不在本节重复罗列国家表）。同场景后续首帧直接把已验真的 `K01` 放进 **`ref[0]`**（扁平星型锚定，链路严格 `<=2` 跳），避免 `K01→K03→K05→K06` 串联色温漂移。

---

## 二、单镜微动作 5 条铁律

1. **单镜只做 1 个连续动作**：推荐默认使用**纯正向表达**（如 `Continuous single unbroken real-time handheld take`），兼容 Veo 等字面解析模型；仅对确认支持负向词的模型按需补充负向约束，切换字面解析模型时同步启用无 `zero` 的 `fallback_prompt`。
2. **I2V 只导变化量（Delta）**：开头写 `Keeping the exact same [subject/outfit/room] from the first frame unchanged...`，80% 篇幅写手/头/重心的具体施力轨迹。
3. **稳态动作 vs 翻车禁区**：
   - ✅ 拨刘海、指腹轻拍、轻晃衣架、镜前移重心 `20°` 微笑、单手触碰按键、无印字面刚体 90° 平稳转动（带印字面旋转严控 `<=30°` 防文字漂移）；
   - ❌ 双臂抱胸、`360°` 转身、单镜套头穿衣、徒手翻鞋底（拆为正侧镜 + 去手静物鞋底特写）、单镜系细丝带。
   - 🛑 **纯配乐露脸防张嘴**：用纯正向词写 `strictly closed-mouth silent smile, relaxed sealed lips throughout, at most 1 slow natural blink`（禁写 `zero speaking` 防字面触发张嘴）；手势提前 `>=0.35s` 收势再切。
4. **动作前置防裁剪**：`4s` 视频裁取 `1.5–2.5s` 时把核心动作压在 `0–2s`，后半段留稳态。
5. **`FL2V` vs `R2V` vs `I2V`**：需要锁定首尾物理状态或精密机械路径时优先 **`FL2V`**；需单固定机位多参考一致性且无快切时选 **`R2V`**；其余常规微动走 **`首帧 + 单镜 I2V + 0 帧硬切`**（整片始终锁定单一 AI 视频主力模型）。

---

## 三、物理与机械控制体系（FL2V）

### 1. 5–8cm 短行程对准与 Gate 1 机械 6 项检查
插拔、拧转、揭贴纸等，起手帧必须保证手指/插头距接触点 **`5–8cm` 且轴线对准**。烧视频前核对 6 项：
1. 打开动作首帧 100% 闭合；合拢动作首帧承接前镜 `state_out` 并压实至末帧；
2. 逐项核对首尾帧零件数量、单轴铰链坐标与手腕旋转角度一致，无幻觉杆件或融指；
3. 前后翻盖与多件套对照固定桌面参照物核对高度/宽度比例一致；
4. 按实物原图锁死实际出液口方位、真实接口型号（如 `USB-A` / `USB-C` / 专用口）与接地阴影；
5. 逆向复合动作（如背面刮净→正面舀起）拆成 2 镜；
6. Prompt 全文已清零 `spin/360/fast zoom/morph` 与 5 类假光词（含否定句）。

### 2. 6 大高频机械双帧锁句（默认纯正向写法兼容字面解析模型，配合 FL2V `4–5s`）
1. **折叠铰链与并行并拢**：
   ```text
   STRICT GEOMETRY LOCK: fold BOTH rigid straight arms smoothly around the single central circular pivot rivet into two parallel vertical bars (||); maintain exact fixed bar count, straight rigid aluminum profiles, and continuous single-rivet pivot alignment.
   ```
2. **旋钮联动挡板（单事件，出料另拆镜）**：
   ```text
   STRICT MECHANICAL COUPLING from first frame to last frame: as fingers turn the rotary dial knob 90 deg, the separate short front guide plate translates continuously in exact simultaneous lockstep in every single frame with rigid housing walls intact.
   ```
3. **拉链 / 对称翻盖**：
   - 拉链：`Start strictly with zipper 100% CLOSED and flush at starting edge; slider pulls continuously along single track before flaps unfold.`
   - 翻盖：`Flip-top front and back lids remain STRICTLY EQUAL in width, depth, and rigid top hinge axis from closed to open, with lid axis fixed along the rear edge.`
4. **底部出液 / 沥水底座接地**：
   ```text
   Dispensing nozzle positioned strictly at the BOTTOM base facing downward; base rests FIRMLY GROUNDED flush on the sink countertop with a continuous dark contact shadow directly underneath.
   ```
5. **软体防压坑 / 细绳加粗 / 刮舀拆镜**：
   - `Silicone roller glides smoothly across fabric surface preserving intact fluffy fabric pile; elastic cord rendered clearly thick and continuous throughout tension.`
   - 刮舀拆 `Clip A`（`COMPLETELY UPSIDE-DOWN / BACK-SIDE UP squeegee wiping pan floor mirror-clean`）+ `Clip B`（`RIGHT-SIDE UP scooping gathered mound`）。
6. **插拔同轴（替换单一 `{{PORT_TYPE}}`，插入与拔出严格拆镜）**：
   - 插入：`Plug advances coaxially perpendicular to the socket plane matching exact {{PORT_TYPE}} port shape and seats fully flush into the port; maintain measured relative dimensions against fixed desk props.`
   - 拔出：`Fingers maintain coaxial pull straight outward along insertion axis keeping {{PORT_TYPE}} connector straight until clear of socket.`

- **禁用 AI 精密刻度/仪表充当参数铁证**：**不得依赖 AI 渲染的卷尺、直尺刻度、温度计表盘或电子秤读数证明数字卖点**（将刻度移出微距焦点，数值仅可依据真实 SKU 实测/规格来源由后期代码叠加；凡入镜表盘/印刷数字必放大 `2×` 核验；服饰平铺半胸宽与整圈换算口径同步参照 `ai-image-production` 垂类与真实感手册 §一/§三）。
- **物理逻辑与状态增量硬防线**：严查**不可能的相机/镜面几何**（如站在手机正面却声称后置自拍）、**零变化前后对比**（未抽扁的真空袋配“瞬间压扁”字幕）、**液体/配件镜内凭空消失**、**未插电却自亮 LED**、**悬空无源蒸汽**、**封闭袋内外同时出现同款纸巾**、**多手/三手/融指/断腕畸变与宠物体态重复**（结合画面人物数与合理遮挡逐帧核查肢体归属），以及**字幕与画面数量/面料/配色自相矛盾**。
- **气液特例**：干吹风机湿→干 FL2V **不写 `mist/spray/stream/water/droplets`**，只写透明气流与干爽位移。
- **跨镜状态守恒（`state_delta` 与 `N → N-1`）**：状态有变化的镜填 `"<state_in> -> <state_out>"`（如 `"desk_5_pens -> hand_1_desk_4"`），后镜首帧承接前镜 `state_out`，不凭空复位或边缘增生；画面字幕只描述对应时段内肉眼已发生的动作；盒盖末帧压实不回弹，动态构图四周安全留白 `>=5%`（按画幅短边计）。

---

## 四、A 档 2.0 真手机光学还原引擎（后处理顺序）

既有实测样本中 AI 裸片锐度常达真机 `2.3x+`（经验观察；QA 过锐判据见 `qa-and-postprod.md` §一 `>2.2x`）。UGC 片段本地合成**禁用人工正锐化**，按以下 5 步执行（**仅 AI 素人片段跑第 3 步 26mm 柔化**；商业微距、真实网页录屏、纯矢量卡及真实实拍跳过重复柔化，食品暖光跳过第 1 步冷白中和）：
1. **中性白平衡 + 亮白保护**：仅采样低饱和中性区（`sat<0.22, 35<Y<230`）调 RGB 增益（`0.93–1.07`），`Y>200` 平滑衰减回 `1.0` 防彩色道具把白墙染偏。
2. **Smart-HDR 分位映射**：对齐真机 `p01–p99` 亮度分布，抬死黑、压过曝。
3. **26mm 光学退化（必须在叠字幕之前 `apply_before_overlays=true`）**：轻度高斯 MTF 柔化（半径 `0.25–0.70`）+ `4:2:0` 色度柔化 + `~3px` 非周期手持微抖 + 轻微高光溢晕（`0.10`）+ 四角微暗角（`0.045`）+ 仅亮度通道时变 CMOS 微颗粒（`sigma ≈ 1.2–1.35`）。
4. **顶层叠加锐利数字花字**：在柔化底片上叠像素级清晰字幕，形成“柔底片 + 锐文字”真手机观感。
5. **环境底噪 + 真实 Foley（仅限有声模式）**：非静音成片按 `qa-and-postprod.md` §四阈值铺室内空气底噪（Room Tone）与真实/CC0 动作微音（`silent_pdp` 静音商详跳过）。
