---
name: ai-video-production
description: >-
  End-to-end, provider-agnostic AI and hybrid e-commerce video production: short-form selling videos
  (including the video branch of hybrid video+carousel suites), video keyframes (K01..Kn), video
  cover/thumbnail, silent dynamic PDP videos (动态商详主图视频), VTON video, live+AI remix,
  multilingual captions/RTL, video screen recording, and postprod QA/revision across global markets
  (TikTok, IG/FB Reels, YT Shorts, Shopee, Lazada, Amazon, Douyin). Covers scripting, storyboarding,
  routing, prompting, budgeting, CFR, EBU R128 LUFS, and cultural localization. Do NOT use for
  standalone static e-commerce product image suites (white-background main photos, static PDP image
  galleries, image-only carousels, static posters — use ai-image-production) or company-private ops
  portals, ad-code boxes, and internal warehouses.
metadata:
  version: 0.10.5-beta
  stage: beta
---

# Universal AI Video Production System (Beta)

**供应商与工具链无关**的电商视频手册（纯 AI、实拍、混剪与混合流）。

> **适用边界与冲突裁决**：`用户本轮要求 > 项目规约 > 私域运维技能 > 本通用默认`。仅处理视频及附属首帧/封面/动态商详 MP4；静图转 `ai-image-production`（双发共享 `hero_refs` 各自验审），BGM 选曲/版权/防撞/混音 QA 转 `ai-bgm-production`。
> **直接干活**：直出分镜、Prompt 与命令；不填 `PENDING_*`、不堆免责；批量跑 `scripts/postprod_kit.py scaffold`。

---

## 一、冷热分层导航（命中才读）

### 常用核心（4 份）
| 需求 | 参考文件 |
| :--- | :--- |
| 3 步流程、爆款模板、局部返修与 3 抽止损 | [references/workflow-and-gates.md](./references/workflow-and-gates.md) |
| 首帧 6 层公式、去 AI 假光、FL2V 机械锁与 2.0 光学 | [references/craft-realism-and-physics.md](./references/craft-realism-and-physics.md) |
| `postprod_kit.py` 探针阈值、9:16 录屏、R128 与多语字幕 | [references/qa-and-postprod.md](./references/qa-and-postprod.md) |
| 能力路由、分辨率档位、单模型锁、实时查池与计费防雷 | [references/capability-routing.md](./references/capability-routing.md) |

### 按需专查（6 份）
| 需求 | 参考文件 |
| :--- | :--- |
| 5 大原型、F1–F6、前 6 秒结构、9:16 安全区与测流 | [references/archetypes.md](./references/archetypes.md) |
| VTON/食品/美妆/大件/潮玩/POD/商详动态静音/实拍混剪 | [references/ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) |
| 全球多国排版、插头电压、季节、热梗与禁忌 | [references/localization-cn-and-global.md](./references/localization-cn-and-global.md) |
| 现役主流模型家族与开源栈（ComfyUI/Wan/LTX）避坑 | [references/model-field-guide.md](./references/model-field-guide.md) |
| API/MCP/ComfyUI/零 API 手工单与防双扣账本 | [references/api-adapters.md](./references/api-adapters.md) |
| `/create` `/probe` `/fix` `/digest` `/research` `/init` 与 JSON 契约 | [references/modes-and-schemas.md](./references/modes-and-schemas.md) |

**模板与工具**：[hero_refs.template.json](./assets/templates/hero_refs.template.json) · [storyboard.template.json](./assets/templates/storyboard.template.json) · [assembly_spec.template.json](./assets/templates/assembly_spec.template.json) · [provider_config.template.json](./assets/templates/provider_config.template.json) · [manual_webui_brief.template.md](./assets/templates/manual_webui_brief.template.md) · [compliance_checklist.template.md](./assets/templates/compliance_checklist.template.md) · [sandbox_probe_template.md](./assets/sandbox_probe_template.md) · [postprod_kit.py](./scripts/postprod_kit.py)

---

## 二、5 条硬底线

1. **付费审批 + 防双扣**：付费前报基准+封顶获批；建单先记账，结果未知不盲重投。
2. **零明文密钥**：Key 只走环境变量/系统凭据，不进代码、Prompt 与日志。
3. **双档上限 + 单片单模型**：默认 `720p`（MiniMax H3 `768P`），无密字/小标/细密纹理且型号支持时可用 `480p/540p` + 终剪后单次超分 `1080P`（密字留原生档）；未批禁直出 `1080p/1440p/2K/4K`。单片 AI 视频锁单一模型（留非 AI 层；仅单镜安全拦截或连败无法拆镜时在累计 3 抽上限内获批回退）；旗舰 IP/复杂物理/高帧率禁塞低配池。
4. **真品真录屏 + 漏标 `2×` 验字**：先锁同平台高热竖屏对标与 7 维本地化；真品图 `>=600px` 禁 `unbranded`/假读数，漏标实物亦 `2×` 验字并清零仿标；APP/网页真 9:16 录屏核 SKU/国旗/币种。
5. **探针验帧 + 反假动态 + 先剪后配**：合成前核 1:1 唯一素材与第 0 帧，禁静默 Ken Burns；V2A 与超分终剪后单次执行；跑 `scripts/postprod_kit.py probe` 复核反自对标、遮罩与 BGM 去重。

---

## 三、3 步直出主流程

1. **Step 1 定基与分镜**：先判视频/纯图文/双发，`K01` 前锁真品图、同平台高热对标与痛点（双冷停拍换品）、7 维本地化（拦无源卖点、扣尾卡算 WPM）、单模型与档位预算。
2. **Step 2 先图后片与后期**：验 `K01` → `ref[0]` 出首帧 → 按模型最低时长生成并裁为单事件片（核第 0 帧、单镜 `<=3` 抽/同位 2 连败止损）→ 1:1 审计 → 0 帧硬切 + 26mm 柔化叠花字遮罩 + 终剪后按需 V2A/超分；有声片配冷却合规 BGM 与 R128（静音跳过）。
3. **Step 3 验片与交付**：跑 `scripts/postprod_kit.py probe`，人工核对照卡、反自对标、溢出/字形/录屏；打回即移出待发区，返修原子同步版本、清单词数、BGM 文件名（静音标无）与负责人/地区链接。

> 轻量验片默认单次独立复核；升级多视角盲审与全量三层 JSON 的条件见 [workflow-and-gates.md](./references/workflow-and-gates.md)。
