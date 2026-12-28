# ai-video-production-skill

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

一个专注**电商与品牌短视频（含视频首帧 `K01..Kn`、封面与静音动态商详主图视频）**的独立 Skill 研发仓库。纯静态商品图套组（纯白底主图、静图商详、纯静图轮播、静态海报）不在本仓库范围内，应交给独立的静态商品图工作流。核心交付物是位于 [skill/ai-video-production/](skill/ai-video-production/) 的纯净、供应商无关、可跨客户端分发的 `ai-video-production` Skill。

> **Beta 公测版说明（`v0.x-beta`）**：当前处于公开测试阶段，全部历史迭代按序统一编排在 `1.0.0` 以下（`v0.0.1-beta`～`v0.10.9-beta`），正式版再切 `v1.0.0`。

---

## 核心特性（v0.10.9-beta）

- **画幅垫边探针、音画复审加固与 40 能力脱敏校验器（v0.10.7–v0.10.9-beta）**：在 `scripts/postprod_kit.py` 新增 `probe_framing_padding()`（v1.0.0，覆盖对称/偏心/单侧黑边与硬边/压暗羽化模糊垫边、`42%` 扫描、四态裁决、跨平台 x264/缩放白字灰晕掩码与单侧浅标题条防误杀、`rotation`/`SAR` 归一化、10-bit YUV、真实时间连续性与截断流 `INCOMPLETE`）；收紧 `post_aac <= -2.0 dBTP`、升级流式双三次左右同屏 `review-sheet`、补齐逐 SKU `sourcing_verification`、40 项公开能力白名单与 16 题语义锚点及全仓打码脱敏扫描（**`781/781`** 严格测试全过）。

- **Seedance 2.6 Flash、盲测瘦身 45.0%、口播/真品/1:1 复刻门禁与脚本清注释（v0.10.6-beta）**：补齐 `ByteDance Seedance 2.6 Flash`（`4–30s`、仅 `720p`/`1080p`、10-bit HEVC、`omni_reference_task_type` 边界）；核心 Markdown 经 18 次隔离盲测与跨模型盲评验证从 `99,152 B` 瘦身至 `54,486 B`（`SKILL.md` `48` 行 / `3,478` 字符）且零质量退化；商业口播禁免费机械 TTS 并优先拟真神经语音（如 ElevenLabs V4/V4 Turbo/V3 Dialogue 按实际字数计费）；明确商品须真实在售且具可核实原始电商链接；完整强化产前社媒高热对标并新增「1:1 对标复刻逐帧骨架与零穿帮 6 条硬门禁」；清理 `scripts/postprod_kit.py` 全部 `7` 条非豁免注释（迁至 `docs/ADR_SCRIPTS.md`，**`229/229`** 严格测试全过）。

- **配乐规范解耦移交 `ai-bgm-production`（v0.10.5-beta）**：通用选曲、授权分流、冷却防重、副歌切点、闪避及 `mono_fold_loss_db` 质检细则收口为指向姊妹技能 `ai-bgm-production` 的精确引用，保留视频独有的口播同步、Foley、Room Tone 与终剪后单次 V2A/超分规范。

- **校验器与 `postprod_kit.py` 质检引擎硬拦截升级（v0.10.3-beta）**：`validate_skill.py` 纳入顶层 `evals/*.json` 脱敏扫描、强制 `>=2` 正例触发路由并强化 `--mode project` 全套契约（市场/爆款/披露/语速/成本/单模型/高清/`ai_clip` 裁切边界）；`postprod_kit.py` 新增 `silent_pdp` 非静音硬拦、`audio_coverage_sync`、精确帧数、分段录屏重复比 `<=1%`、`390×844` 告警、无豁免 `still_card`、`source_type` 枚举与 CTA `backdrop_scrim` 校验（**`229/229`** 严格测试全过）。

