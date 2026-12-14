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

一套**供应商与工具链无关**的通用电商视频生产总控方法论，覆盖 **纯 AIGC、真人实拍、合规二创混剪与实拍+AI 混合流** 四大形态，兼容聚合 API、直连 API、MCP、本地 ComfyUI/开源栈及零 API 网页工具。

> **核心原理**：真实感 **70% 决定于首帧底图**，**30% 决定于单物理事件微动 + 本地 0 帧硬切 + 真手机光学/广播级混音**；策划、生成、后期拆为三层 JSON，使审片后多数修改可在本地 **0 API 成本**重渲。

---

## 一、按需加载导航（Progressive Disclosure）

**按需加载，严禁全量混读防“语法串味”**——每次仅加载当前阶段所需的 **1–3 份**手册：

| 任务需求 | 必读参考文件 |
| :--- | :--- |
| 全流程 8 阶段、双轨适配、Gate 0/1/2、批量 Wave 1–3 与错题飞轮 | [references/workflow-and-gates.md](./references/workflow-and-gates.md) |
| 能力抽象路由、单位有效秒选优、算力让路、预算审批与 `480p` 边界 | [references/capability-routing.md](./references/capability-routing.md) |
| 接入 API / MCP / ComfyUI / 自定义 REST / 零 API 网页手工交接 | [references/api-adapters.md](./references/api-adapters.md) |
| 首帧 6 层公式、去 AI 假光、物理机械锁、`state_delta` 守恒与构图 | [references/craft-realism-and-physics.md](./references/craft-realism-and-physics.md) |
| 5 大题材原型、F1–F6 矩阵、去广告腔剧本与 48h 测流 | [references/archetypes.md](./references/archetypes.md) |
| 5 大高难电商垂类、客单分层、静音商详、投后归因与实拍/混剪 | [references/ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) |
| 全球市场本地化、声明-证据三级裁决、商标三层边界与多语复用 | [references/localization-cn-and-global.md](./references/localization-cn-and-global.md) |
| 12 大图像/视频模型家族（NB3/GPT/Seedream/FLUX 3/MJ/Veo/Omni/Seedance/MiniMax/Sora/Kling 4/Runway/HappyWan 等）与开源栈 | [references/model-field-guide.md](./references/model-field-guide.md) |
| 6 大工作模式（`/create` `/probe` `/fix` `/digest` `/research` `/init`）与三层 JSON 契约 | [references/modes-and-schemas.md](./references/modes-and-schemas.md) |
| 自动化探针、双正交节奏、伪动态复核、真机录屏与广播级混音 | [references/qa-and-postprod.md](./references/qa-and-postprod.md) |

**配套标准模板（`assets/`）**：
- 三层数据契约：[hero_refs.template.json](./assets/templates/hero_refs.template.json) · [storyboard.template.json](./assets/templates/storyboard.template.json) · [assembly_spec.template.json](./assets/templates/assembly_spec.template.json)
- 通用接口与手工交接：[provider_config.template.json](./assets/templates/provider_config.template.json) · [manual_webui_brief.template.md](./assets/templates/manual_webui_brief.template.md)
- 合规与探雷：[compliance_checklist.template.md](./assets/templates/compliance_checklist.template.md) · [sandbox_probe_template.md](./assets/sandbox_probe_template.md)

---

## 二、6 大工作模式（快捷指令与自然意图均可触发）

缺关键约束且无法合理推断时，先用 **`<= 3` 个简短问题**一次问清。完整规范见 [references/modes-and-schemas.md](./references/modes-and-schemas.md)。

1. **`/create`**：环境探测 → 0 成本定基 → 路由与预算审批 → 排雷分镜表 → 首帧/视频 Prompt 与静检行 → 3 条风控 → 执行/交接单。
2. **`/probe`**：新模型、新 API 或高难材质必先跑 **静物保真 + 物理交互 + 实拍光影** 3 镜低成本压测并归档结论。
3. **`/fix`**：按 ① 4 类根因定性（2 连败立即叫停换路）→ ② 最快止血（优先 0 成本裁窗）→ ③ 1 行如实计数的知识库补丁输出。
4. **`/digest`**：将文章或发版说明去水拆成可执行 `DO / DON'T` 原子规则，并标注冲突与时效预警。
5. **`/research`**：只采信官方文档、高星仓库与带参对比实测，未验证项统一标注 `[待3镜沙盒自测]`。
6. **`/init`**：初始化项目合规表、`hero_refs.json`、`provider_config.json` 与 `LESSONS_DB.json`，或按 7 节模板扩充新模型。

---

## 三、工具无关执行原则（不管用户有什么工具都能跑）

动手生成付费素材前，先完成 **环境探测 → 能力映射 → 预算审批** 三步（细则见 [capability-routing.md](./references/capability-routing.md)）：

