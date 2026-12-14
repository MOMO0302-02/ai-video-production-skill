---
name: ai-video-production
description: >-
  End-to-end, provider-agnostic AI and hybrid e-commerce video production system covering AIGC,
  live-action shooting, compliant remix/re-editing, and real+AI workflows across all categories
  (gadgets, apparel/VTON, food, beauty, large appliances, collectibles/blind boxes) and all global
  markets (US/EU, CN, SEA, JP/KR, MENA, LATAM — TikTok, Meta, Shopee, Lazada, Amazon, Douyin).
  Covers scripting, storyboarding, capability routing, prompting, budgeting, API/MCP/local/WebUI
  execution, mobile web recording, broadcast post-production, and multi-gate QA. Use for planning,
  generating, editing, remixing, localizing, troubleshooting, or QA-ing any e-commerce video.
---

# Universal AI Video Production System

一套**供应商无关、工具链无关、全品类全市场通用**的工业级电商视频生产总控方法论，统一覆盖 **纯 AIGC、真人实拍、合规二创/混剪重构、以及实拍 + AI 混合流** 四大制作形态。无论使用者手头是聚合网关 API、官方直连 API、MCP 工具池、本地 ComfyUI / 开源模型、自定义 REST 接口、真实手机/相机拍摄素材，还是**零 API 的纯网页版工具**，均可按同一套“前置 0 成本定基 → 能力路由 → 画面定型与剪辑 → 本地确定性后期 → 硬质检闭环”跑通高转化成片。

> **为什么这套架构有效？**
> 实战证明，成片真实感 **70% 决定于首帧底图**（真实商品参考、自然肤质/杂物、准确物理光源与接地），**30% 决定于单镜单动作微动 + 本地 0 帧硬切 + 真手机光学/广播级音频后处理**。同时，把“策划/生成/剪辑”拆成三层声明式文件，可以让审片后的绝大多数修改（删镜、重配音、改字幕、加 CTA、调节奏）以 **0 API 成本**在本地分钟级重渲。

---

## 一、按需加载导航（Progressive Disclosure）

**严禁单次任务把所有手册全量读进上下文**——不同模型的提示词语法、否定词行为差异很大，全量混读会导致“语法串味”并浪费上下文。按当前任务阶段仅加载所需的 **1–3 份**参考文档：

| 任务需求 | 必读参考文件 |
| :--- | :--- |
| 全流程 8 阶段、Gate 0/1/2、局部返修与错题飞轮 | [references/workflow-and-gates.md](./references/workflow-and-gates.md) |
| 按能力选型、实时查池/算力避让、预算审批与 IP 回退 | [references/capability-routing.md](./references/capability-routing.md) |
| 接入任意 API / 聚合网关 / MCP / ComfyUI / 自定义 REST / 零 API 网页手工交接 | [references/api-adapters.md](./references/api-adapters.md) |
| 首帧 6 层公式、去 AI 假光、机械物理双帧锁、A 档 2.0 光学退化 | [references/craft-realism-and-physics.md](./references/craft-realism-and-physics.md) |
| 5 大题材原型、F1–F6 多形式宣传矩阵、去广告腔剧本、48h 测流 | [references/archetypes.md](./references/archetypes.md) |
| 电商 5 大垂直品类（服饰/食品/美妆/大件/潮玩手办）、客单价/静音主图/投后归因、真人实拍与合规二创混剪 | [references/ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) |
| 全球所有市场本地化（国内/欧美/东南亚/日韩/中东/拉美画幅、字形、合规与多语复用） | [references/localization-cn-and-global.md](./references/localization-cn-and-global.md) |
| 12 大模型家族（NB3/GPT/Seedream/FLUX 3/MJ/Veo/Omni/Seedance/MiniMax/Sora/Kling 4/Runway/HappyWan/PixVerse/Vidu/Wan 3）与开源栈避坑 | [references/model-field-guide.md](./references/model-field-guide.md) |
| 6 大工作模式（`/create` `/probe` `/fix` `/digest` `/research` `/init`）与三层 JSON 规范 | [references/modes-and-schemas.md](./references/modes-and-schemas.md) |
| 自动化技术探针阈值、无剧透盲审、Playwright 9:16 真机录屏、广播级母带混音 | [references/qa-and-postprod.md](./references/qa-and-postprod.md) |