- **双模型逐字审计、双档分辨率上限、单视频单模型锁与 Schema 先查防雷（v0.10.2-beta）**：经 `Gemini 4 Neon` × `codex/gpt-6.3-astra` 两轮对抗复审落盘 20 文件 / 47 条共识改写，清零悬空内部编号 `Rule 9`，统一所有回退严格限定在累计 3 抽上限内，在 `provider_config.template.json` 补齐 `poll_paused`，要求建单前查 `GET /api/v1/models/{model}/schema` 并仅在 Schema 支持时显式关闭水印，统一已知 `<10k` 播放全平台硬淘汰、`silent_pdp` 静音检测与“仅含 AI 视频镜头的成片核验单模型数”（纯实拍/录屏允许为 `0`），并完成 `postprod_kit.py` 两处外科修复（`SKILL.md` `67` 行 / `4,185` 字符，`153/153` 严格测试全过）。

- **触发/排除边界硬化、动态主图视频消歧与 12 题路由盲测集（v0.10.1-beta）**：在 [SKILL.md](skill/ai-video-production/SKILL.md) `description` 与正文顶部显式声明排除纯静态商品图套组及公司私域后台/取码盒/内部仓库；在 [ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md)、[capability-routing.md](skill/ai-video-production/references/capability-routing.md) 与 [localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md) 统一将“商详主图”消歧为“静音动态主图视频（动态 MP4）”；新增通用脱敏必检 12 题 [evals/trigger_suite.json](evals/trigger_suite.json)（四类路由覆盖，反例误触率 `0%`），[validate_skill.py](tools/validate_skill.py) 对齐 `>80` 行 / `>4200` 字符告警与排除边界正则校验，[test_postprod.py](tools/test_postprod.py) `--strict` 扩充至 **153/153** 全过。

- **产前爆款热度硬门禁、7 维文化本地化与后期完整性加固（v0.10.0-beta）**：`K01` 前强制锁定高热竖屏实拍对标并提炼 1–2 个评论痛点进 `0–3s` 钩子（禁事后补拍与 RAW-vs-FX 同源伪对比；撞登录墙切已登录浏览器人工暂停；双端皆冷标 `COLD_SKU_SWAP_CANDIDATE` 换品）；新增 7 维 `market_context`（发布日 7–21 天节日/截止日窗口、10 国热梗与假朋友禁忌、BGM 文化匹配/批量去重/非零前奏偏移/节日曲隔离、左右舵 `RHD/LHD` 与单一单位币种/房屋插头、独立三轨口播花字文案与前置法定商业披露、严禁跨国机翻克隆）及 `promo_requires_card` 自然流隔离；禁用 AI 卷尺/表盘读数证参数与物理穿帮；补齐合成前 1:1 节拍-唯一素材审计、字幕节拍锚定/截断空格/国旗 Emoji/暗底胶囊与录屏尾卡遮罩、内嵌录屏 SKU/国旗/币种对齐、合规扫描剔除模板说明行及 4 处原子元数据同步；扩展 `storyboard.template.json` 与 [validate_skill.py](tools/validate_skill.py) 向下兼容校验，[test_postprod.py](tools/test_postprod.py) 扩充至 **144 项**严格测试全过，新增 **Eval 8**（8 项断言，全集 `8` 场景 / `70` 断言），[SKILL.md](skill/ai-video-production/SKILL.md) 保持 **`60` 行（`3,775` chars）**。

- **全包瘦身 50.2%、清零免责样板话术与 `scaffold` 脚手架（v0.9.0-beta）**：[SKILL.md](skill/ai-video-production/SKILL.md) 精简至 **`60` 行（`3,619` chars）**，10 份参考手册压缩 **`58.7%`**（全 19 文件包 `117,122 -> 58,342` chars），并彻底清零 `[待3镜沙盒自测]`、`PENDING_*`、`compliance_check` 全 `false` 仪式占位与法律免责墙（含移除已下线 Sora 2）；[postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) 新增 `scaffold` 命令、修复 `int16/32` `-32768` 峰值溢出、补齐 VFR 抖动 `cfr_timing`、双后端 `color_space_sdr`、9:16 底部字幕溢出与 `room_tone_dbfs` 检查；[validate_skill.py](tools/validate_skill.py) 升级多文件联合包校验与能力白名单，[test_postprod.py](tools/test_postprod.py) 通过 **127 项**严格测试（CI 自动装 `av numpy` 并跑 `--strict`）。

