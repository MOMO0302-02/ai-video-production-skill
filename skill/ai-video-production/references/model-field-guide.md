# 主流模型家族实战避坑与语法速查（Model Field Guide）

> **鲜度治理**：AI 模型以周为单位迭代，本手册仅沉淀官方未写明的实盘暗坑与语法边界；**下述参数名（如 `mask_url` / `enhance_prompt` / `generate_audio`）随官方直连 API 与聚合网关不同而异，提交前务必核对目标通道实时 Schema**；开工前实时查池与联网汰旧机制见 [capability-routing.md](./capability-routing.md)，未实测新特性统一标 `[待3镜沙盒自测]`。
> **防串味纪律**：单次出片**只读实际选用的 1–2 个模型条目**，切勿把 A 模型的特殊语法混写进 B 模型的 Prompt。

---

## 一、图像模型家族（首帧定型与锁品主力）

### 1. Google Nano Banana 系列（`NB3` 主力，淘汰同价旧 `NB 2.1`） · `last_verified: 2026-12-16`
- **定位**：素人真实感首帧、多图融合锁品、高服从度换原创脸指令的默认主力；`NB3` 最多支持 **14 张参考图（上限为最多 10 张物体参考 + 最多 4 张角色参考，而非任意混用）** 与原生透明底，当期网关同价且能力更优时按实时报价淘汰旧版 `NB 2.1`（10 图）。
- **黄金语序**：**Identity 必须在 Scene 之前**（严格按 6 层公式：抓拍形态 → 角色身份/商品锚点 → 动作服装 → 生活杂物场景 → 实测物理光+防贴纸 4 句 → 洁净约束），防背景光色温污染面部。
- **有效语法与避坑**：用直双引号 `"Exact Text"` 锁死包装大字；支持精确 HEX 色号；需要透明底抠图时写 `isolated transparent background cutout`，**勿混写桌面/地板场景词**；**局部 `mask_url` 编辑输入图勿用带透明通道的 PNG/WebP（兼容实底 JPEG/PNG）**；竖屏带货建议 `leave top 22% clean for overlay`；多镜同房必须把已验真首镜放进 `ref[0]` 做单母图硬锚定。

### 2. OpenAI GPT Image 系列（如 `GPT Image 1 / 1.5 / 2.6` 网关别名） · `last_verified: 2026-12-16`
- **定位**：**仅限无真人脸**的高难度密字包装盒、复杂插画、POD 印花、实物质检静物锚点特种主力；支持最多 **16 张**输入参考图与局部遮罩编辑（注：OpenAI 官方直连 `/v1/images/edits` 使用 **`mask`** 文件字段并返回 `b64_json`/URL，部分聚合网关封装为 **`mask_url`**）。
- **致命红线**：**严禁传入外部真人/原博主脸部参考图！** 其视觉人脸权重极易压倒文本否定，即便写了 `NOT the woman in image 1` 仍高概率克隆原图人脸，触发肖像侵权红线。
- **成本与分界**：高质档位单价显著高于 `NB3`，仅在 `NB3` 2K/4K 仍搞不定超密插画包装且 **100% 无真人脸** 时才升级选用；**仅限已核验商用授权的素材遭误拦截时** 0 重试秒切 `NB3` 或 `Seedream`（缺授权一律硬停，禁换通道绕行）；`<10px` 超密小字进视频仍易微闪。

### 3. ByteDance Seedream 系列（`4.0 / 4.5 / 5.0 / 5.5`） · `last_verified: 2026-12-16`
- **定位**：`4.5` 强在电商海报与中文大字（4–8 字最稳）；`5.0/5.5` 强在电影暗调体积光微距、结构化信息图与原生透明底（**透明底仅限 PNG 格式，选 JPEG 无效**）；参考图上限依子版本区分：**`4.0 / 4.5 / 5.0-lite` 最高 14 张，`5.0-pro / 5.0-flash / 5.5` 等新版多上限 10 张**。
- **语序与禁区**：直双引号锁字；`4.5+` **忌形容词堆砌，且严禁把 `4K`、`16:9`、`9:16` 写进 Prompt 正文**（全交 API 参数）。单字少笔画优先局部框选重绘，注意部分网关 `5.5` 图生图按输入参考图逐张计费，多图素人 UGC 需对比 `NB3` 实盘单价。

