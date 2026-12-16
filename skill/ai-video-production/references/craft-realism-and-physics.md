# 真实感提示词工程、物理机械控制与 A 档 2.0 光学还原

> **经验优先级**：AI 成片的真实感主要决定于首帧底图（经验占比约 **70%**，包含真实肤质、自然生活杂物、准确物理光源与接触阴影），其次决定于单镜单动作微动 + 本地 0 帧硬切 + 零成本真手机光学退化（约 **30%**）。底图一旦出现棚拍光、磨皮塑料脸或抠图浮空，下游任何顶级视频模型都救不回来。

---

## 一、首帧生图万能 6 层公式与防贴纸融合

### 1. 强制 6 层语序（Identity 必须在 Scene 之前）
将角色/主体身份块置于场景描述之前，可防止背景光照词污染面部特征或导致换脸失败：

```text
[1. 手机抓拍形态与机位]
+ [2. 固定身份块（年龄/族裔/五官/发型/自然毛孔肤质）或 不可变商品视觉锚点]
+ [3. 服装/手持状态与具体放松微动作]
+ [4. 有人住的真实生活杂物场景]
+ [5. 实测物理光源 + 防贴纸物理融合 4 句]
+ [6. 洁净约束（零乱码/零水印/屏幕留白交后期）]
```

- **真手机正向质感词（替代一切影楼精修词）**：
  `raw unedited iPhone smartphone snapshot, natural deep depth of field, subtle digital sensor noise in shadows, casual slightly off-center framing, authentic smartphone optics`（仅画面中真实出现人物皮肤与发丝时追加：`visible skin pores, stray flyaway hairs`；**静帧 Prompt 严禁写 `30fps` 等视频帧率词**）。
- **多图合成防“抠图浮空/贴纸感”融合 4 句咒语（多参考图同框必写，FLUX 等弱负向模型优先正向描述第 4 句）**：
  1. 接触阴影：`strong dark contact shadows directly under shoes/feet/hands where they touch the floor/surface`
  2. 环境遮蔽：`soft natural ambient occlusion in contact crevices`
  3. 环境色反光：`subtle environmental color bounce from surrounding walls/floor onto clothing edges and skin`
  4. 正向光学融合：`seamless optical integration with natural depth falloff, matching exact color temperature, exposure, and subtle sensor grain of the background scene`

### 2. 正版包装与带标商品防白牌锁
- 涉及美妆、护肤、个护、潮玩盒、数码外包装等带印刷单品，**严禁在 Prompt 中写 `unbranded`、`plain blank`、`无字`、`无Logo`**（洗成空白光瓶一眼廉价假货感）。**即使拍摄无标通用款或背景配角手机/道具，Prompt 中也严禁出现 `unbranded` 字样**，一律改用正向材质词（如 `clean logo-free matte black aluminum`、`plain dark silicone`）描述。
- **单 SKU 纯净锚图防克隆**：若商家原图是多瓶/套装合影，生成单品特写或手持软露前**必须先裁出单一干净 SKU 图作为参考**（避免 AI 在手里或桌面背景克隆出多余副瓶），前景适当放大主体占比（约 `40%` 画面高度）叠加真实 3D 拿取/微倾/轻拍动作，优于呆板 2.5D 静图轮播。
- 正确做法：喂入 **短边 `>= 600px`（带标密字建议 `>= 1000px`）** 的高清去水印实拍参考图，用直双引号 `"Brand Name"` 锁死主体正面大标，生成首帧后 **放大 `2×` 逐字核验无乱码**；顶部构图留白建议 **`top 22%`** 对齐主流短视频平台顶部安全区；进入视频阶段后，**带字面旋转严格控制在 `<= 30°`**，且超细 `<10px` 密字尽量靠景别避开大幅运动防闪烁。
- **细部结构与连接件锁定**：`visual_lock_anchors` 除主体外观与包装文字外，必须锁死跨镜高频漂移的**连接件/五金形态、非正面/背面结构及容器/桌面初始件数**。

