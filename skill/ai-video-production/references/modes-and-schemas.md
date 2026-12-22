# 6 大工作模式、三层 JSON 契约与脚手架工具

---

## 一、6 大工作模式（自然语言或 `/指令` 均可触发）

缺关键约束时最多问 `<=3` 个简短问题直接开干，不做开场仪式。

1. **`/create [需求]`**：先做形式先判（纯静图需求直转 `ai-image-production`），再直接给出视频方案（定基与单模型选型 → 分镜表 → 首帧与视频 Prompt → 本地后期与预算明细）。**需要批量自动化 JSON 时运行 `scripts/postprod_kit.py scaffold` 生成骨架再改字段**，日常单条不必手敲整套 JSON。
2. **`/probe [新模型 / 高难材质]`**：先获预算批准再按 [sandbox_probe_template.md](../assets/sandbox_probe_template.md) 跑 **1-Shot 扣费与默认参数暗坑核对**及 **3 镜压测**（静物保真与支持低档时的 `480p/540p+超分` vs 原生 `720p/768P` 对照 + 单手物理/FL2V + 真实室内光影），记录结论：**`放量采用 / 有条件绕过 / 直接禁用`**。
3. **`/fix [翻车现场]`**：① 定性根因（`Prompt 缺陷 / 首帧瑕疵 / 模型边界 / 动作超载`；同一部位连翻 2 次立刻停抽改景别/Prompt/拆镜）→ ② 给最快止血动作（优先 0 成本裁窗，再改 Prompt/拆镜；**仅单镜满足安全拦截或连败且无法拆镜时才在累计 3 抽上限内走获批换模例外**，局部换镜做包装/底座配件/尺码/余件 4 项横向核对）→ ③ 提炼 1 行可复用避坑规则（跨任务复发才升为常驻规则）。
4. **`/digest [外部文章/文档]`**：去水提炼可执行参数与 `DO / DON'T` 并入对应手册，指出与现行做法的冲突。
5. **`/research [主题]`**：只采信官方文档、Release Notes、可复现开源仓实测与实时接口 Schema，未亲测项须显式注明来源与验证日期。
6. **`/init [项目名 或 新模型]`**：用 `scripts/postprod_kit.py scaffold` 或模板初始化工程文件与项目错题台账（建议对象结构 `{"schema_version":"1.0","lessons":[]}`）。

---

## 二、三层数据契约与脚手架

拆成 3 个 JSON 的目的只有一个：**参考资产跨片复用、生成计划可断点续传、审片改节奏/字幕/BGM 本地 0 成本重渲**。

1. **`hero_refs.json`**（[模板](../assets/templates/hero_refs.template.json)）：存真品高清参考图路径（常规 `>=600px`，密字 `>=1000px`）、英文视觉锁词 `visual_lock_anchors`、包装一致口径、实测直链及人工 `2×` 验字/仿标核验状态（模板默认 `false`）。
2. **`storyboard.json`**（Schema `1.1`，[模板](../assets/templates/storyboard.template.json)）：存以下核心块、单模型与分辨率档位片级契约字段（见 `capability-routing.md` §二：**`primary_video_model`**、**`single_model_lock`**、**`upscale_plan`**）与 `budget_summary`（全是真实非负数字，禁用音轨 `est_cost` 为 0）：
   - **`market_context`**：除 `target_country` / `target_platform` / `language_locale` / `cultural_and_custom_notes` / `idiomatic_tone` / `seasonal_or_calendar_window` / `trend_hook_strategy` 外，含 **`holiday_or_seasonal_hook`**（`str`，发帖日 7–21 天窗口与截单规则）、**`local_meme_or_slang`**（`list[str]`，地道口语/热梗）、**`cultural_setting_details`**（`str`，住宅环境/左右舵 LHD·RHD/插头电压/单一度量衡与币种）、**`bgm_cultural_fit`**（`str`，文化曲风说明）、**`ad_disclosure_tag`**（`str`，商业帖法定披露标签，纯自然流无商业关系养号帖留空 `""`）、**`taboo_checklist`**（`list[str]`，文化与表达禁忌清单）。
   - **`benchmark_template`**：除 `detected_cuts_s`、`action_chain`、`suitability_status` 等外，含 **`pre_shoot_locked`**（`bool`，仅在取得真实来源 URL、互动数据、归一化视频与动作链后才可由 `false` 改为 `true`）、**`heat_verified`**（`bool`，同上）、**`cold_sku_swap_candidate`**（`bool`，冷门死品标记）、**`comment_pain_points`**（`list[str]`，评论区高频痛点反哺钩子）。
   - **`bgm`**：除 `style`、`negative_tags`、`est_cost` 等外，含 **`cultural_fit`**（`str`，曲风文化标签）、**`batch_allocation_id`**（`str`，批次去重台账 ID）、**`intro_skip_s`**（非负 `int | float`，批量生产采用非零错峰起点且与 `assembly_spec` 的 `audio_mix.bgm_start_s` 一致，兼容自然流合法 `0` 值）、**`seasonal_safe`**（`bool`，非节日档严禁混入节日 jingle）。
   - **`voiceover`**（代码实算 `char_count` / `word_count`，同步记录扣尾卡静默后的有效口播窗口与实测语速）、**`keyframes[]`**、**`videos[]`**（含 `state_delta` 与回包 `clip_f0_vs_kf` 核验记录）、**`web_clips[]`**。
3. **`assembly_spec.json`**（Schema `1.1`，[模板](../assets/templates/assembly_spec.template.json)）：存 `audio_mode`（含 `silent_pdp`）、`delivery_meta`、`output`（`fps_policy`、`caption_renderer`）、`segments[]`（`dur_s`、`speed`、`source_type`、`transition_in`、`frame_interp`）、`static_exempt_ranges[]`（仅单个末段 `still_card <=3.0s` 配 `hard_cut_0f`）、`optics_profile`、`overlays[]`、`audio_mix`（`target_lufs_i`、`ebur128_2pass`、`room_tone_dbfs`）与 `qa_contact_sheet`。
4. **配套模板**：[provider_config.template.json](../assets/templates/provider_config.template.json)（通道配置与 `job_ledger` 结构）、[manual_webui_brief.template.md](../assets/templates/manual_webui_brief.template.md)、[compliance_checklist.template.md](../assets/templates/compliance_checklist.template.md)。

### 脚手架与自检命令
```bash
# 一键生成最小可编辑 JSON 骨架（免手敲样板）
python -X utf8 scripts/postprod_kit.py scaffold --video-id V01_demo --out-dir production/V01_demo

# 校验后期规格与帧边界（独立安装包可用）
python -X utf8 scripts/postprod_kit.py plan production/V01_demo/assembly_spec.json

# 源码仓维护者可一次性联合校验全套 JSON（结构检查，具体执行与审批按项目规则走）
python -X utf8 tools/validate_skill.py --hero hero_refs.json --storyboard storyboard.json --spec assembly_spec.json --provider provider_config.json --mode project
```
