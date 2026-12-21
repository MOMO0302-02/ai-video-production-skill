---
name: ai-video-production
description: >-
  End-to-end, provider-agnostic AI and hybrid e-commerce video production: short-form selling videos,
  video keyframes (K01..Kn), video cover/thumbnail, silent dynamic PDP videos (动态商详主图视频),
  VTON video, live+AI remix, multilingual captions/RTL, web recording, and postprod QA/revision across
  global markets (TikTok, Meta, Shopee, Lazada, Amazon, Douyin). Covers scripting, storyboarding,
  routing, prompting, budgeting, CFR, EBU R128 LUFS, and cultural localization. Do NOT use for
  standalone static e-commerce product image suites (white-background main photos, static PDP image
  galleries, image-only carousels, static posters — use a dedicated static image skill such as
  ai-image-production) or company-private ops portals, ad-code boxes, and internal warehouses.
metadata:
  version: 0.10.1-beta
  stage: beta
---

# Universal AI Video Production System (Beta)

**供应商与工具链无关**的电商视频手册（纯 AI、实拍、混剪与混合流）。

> **适用与排除边界**：仅处理视频及附属首帧/封面/动态商详主图视频；纯静态白底/静图商详/纯图文轮播/海报与私域后台/取码盒/内部仓库不适用。
> **直接干活原则**：直出分镜、Prompt 与命令；**不填 `PENDING_*`、不堆免责声明**；批量化跑 `scripts/postprod_kit.py scaffold`。

---

## 一、冷热分层导航（命中才读）

### 常用核心（4 份）
| 需求 | 参考文件 |
| :--- | :--- |
| 3 步流程、爆款模板、局部返修与 3 抽止损 | [references/workflow-and-gates.md](./references/workflow-and-gates.md) |
| 首帧 6 层公式、去 AI 假光、FL2V 机械锁与 2.0 光学 | [references/craft-realism-and-physics.md](./references/craft-realism-and-physics.md) |
| `postprod_kit.py` 探针阈值、9:16 录屏、R128 与多语字幕 | [references/qa-and-postprod.md](./references/qa-and-postprod.md) |
| 10 类能力路由、实时查池让路、预算与 480p 边界 | [references/capability-routing.md](./references/capability-routing.md) |

### 按需专查（6 份）
| 需求 | 参考文件 |
| :--- | :--- |
| 5 大原型、F1–F6、前 6 秒结构、9:16 安全区与测流 | [references/archetypes.md](./references/archetypes.md) |
| VTON/食品/美妆/大件/潮玩/POD/商详动态静音/实拍混剪 | [references/ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) |
| 全球多国排版、插头电压、季节、热梗、BGM 与禁忌 | [references/localization-cn-and-global.md](./references/localization-cn-and-global.md) |
| 11 大在役模型家族与开源栈（ComfyUI/Wan/LTX）避坑 | [references/model-field-guide.md](./references/model-field-guide.md) |
| API/MCP/ComfyUI/零 API 手工单与防双扣账本 | [references/api-adapters.md](./references/api-adapters.md) |
| `/create` `/probe` `/fix` `/digest` `/research` `/init` 与 JSON 契约 | [references/modes-and-schemas.md](./references/modes-and-schemas.md) |

**模板与工具**：[hero_refs.template.json](./assets/templates/hero_refs.template.json) · [storyboard.template.json](./assets/templates/storyboard.template.json) · [assembly_spec.template.json](./assets/templates/assembly_spec.template.json) · [provider_config.template.json](./assets/templates/provider_config.template.json) · [manual_webui_brief.template.md](./assets/templates/manual_webui_brief.template.md) · [compliance_checklist.template.md](./assets/templates/compliance_checklist.template.md) · [sandbox_probe_template.md](./assets/sandbox_probe_template.md) · [postprod_kit.py](./scripts/postprod_kit.py)

---

## 二、4 条硬底线

1. **付费审批 + 防双扣**：调付费前报基准+封顶金额获批；建单先记账，超时不盲重投。
2. **零明文密钥**：Key 只走环境变量/系统凭据，不进代码、Prompt 与日志。
3. **产前真爆款 + 真品真录屏**：先锁高热竖屏对标（禁事后补/自对标）与 7 维文化本地化；真品图 `>=600px` 禁 `unbranded` 与 AI 假读数；APP/网页用真 9:16 录屏并核 SKU/国旗/币种。
4. **探针验帧 + 音频/节拍锁**：合成前核 1:1 节拍-唯一素材；成片跑 `probe` 查反自对标、字幕对齐/遮罩、BGM 去重与文化匹配。

---

## 三、3 步直出主流程

1. **Step 1 产前门禁与分镜**：`K01` 前锁真品图、高热竖屏对标+评论痛点（无热品报 `COLD_SKU_SWAP_CANDIDATE`）与 7 维本地化（热度/节日/热梗/BGM/左右舵与度量币种/调性/三轨独立文案+商业披露），直出分镜、Prompt 与预算。
2. **Step 2 先图后片与后期**：验 `K01` → `ref[0]` 出首帧 → `2–5s` 单事件片（3 抽/2 连败止损）→ 1:1 素材审计 → 0 帧硬切 + 26mm 柔化后叠花字遮罩 + 唯一非零偏移文化 BGM 与 R128 混音。
3. **Step 3 验片与交付**：跑 `postprod_kit.py probe`，核对照卡、反自对标、溢出/国旗字形/SKU 录屏；打回即移出待发区，返修**原子同步 4 处元数据**（版本/清单/BGM 文件名/负责人与地区链接）。

> 默认单次独立验片 + 探针；仅复杂 FL2V、高客单、强 IP 露脸或跨国多语母片增开多视角盲审与全量三层 JSON 归档。