### 3. 双轨光影边界与防“AI 假光”量化铁律
- **UGC / 素人带货 / 人设号永久拉黑 5 类 AI 假光毒词**：
  1. `warm golden morning light` / `golden hour glow`（把冷白墙洗成廉价橘黄）
  2. `fairy-light bokeh` / `warm string lights`（浮夸假散景）
  3. `cozy warm glow` / `cinematic soft diffused lighting`（抹掉真手机硬阴影）
  4. `studio fill light` / `ring light beauty glow`（把普通暗卧室拍成亮棚）
  5. `8K, masterpiece, ultra sharp, DSLR 85mm f/1.4, flawless skin, porcelain skin, smooth gimbal glide`
- **严防否定句字面泄露（极易踩坑！）**：许多图像/视频模型会字面抓取 Prompt 里的关键词而忽略前面的 `no / zero`。因此，**上述 5 类假光毒词以及变形诱导词（`spin` / `360` / `fast zoom` / `morph`）不仅禁止正向出现，也绝不要以 `zero warm golden cast`、`zero morphing` 等否定句式反写进 Prompt**；一律改用**纯正向物理描述**（例如用 `5600K flat neutral indoor overhead LED light` 替代 `zero warm golden cast`，用 `rigid continuous metallic geometry holding exact rivet shape` 替代 `zero morphing`）。
- **例外边界索引（商业微距与食品暖中性光）**：商业微距大片允许明确光位与色温的受控三点布光（如 `4200K directional soft key light + 6500K crisp rim light`）；食品食欲感允许 `3800K–4500K` 暖中性食拍窗光；两者仍禁用上述笼统网感词。详细垂类例外与服饰 VTON 全套互锁规范统一见 [ecom-verticals-and-conversion.md](./ecom-verticals-and-conversion.md)。
- **实测光照锚点与扁平星型母图锚定**：
  - 开拍前测清场景基准光照：冷白吸顶锚定 `5600K`（`R-B` 误差控 `±8` 内）；暗阴天/夜间卧室保留低亮度背景（`Y ≈ 85–95`）与墙角暗影，严禁自动提亮；直射硬日光显式写出斜射硬投影。
  - 同片多镜、换配色或定制印花（POD），**优先采用扁平星型锚定（Star Anchoring）**：把已验真的**第 1 张主母图（如 `K01`）直接固定在后续所有同场景首帧的 `ref[0]`**（距主母图 `<= 1` 跳，实测跨镜色温误差极低），把形态/动作参考图放在 `ref[1..N]`；**避免 `K01→K03→K05→K06` 这类 3–4 跳串联**导致色温与清晰度逐跳漂移（仅 FL2V 紧邻尾帧可做 2 跳承接，且 Gate 1 仍须对照 `K01` 校色）。
  - 服饰上身与平铺/对镜互锁（SSOT）详见 [ecom-verticals-and-conversion.md](./ecom-verticals-and-conversion.md) 第一节。

---

## 二、单镜微动作视频防溶图 5 条铁律

1. **单条只做 1 个连续微动作，严禁跨越切点或换装**：Prompt 首尾写明 `Continuous single take, uninterrupted real-time shot, zero cuts, zero dissolves, zero transitions`。所有快切与换装全由本地 0 帧硬切完成。
2. **I2V 严格 Delta 原则（只导变化，不重述外貌）**：开头用一句 `Keeping the exact same [subject/outfit/single bag/room] from the first frame unchanged...` 锁死现状，把 **80% 篇幅留给手部/头部/重心的具体物理微路径**，防止模型重新理解外貌时中途长出第二只包或改领口。
3. **高成功率动作 vs 高翻车禁区**：
   - ✅ 稳态高过审微动作：拨刘海、指腹轻拍、刷子轻扫、轻晃衣架、镜前移重心 `20°` 微笑、单手触碰包带/按键、刚体 90° 平稳转动检查盒面。
   - ❌ 高翻车禁区：双臂交叉抱胸（多手穿模）、`360°` 连续大转身（服饰/配件复制）、单镜直接穿袖套头、徒手大角度翻鞋底（强拆为正侧镜 + 去手静物斜卧鞋底特写）、单镜系细丝带打结或悬空夹取透明薄片。
   - 🛑 **纯配乐露脸防“无声对口型”与切前收手**：纯配乐无旁白的正面露脸镜，Prompt 必写 `strictly closed-mouth silent smile, zero speaking mouth movement, at most 1 slow natural blink`（防止视频模型自发张嘴说话或 `<0.7s/次` 机械高频眨眼）；单镜手势须**提前 `>= 0.35s` 自然垂落收势**后再做 0 帧硬切，防硬切瞬间截断悬停半空的手臂。