### 4. FLUX（`2` / `Kontext` / `3 Klein`）& Midjourney v7 · `last_verified: 2026-12-16`
- **FLUX 3 Klein**：极低成本快出与无脸换景新星，部分网关 1–10 张输入参考图不额外加费；**关键参数避坑**：`enhance_prompt` 常默认开启，做精确锁字或局部改图时务必显式设 **`enhance_prompt=false`** 防系统篡改原文与构图 `[待3镜沙盒自测]`。
- **FLUX.2 / Kontext**：精确品牌 HEX 色号（`exact HEX color #xxxxxx`）、多角度 3–5 张产品图几何硬锁换景、结构化 JSON 批量出图。**致命点：基本不响应 Negative Prompt**，全部约束必须正向写透；无 `[Reference Product Fused]` 类伪标签语法。
- **Midjourney v7**：用 `--oref <URL>` + `--ow` 锁对象（`25–50` 借质感、`100–300` 自然融景、**`400–1000` 严格锁品**），配 `--sref` 锁画风。**劝退场景**：天生影楼商业精修审美，**不适合冒充粗糙真手机素人实拍**；中文超密小字弱于 Seedream/NB3。

---

## 二、视频模型家族（单镜微动、双帧物理、短镜攻坚与强 IP 路由）

### 5. 快手可灵 Kling 系列（`2.6` / `3.0` / `4.0` / `4.0 Flash`） · `last_verified: 2026-12-16`
- **定位**：强 IP 收藏品/影视周边与高难物理 **FL2V 双帧锁定**旗舰主力；标准 `Kling 4.0` 支持多关键帧与最高 4K HDR（**重要约束：`dynamic_range=hdr` 仅支持 1080p/4K HEVC BT.2020 HLG，在 `720p` 档位下会被拒绝** `[待3镜沙盒自测]`）。官方直连同时支持**新版 API Key（Bearer）**与**传统 AccessKey/SecretKey JWT** 两种鉴权，切勿写死单个方案。
- **版本致命分界**：**`Kling 4.0 Flash`（速享低价档）仅支持单首帧，不支持尾帧与多关键帧** `[待3镜沙盒自测]`！凡需首尾帧双锁（FL2V）必须切标准 `Kling 4.0` 或其他确认支持 FL2V 的模型。
- **语法与避坑**：中文推荐**运镜前置**；**I2V 严格 Delta 原则**（不重述首帧外观）；**必写 Motion Endpoint（静止收束终点）**（如 `camera settles into a static centered product shot`；不写运镜常触发慢推，需静止写 `static locked-off shot`）；胶片/大光圈堆栈词 UGC 禁用；流体/织物压低动作幅度 `[待3镜沙盒自测]`；**原生音频陷阱**：无明确强动作音事件时即使写 `zero music` 模型仍可能塞配乐，ASMR/静物镜请设关闭音频并在后期铺真实 Foley。