- **GPT 6.3 Astra ⇄ Gemini 双模型两轮全仓逐字交叉审计与代码硬化（v0.8.0-beta）**：全量 19 个分发文件及 Fast Track + 6 项新增规则均经双模型两轮盲审与双向交叉仲裁精修，[SKILL.md](skill/ai-video-production/SKILL.md) 收敛至 **`117` 行（`6,983` chars）**并确立 [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) 为 **Fast Track（快车道｜顶部 3 行市场/合规/预算简报 + 5 条硬底线 + 全片 `probe` 与人工补检，急单不豁免付费审批与安全区）vs Full Pipeline** 唯一分流真源，同时明确 SSOT 边界（VTON 归入电商垂类手册、5 类错误优先序与 9 态归一化归入 API 适配手册、`LESSONS_DB` Schema 与四处同源 `delivery_meta` 归入模式契约手册）；[postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) 与 [validate_skill.py](tools/validate_skill.py) 实现单源 `analyze_assembly_spec()` 校验、严格 JSON、PyAV 原始布局 `sample_peak` + FIR 静音冲洗、36 帧@24fps 冻结精度、9:16 最低 `720×1280` 与 `y_px` 安全区检查、`silent_pdp` 3:4 宽度公式、末段 `still_card` 静态豁免防绕过锁、强制付费审批开关校验、`probe --help` 修复及四模板一致性核对；[build_release.py](tools/build_release.py) 与 [release.yml](.github/workflows/release.yml) 实现字节确定性打包及 `target_sha` 防错检出，[test_postprod.py](tools/test_postprod.py) 扩充至 **108 项**严格测试全过；补充产前 VO 字数预算、双行字幕信息增量规则，并全面校准上游模型（标注 Sora 2 `2026-09-24` 下线、Runway/Kling/MiniMax H3/NB3/LTX-2/Wan 2.2）及法规历法光学细节（日本隐性广告、巴西分期、英国母亲节大斋期第 4 主日、安全区中心 `x=470px`）。

- **C-Lite 0 依赖后期探针、`Schema 1.1` 与目标市场 5 维文化热点协议（v0.7.0-beta）**：新增零第三方必装依赖的单文件 CLI [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py)（`env | plan | probe`，支持 `PyAV ⇄ FFmpeg` 双后端）；`storyboard` 与 `assembly_spec` 同步升 **Schema `1.1`**（确立 `24fps` 原生 CFR 优先与 `Practical-RIFE` `[待3镜沙盒自测]` 四重隔离、`hard_cut_0f` 前置静音尾卡与 L15/L16 共用 `static_exempt_ranges`、`dur_s` 输出时长与单侧 `transition_in`、两遍 `ebur128` LUFS 互斥 RMS、Windows 探针分流 `Pillow RGBA` 与 Fail-Closed 阿泰 `HTML/CSS Alpha` RTL/`<bdi>`、并明确淘汰 `Pycaps`/`pyautoflip`/`pyJianYingDraft` 核心/UGC 超分等膨胀库）；新增每片必检 `market_context`（国家×平台调性、南北半球季节反转、去翻译腔口语短句、手势礼赠习俗及 `PENDING_LIVE_TREND_CHECK` 离线防脑补 + 3 闸门）。