4. **动作时序前置防截断**：若需从 `4s` 视频裁取 `1.5–2.5s` 紧凑演示拍，Prompt 显式把核心动作压缩在 `0–2s`，`2–4s` 留自然稳态停顿，避免裁剪时切在半动作上。
5. **`r2v` vs `i2v` 精确边界**：仅当镜头是**单一固定机位、无快切、地砖倒影或复杂接触影极难重绘**时才用多参考 `r2v`；凡含多切镜、单品切上身、换装变装，一律走 **首帧 + 单镜 `i2v` + 本地 0 帧硬切**。

---

## 三、物理与机械控制体系（根治第一大翻车痛点）

物理与机械连续性失效是工业级成片最主要退回原因之一。凡涉及折叠、开合、旋拧、插拔、出液或软硬接触，必须执行以下硬控：

### 1. 5–8cm 短行程起手对准帧铁律
插拔、拧转、揭贴纸等操作，严禁从“空桌面 → 已完成”大跨度硬赌首尾帧插值。Gate 1 必须先生成**手指/工具/插头距接触点 `5–8cm` 且轴线对准**的起手帧；旋拧类首尾帧的手腕与手指必须存在真实旋转角度与空间位移（禁止把手钉死在同一坐标）。

### 2. Gate 1 机械 6 项人工必检表（全过才准烧视频）
- [ ] **方向对齐的起手与闭合/开口终态**：打开动作（拉开/展开/揭开）首帧是否 `100%` 完全闭合（未拉先开口 = P0）？合拢/收纳动作首帧是否严格承接前镜 `state_out` 并压实锁紧至末帧？
- [ ] **拓扑与铰链位移**：首尾帧零件数、单轴铰链位置、手腕位移是否真实且无多余幻觉杆件？
- [ ] **等大与梯级比例**：前后翻盖、大中小多件套相对固定桌面参照物是否比例准确？
- [ ] **出液口、接口孔型与接地影**：底部出液位、实际插口型号（如 USB-A / USB-C 等写明）、插头垂直度及底座接地阴影是否锁定？
- [ ] **逆向复合动作拆镜**：如“背面刮净 → 正面舀起”“拉开 → 合上”是否已拆成 2 条独立单向短镜？
- [ ] **彻底清零变形词（含否定式）**：Prompt 全文（包含否定句）是否彻底清除了 `spin`、`360`、`fast zoom`、`morph`（含 `morphing`）以及 5 类假光毒词，全部改用正向物理描述？

### 3. 6 大高频机械双帧锁句模板（配合 FL2V `first_frame + last_frame`，4–5s）

1. **折叠铰链与并行并拢**（折叠凳、夹子、折叠支架；默认正反双写可选以兼容支持负向约束的 FL2V 模型，若使用 Veo 等字面抓取模型则删去 `ZERO...` 尾句仅保留正向刚体锁）：
   ```text
   STRICT GEOMETRY LOCK: fold BOTH rigid straight arms smoothly around the single central circular pivot rivet into two parallel vertical bars (||); maintain exact fixed bar count, straight rigid aluminum profiles, and continuous single-rivet pivot alignment. [可选强锁，仅支持负向词模型保留: ZERO extra upper hinge, ZERO extra phantom struts, ZERO rubber-like bending.]
   ```
2. **旋钮与挡板联动 + 定向出料**（切片机、调档旋钮）：
   ```text
   STRICT MECHANICAL COUPLING from first frame to last frame: as fingers turn the rotary dial knob 90 deg, the separate short front guide plate translates continuously in EXACT SIMULTANEOUS LOCKSTEP in every single frame (ZERO delay/lag); freshly cut slice exits cleanly out the OPEN BACK-RIGHT space (ZERO tall side wall).
   ```
