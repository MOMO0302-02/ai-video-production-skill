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
  version: 0.10.6-beta
  stage: beta
---

# Universal AI Video Production System (Beta)

> **适用边界与冲突裁决**：`用户本轮要求 > 项目规约 > 私域运维技能 > 本通用默认`。仅处理视频及附属首帧/封面/动态商详 MP4；静图转 `ai-image-production`（双发共享 `hero_refs` 各自验审），BGM 选曲/版权/防撞/混音 QA 转 `ai-bgm-production`。直接干活，不填占位符；批量骨架跑 `scripts/postprod_kit.py scaffold`。

## 一、冷热分层导航（命中才读）

### 常用核心（4 份）
| 需求 | 参考文件 |
| :--- | :--- |
| 3 步流程、爆款模板、局部返修与 3 抽止损 | [references/workflow-and-gates.md](./references/workflow-and-gates.md) |
| 首帧 6 层公式、去 AI 假光、FL2V 机械锁与 2.0 光学 | [references/craft-realism-and-physics.md](./references/craft-realism-and-physics.md) |
| `postprod_kit.py` 探针复核、9:16 录屏、R128 与多语字幕 | [references/qa-and-postprod.md](./references/qa-and-postprod.md) |
| 能力路由、分辨率档位、单模型锁、实时查池与计费防雷 | [references/capability-routing.md](./references/capability-routing.md) |

### 按需专查（6 份）
| 需求 | 参考文件 |
| :--- | :--- |
| 5 大原型、F1–F6、前 6 秒结构与测流 | [references/archetypes.md](./references/archetypes.md) |
| VTON/食品/美妆/大件/潮玩/POD/商详动态静音/实拍混剪 | [references/ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) |
| 全球多国排版、插头电压、季节、热梗与禁忌 | [references/localization-cn-and-global.md](./references/localization-cn-and-global.md) |
| 现役主流模型家族与开源栈避坑 | [references/model-field-guide.md](./references/model-field-guide.md) |
| API/MCP/ComfyUI/零 API 手工单与防双扣账本 | [references/api-adapters.md](./references/api-adapters.md) |
| `/create` `/probe` `/fix` `/digest` `/research` `/init` 与契约 | [references/modes-and-schemas.md](./references/modes-and-schemas.md) |

**模板与工具**：[hero_refs.template.json](./assets/templates/hero_refs.template.json) · [storyboard.template.json](./assets/templates/storyboard.template.json) · [assembly_spec.template.json](./assets/templates/assembly_spec.template.json) · [provider_config.template.json](./assets/templates/provider_config.template.json) · [manual_webui_brief.template.md](./assets/templates/manual_webui_brief.template.md) · [compliance_checklist.template.md](./assets/templates/compliance_checklist.template.md) · [sandbox_probe_template.md](./assets/sandbox_probe_template.md) · [postprod_kit.py](./scripts/postprod_kit.py)

## 二、核心判断底线

1. **付费审批 + 防双扣 + 零明文密钥**：付费前报基准+封顶获批，提交未知不盲重投，凭据仅走环境变量。
2. **双档分辨率 + 单片单模型**：默认 `720p`（MiniMax H3 `768P`），无密字/小标/细纹且型号支持时走 `480p/540p` + 终剪后单次 `1080P` 超分（密字留原生档）；未批禁直出 `1080p+`。单片 AI 视频锁单一模型，旗舰 IP/复杂物理/高帧率禁塞低配池。
3. **真品保真 + 对标找高热 + 反假动态 + 先剪后配**：`K01` 前完成形式先判、**账号风格对标与同平台社交媒体高热爆款检索**（TT/IG/FB/YT 优先，硬底线 `>=10k` 播放、目标 `>=50k`/`>=1k` 赞，登录墙暂停请人工扫码，提炼评论痛点并归一化防自对标）与 7 维本地化；商品须真实在售且有可核实电商源链接，漏标实物亦 `2×` 验字并清零仿标；APP/网页真 9:16 录屏核 SKU/国旗/币种；禁静默 Ken Burns；V2A 与超分终剪后单次执行。
