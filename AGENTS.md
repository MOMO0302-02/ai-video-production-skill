# ai-video-production-skill 项目维护总规（AGENTS.md）

> **新对话接棒必读入口**：
> 1. 本文件 `AGENTS.md`（项目定位、唯一真源边界、维护红线与发版纪律）
> 2. [README.md](README.md) / [README_CN.md](README_CN.md)（英文主门面与中文完整说明）
> 3. [CHANGELOG.md](CHANGELOG.md)（历史版本演进与打磨背景）
> 4. [skill/ai-video-production/SKILL.md](skill/ai-video-production/SKILL.md)（Skill 总控正文）

---

## 一、项目定位与唯一真源边界

- **项目使命**：独立研发、评估与发行通用、供应商无关的电商内容一体化生产 Skill（视频 + 静图与图文轮播 + 配乐授权与混音）—— **`ai-video-production`**。
- **物理隔离原则**：
  - `skill/ai-video-production/` 是**唯一可分发真源**，只放使用者实际需要的 `SKILL.md`、`references/`、`assets/`（以及未来经批准新增的 `scripts/`）。
  - 评估题集（`evals/`）、项目自检与打包脚本（`tools/`）、发行压缩包（`dist/`）及本仓库运维文档（`README.md` / `AGENTS.md` / `CHANGELOG.md`）**严禁放进 `skill/ai-video-production/` 内部**。

---

## 二、6 条维护硬红线（改 Skill 前必读）

1. **零业务绑定、全仓脱敏与零原文回显**：
   - 公开仓全部可发布源码文件（`skill/`、`tools/`、`docs/`、`.github/`、根目录与顶层 `evals/*.json`，保留 `evals/runs/**` 历史分区契约）**严禁出现**特定公司/店铺名、私有能力 ID、私有参考文件名、本机绝对路径或明文密钥；所有凭据仅引用环境变量名。
   - `tools/validate_skill.py` 对明文密钥、本机路径、内部评审词、禁用品牌词、本地黑名单词及被拒绝的非法能力 ID/锚点路径报错均经 `mask_secret` 打码，零原文回显。
2. **保持主控 `SKILL.md` 精简 + 反文字墙（单行字节上限 + Token 预算）**：
   - 废除易诱发文字墙的机械 `<= 80` 行压缩限制，改为强制 **`SKILL.md` 与 `references/*.md` 正文/列表单行 `<= 260` 字节**（自动豁免 Frontmatter、代码块、Markdown 表格与裸 URL）并守 Token 预算上限（`SKILL.md` 硬上限 `<= 2,000` 估算 Token / `500` 行，`SKILL.md` + `references/*.md` 合计 `<= 28,000` Token，三分支按需加载）；具体垂类、模型语法、本地化规则与技术阈值一律放入 `references/` 按需加载，同时保持本仓独立安装时的完整安全底线。
3. **宁缺毋滥，拒绝凭空编造与免责废话**：
   - 新模型能力与参数必须核对官方文档或经真实 3 镜沙盒验证，每次更新模型手册同步刷新 `last_verified` 日期（超 60 天提醒复核）；不在文档与模板里堆砌法律免责话术。
4. **模板卫生**：
   - 模板保持清晰可执行，不堆砌形式化免责占位字段；
   - `provider_config.template.json` 的 `capability_bindings` 严禁包含未在 `providers` 声明的悬空前缀；
   - 所有示例 Prompt 严禁包含 5 类 AI 假光毒词与变形诱导词（**含否定式如 `zero morphing`**）。
5. **每次修改必须过自动化校验**：
   - 任何涉及 `skill/ai-video-production/` 的改动完成后，提交或打包前**必须运行**：
     ```powershell
     python -B -X utf8 tools/validate_skill.py
     python -B -X utf8 tools/test_all.py --strict
     ```
   - 必须 0 错误通过（Frontmatter 规范、全部 Markdown 相对链接可达、全部 JSON 合法、预执行卫生、Provider 引用完整性、零业务词与零密钥泄露）。
6. **统一通过发版脚本打包**：
   - 严禁手动右键压缩。统一执行：
     ```powershell
     python -X utf8 tools/build_release.py --version <X.Y.Z>
     ```
   - 同步更新 `CHANGELOG.md`，并在有结构性改动时对照 `evals/evals.json` 跑增量回归评估。

---

## 三、目录约定速查

- `skill/ai-video-production/SKILL.md`：总控入口与导航
- `skill/ai-video-production/references/`：11 份三分支去重按需手册（视频与共通 7 份 · 静图与图文 2 份 · 配乐与音频 2 份）
- `skill/ai-video-production/assets/templates/`：7 份标准 JSON 契约模板（`hero_refs`、`storyboard`、`assembly_spec`、`provider_config`、`image_suite`、`bgm_catalog`、`bgm_allocation`）
- `skill/ai-video-production/scripts/`：3 套零必装依赖确定性 CLI 工具（`postprod_kit.py` 视频后期与画幅/审片探针、`image_qa_kit.py` 静图与图文轮播 QA、`bgm_kit.py` 曲库/336h 冷却/副歌/混音质检）
- `evals/`：21 场景 135 项断言回归集 + 26 题触发与分支锚点盲测集（`trigger_suite.json`，覆盖全部 40 项公开能力白名单与三分支锚点校验）及 `runs/` 历史评估基准
- `tools/`：全仓脱敏校验器 `validate_skill.py`、统一严测入口 `test_all.py`（`test_postprod.py` / `test_image_qa.py` / `test_bgm_skill.py`）与确定性打包脚本 `build_release.py`
- `.github/workflows/release.yml`：GitHub Tag 与 Release 自动化发版工作流（支持历代版本回补）
- `dist/`：打包生成的 `.zip` 与 `.skill` 成品