3. **拉链与对称翻盖**（按需选用拉链段或翻盖段）：
   - *拉链开合*：
     ```text
     Start strictly with zipper 100% CLOSED and flush at starting edge (NEVER pre-opened); slider pulls continuously along single track before flaps unfold.
     ```
   - *对称翻盖*：
     ```text
     Flip-top front and back lids remain STRICTLY EQUAL in width, depth, and rigid top hinge axis from closed to open, with lid axis fixed along the rear edge.
     ```
4. **底部出液 / 沥水底座接地**（洗刷、沥水篮、立式底座）：
   ```text
   Dispensing nozzle strictly positioned at the BOTTOM base (ZERO spray onto push-button); base rests FIRMLY GROUNDED with natural contact shadow on sink/countertop (ZERO mid-air floating, ZERO water leaking out of suspended base).
   ```
5. **软体防压坑 / 加粗弹性绳 / 刮舀拆镜**（粘毛滚轮、绑带、刮勺）：
   ```text
   Silicone roller glides smoothly across fabric surface preserving intact fluffy fabric pile; elastic cord rendered clearly thick and continuous throughout tension.
   ```
   - 刮舀必拆 2 镜：`Clip A`（`COMPLETELY UPSIDE-DOWN / BACK-SIDE UP squeegee wiping pan floor mirror-clean`）+ `Clip B`（`RIGHT-SIDE UP scooping gathered mound`）。
6. **插拔同轴守恒与多件套比例**（使用前将 `{{PORT_TYPE}}` 替换为真实规格 `USB-A` / `USB-C` / 当地电源插头，勿混写双选）：
   - *插拔/对齐类*：
     ```text
     Object enters and exits with IDENTICAL orientation; plug aligns coaxially perpendicular to socket plane matching exact {{PORT_TYPE}} port shape; maintain measured relative dimensions against fixed desk props.
     ```
   - *移除/拆下类*：
     ```text
     Fingers maintain coaxial pull straight outward along insertion axis keeping {{PORT_TYPE}} connector straight until clear of socket.
     ```
- **气液特例警示**：干吹风机湿→干 FL2V **视频 Prompt 严禁出现 `mist/spray/stream/water/droplets` 等液体词**（会诱发风嘴喷白雾水柱），只写 100% 透明气流与干爽物理位移；抽洗机必写吸头 100% 贴面抽吸纯液渍。
- **跨镜单向状态守恒（`state_delta` 与 `N → N-1`）**：
  - **仅状态发生变化的镜头填写可选字段 `state_delta`**（格式 `"<state_in> -> <state_out>"`，如 `"desk_5_pens -> hand_1_desk_4"`、`"slot2_full -> empty_locked"`、`"lamp_off -> lamp_on"`；无状态变化的纯展示镜可省略，不必全镜强填）；
  - 同一连续场景下，后镜首帧必须严格承接前镜 `state_out`（禁止无因时光倒流：已点亮退回熄灭、已绘制退回白纸、从容器/桌面拿走 1 件后原位未减至 `N-1`）；仅明确展示复位动作或显式换场时允许重置；
  - 多件定数陈列优先固定机位；若需运镜，必须确保移动过程中数量严格守恒不边缘增生。
- **动态构图防裁切铁律**：按最终输出画幅检查首帧、尾帧与动作极值帧，保证商品关键轮廓、把手、按钮、施力接触点与人物眼额保有合理留白（建议 `>=5%–8%`），不被画幅或微变焦误裁（仅计划内特写/微距允许局部出画）。
- **合盖压实防回弹 + 字幕动作“肉眼实发生”**：盒盖/卡扣合拢镜末帧须压实锁紧至最终帧（防末尾回抬，且裁除开场反向扫手）；画面字幕与口播仅可描述对应时段内**肉眼已真实发生**的动作（未出墨、未转动、未拉合或未展平时不得提前写“已画出/旋转/拉合/180°平铺”）。