- **SSOT 精简（120 行）、`L1/L2/L3` 合规分级、大规模离线质检与三级修复漏斗（v0.6.0-beta）**：`SKILL.md` 精简至 **`120` 行**，确立**声明-证据三级（`L1` 有证 / `L2` 待核 / `L3` 夸大拦截，不再一刀切封杀 `*-free`）**与**商标三层边界（`T1` 授权保真 / `T2` 限定兼容 / `T3` 禁蹭 `#magsafe` 等标签及杂标）**；新增候选爆款 3 项硬适配筛查（`suitability_status`）与登录墙人工协同；引入可选 `state_delta` 跨镜守恒（`N -> N-1`）、**废除 `75%` 机械切数下限**改为双正交节奏与相机补偿 `PSEUDO_STATIC` 复核（豁免静态尾卡）、终幅 `>=5%–8%` 主体留白校验、推荐 `6px` 防串边边框（`tile_gap_px: 6`）、**Wave 1（四处版本/日期/规格同步）→ Wave 2（0 成本裁窗并复核动作证据）→ Wave 3（单镜重制 + 横向 4 项扫表）**三级漏斗、离线只读异构 `--output-schema` 批量审计，并严格区分关键路径并发突发（`max_concurrency`）、单镜扣费探针 vs 3 镜 `/probe` 及仅无文字（`non-text`）低客单辅助镜的 `480p` 边界。

- **产品片爆款模板先找后做 + 双轨分流（v0.5.0-beta）**：产品为主带货片彻底废弃“跨品类套用老账号历史原片”，开拍前强制跨 **TikTok、Instagram Reels、抖音、小红书（辅以 YouTube Shorts）** 检索热度最高的**同款（`exact_same_sku`）**或**同品类同机理（`same_category_mechanism`）**实拍爆款作为唯一结构模板，写入 `storyboard.json` 的 `benchmark_template` 与 `no_unauthorized_pixel_copy` 门禁（国内抖音/小红书模板出海时 100% 清零原水印、中文 UI 与原币种，仅 1:1 吸收钩子与动作骨架）；纯人设起号 / 品牌 IP 连续剧维持既有模板轨道，软带货期保留人设并嫁接单品爆款演示骨架。

- **工具链完全无关 + 自动探新汰旧**：不管使用者手头是聚合网关 API（KIE / fal.ai / Replicate / HeyGen）、官方直连 API（Google / OpenAI / Kling / MiniMax / Runway / ElevenLabs / Suno）、MCP 工具池、本地 ComfyUI、任意自定义 REST 接口，还是**零 API 的纯网页版工具（可灵/即梦/Midjourney/剪映网页版）**，均按同一套“能力抽象 → 四级选型与实时探新汰旧 → 5 原语适配 → 幂等账本 / 两阶段手工交接”跑通；遇新模型发布、关键参数/计费变化或同价汰旧自动联网查官方文档并在任务末递交更新/删旧补丁。
- **工业级防翻车工艺**：
  - 70% 首帧 + 30% 单镜 `2–5s` 微动/本地 0 帧硬切/真手机光学还原（禁用人为过锐化，先柔底片再叠锐字）；
  - 扁平星型母图锚定（防多跳色温漂移）、防否定句字面泄露、正版包装 2× 验字防白牌、单 SKU 纯净裁图防克隆、平铺↔对镜镜像手性与纯配乐闭口防对口型；
  - 6 大机械物理 FL2V 双帧锁 + 5–8cm 起手对准 + Gate 1 机械 6 项表 + 3 抽/2 连败止损；
  - 局部返修“全片横向 4 项扫表” + 确定性 Layer 1 技术探针 + 无剧透 Layer 2 盲审。
