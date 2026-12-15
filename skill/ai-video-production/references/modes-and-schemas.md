# 6 大工作模式输出规范与三层声明式数据契约

本手册定义两件事：① 触发 `/create`、`/probe`、`/fix`、`/digest`、`/research`、`/init` 时的标准输出结构；② 贯穿策划、生成与本地后期的三层 JSON 数据契约。

---

## 一、6 大内置工作模式详细执行规范

> 支持用户直接输入 `/指令`，也支持用自然语言触发（如“出完整分镜脚本”“帮我测测这个新模型”“这镜翻车了怎么救”）。缺少关键约束且无法推断时，先用 **`<=3` 个简短问题**确认，禁止客套废话。

### 1. `/create [产品/网站/卖点/平台/时长/可用工具]` —— 端到端出片模式
严格按以下 **6 段顺序**输出：
1. **挂载与工具链探测声明**：列出本次仅按需加载的参考手册（1 题材 + 1–2 模型，防语法串味），以及探测到的用户后端（API / MCP / 本地 / 手工网页版）。
2. **策略定调、能力路由与花费审批门禁**：
   - 明确题材原型（或 F1–F6 赛道）、**目标国家/平台 5 维文化/地道口语/习俗禁忌/实时热点语境（`market_context`，离线保持 `PENDING_LIVE_TREND_CHECK` 严禁脑补，写明 `<=2s` 桥接/三不碰/贴片隔离 3 闸门）**、前 3 秒钩子、0 成本前置件清单（参考图、产品片先跨 TikTok/IG/抖音/小红书/YT Shorts 找最热同款或同类同结构爆款并落盘 `benchmark_template`、合规口径、真录屏）；
   - 给出每项能力绑定的主力模型、回退链、**视频后端按物理/合规能力与单位合格有效秒成本（总实耗÷合格有效秒）的选优规则（明确允许单一全面胜出模型独立承接量产、不强行多模型混流）**、后期代码/录屏分工（**涉多帧率/无 `raqm` 复杂语种或混剪时须明示：主力 CFR 与 `Practical-RIFE` 4 重隔离 `[待3镜沙盒自测]`、EBU R128 两遍 `loudnorm` + `aresample=48000` + `~5 dB` RMS/LUFS 差异防双重归一化、L15/L16 共用 `static_exempt_ranges`（保留上报 `raw_dup_ratio`、按 `active_dup_ratio` 判硬拦截）**），以及**逐项预计花费（基准 + 封顶）**——明确标注“**审批通过后才发起付费生成**”（零 API 用户则标注 0 API 费并切换到手工交接单）。
3. **卡点 1 排雷后的 9 列标准分镜表**（输出前以毒舌质检员逐镜扫描，拆解复杂动作/逆向动作、清跨镜指代、扫 5 类假光词）：
   `| 镜号 | 时长 | 阶段作用 | 景别与运镜 | 主体与具体物理动作（自包含） | 精确场景与光线 | 抽象能力与绑定模型 | 音频/口播/SFX | 质检与高危穿帮点 |`
4. **首帧图提示词 & 视频原生 Prompt（或落盘 `storyboard.json`）**：
   - 严格遵循目标模型手册语序与否定词规则，输出可直接复制/执行的成品级 Prompt；
   - **每镜首帧必附 1 行 Gate 1 静态质检要点**（轮廓比例、正版大标 `2×` 验字、肤质/材质、指节自然度、光影锚点一致；机械镜另附 6 项检查提醒，注明“有任一瑕疵必须重出，严禁带病进视频模型”）。
5. **本片 3 条高危风控提醒**：提炼成片最可能翻车的 3 个具体物理/光影/音频/合规检查点。
6. **下一步执行包**：按后端给出可直接执行的命令/调用步骤、或输出 `MANUAL_GENERATION_BRIEF.md`（零 API 用户）；若本次联网获取到新模型规律，附 `[知识库更新补丁]`。