### 4. 8 类刚性失效快速诊断对照
| 失效类型 | 典型症状 | 根治手法 |
| :--- | :--- | :--- |
| 1. 结构形变 / 多杆幻觉 | 折叠腿变弯、多出幽灵支撑杆、短挡板变高墙 | 首尾帧锁骨架 + 单铰链刚体描述（兼容模型附 `ZERO extra struts / rubber bending`） |
| 2. 开合状态机破坏 / 铰链瞬移 | 顶翻盖中途变侧翻、未拉拉链先开口 | 方向对齐首帧（开启镜 100% 闭合）+ 4–5s 短行程锁死单一铰链轴 |
| 3. 机构脱耦与滞后 | 旋钮转完挡板才动、手悬空盖子自关 | 写死 `EXACT SIMULTANEOUS LOCKSTEP` 与明确手指施力点 |
| 4. 前后盖不等大 / 朝向反转 | 翻盖缩水、液体喷向按钮、刷毛进出反了 | 锁等大比例 + 底部出液 + 进出朝向守恒锁 |
| 5. 压坑 / 细绳蒸发 / 刮舀混淆 | 滚轮把毛衣压平凹坑、720p 细绳消失 | 加绒面完好保持描述、首帧加粗细绳、刮舀拆 2 镜 |
| 6. 物质守恒失效与状态回滚 | 整物不消出碎末、取走 1 件原位仍剩 N 件、已亮/已画状态退回初始、边缘增生同款、合盖末段微回弹 | 消耗前后态 0 帧硬切 + `state_delta` 显式承接与 `N→N-1` 锁 + 末帧压实与帧差裁尾 |
| 7. 尺码比例与接口错位 | 迷你款和大款一样大、错插接口 | 固定桌面参照物锚定实测相对比例 + 显式标明单一 `{{PORT_TYPE}}` |
| 8. 多手畸变与假笑歪脸 | 切镜冒出第三只手、露脸油光歪斜 | 明确画内手部归属 + 露脸必过 Gate 2 `2×` 人脸放大检 |

---

## 四、A 档 2.0 真手机光学还原引擎（零成本后处理核心顺序）

AI 裸片在锐度上往往明显高于真手机实拍（常见达 `2.3x+`）、高频噪底更强，这是观众一眼识破“AI 塑料味”的底层光学信号。UGC / 素人实拍类成片在本地合成时，**全面禁用人为对比度锐化（如 `crisp_contrast` / 过度 `unsharp` 正锐化）**，严格按以下 5 步顺序执行（**注**：仅 AI 生成素人片段走第 3 步 26mm 柔化退化；**商业微距、真机网页 `web_recording`、纯矢量卡片及真实手机实拍切片**跳过重复 `26mm` 物理退化——混合流由 AI 补镜匹配实拍母片基准；食品暖中性光同样跳过第 1 步冷白中和以保留 `3800K–4500K` 食欲色调）：

1. **中性像素白平衡 + 高光白点保护**：仅采样画面中低饱和中性区（`sat < 0.22` 且 `35 < Y < 230`）校准 RGB 增益（限幅 `0.93–1.07`），并对 `Y > 200` 亮白区域将增益平滑衰减回 `1.0`（防止大面积鲜艳道具把白墙/白盒染偏色）。
2. **Smart-HDR 单调分位映射**：对齐真手机亮度分位曲线（`p01–p99`），适度抬升 AI 死黑阴影、压回惨白过曝。
3. **26mm 手机镜头物理退化（必须在叠字幕之前！）**：
   - 按 `AI/真片` 拉普拉斯方差锐度比自动施加轻度高斯 MTF 柔化（半径约 `0.25–0.70`）；
   - `4:2:0` 色度轻柔化（U/V 缩小再还原，模拟手机 ISP 色度压缩）；
   - 非周期多频正弦手持呼吸微抖（边缘裁切缩放，幅值约 `3px`，零黑边）；
   - 轻微高光溢晕（`Y > 220` 强度约 `0.10`）+ 极轻四角暗角（`0.045`）+ 暗部略强、亮部极弱的**仅亮度通道时变 CMOS 微颗粒**（`sigma ≈ 1.2–1.35`，禁用彩色颗粒防 720p 彩噪雪花）。
4. **顶层叠加锐利原生数字花字与安全区 UI**：在已柔化的镜头底片之上叠加锐利、像素级清晰的数字字体与徽章，还原真平台“柔底片 + 锐文字”的潜意识真实感分水岭。
5. **轻环境音底衬**：在商用 BGM 下叠加极低电平的真实室内空气底噪（Room Tone）与克制的动作微音（Foley），消除“完全静音的 AI 画面硬铺音乐”的抽离感。