- **全品类、全制作形态与全球全市场覆盖（v0.2-beta–v0.8-beta）**：
  - 统一覆盖 **纯 AIGC、真人实拍、合规二创/混剪重构、实拍 + AI 混合流** 四大电商视频形态（含轻小百货真手实拍 + AI 多语原生配音捷径、转化片前 6 秒结构硬规、48–72h 自然流 80/20 筛片与可选 3–5 人 A/B/C 配对验证协议）；
  - 6 大高难垂直品类专项（服饰 VTON 版型面料防美化、食品食欲感暖光例外、美妆试色与四端联动审核红线、家居大件尺度防微缩、**手办/潮玩/盲盒** 与 **POD 按需定制三类结构/预览明示/侵权防线**）；
  - 客单价分层脚本、商详 1:1 & 3:4 **静音动态主图视频**规范、投后核心指标（3s 留存 / 完播 / CTR / CVR）反推 0 成本改片矩阵；
  - **全球所有主流市场本地化规范**：中国大陆（抖音/千川、小红书、淘宝/天猫、视频号、《广告法》）、欧美澳新（TikTok/Meta/Amazon、FTC/`#ad`）、东南亚（TikTok Shop SEA/Shopee/Lazada 六国字形、Halal 红线、多国插头与 COD 留白）、日韩（《景品表示法》/《药机法》）、中东（阿语 RTL 连字与文化红线）及拉美（pt-BR/拉美西语）；
  - **12 大图像/视频模型家族避坑**（含 NB3 同价汰旧、FLUX 3 Klein、Kling 4.0 Flash 无尾帧红线、Runway Gen-4/4.5、HappyWan 2s 短镜/`edit`、PixVerse v6 / Vidu Q4 / Wan 3.0）与本地开源栈（ComfyUI / Wan 2.2 / LTX-2 `8n+1` / Faster-Whisper / 零授权风险 HTML/CSS + 无头 Chromium + PyAV，兼容存量 Remotion 但 >3 人商用团队须留意其商业许可），未实测项严守 `[待3镜沙盒自测]` 标注。
- **三层声明式数据契约**：`hero_refs.json`（真实资产锁定）→ `storyboard.json`（DAG 生成与合规/预算门禁）→ `assembly_spec.json`（0 成本本地无限次返修）。

---

## 目录结构

```text
ai-video-production-skill/
├── README.md                          # 英文主门面（English landing page）
├── README_CN.md                       # 中文完整说明（本文件）
├── AGENTS.md                          # 新开对话接棒总规与维护红线
├── CHANGELOG.md                       # 版本演进日志
├── skill/ai-video-production/         # ← 唯一纯净可分发真源
│   ├── SKILL.md                       # 精简总控入口（67 行，按需加载导航）
│   ├── references/                    # 10 份按需参考手册（单次仅挂 1–3 份防串味）
│   ├── assets/                        # 7 份标准 JSON / Markdown 模板
│   └── scripts/postprod_kit.py        # 0 必装依赖 env/plan/probe/review-sheet/scaffold + 画幅垫边探针 CLI
├── evals/                             # 回归测试集与历次对照评估基准
│   ├── evals.json                     # 8 场景 70 项加严回归断言
│   ├── trigger_suite.json             # 16 题触发与排除边界盲测集
│   └── runs/                          # iteration-1 ~ 6 基准与审阅页
├── tools/
│   ├── validate_skill.py              # 零第三方依赖全自动校验器
│   ├── test_postprod.py               # 零二进制自合成媒体回归测试
│   └── build_release.py               # 一键校验并打出 .zip 与 .skill 发行包
└── .github/workflows/release.yml      # GitHub Tag 与 Release 自动化发版工作流
```

---

## 快速命令（PowerShell / 任意 Python 3.10+）

### 1. 运行全自动校验（每次改完 Skill 必跑）
```powershell
python -X utf8 tools/validate_skill.py
```

### 2. 一键打包发行（生成 `.zip` 与 `.skill` 双格式）
```powershell
python -B -X utf8 tools/test_postprod.py --strict
python -B -X utf8 tools/build_release.py --version 0.10.9-beta
```
打包产物位于 `dist/`，保留顶层 `ai-video-production/` 目录层级：
- 解压 `.zip` 到任意客户端的 `skills/` 目录即可生效；
- 或将 `.skill` 直接导入支持 `.skill` 安装包的客户端。

---

## 回归评估实绩

