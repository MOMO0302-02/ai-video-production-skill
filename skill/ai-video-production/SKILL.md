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

一套**供应商与工具链无关**的电商视频生产手册，覆盖纯 AI、真人实拍、混剪与混合流。

> **直接干活原则**：直接产出可用分镜、Prompt 与执行命令；**不为防背锅加步骤、不堆免责声明、不填 `PENDING_*` 占位标签**。未在线核实的信息半句交代即可；需要批量自动化时跑 `scripts/postprod_kit.py scaffold` 生成 JSON 骨架，无需每次手敲两百行模板。

---

## 一、冷热分层导航（命中才读，单次仅载所需）

### 常用核心（4 份）
| 需求 | 参考文件 |
| :--- | :--- |
| 3 步出片流程、爆款模板挑选、局部返修与 3 抽止损 | [references/workflow-and-gates.md](./references/workflow-and-gates.md) |
| 首帧 6 层公式、去 AI 假光、FL2V 机械锁句与 A 档 2.0 光学 | [references/craft-realism-and-physics.md](./references/craft-realism-and-physics.md) |
| `postprod_kit.py` 探针阈值、9:16 录屏、R128 混音与多语字幕 | [references/qa-and-postprod.md](./references/qa-and-postprod.md) |
| 10 类能力抽象路由、实时查池让路、预算与 480p 边界 | [references/capability-routing.md](./references/capability-routing.md) |

### 按需专查（6 份，命中场景再读）
| 需求 | 参考文件 |
| :--- | :--- |
| 5 大题材原型、F1–F6 矩阵、前 6 秒结构、9:16 安全区与测流 | [references/archetypes.md](./references/archetypes.md) |
| 服饰 VTON / 食品 / 美妆 / 大件 / 潮玩 / POD / 商详静音 / 实拍混剪 | [references/ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) |
| 国内与欧美/东南亚/日韩/中东/拉美排版、插头电压、季节与禁忌 | [references/localization-cn-and-global.md](./references/localization-cn-and-global.md) |
| 11 大在役图像/视频模型家族与本地开源栈（ComfyUI/Wan/LTX）避坑 | [references/model-field-guide.md](./references/model-field-guide.md) |
| API / MCP / ComfyUI / 零 API 手工网页版交接与防双扣账本 | [references/api-adapters.md](./references/api-adapters.md) |
| `/create` `/probe` `/fix` `/digest` `/research` `/init` 输出格式与 JSON 脚手架 | [references/modes-and-schemas.md](./references/modes-and-schemas.md) |

**模板与工具**：[hero_refs.template.json](./assets/templates/hero_refs.template.json) · [storyboard.template.json](./assets/templates/storyboard.template.json) · [assembly_spec.template.json](./assets/templates/assembly_spec.template.json) · [provider_config.template.json](./assets/templates/provider_config.template.json) · [manual_webui_brief.template.md](./assets/templates/manual_webui_brief.template.md) · [compliance_checklist.template.md](./assets/templates/compliance_checklist.template.md) · [sandbox_probe_template.md](./assets/sandbox_probe_template.md) · [postprod_kit.py](./scripts/postprod_kit.py)

---

## 二、4 条真正重要的硬底线

1. **付费前报预算 + 防双扣**：调付费生成前报基准+封顶金额获批；建单先记账，超时不盲重投。
2. **绝不写明文密钥**：Key 只走环境变量或系统凭据，不进代码、Prompt 与日志。
3. **真品保真 + 真网页录屏**：高清无水印参考图（`>=600px`），全 Prompt 不写 `unbranded`；网站/APP 演示用真浏览器 9:16 录屏，花字留给后期代码叠加。
4. **出片跑探针并亲眼看帧**：成片跑 1 次 `postprod_kit.py probe`，亲眼看关键帧/对照卡过关再交付。

---

## 三、3 步直出主流程（默认轻量，复杂片按需增强）

1. **Step 1 定基与分镜**：定好目标市场、真品参考图、爆款动作骨架（产品片找同款/同类实拍爆款）与可用工具，直接输出可执行分镜、Prompt 与预算。
2. **Step 2 先图后片与本地后期**：先出并看验主首帧 `K01` → 用 `K01` 作 `ref[0]` 锚定出齐首帧 → 生成 `2–5s` 单物理事件视频（单镜最多 3 抽，同位连翻 2 次换路）→ 本地 0 帧硬切 + 先 26mm 柔化再叠锐利花字 + EBU R128 混音。
3. **Step 3 验片与交付**：跑 `postprod_kit.py probe <成片>` 并核验关键帧与参考图对照卡；有瑕优先 0 成本裁窗或单镜替换，洁净输出成片、对照卡与发帖清单（打回旧版本立刻移出待发区）。

> 默认采用单次独立验片 + 探针，**仅复杂机械 FL2V、高客单、强 IP 露脸或跨国多语母片**时增开多视角盲审与全量三层 JSON 归档。