**配套标准模板（`assets/`）**：
- 三层数据契约：[hero_refs.template.json](./assets/templates/hero_refs.template.json) · [storyboard.template.json](./assets/templates/storyboard.template.json) · [assembly_spec.template.json](./assets/templates/assembly_spec.template.json)
- 通用接口与手工交接：[provider_config.template.json](./assets/templates/provider_config.template.json) · [manual_webui_brief.template.md](./assets/templates/manual_webui_brief.template.md)
- 合规与探雷：[compliance_checklist.template.md](./assets/templates/compliance_checklist.template.md) · [sandbox_probe_template.md](./assets/sandbox_probe_template.md)

---

## 二、6 大工作模式（快捷指令与自然意图均可触发）

缺关键约束（商品材质、画幅、目标平台、用户现有工具/预算）且无法合理推断时，先用 **不超过 3 个简短问题**一次问清，不要瞎猜。完整输出格式见 [references/modes-and-schemas.md](./references/modes-and-schemas.md)。

1. **`/create`（端到端出片）**：环境工具探测 → 0 成本前置锁定（参考图/合规口径/真录屏）→ 能力路由与预算审批 → 排雷后 9 列分镜表 → 带首帧静检行的原生 Prompt（或 `storyboard.json`）→ 3 条高危风控提醒 → 执行/交接清单。
2. **`/probe`（3 镜探雷沙盒）**：遇到新模型、新 API 或高难材质（透明/反光/复杂机械/密字包装）时，不直接做整片；只跑 **镜 1 静物保真 + 镜 2 物理交互 + 镜 3 实拍光影** 3 镜低成本压测并归档结论（通过 / 有条件绕过 / 禁用）。
3. **`/fix`（翻车诊断与止血）**：根据用户提供的翻车画面/参数/抽卡次数，严格分 3 步输出——① 根因定性（Prompt 缺陷 / 首帧瑕疵 / 模型物理边界 / 动作超载）；② 最快止血方案；③ 1 行标准知识库补丁（并判断是否触发“二次固化”）。
4. **`/digest`（外部经验去水入库）**：把文章、社区帖子或模型发布说明暴力去水，拆成可直接合并的 `DO / DON'T` 规则与冲突/时效预警。
5. **`/research`（高信噪比调研）**：优先核查官方文档、高星开源仓库和带参数对比实测，输出核心共识、工业管线对比、可复用开源模块与待自测项（未实证项一律标注 `[待3镜沙盒自测]`）。
6. **`/init`（项目/知识库初始化）**：为新项目建立标准目录、`compliance_checklist.md`、`provider_config.json` 与 `LESSONS_DB.json`，或为新模型补全手册。

---

## 三、工具无关执行原则（不管用户有什么工具都能跑）

动手生成任何付费素材前，必须先完成 **环境探测 → 能力映射 → 预算审批** 三步：

1. **探测用户实际可用工具链**（不假设用户有特定平台）：
   - **环境变量 / 配置文件**：检查常见 API Key（聚合网关、官方直连、TTS/BGM）或用户提供的 `provider_config.json`。
   - **活跃 MCP 工具**：检查当前会话是否已挂载图像/视频/音频生成 MCP 及其实时队列负载。
   - **本地运行环境**：检查本地 ComfyUI 端口、Python（PyAV / PIL / NumPy / Playwright）、FFmpeg、Faster-Whisper 或 Remotion。
   - **零 API 降级**：若用户只有网页版工具（可灵/即梦/Runway/Midjourney/剪映等），自动切换至 **Manual WebUI Handoff 模式**——导出带编号 Prompt、参考图路径、参数和**严格目标文件名**的 `MANUAL_GENERATION_BRIEF.md`，用户拖入产出文件后无缝接管后续本地合成与 QA。
