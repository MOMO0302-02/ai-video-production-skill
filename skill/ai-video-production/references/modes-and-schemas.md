# 6 大工作模式、三层 JSON 契约与脚手架工具

---

## 一、6 大工作模式（自然语言或 `/指令` 均可触发）

缺关键约束时最多问 `<=3` 个简短问题直接开干，不做开场仪式。

1. **`/create [需求]`**：直接给出可用的方案（定基与选型 → 分镜表 → 首帧与视频 Prompt → 本地后期与预算明细）。**需要批量自动化 JSON 时运行 `scripts/postprod_kit.py scaffold` 生成骨架再改字段**，日常单条不必手敲整套 JSON。
2. **`/probe [新模型 / 高难材质]`**：用最低成本跑 **3 镜压测**（静物保真文字/材质 + 单手物理交互 + 真实室内光影）并按 [sandbox_probe_template.md](../assets/sandbox_probe_template.md) 记录结论：**`放量采用 / 有条件绕过 / 直接禁用`**。
3. **`/fix [翻车现场]`**：① 定性根因（`Prompt 缺陷 / 首帧瑕疵 / 模型边界 / 动作超载`；同一部位连翻 2 次立刻停抽改方案）→ ② 给最快止血动作（优先 0 成本裁窗，再改 Prompt/拆镜/换模型，局部换镜做 4 项横向核对）→ ③ 提炼 1 行可复用避坑规则（跨任务复发才升为常驻规则）。
4. **`/digest [外部文章/文档]`**：去水提炼可执行参数与 `DO / DON'T` 并入对应手册，指出与现行做法的冲突。
5. **`/research [主题]`**：只采信官方文档、Release Notes、高星开源仓与带参对比实测，未亲测项半句注明来源即可。
6. **`/init [项目名 或 新模型]`**：用 `postprod_kit.py scaffold` 或模板初始化工程文件与 `LESSONS_DB.json`（空结构 `{"schema_version":"1.0","lessons":[]}` 或 `[]`）。

---

## 二、三层数据契约与脚手架

拆成 3 个 JSON 的目的只有一个：**参考资产跨片复用、生成计划可断点续传、审片改节奏/字幕/BGM 本地 0 成本重渲**。

1. **`hero_refs.json`**（[模板](../assets/templates/hero_refs.template.json)）：存真品高清参考图路径（`>=600px`）、英文视觉锁词 `visual_lock_anchors`、包装一致口径与实测直链。
2. **`storyboard.json`**（Schema `1.1`，[模板](../assets/templates/storyboard.template.json)）：存以下核心块与 `budget_summary`（全是真实非负数字，禁用音轨 `est_cost` 为 0）：
   - **`market_context`**：除 `target_country` / `target_platform` / `language_locale` / `cultural_and_custom_notes` / `idiomatic_tone` / `seasonal_or_calendar_window` / `trend_hook_strategy` 外，新增 **`holiday_or_seasonal_hook`**（`str`，发帖日 7–21 天窗口与截单规则）、**`local_meme_or_slang`**（`list[str]`，地道口语/热梗）、**`cultural_setting_details`**（`str`，住宅环境/左右舵 LHD·RHD/插头电压/单一度量衡与币种）、**`bgm_cultural_fit`**（`str`，文化曲风说明）、**`ad_disclosure_tag`**（`str`，商业帖法定披露标签，纯自然流养号帖留空 `""`）、**`taboo_checklist`**（`list[str]`，文化与表达禁忌清单）。
   - **`benchmark_template`**：除 `detected_cuts_s`、`action_chain`、`suitability_status` 等外，新增 **`pre_shoot_locked`**（`bool`，生图前锁定为 `true`）、**`heat_verified`**（`bool`，热度核验通过）、**`cold_sku_swap_candidate`**（`bool`，冷门死品标记）、**`comment_pain_points`**（`list[str]`，评论区高频痛点反哺钩子）。
   - **`bgm`**：除 `style`、`negative_tags`、`est_cost` 等外，新增 **`cultural_fit`**（`str`，曲风文化标签）、**`batch_allocation_id`**（`str`，批次去重台账 ID）、**`intro_skip_s`**（非负 `int | float`，跳过静音/慢前奏的错峰起点，建议与 `assembly_spec` 的 `audio_mix.bgm_start_s` 一致）、**`seasonal_safe`**（`bool`，非节日档严禁混入节日 jingle）。
   - **`voiceover`**（代码实算 `char_count` / `word_count`）、**`keyframes[]`**、**`videos[]`**（可选 `state_delta`）、**`web_clips[]`**。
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