### 6. MiniMax Hailuo / H3 系列（`02` / `2.3` / `H3`） · `last_verified: 2026-12-16`
- **定位**：高性价比稳态 I2V 与**高版权容忍度方案**；`Hailuo 02` 及部分网关支持首尾帧（FL2V）。
- **黄金语序**：**时间轴分段法**（`0-2s: ...; 2-4s: ...`）打破监控静态感；对传统负向词响应弱，改正向物理边界。
- **六大必防踩坑**：
  1. **`H3 R2V` 图频上限与溢价**：纯参考图最高可传 **9 张**（通常**前 5 张包含在基础价内**，第 6–9 张与部分网关加图规则按官网计费）；**严禁盲目传 `reference_video_urls`**，视频参考按 `input_s / output_s` 倍增溢价且有最低输入时长限制；
  2. **分辨率门槛**：官方 Hailuo I2V 最低边长下限 `>300px`（`H3 R2V` 通常 `256–5760px`），但**在本系统带货规范中统一执行 `短边 >= 600px`** 作为清晰度防糊红线；
  3. **无口播人物不声明静音会莫名张嘴**：必写 `the character is mute with relaxed closed lips` 并明确视线落点；
  4. 干写 `walk` 易原地踏步：必给相对镜头运动矢量（`walks forward toward lens while camera tracks laterally`）；
  5. **开源 `MiniMax-H3` 本地权重特例**：若自建开源 `MiniMax-AI/MiniMax-H3` 推理，`352p–416p` 空间指令遵循度在早期社区反馈中往往高于直接拉高分辨率 `[待3镜沙盒自测]`；
  6. **FL2V 尾段落地静帧**：双帧末尾/起手常残 `0.3–0.6s` 定格，合片前按 [qa-and-postprod.md](./qa-and-postprod.md) 裁除首尾异常静帧。

### 7. ByteDance Seedance 系列（`2.0 Mini` / `2.5 Flash` / `2.5`） · `last_verified: 2026-12-16`
- **定位**：普通日用/结构化商品的高性价比 FL2V 物理主力（`2.0 Mini`），以及多模态长视频（`2.5 Flash / 2.5`）。**硬限制：`first_frame / last_frame`（FL2V）与 `reference_image / reference_video / reference_audio` 在 API 中严格互斥，绝不可混传**。
- **黄金 6 要素语序**：`主体 → 动作与刚体锁 → 场景 → 风格光源 → 慢运镜 → 声音`（部分网关支持 `@Image_1 / @Video_1 / @Audio_1` 索引语法，非官方通用标准，`@Image_N` 语法以当前网关 Schema 为准 `[待3镜沙盒自测]`）。
- **五大必防踩坑**：
  1. **计费陷阱**：`seedance-2-mini` 无需原生音频时**必须显式设 `generate_audio=false`**（开音频常显著加价，具体差价以当期官网/网关实时报价为准）；`2.5 Flash / 2.5` 单秒价显著高于 `2.0 Mini`，常规带货勿误选；
  2. **强 IP 版权高压线**：对漫威、迪士尼、潮玩盲盒、知名动漫 IP 拦截极严；**仅限已核验合法商用授权且合规之素材**优先选高容忍通道 `Kling` / `MiniMax H3`（遇误伤 0 重试切回退链），**授权缺失或不明一律硬停，严禁借换模型绕过审核**；
  3. **多色阶梯弹出物易翻色** → 改同色或拆“触发短镜 + 0 帧硬切已弹出定格镜”；
  4. 多参任务务必明确每个参考对象的角色职责；
  5. **`480p` 严控边界**：仅无文字（non-text）、无精细纹理的低客单 UGC 辅助短镜试投（详见 [capability-routing.md](./capability-routing.md)）。

### 8. Google Veo 3.1 & Gemini/Flow Omni 1.2 Flash · `last_verified: 2026-12-16`
- **精确参数边界**：**`Veo 3.1` 官方单镜支持 `4s / 6s / 8s` 三档（部分多参考图/1080p/FL2V 模式强制 `8s`）**；**`Omni 1.2 Flash` 官方云端通道：T2V/I2V 支持 `3–15s`，FL2V 支持 `3–10s`，视频局部 `edit` 模式禁止传 `duration`，且 `first_frame/last_frame` 与 `reference_image_urls / character_ids` 严格互斥** `[待3镜沙盒自测]`。
- **黄金语序（Ingredients-First）**：前 30% 权重最高，按 `景别 → 主体 → 单动作 → 风格 → 单运镜/防溶图护栏 → 音频` 排布；胶片颗粒词（`16mm film grain`）仅限品牌叙事片，UGC 禁用。
- **四大必防踩坑**：
  1. **字面解析否定词**：写 `no text / no walls / zero cuts` 反而召唤文字/墙/切镜！一律纯正向描述（如 `clean bare matte surface completely free of markings`）；
  2. **多切溶图灾难**：单条严守 `2–5s`（输出过长则本地 0 帧裁剪）单一微动作 + 0 帧硬切；
  3. 有对话时明确说话人防模型乱画字幕；
  4. **`Omni 1.2 Flash` 横移增生与尾段漂移**：多件陈列锁固定机位防边缘增生，合片前经 12–16 帧快筛定裁切窗。