2. **分镜只声明抽象能力，执行时按四级裁决优先级绑定具体后端**：
   - 例如 `image.realism_reflock`、`image.dense_text`、`video.i2v_workhorse`、`video.fl2v_physics`、`video.r2v_multiref`、`video.native_audio`、`audio.tts`、`audio.bgm`。
   - **四级裁决顺序**：`① 本片/单镜物理与合规需求 + 同价新模型淘汰老模型红线（第一原则） > ② 动态算力通道避让（优先同宗跨通道平替） > ③ 同号同类型尽量沿用主引擎保画风 > ④ 性价比微调`。严禁为“同号固定”硬套已被同价替代的老模型。
3. **先报预算明细，获批再调用付费接口**：
   - 实时核查所用接口的最新模型与单价，列出逐张/逐镜预计消耗与封顶预算（基准 + 20% 封顶），经用户确认后再发起付费生成（纯免费/本地 `0` 成本通道仅发 1 行选型与负载报备即可直跑）；若实时查池发现**新模型发布、关键参数/计费变化、同价汰旧或手册条目超 60 天未核验**，当场联网查官方文档/Schema（不信无参数软文，实盘暗坑仍需 `/probe` 验证），并在交付末尾附 3 行 Skill 更新/删旧补丁建议；全过程维护幂等断点续传账本 `job_ledger.json`，绝不因中断重跑重复扣费。

---

## 四、6 条跨模型全局铁律

无论使用哪家模型或工具，这 6 条底线决定了视频能不能过工业级品控：

1. **动作物理化**：禁写抽象词（“高级感”“优雅展示”），必须翻译为可拍的接触点、施力方向、位移幅度与物理轨迹。
2. **镜头完全自包含**：每一镜都独立写清主体、商品/道具、动作、场景、光源与运镜；**严禁出现“延续上一镜”“同图 2 姿势”等跨镜指代**（模型读不到上镜上下文，只会自由发挥导致漂移）。
3. **单镜单动作 + 本地 0 帧硬切**：单条 AI 镜头控制在 `2–5s`（支持 `2s` 精准短镜控费的新一代模型优先按动作取 `2–3s`）且仅承载 **1 个单向连续微动作**；逆向复合动作（如刮净→舀起、拆开→复原）强制拆成两镜；一切快切、变装、节奏卡点交本地 0 帧硬切完成，严禁靠“把前拍放大 28% 复读”凑时长。
4. **商品/UI 保真与后期分工**：
   - 真实商品严禁纯 T2V，必须“真品高清单品参考图（短边 `>=600px`、无水印、多瓶套装先裁纯净单 SKU 防克隆副瓶、校验在售非死链）→ 高保真首帧锁大标并 `2×` 验字 → I2V/FL2V 微动”或实拍合成；**严禁写 `unbranded/无字` 把正版带标商品洗成廉价白牌**。
   - **屏上价签、参数条、花字、CTA 按钮一律留白交后期代码叠加**；**网站/APP 界面一律用真实浏览器 9:16 移动端录屏**，严禁让 AI 伪造乱码网页 UI。
5. **双轨光影边界与光学顺序**：
   - 素人 UGC / 带货 / 人设号永久禁用 5 类 AI 假光词（`warm golden glow`、`fairy-light bokeh`、`cozy warm glow`、`studio fill light`、`8K/DSLR/porcelain skin`）与变形诱导词（`spin/360/fast zoom/morph`），**连 `zero morphing` / `zero warm golden` 这类否定式反写也要清零**（防模型字面抓取），一律按实测物理光源与刚体正向直写，并在后期严格执行 **“先做镜头光学柔化与微颗粒，再在顶层叠加带安全区折行的锐利原生数字花字”**（禁用人为过锐化）。
   - 商业微距大片与**食品食欲感**为显式边界例外：前者允许写明具体光位与色温的受控三点布光，后者允许受控暖中性食拍光（`3800K–4500K` 突出油润与层次，详见 [ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md)），两者仍禁用笼统网感词。