### 2. `/probe [新模型 或 新品类/特殊材质]` —— 3 镜探雷沙盒
面对新模型、新接入的陌生 API 或高难材质（透明液态、高反光金属、超密小字、复杂折叠结构），绝不直接拿整条成片当小白鼠；先输出极低成本的 **3 镜压力测试包**（报 3 镜预算获批后跑）：
- **测试镜 1（静物保真镜）**：微距慢推，专测边缘稳定性、正版大字拼写、透明/反光/软塌材质是否闪烁形变；
- **测试镜 2（物理交互镜）**：单手拿取/轻按/开合核心部位，专测手指穿模、接触阴影、重力感与刚体拓扑；
- **测试镜 3（实拍光影镜）**：真实日常室内/自然光环境，专测塑料锐度、AI 假光倾向与肤色还原度。
- 输出 3 镜原生 Prompt、观察打分表（`通过 / 有条件绕过 / 直接禁用`），并按 [sandbox_probe_template.md](../assets/sandbox_probe_template.md) 归档结论。

### 3. `/fix` —— 翻车根因诊断与防复发补丁
用户提供翻车现场（所用模型、画面意图、具体翻车症状、原 Prompt、已抽次数）后，严格分 **3 步**输出：
1. **翻车定性**：明确归类为以下 4 种根因之一——
   - `Prompt 写法缺陷`（缺物理锚点、踩否定词坑、重述外貌、缺收束终点）
   - `首帧参考图瑕疵`（未 100% 闭合、假光暖黄、大字已糊、未做 5–8cm 起手对准）
   - `模型物理/审核边界`（不可硬刚，如某模型强 IP 拦截或复杂刚体解算崩坏）
   - `动作超载`（单镜塞了多动作、逆向动作或跨切点）
   - *硬规则*：若同一位置已连续翻车 2 次，**强制定性为方案级缺陷，立刻叫停调词抽卡**。
2. **最快止血方案**：给出 1 个见效最快的救片动作（优先排查 0 成本平移裁切窗/微裁避开局部穿帮并复核未裁掉关键动作证据，全段不可用再改写 Prompt 或拆镜/换景别/加双帧锁/换模型/改后期；局部返修附横向 4 项扫表，详细流程见 [workflow-and-gates.md](./workflow-and-gates.md)）。
3. **`[知识库更新补丁]`**：浓缩为 1 条标准 7 列 Markdown 表格行，标注今日日期及**如实统计的出现次数**（首次出现记 `occurrence_count: 1` / 观察状态；仅确实第 2 次及以上复发才标 `occurrence_count >= 2` 并触发“二次固化强制规则”，切勿把只发生过 1 次的新坑误标为 `2`），供追加至知识库或 `LESSONS_DB.json`（剥离具体商品名防个案污染）：
   `| 风险分类 | 触发条件 | 典型翻车现象 | 根因 | 永久绕过/禁用硬规则 | 适用阶段 | 信源与日期 |`

### 4. `/digest [来源与日期] + [粘贴的原文/帖子/文档]` —— 外部干货去水入库
1. **暴力去水**：砍掉营销废话、情绪铺垫与泛泛而谈，只留可执行参数、实测对比数据、有效 Prompt 结构与坑位。
2. **自动归类**：拆成可直接并入对应手册（`model-field-guide` / `archetypes` / `craft-realism-and-physics` / `capability-routing` / `qa-and-postprod`）的干净段落。
3. **原子规则**：提炼直接可执行的 `DO / DON'T` 列表。
4. **冲突与时效预警**：若与既有铁律冲突（例如提倡用 `unbranded` 或给 UGC 加棚拍光）或有隐藏高费用，末尾用 `> [!WARNING]` 显式提醒。

### 5. `/research [主题/模型/视频类型]` —— 高信噪比定向调研
仅采信官方文档、Release Notes、高星开源仓库/Issues 与带参数对比的实战复盘（拒收无图软文/卖课贴），输出 4 部分精炼报告：
1. 核心共识与反直觉结论（带信源与日期，未实证标 `[待3镜沙盒自测]`）；
2. 主流工业管线对比表（工具链、适用场景、高频翻车点、成本耗时）；
3. 可直接复用的开源项目/模板清单（精确到值得复用的模块）；
4. 版本时效提醒与 `[知识库更新补丁]`。

