# ai-video-production-skill 维护总规（AGENTS.md）

> **入口**：[README.md](README.md) / [README_CN.md](README_CN.md) · [CHANGELOG.md](CHANGELOG.md) · [SKILL.md](skill/ai-video-production/SKILL.md)。

## 一、真源隔离与 5 条维护红线

1. **唯一可分发真源**：`skill/ai-video-production/` 只放 `SKILL.md`、`references/`、`assets/`、`scripts/`；`evals/`、`tools/`、`dist/` 与仓根文档禁入其中。
2. **全仓脱敏零回显**：可发布文件（含顶层 `evals/*.json`，保留 `evals/runs/**`）禁公司/店铺名、私有能力/文件名、本机绝对路径与明文密钥（凭据仅环境变量）；`validate_skill.py` 报错须经 `mask_secret` 打码。
3. **反文字墙与预算**：`SKILL.md` 与 `references/*.md` 正文/列表单行 `<=260` 字节（豁免 Frontmatter/代码块/表格/裸 URL）；`SKILL.md <=2,000` Token/`500` 行，全手册 `<=28,000` Token；`scripts/*.py` 保持 0 非 pragma `#` 注释。
4. **实证与模板卫生**：更新模型手册同步刷新 `last_verified`（超 60 天复核）；不堆免责废话；模板零悬空 `capability_bindings`、零假光毒词/变形诱导词（含否定式）。
5. **强制门禁与发版**（禁手动右键压缩，有结构性改动同步更新 `CHANGELOG.md` 并跑 `evals/evals.json`）：
   ```powershell
   python -B -X utf8 tools/validate_skill.py
   python -B -X utf8 tools/test_all.py --strict
   python -X utf8 tools/build_release.py --version <X.Y.Z>
   ```

## 二、目录边界

- `skill/ai-video-production/`（`SKILL.md` + `references/` + `assets/templates/` + `scripts/{postprod_kit,image_qa_kit,bgm_kit}.py`）· `evals/` · `tools/` · `.github/workflows/release.yml` · `dist/`。
