# Changelog

All notable changes to `ai-video-production-skill` are documented in this file.

## [1.3.0] - 2026-12-11
### Added
- 扩展 [references/model-field-guide.md](skill/ai-video-production/references/model-field-guide.md) 至 **10 大模型家族**：基于官方文档新增 **Runway Gen-4 Turbo / Gen-4.5**（`POST /v1/image_to_video` 固定 `ratio` 像素比白名单、`0.5–2.0` 输入宽高比、`<=1000` 字符纯变化量 4 轨道、`promptExpansionMode` 与单首帧机械边界），并升级本地开源栈至 **Wan 2.2**（`TI2V-5B` / `MoE A14B` 显存档位）与 **LTX-2 / LTX-2.3**（原生音画联合、FL2V、`8n+1` 帧数硬约束、`32/64` 宽高倍数、4–8 句现在时段落语法）；所有未实盘压测条目统一标注 `[待3镜沙盒自测]`。
- 新增 **Iteration 3 专项对照评测**（[evals/evals.json](evals/evals.json) 扩展 Eval 4 国内多平台实拍混剪/静音主图/《广告法》/投后归因 + Eval 5 食品食欲暖光/大件尺度防微缩/英德泰多语出海/Runway 规范，新增 18 项断言，累计 5 用例 45 项断言）：实测 `with_skill` **`18/18 (100.0%)`** vs `without_skill` **`3/18 (16.7%)`**（`+83.3%`），结果归档至 [evals/runs/iteration-3/benchmark.md](evals/runs/iteration-3/benchmark.md)。

### Changed
- 根据 Iteration 3 对照复盘，在 [references/localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md) 补充泰语/阿拉伯语等复杂字形 **HarfBuzz/raqm** 渲染与词边界断行避坑，以及多语 TTS 发单前模型语种覆盖前置核验。
- 更新 [skill/ai-video-production/SKILL.md](skill/ai-video-production/SKILL.md) 模型手册导航摘要（仍严格保持 133 行）与 [AGENTS.md](AGENTS.md)。
- 强化 [tools/validate_skill.py](tools/validate_skill.py) 面向开源公开仓库的脱敏校验：改为通用密钥与本机绝对路径扫描，并支持通过 gitignored 的 `.local-blocklist.txt` 按需加载本地私有黑名单。

## [1.2.0] - 2026-12-11
### Added
- 独立立项为 `ai-video-production-skill` 仓库，分离纯净分发真源（`skill/ai-video-production/`）、回归评估区（`evals/`）与工程工具区（`tools/`、`dist/`）。
- 新增 [references/ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md)：补齐电商 4 大难点品类（服饰 VTON、食品食欲感暖光例外、美妆试色与审核红线、大件家居尺度锚定）、客单价分层、商详 1:1 & 3:4 静音主图规范、投后指标（3s 留存/完播/CTR/CVR）0 成本改片归因矩阵，以及商家实拍丑素材 + AI 混合流。
- 新增 [references/localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md)：补齐国内主流电商平台（抖音/千川、小红书 3:4、淘宝/天猫、视频号、《广告法》红线与中文折行）及多语出海防膨胀爆框本地化规范。
- 新增零第三方依赖全自动校验器 [tools/validate_skill.py](tools/validate_skill.py) 与一键发版打包脚本 [tools/build_release.py](tools/build_release.py)。
- 新增项目接棒总规 [AGENTS.md](AGENTS.md) 与 [README.md](README.md)。

### Changed
- 更新 [skill/ai-video-production/SKILL.md](skill/ai-video-production/SKILL.md) 的描述、按需加载导航表及铁律 5 光影例外说明（纳入食品食欲感受控暖光例外），仍保持精简可控行数。

## [1.1.0] - 2026-12-10
### Changed (Iteration 2 — 27/27 断言实测 100% 通过 vs 基线 3/27)
- **预执行状态卫生**：所有模板中的核验状态字段改为默认 `"PENDING_LIVE_CHECK"` / `false`，防未实测提前置真。
- **防否定句字面泄露**：明确 5 类 AI 假光毒词与变形诱导词连否定式（如 `zero morphing`）也须清零，同步清除模板自身残留。
- **扁平星型母图锚定**：明确同场景首帧固定直连主母图 `K01`（`<=1` 跳，FL2V 尾帧最多 `2` 跳），消除 3–4 跳色温漂移。
- **`provider_config` 自洽与优先级**：禁止悬空未定义后端前缀，新增 `error_classification_precedence` 确保 `safety_policy` 优先于 HTTP `400/422` `invalid_input`，未探雷接口隔离在 `video.sandbox_probe`。
- **9:16 字幕自动折行与诚实计数**：模板新增 `max_width_px: 868` 与 `auto_wrap: true`；错题飞轮明确区分首次观察（`occurrence_count: 1`）与二次固化（`>=2`）。

## [1.0.0] - 2026-12-10
### Added (Iteration 1 — 21/21 断言实测 100% 通过 vs 基线 2/21)
- 从多套真实海外电商短视频与品牌宣传实战体系提炼并完全去业务化，建立 `SKILL.md` + 8 份按需手册 + 7 份标准 JSON/Markdown 模板。
- 建立工具无关的 5 原语 API 适配规范（支持聚合网关、官方 API、MCP、本地 ComfyUI、自定义 REST 及零 API 网页手工交接模式）。