### 6. `/init [项目名 或 新模型名]` —— 项目/知识库初始化
- **项目初始化**：基于 `assets/templates/` 一键落盘 `docs/compliance_checklist.md`、`assets/refs/hero_refs.json`、`provider_config.json` 与空 `LESSONS_DB.json`。
- **模型手册扩充**：为新模型按统一 7 节结构补充条目（杀手锏与劝退场景、黄金语序、否定词行为、有效控制词与无效词、参数与喂图规范、高频 Bug 修法、3 组带 `{{变量}}` 基准模板，标注 `last_verified`）。

---

## 二、三层声明式数据契约（为什么要拆成 3 个 JSON？）

把“真实素材资产”、“AI 生成 DAG 计划”和“本地后期剪辑参数”拆成 3 个独立文件，有 3 个巨大工程红利：
1. **跨视频复用商品资产**：`hero_refs.json` 一次建好，同系列 10 条视频共享，视觉锁词永不走样；
2. **适配任意 API/MCP/手工执行器**：`storyboard.json` 把 `keyframes[]`、`videos[]`、`web_clips[]` 扁平化为 DAG 资源池，天然支持“先全量批跑静帧 → Gate 1 眼检 → 再批跑视频”，并通过 ID 直接引用前序首帧做单母图硬锚定或首尾帧双锁；
3. **审片后 0 成本极速迭代**：任何删页面、调节奏、重做花字、换 BGM、加片尾 CTA 按钮、做音频母带微调，都只改 `assembly_spec.json` 本地重渲，**1 分钱 API 都不再花**。

### 三层文件职责、预执行状态卫生与跨文件自洽原则

> **交付前两条铁律（防止假通过与跨文件漂移）**：
> 1. **未实测状态严禁提前置真**：在尚未实际执行在售校验、去水印检查、联网热点核验、音频生成或 Whisper 扫描的产前 JSON 里，`live_status` 保持 `"PENDING_LIVE_CHECK"`，`market_context.trend_check_status` 保持 `"PENDING_LIVE_TREND_CHECK"`（任何自建商品规格/理化声明核验字段如 `claim_evidence_status` 同样须保持 `PENDING*` / `L2_PENDING*`，严禁在无实物清点或官方证书输入前标为 `VERIFIED` / `L1_VERIFIED`），`compliance_check.*` **全部布尔键（含 `no_secrets_in_files`）一律保持 `false`**（且 `compliance_check` 内只放纯布尔键，严禁混入 `_note` 等字符串注释键），待 Stage 0/Gate 0 正式签署后统一置 `true`；若已文本预筛出对标候选但尚未实际下载归一化 `bench_norm.mp4`，`benchmark_template.status` **必须严格以 `PENDING` 开头**（如 `"PENDING_INGEST"` 或 `"PENDING_LOCALIZATION"`，严禁自造 `BENCHMARK_SELECTED_...` 等非 `PENDING` 前缀值）（注：已完成候选 3 项适配筛查后，入选条目 `suitability_status` 应标 `"PASS"`、淘汰条目列明 `"FAIL"`，仅未筛查空白模板保留 `"PENDING"`）且 `pixel_copy_free_verified` 保持 `false`。
> 2. **落盘前做一轮程序数值核对**：**用代码实算 `len(script)` 写入 `voiceover.char_count`（禁止目测估算）**；`budget_summary` 的 `image_est`/`video_est`/`audio_est`/`total_est`/`cap_limit` 必须全为合法数字（未查实时单价前填暂估数字或 `0.0` 并满足加总与 `cap_limit >= total_est`，待查说明写入独立 `pricing_note` 字符串字段，严禁把文本塞进数值字段）；并核对品牌名拼写、方案与 `assembly_spec.json` 花字/CTA 一致性及总时长计算。