基于 [evals/evals.json](evals/evals.json) 累计覆盖 **8 场景 70 项加严断言**，并新增 12 题 [evals/trigger_suite.json](evals/trigger_suite.json) 触发与排除边界盲测集（以下历史基准表为 Iteration 1–6 / 7 场景 63 项加严断言结果，累计 Iteration 2–5：`with_skill` **`62/63 (98.4%)`** vs `without_skill` **`6/63 (9.5%)`**）：
- **Iteration 1（Eval 1–3，21 项断言）**：带 Skill `21/21 (100.0%)` vs 无 Skill 基线 `2/21 (9.5%)`（`+90.5%`），并通过隐含声明审计揪出 6 处微瑕疵；详见 [evals/runs/iteration-1/benchmark.md](evals/runs/iteration-1/benchmark.md)；
- **Iteration 2（Eval 1–3 加严至 27 项断言）**：带 Skill `27/27 (100.0%)` vs 无 Skill 基线 `3/27 (11.1%)`（`+88.9%`），6 项针对性打磨全部经 Python 自动化核验 0 违规通过。详见 [evals/runs/iteration-2/benchmark.md](evals/runs/iteration-2/benchmark.md)；
- **Iteration 3（Eval 4–5 新增 18 项专项断言）**：带 Skill `18/18 (100.0%)` vs 无 Skill 基线 `3/18 (16.7%)`（`+83.3%`），覆盖国内电商垂类、实拍混剪、静音商详、三语出海、Runway Gen-4.5 与 LTX-2。详见 [evals/runs/iteration-3/benchmark.md](evals/runs/iteration-3/benchmark.md)；
- **Iteration 4（Eval 6 新增 9 项综合大批量断言）**：经 `codex exec -m group/gpt` 匿名盲评与 Python 审计实测，带 Skill `9/9 (100.0%, 0 findings)` vs 无 Skill 基线 `0/9 (0.0%, 8 findings)`（`+100.0%`），覆盖爆款筛查与跨市场本地化、L1/L2/L3 与 T1/T2/T3 合规、关键路径并发与 `480p` 无文字边界、Wave 1–3 分级修复、`state_delta` 守恒及离线异构 `--output-schema` 批量质检。详见 [evals/runs/iteration-4/benchmark.md](evals/runs/iteration-4/benchmark.md)；
- **Iteration 5（Eval 7 `v0.7.0-beta`，`group/gpt` 盲评）**：带 Skill（R8）达 **`8/9 (88.9%, 0 契约错误, 0 违禁词)`** vs 无 Skill 基线 **`0/9 (0.0%, 30 契约错误, 1 违禁词)`**（`+88.9%`）。详见 [evals/runs/iteration-5/benchmark.md](evals/runs/iteration-5/benchmark.md)；
- **Iteration 6（Eval 7 `v0.8.0-beta` 零提示复测，升级至更严 `codex/gpt-6.3-astra` 盲评）**：带 Skill（R3）实测 **`8/9 (88.9%, 0 契约错误, 0 警告, 0 违禁词)`**，彻底消除上版 `pt-BR` 同义重复字幕与 259 WPM 超密缺陷并一次通过内存静卡模拟，仅剩 1 处严格巴葡母语表达细节扣分。详见 [evals/runs/iteration-6/benchmark.md](evals/runs/iteration-6/benchmark.md)。

---

## 后续演进路线

1. **电商实战持续沉淀**：遇到新模型版本或新电商细分品类（如宠物活体、3C 拆机、直播切片）时，先通过 `/probe` 与 `/fix` 实测，确认规律后再追加原子条目，杜绝凭空编造规则。
2. **英文版参考手册（`references/*.md`）**：分阶段补齐 10 份深度手册的英文版，使英文主门面与内层手册保持一致。
3. **可选执行脚本扩展**：`v0.7.0-beta` 已随包交付 0 依赖的 `scripts/postprod_kit.py`（`env / plan / probe`）；后续仅在充分多镜沙盒实测后按需增补光学混音或 Playwright 9:16 录屏器。
4. **跨赛道插槽扩展**：保持电商为主线的同时，未来如需扩展 16:9 长科普、AI 漫剧或实拍精剪，统一以独立按需手册挂载，绝不破坏主控精简度。