6. **一致、止损与合规**：
   - 同片跨镜用 **扁平星型母图锚定**（将主首帧 `K01` 直接固定在同场景首帧 `ref[0]`，防多跳串联漂移）锁死房间色温、杂物、印花与盒型；产前未实测校验项一律保持 `false` / `PENDING` 不提前置真；开拍前先固化项目官方合规口径，禁止编造价格/运费/时效/免税/疗效或抹除 AIGC 元数据，任何文件禁止写明文密钥。

---

## 五、端到端 8 步标准闭环与三道门禁

```text
Step 0  0成本定基：合规口径表 + 真品参考图(去水印/防死链) + 产品片先跨 TikTok/IG/抖音/小红书/YT Shorts 找最热同款/同类爆款模板并量化拆解 + hero_refs.json + 真机9:16录屏
Step 1  能力路由与预算审批：实时查池/队列 → 选模型与回退链 → 报基准+封顶预算获批
Step 2  Gate 0 产前排雷：注入历史错题疫苗 → 多视角审查(实体/物理/节奏合规) → 卡点1毒舌排雷拆镜
Step 3  首帧定型与锚定：先出并验真主首帧 → 同场景/多色/多镜共用主首帧作 ref[0] 防色温与款式漂移
Step 4  Gate 1 首帧静检：2×放大验印刷字与人脸 + 机械6项检查(闭合态/短行程起手/铰链轴) → 有瑕即重出
Step 5  受控生成与快筛：按 storyboard.json DAG 批量跑单镜视频/配音/BGM + 故障按错误类别自动回退 + 12–16帧逐镜快筛
Step 6  确定性本地后期：按 assembly_spec.json 0帧硬切 + 真手机光学还原 + 顶层锐利花字/CTA + 广播级混音与幽灵人声排雷
Step 7  受控返修与止损：局部返修必做全片横向4项扫表(包装/局部纹路/尺码参照/内部状态)；单镜<=3抽(连2次同位翻车换路)，整片<=2轮止损
Step 8  Gate 2 盲审与交付：确定性代码探针 + 无剧透冷启动多席位盲审(含露脸2×放大) + 成品包归档 + 同坑第2次固化进知识库/飞轮
```

---

## 六、关键产出物与验收标准

无论全自动 API 还是零 API 手工模式，一个规范的短视频项目目录建议保持统一结构，便于任意工具衔接与 0 成本返修：

```text
<project>/
├── docs/compliance_checklist.md        # 官方合规口径（安全表达 vs 禁用表达）
├── assets/
│   ├── refs/hero_refs.json             # 真品高清参考图 + visual_lock_anchors 英文锁词
│   ├── benchmarks/<video_id>/          # （产品片）全网最热同款/同类爆款 bench_norm.mp4 + benchmark_template.json
│   └── web_recordings/                 # 真实 9:16 移动端网页/APP 录屏 + 6 帧 QA 条
├── production/<video_id>/
│   ├── storyboard.json                 # 策划与生成 DAG 规格（含预算汇总与合规勾选）
│   ├── job_ledger.json                 # 幂等断点续传与实耗对账账本
│   ├── assembly_spec.json              # 0 成本本地剪辑、花字、CTA 与母带混音配置
│   ├── MANUAL_GENERATION_BRIEF.md      # （仅零 API 模式）手工网页版生成交接单
│   ├── keyframes/  clips/  audio/      # 分阶段中间素材
└── deliverables/<video_id>/            # 洁净交付件（过程稿绝不混入）
    ├── 01_final.mp4                    # 终审通过成片
    ├── 02_qa_contact_sheet.jpg         # 真品参考 + 动作瞬间连续帧对照卡
    └── 03_post_copy_and_links.md       # 发帖文案、合规置顶答疑与准确链接清单
```

**放行硬底线**：确定性技术探针全绿（无黑帧、无冻结、无卡顿重复帧、无未计划闪跳、无动作反转、无数字削波、无伪正弦合成音）+ 盲审综合达标且 0 项 P0 缺陷 + 人工/主控亲眼核验参考对照卡与连续帧。凡被打回返修的旧包，**第一时间撤出待发区**防止误发。