1. **`hero_refs.json`**（模板：[hero_refs.template.json](../assets/templates/hero_refs.template.json)）
   - 管理每个主体/SKU 的在售有效性校验（防死链/下架重定向）、高质量去水印 `hero_images` 路径、精确英文 `visual_lock_anchors`（连局部配饰与盒面文字都锁死）、合规直链，以及 `dropped_items_note`（被剔除的死链或低质项备忘）。
2. **`storyboard.json`**（Schema `1.1`，模板：[storyboard.template.json](../assets/templates/storyboard.template.json)）
   - 顶层元数据：`video_id`、`archetype_or_format`、`aspect_ratio`、`target_duration_s`、`audio_mode`（`vo_plus_bgm` / `zero_vo_pure_asmr` / `cinema_sfx_only` / `bgm_plus_foley` / `silent_pdp`）、`primary_goal`、`market_context{target_country, target_platform, language_locale, cultural_and_custom_notes[], idiomatic_tone, seasonal_or_calendar_window, trend_hook_strategy("evergreen_core" | "timely_trend_hook"), trend_check_status("PENDING_LIVE_TREND_CHECK")}`。
   - 爆款模板基准（产品为主视频必填）：`benchmark_template{status("PENDING_DISCOVERY"), track, search_pool, match_tier("exact_same_sku" | "same_category_mechanism"), source_platform, source_url, engagement_metrics, normalized_video_path, hook_pattern, detected_cuts_s, action_chain, localization_required, suitability_status("PENDING" | "PASS" | "FAIL"), pixel_copy_free_verified}`。
   - 音频池：`voiceover{}`、`bgm{}`。
   - 生成 DAG 资源池：`keyframes[]`（支持引用前序 keyframe `id` 做单母图硬锚定）、`videos[]`（用 ID 绑定 `first_frame` / `last_frame`、声明抽象 `capability` + `preferred_model` + `fallback_models[]` + `generate_audio` + 状态变化镜可选 `state_delta`）、`web_clips[]`（支持单条真录屏切出多段 `slices`）。
   - 治理门禁：`budget_summary{image_est, video_est, audio_est, total_est, cap_limit, currency}` + `compliance_check{...boolean}`（含 `no_absolute_claims_or_unauthorized_trademarks`，全 `true` 才可审批开机）。
3. **`assembly_spec.json`**（Schema `1.1`，模板：[assembly_spec.template.json](../assets/templates/assembly_spec.template.json)，可用 `scripts/postprod_kit.py plan` 校验）
   - 确定性剪辑轨道：顶层 `audio_mode`（含 `silent_pdp`）、`output`（含 `fps_policy` 与 `caption_renderer`）、`segments[]`（明确 **`dur_s` 为输出成片时长**、源片消耗为 `dur_s * speed`、累计时间算帧边界、单向 `transition_in` 防切点互搏、可选 `frame_interp`）、`static_exempt_ranges[]`（L15 冻结与 L16 重复帧共用静态尾卡豁免掩码）、`optics_profile`（UGC A 档 2.0 柔化 vs 商业片直出）、`overlays[]`、`audio_mix`（**`target_lufs_i` 与旧 `target_rms_dbfs` 严格互斥二选一**、2-pass `loudnorm`、`true_peak_ceiling_dbtp <= -2.0`、`foley_inserts`、触屏微音时间点）以及 `qa_contact_sheet`。

### 配套配置文件模板
- **多后端自定义配置**：[provider_config.template.json](../assets/templates/provider_config.template.json)（内置聚合网关、官方直连、MCP、ComfyUI、任意自定义 REST 与 Manual WebUI 声明规范 + `job_ledger` 字段定义）。
- **零 API 网页手工交接单**：[manual_webui_brief.template.md](../assets/templates/manual_webui_brief.template.md)。
- **项目合规口径速查表**：[compliance_checklist.template.md](../assets/templates/compliance_checklist.template.md)。