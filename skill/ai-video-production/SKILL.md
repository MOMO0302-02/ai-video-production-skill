---
name: ai-video-production
description: >-
  End-to-end, provider-agnostic AI and hybrid e-commerce video production system covering AIGC,
  live-action shooting, compliant remix/re-editing, and real+AI workflows across categories
  (gadgets, apparel/VTON, food, beauty, appliances, collectibles) and global markets (US/EU, CN,
  SEA, JP/KR, MENA, LATAM — TikTok, Meta, Shopee, Lazada, Amazon, Douyin). Covers scripting,
  storyboarding, capability routing, prompting, budgeting, API/MCP/local/WebUI execution, web
  recording, captions, RTL, CFR/frame rates, EBU R128 LUFS, cultural taboos, local trends, and
  multi-gate QA. Use for e-commerce videos (电商带货短视频/商详主图/虚拟试穿/实拍混剪/多语字幕/录屏/返修).
---

# Universal AI Video Production System

一套**供应商与工具链无关**的通用电商视频生产总控方法论，覆盖 **纯 AIGC、真人实拍、合规二创混剪与实拍+AI 混合流**，兼容聚合 API、直连 API、MCP、本地 ComfyUI/开源栈及零 API 网页工具。

> **经验优先级**：成片真实感主要决定于首帧底图（经验占比约 70%），其次为单物理事件微动 + 本地 0 帧硬切 + 真手机光学/广播级混音（约 30%）；策划、生成、后期拆为三层 JSON，使审片后多数修改可在本地 **0 API 成本**重渲。

---

## 一、按需加载导航（Progressive Disclosure）

**按需加载，防“语法串味”**——每次仅挂当前阶段所需 **1–3 份**手册：

| 任务需求 | 必读参考文件 |
| :--- | :--- |
| Stage 0 前置 + 8 步闭环、轻重分流、Gate 0/1/2、Wave 1–3 与错题飞轮 | [references/workflow-and-gates.md](./references/workflow-and-gates.md) |
| 能力抽象路由、单位有效秒选优、算力让路、预算与 `480p` 边界 | [references/capability-routing.md](./references/capability-routing.md) |
| 接入 API / MCP / ComfyUI / 自定义 REST / 零 API 网页手工交接 | [references/api-adapters.md](./references/api-adapters.md) |
| 首帧 6 层公式、去 AI 假光、物理机械锁、`state_delta` 与构图 | [references/craft-realism-and-physics.md](./references/craft-realism-and-physics.md) |
| 5 大题材原型、F1–F6 矩阵、去广告腔与前 6 秒 / 80–20 测流 | [references/archetypes.md](./references/archetypes.md) |
| 6 大高难电商垂类（含 VTON/POD）、客单分层、静音商详、投后归因与实拍/混剪 | [references/ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) |
| 全球国家/平台文化禁忌、地道口语、实时热点、L1–L3/T1–T3 与多语扩框 | [references/localization-cn-and-global.md](./references/localization-cn-and-global.md) |
| 12 大图像/视频模型家族（闭源与本地开源栈）参数避坑与探新 | [references/model-field-guide.md](./references/model-field-guide.md) |
| 6 大工作模式（`/create` `/probe` `/fix` `/digest` `/research` `/init`）与三层契约 | [references/modes-and-schemas.md](./references/modes-and-schemas.md) |
| 自动化探针、CFR/RIFE、双正交节奏、真机录屏、RTL/泰语字幕与 R128 混音 | [references/qa-and-postprod.md](./references/qa-and-postprod.md) |

**配套标准模板（`assets/`）与本地工具**：
- 三层数据契约：[hero_refs.template.json](./assets/templates/hero_refs.template.json) · [storyboard.template.json](./assets/templates/storyboard.template.json) · [assembly_spec.template.json](./assets/templates/assembly_spec.template.json)
- 通用接口与手工交接：[provider_config.template.json](./assets/templates/provider_config.template.json) · [manual_webui_brief.template.md](./assets/templates/manual_webui_brief.template.md)
- 合规与探雷：[compliance_checklist.template.md](./assets/templates/compliance_checklist.template.md) · [sandbox_probe_template.md](./assets/sandbox_probe_template.md)
- 本地 0 依赖工具：[postprod_kit.py](./scripts/postprod_kit.py)（`env / plan / probe` 能力与契约探针）

---

## 二、6 大工作模式（快捷指令与自然意图均可触发）

缺关键约束先用 **`<= 3` 短问**一次问清。完整规范见 [modes-and-schemas.md](./references/modes-and-schemas.md)。

1. **`/create`**：探测环境 → 0 成本定基 → 路由与预算审批 → 排雷分镜表 → 首帧/视频 Prompt 与静检 → 3 条风控 → 执行/交接单。
2. **`/probe`**：新模型/API/高难材质必先跑 **静物保真 + 物理交互 + 实拍光影** 3 镜低压测并按模板归档。
3. **`/fix`**：① 4 类根因定性（同位 2 连败停抽换路）→ ② 最快止血（优先 0 成本裁窗）→ ③ 1 行如实计数的补丁行。
4. **`/digest`**：将外部文档去水拆成可执行 `DO / DON'T` 并入对应手册，标出冲突与时效预警。
5. **`/research`**：只采信官方/高星仓/带参对比实测，未验证项统一标注 `[待3镜沙盒自测]`。
6. **`/init`**：初始化合规表、`hero_refs.json`、`provider_config.json` 与 `LESSONS_DB.json`，或按 7 节模板扩充新模型。

---

## 三、工具无关执行原则

生成付费素材前必经 **环境探测 → 能力映射 → 预算审批**（见 [capability-routing.md](./references/capability-routing.md)）：