1. **探测真实工具链**：检查环境变量/配置文件、活跃 MCP 队列与本地环境（ComfyUI / Python / FFmpeg / Whisper / Remotion）；无 API 时自动切至 **Manual WebUI Handoff**（导出 `MANUAL_GENERATION_BRIEF.md` 交用户网页生成后接管后期）。
2. **分镜只声明抽象能力，按四级优先级绑定后端**：如 `image.realism_reflock`、`image.dense_text`、`video.i2v_workhorse`、`video.fl2v_physics`、`video.r2v_multiref`、`audio.tts`、`audio.bgm_sfx`；按 `① 物理与合规需求+同价汰旧 > ② 通道让路 > ③ 同系列协调(非死锁) > ④ 单位合格有效秒成本（总实耗÷合格有效秒，路由须明示对比；单模型全面胜出时允许单模型量产，不强行混流）` 选优。
3. **实时查池与先批后烧**：开工前实查最新价格与队列，命中新版本/参数计费变化/超 60 天未核验时查官方文档并附补丁建议；列基准+封顶预算获批后再调付费接口（0 成本池报备直跑），全程维护幂等 `job_ledger.json`。

---

## 四、6 条跨模型全局铁律

无论使用哪家模型或工具，这 6 条底线决定了视频能不能过工业级品控：

1. **动作物理化**：禁写“高级感”等抽象词，翻译为可拍接触点、施力方向与位移轨迹。
2. **镜头完全自包含**：每镜独立写清主体、道具、动作、场景、光源与运镜，**严禁“延续上一镜”等跨镜指代**。
3. **单物理事件 + 本地 0 帧硬切**：单镜 `2–5s` 且仅承载 **1 个连续物理事件**（允许同向连贯微动作，逆向复合动作强制拆镜）；快切与卡点交本地 0 帧硬切，**严禁同源缩放乒乓凑切点**。
4. **商品/UI 保真与后期分工**：真实商品禁纯 T2V（须高清无水印单品图 `>=600px` → 首帧 `2×` 验字 → I2V/FL2V 或实拍），**全 Prompt 严禁写 `unbranded`**（带标品禁洗白，无标通用款/配角改用正向材质词）；花字价签留白交代码叠加，网站/APP 用真机 9:16 录屏。
5. **双轨光影与光学顺序**：UGC 永久禁用 5 类 AI 假光词（`warm golden / studio fill / fairy-light / cozy warm / 8K·DSLR·porcelain`）与变形词（`spin / 360 / fast zoom / morph`，**含否定式如 `zero morphing`**），后期须**先镜头光学柔化再叠锐利折行花字**；商业微距与食品暖中性光例外见 [ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md)。
6. **一致、止损与合规**：星型母图锚定 `K01`（`<=1–2` 跳）+ **仅状态变化镜**填可选 `state_delta`（无态变纯展示镜可省略）跨镜守恒；未核验状态保持 `false`（`compliance_check` 仅放纯布尔键），`benchmark_template.status` 须以 `PENDING` 开头；按 [localization-cn-and-global.md](./references/localization-cn-and-global.md) 区分声明-证据三级（L1 有证 / L2 待核 / L3 拦截）与商标三层（T1 授权保真 / T2 限定兼容 / T3 禁蹭标），严禁明文密钥。

---

## 五、端到端 8 步标准闭环与三道门禁

```text
Step 0  0成本定基：合规口径表 + 真品参考图(去水印/防死链) + 产品片跨平台爆款适配筛查(suitability_status=PASS) + hero_refs.json + 真机录屏
Step 1  能力路由与预算审批：实时查池/队列 → 选模型与回退链(生图拥堵切付费并行突发) → 报基准+封顶预算获批
Step 2  Gate 0 产前排雷：注入错题疫苗 → 多视角审查(实体/物理/状态/节奏) → 卡点1毒舌拆镜
Step 3  首帧定型与锚定：先出并验真主首帧 K01 → 同场景共用 K01 作 ref[0] 防色温与款式漂移
Step 4  Gate 1 首帧静检：2×放大验字与人脸 + 机械6项检查 + 动态构图留白检查 → 有瑕即重出
Step 5  受控生成与快筛：按 storyboard.json DAG 批量跑片 + 故障按类回退 + 12–16帧快筛与帧差裁尾
Step 6  确定性本地后期：0帧硬切 + 真手机光学柔化 + 避主体锐利花字/CTA + 广播级混音与Whisper排雷
Step 7  受控返修与止损：先0成本裁窗/改字幕(大批量按需启Wave 1→2→3) + 局部返修4项扫表；单镜<=3抽/2连败换路，整片<=2轮
Step 8  Gate 2 盲审与交付：Layer 1探针(含终幅构图留边与字幕避让) + Layer 2无剧透/异构盲审(含露脸2×) + 交付件四处(版本/日期/规格)同源同步 + 归档与二次固化
```

---

## 六、关键产出物与验收标准

一个规范的短视频项目建议保持以下三层分离结构，便于任意工具衔接与 0 成本返修：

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
