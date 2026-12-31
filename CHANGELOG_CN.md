# 更新日志（Changelog）

本文件按 [Keep a Changelog 1.1.0](https://keepachangelog.com/zh-CN/1.1.0/) 规范记录 `ai-video-production-skill` 的重要演进；公测阶段统一使用 `0.x-beta` 序列，正式版切 `1.0.0`。

[English](CHANGELOG.md) · **简体中文**

## [0.13.0-beta] - 2026-12-31

### 新增（Added）
- **四层物理因果与防假动作/防空转质检门禁（`scripts/postprod_kit.py`、`references/craft-realism-and-physics.md`、`references/qa-and-postprod.md`、`references/workflow-and-gates.md`、`assets/templates/storyboard.template.json`）**：
  - **第一层合约硬锁（`plan`）**：强制标注 `proof_mode: "causal" | "display"`（`project` 模式必填且不默认 `display`），`causal` 镜头必填 `action`、`state_delta`（`before -> after`）与 `invariants`；拦截 `display` 镜头夹带 `->` 效果宣称，并禁止对因果动作段使用 `still_card` / `static_pan_zoom` / `ken_burns`。
  - **第二层无字幕先验物理抽检（`clip-triage --storyboard --video-id`）**：在审片条顶部渲染 `START / MID / END` 与 `2×` 活性接触区局部放大图供定稿文案前核验真实动作，并附带轻量级仅提示仿射静图推近检测（`_detect_f1_affine_static_pan_zoom`），不设易误杀的像素差硬闸。
  - **第三层哈希绑定因果审片页（`review-sheet --spec --storyboard`）**：逐段生成 `causal_page_*.png`（`START/MID/END` + `2×` 放大 + `0.2s` 连续条 + 动作/变化/字幕对照），并在 `review_sheet_manifest.json` 写入绑定成片与清单 SHA-256 的 `causal_evidence_manifest`。
  - **第四层防绕过盲审闸（`review-gate --review-manifest --final`）**：校验成片与清单实时 SHA-256，强制逐段提交时间单调且落区间内的 `before/action/result/end_state` 实证与 4 项子判定（`effect_verified`、`physics_plausible`、`component_integrity`、`copy_grounded`），任一 `FAIL` 直接覆盖 `>=90` 总分，`OCCLUDED` 强制转 `HUMAN_REVIEW_REQUIRED`，并校验 `display_audit` 防止把假动作伪装成展示镜绕过。

### 变更（Changed）
- **配乐手册二合一瘦身与模板精简（参考卡 `11 → 10` 份，可分发文件 `22 → 21` 个）**：将副歌切点、人声闪避与母带质检合并入 [references/anti-repeat-and-cooldown.md](skill/ai-video-production/references/anti-repeat-and-cooldown.md) 并删除冗余的 `references/chorus-cut-ducking-and-qa.md`，7 份 JSON 模板进一步压实（`23.0 KB → 21.5 KB`，`-6.4%`），在新增四层因果规则后文档总净体量仍较上版下降（`41.0 KB → 38.7 KB`，`-5.7%`，[SKILL.md](skill/ai-video-production/SKILL.md) 仅 `38` 行 / `~1,039` tokens），同步更新 [evals/trigger_suite.json](evals/trigger_suite.json) 与 [tools/validate_skill.py](tools/validate_skill.py) 白名单。
- **回归单测扩容与多维实测闭环**：在 [tools/test_postprod.py](tools/test_postprod.py) 新增 Section 14 因果门禁与防绕过单测，本地严测提升至 **`1,161/1,161` 全过**（视频 `845` + 静图 `284` + 配乐 `32`，`0` 跳过）；完成反样本空转/丢件拦截实测（跨模型盲审 `4/4` 全拒、防绕过 CLI `7/7` 全拦）、正样本本地零成本实测成片闭环，以及 27 条历史成片脱敏盲测回归（好片与服装对照 `0%` 误杀，真假动作老片 `100%` 精准拦截）。

## [0.12.0-beta] - 2026-12-30

### 新增（Added）
- **P3 五项零成本可分发质量门禁（`scripts/postprod_kit.py` 与 `scripts/image_qa_kit.py`）**：
  - **4 层 JSON 联合契约自检与防编造护栏**：`postprod_kit.py plan --hero/--storyboard/--spec/--provider --mode {template,project}` 离线核验 4 份 JSON Schema、禁词、单模锁、溯源直链（拦截伪造占位路径与非数字 TikTok 视频 ID）、沙盒专模回退泄露、空外链 `brand_text_2x_verified` 预警、语速、预算算术与跨文件一致性；未实核外链/数据时默认 `--mode template`（误用 `--mode project` 自动输出 `anti_fabrication_hint` 阻止编造）；同步收口 [tools/validate_skill.py](tools/validate_skill.py) 委托至 `postprod_kit.py`（体积 `130.2 KB → 73.8 KB`，净减 `-43.3%`）。
  - **物理切镜与反慢动作探针**：新增 `postprod_kit.py probe-pacing <final.mp4> [--benchmark <bench.mp4>] [--benchmark-single-take]`，输出精确 `orig_cut_times_s` / `cand_cut_times_s` / `orig_shot_durations_sec`，离线机检 `PACING_TOO_STATIC`、`SLOW_MOTION_PACING_ALERT`、`SHOT_TOO_LONG_DRAG`、`OPENING_HOOK_TOO_STATIC`。
  - **首帧一致性机检**：`postprod_kit.py clip-triage --keyframe <kf>` 机检 `clip_f0_vs_kf` 视觉偏差并自动在审片条首格置顶 `[KF REF]` 对照图卡。
  - **跨模型家族 L1 盲审裁决闸**：新增 `postprod_kit.py review-gate <critic_a.json> [--critic-b <critic_b.json>] --builder-family <fam> [--family-alias ALIAS=CANONICAL] [--layer1-failed]`，强制 Layer 1 探针硬失败一票作废既有 `APPROVE`（`LAYER1_HARD_FAIL_BLOCK`）、`Critic A` 顺序短接止损、三方模型家族两两互斥（含供应商/代理前缀归一与自定义别名）及 `minor_notes` 非阻断放行。
  - **TikTok 轮播底栏安全区硬校验**：[scripts/image_qa_kit.py](skill/ai-video-production/scripts/image_qa_kit.py) 对 `tiktok_carousel` 数值硬拦 `safe_bottom_px < 180`（`TIKTOK_SAFE_BOTTOM_VIOLATION`）。

### 变更（Changed）
- **P2 模板瘦身与脚手架真源合一**：7 份 JSON 模板精简去冗（`27.9 KB → 23.0 KB`，`-17.5%`），`image_qa_kit.py:scaffold_suite()` 改为直读 `assets/templates/image_suite.template.json` 动态修补。
- **P0+P1 深度去重瘦身（参考卡 21 → 11 份，文档净减 `-33.4%` / 单条视频读取上下文净减 `-81.4%`）**：消除合仓跨分支重复说明，收口为 11 份唯一真源参考卡（视频与共通 `7` · 静图 `2` · 配乐 `2`；可分发文件 `32 → 22`，[SKILL.md](skill/ai-video-production/SKILL.md) 仅 `38` 行 / `~1,075` tokens），补齐旧草稿音频同步跑 `bgm_kit.py mix-check --stage post_aac`、未确认配件隔离/充电口位核验/旧片复用同源单模锁，并在总控明示 CLI 脚本仅调 `--help`/子命令、禁通读 `scripts/*.py` 源码。
- **P0 坏账清理与跨模型真实视频 A/B 实测闭环**：修复 [evals/evals.json](evals/evals.json) 第 21 题路由断言自相矛盾、删除 [scripts/bgm_kit.py](skill/ai-video-production/scripts/bgm_kit.py) 中 2 个零调用死函数、移除 [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) `collect_env()` 误导性 `remotion` 自动回退分支，同步更新 [evals/trigger_suite.json](evals/trigger_suite.json) 与 [tools/validate_skill.py](tools/validate_skill.py) 白名单（`1,140/1,140` 严测全过：视频 `824` + 静图 `284` + 配乐 `32`，`0` 跳过；在多套不同模型家族 × 3 组真实电商视频 A/B 基准上实测提速 `-13.9% ~ -20.8%`、4 份 JSON 联合校验 `4/4` 零错、跨模型家族独立盲评均分提升 `+10.25 ~ +20` 分）。

## [0.11.0-beta] - 2026-12-29

### 新增（Added）
- **公域三合一电商内容工作台（视频 + 静图与图文轮播 + 配乐与音频）**：将原独立静图/图文轮播模块（`6` 份参考卡、`image_suite.template.json`、`scripts/image_qa_kit.py`）与 BGM 选曲/授权/336h 防撞冷却/混音模块（`5` 份参考卡、`bgm_catalog.template.json`、`bgm_allocation.template.json`、`scripts/bgm_kit.py`）完整合入 `skill/ai-video-production/`（共 `32` 个可分发文件，[SKILL.md](skill/ai-video-production/SKILL.md) 仅 `49` 行实现三分支按需渐进加载）。
- **统一严测总控与分支级锚点路由校验**：新增 [tools/test_all.py](tools/test_all.py)、[tools/test_image_qa.py](tools/test_image_qa.py) 与 [tools/test_bgm_skill.py](tools/test_bgm_skill.py)；将 [evals/evals.json](evals/evals.json) 扩至 `21` 场景（`135` 项断言），[evals/trigger_suite.json](evals/trigger_suite.json) 升级为 `26` 题覆盖全部 `40` 项公开能力并强制校验分支级参考卡锚点（`1,115/1,115` 严测全过：视频 `802` + 静图 `281` + 配乐 `32`）。

### 变更（Changed）
- **统一校验器加固与发布流水线精简**：升级 [tools/validate_skill.py](tools/validate_skill.py) 全量校验 `7` 份 JSON 模板与 `3` 套 CLI 脚本，合入 `\#` 转义黑名单词条、仅行号+SHA256 脱敏重叠诊断、非法路由/字段打码及 `--strict-project` 独立参数防误用；精简 [.github/workflows/release.yml](.github/workflows/release.yml) 为安全的标签触发验证、全量严测与 `.zip`/`.skill` 发布流程。

## [0.10.13-beta] - 2026-12-29

### 变更（Changed）
- **L1 跨模型家族异构盲审与双档抽帧口径**：在 [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) 明确 L1 顺序短接盲审要求 `Builder`、`Critic A`、`Critic B` 三方模型家族两两异构，并统一双档抽帧规范（常规 `<=1.0s` + 切点/尾帧 `-200ms`/末帧；1:1 复刻/抠图/高动态 `0.2s` 5-FPS）。
- **按对标运镜分流、精简模型推荐表与模板校准**：在 [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) 与 [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) 补齐对标单镜走秀/静机位/移镜分流豁免；在 [capability-routing.md](skill/ai-video-production/references/capability-routing.md) 移除实测低过审模型推荐；将 [storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json) 已下架 `seedance_2_mini` 替换为 `minimax_h3`，并将 [assembly_spec.template.json](skill/ai-video-production/assets/templates/assembly_spec.template.json) `target_lufs_i` 对齐至 `-14.5`（`802/802` 严测全过）。

## [0.10.12-beta] - 2026-12-29

### 新增（Added）
- **零成本前置硬门禁子命令 `keyframe-gate` 与 `clip-triage`**：在 [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) 新增进 I2V 前首帧洁净筛查 `keyframe-gate`（自动拦白底抠图/画幅分辨率不符并生成 `1×N` 联审图）与合成前逐镜快筛 `clip-triage`（自动给出黄金窗尾跳裁切建议，并精准区分冻结废镜 `RETAKE_OR_DROP` 与微速实景推镜 `SUBTLE_STEADY`），同时支持从 `live_model_probe_path` 文件加载实时模型目录并校状态字符串。
- **形式先判、先裁后写与反慢动作快切节拍**：在 [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) 固化开工形式先判（清单干货/养护表默认锁图文）、`1×N` 首帧联审、`>=4` 镜快切（单镜 `1.2–2.8s`，偏慢 AI 镜 `1.15–1.45x` 物理提速）及先裁定黄金窗再写首屏钩子字幕。

### 变更（Changed）
- **整套文档与脚本瘦身约 50%（契约零缩水）**：全部可分发 Markdown 文档净减 `-51.5%`（`77.7 KB → 37.7 KB`，[SKILL.md](skill/ai-video-production/SKILL.md) 精简至 `46` 行），[scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) 净减 `-42.6%` 行数（`6,450 → 3,700` 行），严格回归扩至 `802/802` 全过。

### 移除（Removed）
- **清理 3 份废弃 Markdown 模板**：移除已被声明式 JSON 契约与 CLI 探针替代的 `sandbox_probe_template.md`、`compliance_checklist.template.md` 与 `manual_webui_brief.template.md`。

## [0.10.11-beta] - 2026-12-28

### 新增（Added）
- **外部用户 L1/L2/L3 三级优雅降级验收与抽象审查角色**：全面去模型/客户端硬绑定，统一采用 `Builder 制作方` / `Independent Critic A 独立盲审员` / `Optional Cross-Model Critic B 跨模复核员`，在 [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) 与 [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) 明确 L1（双多模态视觉模型独立盲审）、L2（单多模态模型新开零上下文独立盲审 + 机械探针）与 L3（纯文本/无视觉能力输出审片图、对比片、6 项清单并显式标 `visual_qa_status: "HUMAN_REVIEW_REQUIRED"`）分级兜底。
- **I2V 前首帧 6 项洁净门禁、Error-to-Fix 归因路由与第 2 轮整片换模升级**：区分“终片片内 `model_count == 1`”与“首轮遇物理/冻结/密字硬伤后第 2 轮整片升级更强模型”，禁止完全相同输入盲重试，固化 6 项首帧洁净硬门禁与 4 类报错归因改法。
- **官网/网页录屏 7 条硬规、`screen_rec` 档位与编码后 AAC 压峰复测指南**：补全 `screen_rec` 动态门档位、网页录屏 7 条版式硬规、编码后 4× 真峰值复测与原母带无损重封装指引、`<= 2.5s` 口播补时尾卡守卫、字幕防空闪/防孤字、`.bak` 备份片过滤及图文转视频标题清洗与承诺数自洽核对。
- **产前 A/B/C 能力硬定级 + 强手工交互品直定实拍图文 + 实时目录比选门禁**：在 [capability-routing.md](skill/ai-video-production/references/capability-routing.md)、[workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) 与 [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) 新增产前 A/B/C 三档分流（按期望过审总成本选型、高难特征禁塞低配模型、强手工卡扣/拉链/拆装缺真人实拍禁纯 AI 推镜硬凑，机械报 `UNDERPOWERED_MODEL_FOR_TASK`），以及开工前 `<=24h` 实时目录/报价/成功率快照（`live_model_probe.json`）与同档 Top 3 比选（报 `STALE_OR_MISSING_LIVE_MODEL_PROBE`）。
- **审片缺陷三层分级（`p0_issues` / `p1_issues` / `minor_notes`）**：在 [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) 明确区分硬穿帮（`p0_issues`）、须返工明显缺陷（`p1_issues`）与非阻塞润色建议（`minor_notes`，不拦 `APPROVE >= 90` 放行），避免轻微润色建议误杀高分合格片。

### 变更（Changed）
- **全仓脱敏校验加固**：升级 [tools/validate_skill.py](tools/validate_skill.py)，将客户端与内部协作模型绑定词扫描覆盖至 `README*`、`CHANGELOG*`、`skill/` 与 `evals/*.json`（全程打码输出）。

## [0.10.10-beta] - 2026-12-28

### 变更（Changed）
- **全面开源通用化脱敏与文档标准化**：将 [SKILL.md](skill/ai-video-production/SKILL.md)、[README.md](README.md)、[README_CN.md](README_CN.md) 与 [evals/trigger_suite.json](evals/trigger_suite.json) 中的内部模块特征词统一替换为开源通用的团队内部系统边界表述，并标准化双语门面文档与 Keep a Changelog 1.1.0 更新日志。

## [0.10.9-beta] - 2026-12-28

> 已合并原预发阶段未公开发布的 `v0.10.7-beta` / `v0.10.8-beta` 跨平台 CI 修正，在 Windows 与 Ubuntu 下均通过 `781/781` 项严格回归测试。

### 新增（Added）
- **画幅黑边与羽化模糊垫边探针（`probe_framing_padding()`，v1.0.0）**：在 [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) 接入对称/偏心/单侧黑边与硬边/压暗羽化模糊垫边自动检测（`42%` 扫描深度、`PASS`/`WARN`/`HARD_FAIL`/`INCOMPLETE` 四态裁决、`rotation`/`SAR` 归一化、10-bit YUV 解码、真实时间连续性与截断媒体 `INCOMPLETE` 阻断），直接集成至 `postprod_kit.py probe`。
- **逐 SKU 货源核验与 16 题语义锚点**：在模板与校验器补齐逐 SKU 三分支 `sourcing_verification`；[evals/trigger_suite.json](evals/trigger_suite.json) 扩至 16 题脱敏案例，完整覆盖 15 项公开视频能力。
- **40 项公开能力白名单与全仓打码校验器**：[tools/validate_skill.py](tools/validate_skill.py) 启用共享 40 能力白名单、小数点安全哈希、同名兄弟目录隔离与全仓脱敏扫描（零原文回显）。

### 变更（Changed）
- **音频防爆音与左右同屏审图加固**：收紧导出 AAC 后真峰值上限至 `<= -2.0 dBTP`（母带 `<= -3.5 dBTP`）并拦截非有限样本；升级 `review-sheet` 为流式双三次色度解码、左对标右终片核对卡、单调时间戳与尾帧 `-200ms` + 末帧必覆。
- **CI 依赖补齐**：[.github/workflows/release.yml](.github/workflows/release.yml) 补装 Pillow 依赖以支持全量视觉回归。

### 修复（Fixed）
- **跨平台高密白字黑边灰晕掩码**：针对纯黑边距行出现亮字峰值时动态下调文字灰晕阈值，消除快速 x264 / 缩放后白字灰晕渗入纯净黑带统计导致的漏检，同时保持平滑暗角零误杀。
- **压暗羽化模糊垫边跨编码器稳健性**：补入严格二维拼接判据，确保压暗 `20px` 羽化模糊垫边在 1/4/16 核 `libx264` 与 CRF 23–24 压缩下稳定检出且零误杀（**`781/781`** 严测全过）。

## [0.10.6-beta] - 2026-12-24

### 新增（Added）
- **ByteDance Seedance 2.6 Flash 实战指南**：补齐 `4–30s`、`720p`/`1080p`（`1080p` 10-bit HEVC 备注）、FL2V 比例与 `omni_reference_task_type` 边界说明。
- **口播、真品源链与 1:1 复刻门禁**：商业口播禁用免费机械 TTS 并优先拟真神经语音（如 ElevenLabs V4 系列，按实际字数计费）；强制在售实物与可核实原始电商货源链；新增 6 点 1:1 复刻产前、几何与逐帧审片门禁。

### 变更（Changed）
- **盲测实证瘦身（核心 Markdown `-45.0%`）**：精简复述代码的赘述，经 18 次跨模型盲测验证零退化，同时完整保留产前社媒高热爆款对标流程。
- **脚本注释清理**：清理 `scripts/postprod_kit.py` `7` 条非豁免注释，将设计决策迁入 [docs/ADR_SCRIPTS.md](docs/ADR_SCRIPTS.md)（`229/229` 严测全过）。

## [0.10.5-beta] - 2026-12-23

### 变更（Changed）
- **配乐规范解耦移交 `ai-bgm-production`**：将通用选曲、授权分流、防撞冷却、副歌切点、人声闪避与声道折叠损耗质检收口为指向姊妹 Skill `ai-bgm-production` 的短指针，保留视频独有的口播同步、拟音、环境底噪与终剪后 V2A/超分规则（跨仓零重复段落）。

## [0.10.4-beta] - 2026-12-22

### 变更（Changed）
- **分镜模板纯正向化表述**：清除 [storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json) 中的否定词写法，统一改为连贯运镜与刚体锁句；同步 [AGENTS.md](AGENTS.md) 触发集题量。

## [0.10.3-beta] - 2026-12-22

### 新增（Added）
- **校验器与后期质检引擎升级**：将脱敏扫描扩展至 `evals/*.json`、强制 `>=2` 正例路由并强化 `--mode project` 校验；`postprod_kit.py` 新增 `silent_pdp` 非静音硬拦、`audio_coverage_sync`、精确帧数、录屏分段重复比 `<=1%`、`390x844` 低清告警、无豁免 `still_card` 规则、`source_type` 枚举与 CTA `backdrop_scrim` 校验（`229/229` 严测全过）。

## [0.10.2-beta] - 2026-12-22

### 变更（Changed）
- **双模型两轮逐字交叉审计（47 条共识改写）**：清理悬空内部编号，统一累计 3 抽回退上限，锁定默认原生 `720p`（或无密字 `480p/540p` + 终剪单次 `1080P` 超分）与单片单 AI 视频模型，要求发单前先查模型 Schema 再决定是否关水印，并在 `provider_config.template.json` 补齐 `poll_paused`。

### 修复（Fixed）
- 统一全平台已知 `<10k` 播放量硬淘汰（仅隐藏播放量时才允许互动替补）、统一 `silent_pdp` 交付静音核验，并修复 `scaffold` 旧路径与 3 行字幕溢出计算（`153/153` 严测全过）。

## [0.10.1-beta] - 2026-12-21

### 新增（Added）
- **明确三方触发与排除边界 + 12 题触发盲测集**：在 [SKILL.md](skill/ai-video-production/SKILL.md) 明确排除纯静态商品图套组与私域后台，将商详主图统一消歧为静音动态 MP4，新增 12 题 [evals/trigger_suite.json](evals/trigger_suite.json)（反例误触率 `0%`，`153/153` 严测全过）。

## [0.10.0-beta] - 2026-12-20

### 新增（Added）
- **产前爆款热度硬门禁与 7 维文化本地化**：`K01` 前强制锁定竖屏高热对标与评论痛点（支持登录墙人工暂停与冷品换品标记）；新增 7 维 `market_context`、`promo_requires_card` 隔离、防自对标校验、节拍锚定字幕与遮罩核验、4 处原子返修同步及 **Eval 8**（全集 `8` 场景 / `70` 断言，`144/144` 严测全过）。

## [0.9.0-beta] - 2026-12-16

### 新增（Added）
- **`scaffold` 脚手架与媒体探针加固**：新增 `postprod_kit.py scaffold`、VFR 抖动检测、双后端 SDR 色彩空间校验、9:16 底部字幕溢出与 `room_tone_dbfs` 区间约束，以及多文件联合包校验（`127/127` 严测全过）。

### 变更（Changed）
- **全包瘦身 50.2%**：在保持 19 文件分发结构下压缩全包体积 50.2%，清零样板免责墙与已下线 Sora 2 章节。

### 修复（Fixed）
- 修复 `int16`/`int32` `-32768` 峰值计算溢出（统一 `float64`），并拦截 `--silent-pdp` 与非静音规格冲突（exit `2`）。

## [0.8.0-beta] - 2026-12-16

### 新增（Added）
- **快车道（Fast Track）分流与 6 项电商实战升级**：引入轻重两档分流、前 6 秒转化前置、轻小百货混合流捷径、美妆四端联动审核、POD 定制垂类、48–72h 自然流 80/20 筛片及可选 A/B/C 验证协议（`108/108` 严测全过）。
- **确定性打包与 CI 防错检出**：[tools/build_release.py](tools/build_release.py) 生成字节级确定性 `.zip`/`.skill`，[.github/workflows/release.yml](.github/workflows/release.yml) 校验 `target_sha`。

### 变更（Changed）
- 完成双模型全仓交叉审计，统一 `validate_skill.py` 单源校验，校准上游模型参数与各国法规/历法细节，加固时间轴分数精度与原始声道真峰值计算。

## [0.7.0-beta] - 2026-12-15

### 新增（Added）
- **零必装依赖 `scripts/postprod_kit.py`（`env | plan | probe`）**：交付双后端（PyAV / FFmpeg）Layer 1 技术探针、Schema `1.1`（`24fps` 优先、静音尾卡静态豁免、两遍 `ebur128` 响度、阿/泰语 Fail-Closed 字幕梯队）、5 维 `market_context`、自动发版 CI 与 **Eval 7**（盲评 `8/9` vs 基线 `0/9`）。

## [0.6.0-beta] - 2026-12-14

### 新增（Added）
- **分级合规、三级返修漏斗与离线批检**：引入 `L1/L2/L3` 宣称证据分级与 `T1/T2/T3` 商标边界、可选 `state_delta` 跨镜守恒、相机补偿伪动态检测、Wave 1–3 返修漏斗、`6px` 防串边核对卡与 **Eval 6**（盲评 `9/9` vs 基线 `0/9`）。

### 变更（Changed）
- `SKILL.md` 瘦身至 120 行，废除机械 `75%` 切数下限改用双正交节奏。

## [0.5.0-beta] - 2026-12-14

### 变更（Changed）
- **产品带货片爆款先找后做**：废弃跨品类套用历史原片，改为跨平台检索最热同款/同类实拍爆款（`exact_same_sku` > `same_category_mechanism`）并写入 `benchmark_template` 与去水印本地化门禁。

## [0.4.1-beta] - 2026-12-11

### 新增（Added）
- **实时模型雷达与演进补丁**：遇新模型发布、参数/计费变化或同价汰旧自动联网核查官方文档，并在任务末附最小补丁建议。

## [0.4.0-beta] - 2026-12-11

### 新增（Added）
- **全球市场矩阵、12 大模型家族与全形态制作**：扩展欧美澳新、中国、东南亚、日韩、中东、拉美本地化规范，补齐潮玩盲盒、真人实拍与合规二创混剪，模型手册扩至 12 大家族。

### 变更（Changed）
- 确立四级选型裁决优先级、同价汰旧机制与 `2–5s` 精准短镜控费窗口。

## [0.3.0-beta] - 2026-12-11

### 新增（Added）
- 新增 **Runway Gen-4 Turbo / Gen-4.5**、**Wan 2.2**、**LTX-2 / LTX-2.3** 实战指南，扩充 **Eval 4–5**（`18/18` vs 基线 `3/18`），并在 `tools/validate_skill.py` 支持 `.local-blocklist.txt` 脱敏扫描。

## [0.2.0-beta] - 2026-12-11

### 新增（Added）
- 独立立项 `ai-video-production-skill`，补齐 4 大高难电商垂类、国内外本地化规范、零依赖校验器与一键发版打包脚本。

## [0.1.0-beta] - 2026-12-10

### 变更（Changed）
- 强化产前状态卫生、纯正向提示词防泄露、扁平星型母图锚定、错误分类优先级与 9:16 字幕自动折行（`27/27` 断言通过 vs 基线 `3/27`）。

## [0.0.1-beta] - 2026-12-10

### 新增（Added）
- 首个供应商无关的电商短视频生产 Skill（`SKILL.md` + 8 份按需手册 + 7 份标准模板 + 5 原语适配规范；`21/21` 断言通过 vs 基线 `2/21`）。

[Unreleased]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.11.0-beta...HEAD
[0.11.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.13-beta...v0.11.0-beta
[0.10.13-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.12-beta...v0.10.13-beta
[0.10.12-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.11-beta...v0.10.12-beta
[0.10.11-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.10-beta...v0.10.11-beta
[0.10.10-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.9-beta...v0.10.10-beta
[0.10.9-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.6-beta...v0.10.9-beta
[0.10.6-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.5-beta...v0.10.6-beta
[0.10.5-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.4-beta...v0.10.5-beta
[0.10.4-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.3-beta...v0.10.4-beta
[0.10.3-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.2-beta...v0.10.3-beta
[0.10.2-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.1-beta...v0.10.2-beta
[0.10.1-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.0-beta...v0.10.1-beta
[0.10.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.9.0-beta...v0.10.0-beta
[0.9.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.8.0-beta...v0.9.0-beta
[0.8.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.7.0-beta...v0.8.0-beta
[0.7.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.6.0-beta...v0.7.0-beta
[0.6.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.5.0-beta...v0.6.0-beta
[0.5.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.4.1-beta...v0.5.0-beta
[0.4.1-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.4.0-beta...v0.4.1-beta
[0.4.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.3.0-beta...v0.4.0-beta
[0.3.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/releases/tag/v0.3.0-beta