### 9. OpenAI Sora 2 / Sora 2 Pro（已官方退市，仅作历史参考） · `retired_at: 2026-09-24`
- **退市通知**：OpenAI 已于 **`2026-09-24` 正式下线 Sora 2 API/服务**，当前严禁作为在役默认或可选生产通道；仅保留其经验证的**历史方法论迁移至其他长镜模型**：禁用模糊副词（`quickly / slowly`），改用**定量步数与节拍**（`takes four measured steps, pauses for a beat`）及固定色标锁色调。

### 10. Runway Gen-4 Turbo / Gen-4.5 · `last_verified: 2026-12-16`
- **定位**：首帧外观硬锚定的电影感单首帧 I2V（`Gen-4 Turbo` 高速 / `Gen-4.5` 高写实运动）；官方核心 `POST /v1/image_to_video` 以单首帧驱动为主，铰链/折叠等硬机械双帧锁仍交 `Kling` / `Seedance` `[待3镜沙盒自测]`。
- **黄金语序（纯变化量分离轨道）**：严禁重述首帧静态外观；把 `<=1000` 字符预算按 `运镜方式 + 主体动作 + 环境微动 + 光影演进` 4 条变化轨道直写，明确状态（`subtle / continuously / holds steady`）。
- **官方参数与避坑（核实自 Runway Developer Docs）**：
  1. `ratio` 仅接受官方白名单（`Gen-4.5` 与 `Gen-4 Turbo` 共用主比例：`1280:720`、`720:1280`、`1104:832`、`832:1104`、`960:960`、`1584:672`；**注意 `Gen-4 Turbo` 官方白名单不含 `672:1584`**，勿错写！）；输入图宽高比 `0.5–2.0`；
  2. `duration`（常用 `2–10s` / 固定档）与 `seed`（相同 `seed` 可得高度相似结果，但**非绝对比特级完全一致**，抽卡仍需验收）；官方 API 无虚构的 `promptExpansionMode` 参数；
  3. 品牌/电影感较强，用于素人手机带货需严守去 AI 假光并在后期做 26mm 真实光学柔化校准 `[待3镜沙盒自测]`。

### 11. Alibaba HappyWan / HappyWan Prime · `last_verified: 2026-12-16` `[待3镜沙盒自测]`
- **定位**：新一代 5 合 1 短镜攻坚引擎，支持文生、首尾帧、最多 **50 张参考图 / 10 条参考视频 / 10 条参考音频**、`edit` 与 `extend`（可配合 `return_last_frame=true`）；**`duration` 最低支持 `2s`**，用 2s 短镜攻坚可压低高单价单秒消耗。
- **四大必防踩坑**：
  1. **三向模式严格互斥**：`first_frame / last_frame`（FL2V）与 `reference_image_urls` / `edit` 严格互斥（依当期 Endpoint Schema 校验）；
  2. **`edit` 模式硬锁**：设 `reference_task_type="edit"` 时须配 `duration=-1` 且 `aspect_ratio="adaptive"`（部分云端通道要求输出不越界时长）；
  3. **输入参考视频双边计费**：传 `reference_video_urls` 时输入与输出秒数双边计费，必先裁剪源片至最短再报价；
  4. **勿用来盲铺 5s 走量长镜**：单秒单价显着高于走量档，专攻 2–3s 难镜、局部视频编辑与多图一致。

