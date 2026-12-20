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
metadata:
  version: 0.10.0-beta
  stage: beta
---

# Universal AI Video Production System (Beta)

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
3. **产前真爆款 + 真品与真录屏**：先锁高热竖屏对标（禁事后补拍/自对标）与 7 维文化本地化；高清参考图（`>=600px`）禁用 `unbranded` 与 AI 刻度假读数；APP/网页演示用真 9:16 录屏并核对 SKU/国旗/币种。
4. **探针验帧 + 节拍/音频锁**：合成前核 1:1 节拍-唯一素材；成片跑 `postprod_kit.py probe` 并查反自对标、字幕对齐/遮罩、BGM 去重及文化匹配。

---

## 三、3 步直出主流程（默认轻量，复杂片按需增强）

1. **Step 1 产前硬门禁与分镜**：`K01` 前锁真品图、**高热竖屏爆款对标+评论痛点**（无热品报 `COLD_SKU_SWAP_CANDIDATE`）、**7 维本地化**（热度/节日/热梗/BGM/左右舵与度量币种/调性/三轨独立文案+商业披露），直接输出分镜、Prompt 与预算。
2. **Step 2 先图后片与确定性后期**：先验 `K01` → `ref[0]` 出齐首帧 → `2–5s` 单物理事件片（3 抽/2 连败止损）→ **1:1 节拍-唯一素材审计** → 0 帧硬切 + 26mm 柔化后叠节拍锚定花字与遮罩 + 唯一/非零偏移/文化匹配 BGM 与 R128 混音。
3. **Step 3 验片、同步与交付**：跑 `postprod_kit.py probe <成片>`，核对照卡、**反自对标独立性**、溢出/国旗字形/SKU 录屏；打回即移出待发区，返修**原子同步 4 处元数据**（版本/清单/BGM 文件名/负责人与地区链接）。

> 默认采用单次独立验片 + 探针，**仅复杂机械 FL2V、高客单、强 IP 露脸或跨国多语母片**时增开多视角盲审与全量三层 JSON 归档。
