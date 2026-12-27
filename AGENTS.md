# ai-video-production-skill 项目维护总规（AGENTS.md）

> **新对话接棒必读入口**：
> 1. 本文件 `AGENTS.md`（项目定位、唯一真源边界、维护红线与发版纪律）
> 2. [README.md](README.md) / [README_CN.md](README_CN.md)（英文主门面与中文完整说明）
> 3. [CHANGELOG.md](CHANGELOG.md)（历史版本演进与打磨背景）
> 4. [skill/ai-video-production/SKILL.md](skill/ai-video-production/SKILL.md)（Skill 总控正文）

---

## 一、项目定位与唯一真源边界

- **项目使命**：独立研发、评估与发行通用、供应商无关的电商 AI 视频生产 Skill —— **`ai-video-production`**。
- **物理隔离原则**：
  - `skill/ai-video-production/` 是**唯一可分发真源**，只放使用者实际需要的 `SKILL.md`、`references/`、`assets/`（以及未来经批准新增的 `scripts/`）。
  - 评估题集（`evals/`）、项目自检与打包脚本（`tools/`）、发行压缩包（`dist/`）及本仓库运维文档（`README.md` / `AGENTS.md` / `CHANGELOG.md`）**严禁放进 `skill/ai-video-production/` 内部**。

---

## 二、6 条维护硬红线（改 Skill 前必读）

1. **零业务绑定、全仓脱敏与零原文回显**：
   - 公开仓全部可发布源码文件（`skill/`、`tools/`、`docs/`、`.github/`、根目录与顶层 `evals/*.json`，保留 `evals/runs/**` 历史分区契约）**严禁出现**特定公司/店铺名、私有能力 ID、私有参考文件名、本机绝对路径或明文密钥；所有凭据仅引用环境变量名。
   - `tools/validate_skill.py` 对明文密钥、本机路径、内部评审词、禁用品牌词、本地黑名单词及被拒绝的非法能力 ID/锚点路径报错均经 `mask_secret` 打码，零原文回显。
2. **保持主控 `SKILL.md` 精简 + 反文字墙（单行字节上限 + Token 预算）**：
   - 废除易诱发文字墙的机械 `<= 80` 行压缩限制，改为强制 **`SKILL.md` 与 `references/*.md` 正文/列表单行 `<= 260` 字节**（自动豁免 Frontmatter、代码块、Markdown 表格与裸 URL）并守 Token 预算上限（`SKILL.md` 硬上限 `<= 2,000` 估算 Token / `500` 行，`SKILL.md` + `references/*.md` 合计 `<= 18,000` Token）；具体垂类、模型语法、本地化规则与技术阈值一律放入 `references/` 按需加载，同时保持本仓独立安装时的完整安全底线。
3. **宁缺毋滥，拒绝凭空编造与免责废话**：
   - 新模型能力与参数必须核对官方文档或经真实 3 镜沙盒验证，每次更新模型手册同步刷新 `last_verified` 日期（超 60 天提醒复核）；不在文档与模板里堆砌法律免责话术。
4. **模板卫生**：
   - 模板保持清晰可执行，不堆砌形式化免责占位字段；
   - `provider_config.template.json` 的 `capability_bindings` 严禁包含未在 `providers` 声明的悬空前缀；
   - 所有示例 Prompt 严禁包含 5 类 AI 假光毒词与变形诱导词（**含否定式如 `zero morphing`**）。
5. **每次修改必须过自动化校验**：
   - 任何涉及 `skill/ai-video-production/` 的改动完成后，提交或打包前**必须运行**：
     ```powershell
     python -X utf8 tools/validate_skill.py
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
- `skill/ai-video-production/references/`：10 份按需手册（工作流、四级能力路由与探新汰旧、API 适配、真实感与物理、题材矩阵、电商 6 大垂类与全形态制作、全球全市场本地化、12 大模型与开源栈避坑、6 模式与 JSON 规范、QA 与录屏母带）
- `skill/ai-video-production/assets/`：标准模板（三层 JSON 契约、自定义 API 配置、合规表、零 API 手工单、3 镜探雷日志）
- `skill/ai-video-production/scripts/`：零必装依赖的 `postprod_kit.py`（`env | plan | probe | review-sheet | scaffold` 确定性后期探针、逐帧审查图、规划与脚手架，内置 `probe_framing_padding()` 黑边与硬/羽化模糊垫边探针）
- `evals/`：8 场景 70 项加严断言回归集 + 16 题触发与边界盲测集（`trigger_suite.json`，严守 40 项跨仓公开能力白名单与真实题意/必答行为/参考锚点一一对应，prompt 规范化摘要保留小数点防撞码）及 `runs/` 历史评估基准
- `tools/`：零依赖校验器 `validate_skill.py`、零二进制自合成媒体测试 `test_postprod.py` 与发版脚本 `build_release.py`
- `.github/workflows/release.yml`：GitHub Tag 与 Release 自动化发版工作流（支持历代版本回补）
- `dist/`：打包生成的 `.zip` 与 `.skill` 成品