### 12. 新一代性价比与多图候选（PixVerse v6 / Vidu Q4 / Wan 3.0 商业云端） · `last_verified: 2026-12-16` `[待3镜沙盒自测]`
- **PixVerse v6**：低价多图与首尾帧候选（注意官网/网关区分：**标准 I2V/多图融合 endpoint 与双帧首尾过渡 `transition` endpoint 常分设不同入参**；关闭 `generate_audio_switch` 可显著省费，具体降幅查当期报价）。
- **Vidu Q4**：多主体一致候选，最多支持 **15 张参考图 + 3 条参考音频**（最高 4K），适合多配件套装与品牌角色连镜验证。
- **Wan 3.0 Video（商业云端版）**：支持音频开关与参考视频（同样存在输入视频同步计费与 `<=` 通道上限总秒数限制，例如 `输入+输出` 总时长受控），2s 短镜微推可作为高性价比探雷备选。

---

## 三、开源本地栈（0 边际成本底座）

> **精简分层与避坑红线**：完整 Tier 0/1/2 路由矩阵、Faster-Whisper VAD 排雷、离线字体、Remotion `useDelayRender()`、多语字幕能力探针、`Practical-RIFE` 四重隔离护栏与永久淘汰清单**唯一真源统一见 [qa-and-postprod.md](./qa-and-postprod.md) 第五节**；本地工具入口为 [scripts/postprod_kit.py](../scripts/postprod_kit.py)。

| 模块 | 推荐开源/本地工具 | 核心定位与已核参数约束 |
| :--- | :--- | :--- |
| **本地图像/精准重打光** | **ComfyUI**（ControlNet / IP-Adapter / IC-Light / Inpaint） | 高客单大牌“实拍商品抠像 + AI 换景重打光”与批量离线出图 |
| **本地开源视频（Wan 2.2 家族）** | **Wan 2.2**（`TI2V-5B` / `MoE A14B` / `Animate` / `S2V`）· `last_verified: 2026-12-16` | `TI2V-5B` 原生 `1280×704@24fps`，**在 24GB 显存跑稳需传 `--offload_model True --convert_model_dtype --t5_cpu`**（量化/卸载可进一步下探至消费卡）；`MoE A14B` 480p/720p FP16 需 80GB+，FP8 约 24GB，GGUF+Offload 需 12–16GB VRAM + 32–64GB 内存 `[待3镜沙盒自测]` |
| **本地开源视频（LTX-2 & 长窗）** | **LTX-2 / LTX-2.3**（原 LTX-Video）、**FramePack** · `last_verified: 2026-12-16` | `LTX-2/2.3` 支持**原生音画联合**与 **FL2V 首尾帧**（`Distilled` 8 步 / `Dev` 30 步）。**两大硬约束**：帧数必须严格满足 `8n + 1`（如 `97`/`121` 帧），**空间尺寸须为 `32`（单阶段）或 `64`/`128`（随具体多阶段管线与蒸馏/空间超分倍数而定，以官方流水线配置为准，而非写死 1024p）倍数**；Prompt 写 4–8 句现在时段落（`<200` 词，忌逗号堆砌，I2V 只写变化量）；无损 PNG 输入可先轻度 H.264 预对齐 `[待3镜沙盒自测]`；`FramePack` 适低显存长窗 |
| **本地后期与长叙事参照** | `postprod_kit.py` + `FFmpeg/PyAV` + `Faster-Whisper` + `@remotion/captions`；叙事框架 `HKUDS/ViMax`、`SkyReels-V2` | 完整音频母带、多语 RTL/泰语字幕梯队、`Practical-RIFE` 护栏与 4 重验证规则统一见 [qa-and-postprod.md](./qa-and-postprod.md) |