1. **探测工具链**：查 Env Var/MCP 队列与本地栈（先跑 `postprod_kit.py env`）；无 API 切 **Manual WebUI Handoff**（导 `MANUAL_GENERATION_BRIEF.md` 后接管后期）。
2. **抽象能力与四级路由**：分镜只声明抽象能力（如 `image.realism_reflock`、`video.fl2v_physics`、`audio.tts` 等 10 类），按 `① 物理与合规+同价汰旧 > ② 通道让路 > ③ 同系列协调 > ④ 单位合格有效秒成本（单模型全面胜出时允许量产）` 选优。
3. **实时查池与先批后烧**：开工前实查官网定价/Schema 与队列负载（版本换代/参数计费变化/超 60 天未核验时查官方信源）；报基准+封顶预算获批后再调付费接口（0 成本池报备直跑），全程维护幂等 `job_ledger.json`。

---

## 四、6 条跨模型全局铁律

1. **动作物理化**：禁写“高级感”等抽象词，翻译为可拍接触点、施力方向与位移轨迹。
2. **镜头完全自包含**：每镜写清主体、道具、动作、光源与运镜，**严禁跨镜指代**。
3. **单物理事件 + 本地 0 帧硬切**：单镜 `2–5s` 仅承载 **1 个连续物理事件**（逆向复合动作拆镜）；快切与卡点交本地 0 帧硬切，**禁同源缩放乒乓凑切点**。
4. **商品/UI 保真**：真实商品禁纯 T2V（无水印单品图 `>=600px` → 首帧 `2×` 验字 → I2V/FL2V 或实拍），**全 Prompt 严禁写 `unbranded`**；花字留白交代码叠加，网站/APP 用真机 9:16 录屏。
5. **双轨光影与光学顺序**：UGC 禁用 5 类假光词与变形词（**含否定式如 `zero morphing`**），后期**先镜头光学柔化再叠锐利花字**；商业微距与食品暖中性光例外见专项手册。
6. **一致、止损与合规**：星型锚定 `K01`（`<=1–2` 跳）+ 状态变化镜可选 `state_delta` 守恒；未核验状态保持 `false`（纯布尔键）及 `PENDING*`；按 [localization-cn-and-global.md](./references/localization-cn-and-global.md) 严守 `L1–L3`、`T1–T3` 与零明文密钥。

---

## 五、Stage 0 前置 + 8 步标准闭环与轻重分流（防简单片过度流程化）

- **轻重分流（唯一规则表见 [workflow-and-gates.md](./references/workflow-and-gates.md) 第零节，先判 Full 未命中才走 Fast，急单不豁免全域硬规则）**：
  - **Fast Track（快车道｜成熟单市场单 SKU 日更 / 常见小物简单微动）**：允许跳过独立合规表、全量 3 层 JSON 与 3 席位盲审，改为在精简分镜顶部附 **3 行内联简报（市场/合规/预算）**并**死守 5 条底线**：① 付费先批、零明文密钥；② 守 `L3/T3`、待核不发、美妆四端及 POD 授权/预览；③ `>=600px` 真品图禁 `unbranded` + 首帧 `2×` 与 3 抽/2 连败止损；④ 去 5 类假光/变形词（含否定式）+ 单动作 0 帧硬切 + 先柔后字；⑤ 按画幅守安全区，全片运行 `postprod_kit.py probe <成片>` 并单人复核 `checks_missing` 与关键帧（仍须 `0 P0`）。
  - **Full Pipeline（工业全量）**：命中任意高客单/新品/强 IP/机械/录屏混剪/多语/批量/高危合规或完整包要求即自动触发下方全链路。

```text
Step 0  0成本定基：目标国/平台文化热点(market_context) + 合规表 + 真品图 + 跨平台爆款(PASS) + 真录屏
Step 1  能力路由与预算审批：实时查池/队列 → 选模型与回退链(生图拥堵切付费并发) → 报基准+封顶预算获批
Step 2  Gate 0 产前排雷：注入错题疫苗 → 多视角审查(实体/物理/状态/节奏) → 毒舌拆镜
Step 3  首帧定型与锚定：先出并验真主首帧 K01 → 同场景共用 K01 作 ref[0] 防色温与款式漂移
Step 4  Gate 1 首帧静检：2×放大验字与人脸 + 机械6项 + 动态构图留白检查 → 有瑕即重出
Step 5  受控生成与快筛：按 storyboard.json 跑片 + 按类回退 + 12–16帧快筛与帧差裁尾
Step 6  确定性本地后期：0帧硬切 + 先柔化再叠锐字/CTA + EBU R128混音与Whisper排雷
Step 7  Gate 2 盲审与受控返修：postprod_kit探针 + 异构盲审(露脸2×)；不通过走Wave 1→2→3，单镜<=3抽/2连败换路，整片<=2轮
Step 8  洁净交付与复盘固化：亲眼验对照卡与连续帧 + 四处同源同步 + 归档固化（打回旧包立刻撤出待发区）
```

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
│   └── keyframes/  clips/  audio/      # 分阶段中间素材
└── deliverables/<video_id>/            # 洁净交付件（过程稿绝不混入）
    ├── 01_final.mp4                    # 终审通过成片
    ├── 02_qa_contact_sheet.jpg         # 真品参考 + 动作瞬间连续帧对照卡
    └── 03_post_copy_and_links.md       # 发帖文案、合规置顶答疑与准确链接清单
```

**放行底线**：全片 `postprod_kit.py probe` 通过 + 补检全部 `checks_missing` 适用项 + 盲审 `0 P0`（Fast Track 限成熟单市场基线可单人复核，仍须 `0 P0`）+ 亲眼核验对照卡与连续帧；打回旧包立即撤出待发区。
