---
name: ai-video-production
description: >-
  End-to-end, provider-agnostic AI and hybrid e-commerce video production: short-form selling videos
  (including the video branch of hybrid video+carousel suites), video keyframes (K01..Kn), video
  cover/thumbnail, silent dynamic PDP videos (动态商详主图视频), VTON video, live+AI remix,
  multilingual captions/RTL, video screen recording, and postprod QA/revision across global markets
  (TikTok, IG/FB Reels, YT Shorts, Shopee, Lazada, Amazon, Douyin). Covers scripting, storyboarding,
  routing, prompting, budgeting, CFR, framing/padding QA, EBU R128 LUFS, and cultural localization.
  Do NOT use for standalone static e-commerce product image suites (white-background main photos,
  static PDP image galleries, image-only carousels, static posters — use ai-image-production),
  standalone BGM sourcing/licensing/cooldown/music remixing (use ai-bgm-production), or
  internal team admin portals, custom publishing pipelines, and proprietary ops workflows.
metadata:
  version: 0.10.11-beta
  stage: beta
---

# Universal AI Video Production System (Beta)

> **冲突裁决**：`用户本轮要求 > 项目规约 > 私域运维技能 > 本通用默认`。
> 仅管视频及附属首帧/封面/动态商详 MP4；静图转 `ai-image-production`（双发共享 `hero_refs` 各自验审）。
> BGM 选曲/版权/冷却/混音 QA 转 `ai-bgm-production`；批量骨架跑 `scripts/postprod_kit.py scaffold`。

## 一、冷热分层导航（命中才读）

### 常用核心（4 份）
| 需求 | 参考文件 |
| :--- | :--- |
| 3 步流程、爆款模板、差异快审与 3 抽止损 | [references/workflow-and-gates.md](./references/workflow-and-gates.md) |
| 首帧 6 层公式、去 AI 假光、FL2V 机械锁与 2.0 光学 | [references/craft-realism-and-physics.md](./references/craft-realism-and-physics.md) |
| `postprod_kit.py` 探针（含画幅垫边）、9:16/16:9 录屏、R128 与多语字幕 | [references/qa-and-postprod.md](./references/qa-and-postprod.md) |
| 能力路由、分辨率档位、单模型锁、实时查池与计费防雷 | [references/capability-routing.md](./references/capability-routing.md) |

### 按需专查（6 份）
| 需求 | 参考文件 |
| :--- | :--- |
| 5 大原型、4 平台受众×长短视频×9:16/16:9 适配、F1–F6 与测流 | [references/archetypes.md](./references/archetypes.md) |
| VTON/食品/美妆/大件/潮玩/POD/商详动态静音/实拍混剪 | [references/ecom-verticals-and-conversion.md](./references/ecom-verticals-and-conversion.md) |
| 全球多国排版、插头电压、季节、热梗与禁忌 | [references/localization-cn-and-global.md](./references/localization-cn-and-global.md) |
| 现役主流模型家族与开源栈避坑 | [references/model-field-guide.md](./references/model-field-guide.md) |
| API/MCP/ComfyUI/零 API 手工单与防双扣账本 | [references/api-adapters.md](./references/api-adapters.md) |
| `/create` `/probe` `/fix` `/digest` `/research` `/init` 与契约 | [references/modes-and-schemas.md](./references/modes-and-schemas.md) |

### 模板与工具
- 契约：[hero_refs](./assets/templates/hero_refs.template.json) · [storyboard](./assets/templates/storyboard.template.json)
- 封装与通道：[assembly_spec](./assets/templates/assembly_spec.template.json) · [provider_config](./assets/templates/provider_config.template.json)
- 清单：[manual_webui_brief](./assets/templates/manual_webui_brief.template.md) · [compliance_checklist](./assets/templates/compliance_checklist.template.md)
- 探针与沙盒：[sandbox_probe](./assets/sandbox_probe_template.md) · [postprod_kit.py](./scripts/postprod_kit.py)（含 `probe_framing_padding()` 画幅探针）

## 二、独立安全底线（单仓自足，绝不可降级）

1. **付费审批 + 防双扣 + 零明文密钥**：
   - 付费生图/视频/口播/超分/V2A 前必报基准+封顶预算获批。
   - 走幂等账本，提交未知锁 `submission_unknown` 禁盲重投；凭据仅走环境变量，零落盘。
2. **双档分辨率 + 单片单模型 + 禁机械 TTS**：
   - 默认原生 `720p`（MiniMax H3 `768P`），无密字/小标/细纹时可用 `480p/540p` + 终剪单次 `1080P` 超分；未批禁直出 `1080p+`。
   - 最终单条 AI 视频锁单一模型（`model_count == 1`，纯录屏/实拍可为 `0`）；首轮遇物理/冻结/密字硬伤禁同模盲抽，须整片升级更强模型。
   - 开工前按 **A/B/C 产前能力定级**（高难特征禁塞低配池，按期望过审总成本选型）并实拉当日目录/报价/24h 成功率快照（`<=24h`）做 Top 3 比选；禁完全相同输入重试。
   - 商业带货口播严禁免费机械 TTS（如 `edge-tts`/`pyttsx3`/`gtts`），须获批用拟真神经配音。
3. **真品保真 + 对标高热 + 广告音频硬闸**：
   - 商品须真实在售且具可核实货源/电商原始链接（禁虚构）；漏标实物亦须 `2×` 验字，禁洗白牌并清零第三方仿标。
   - `K01` 前完成形式先判、账号对标、同平台社媒高热爆款（硬底线 `>=10k`，登录墙人工扫码）、7 维本地化及 I2V 前首帧 6 项洁净门禁。
   - 独立使用时仍守音频商用红线：`spark_ads`/`paid_ads` 仅用商用授权音频（硬拦热曲/未知授权）；自然流留 `clean_mix.wav` 并记录 `clean_mix_path`。
4. **反假动态 + 平台原生画幅 + 先剪后配**：
   - 禁静默 Ken Burns 降级；APP/网页按目标画幅用真 9:16 移动或 16:9 桌面录屏核 SKU/国旗/币种；禁打不可搜索内部 SKU 编码（用 `link in bio`）。
   - 按平台受众与形态选原生画幅（9:16/4:5/16:9），禁黑边/模糊垫边硬转；经 `probe_framing_padding()` 验核，`INCOMPLETE` 一律阻断。
   - 视觉验收按环境能力走 L1/L2/L3 优雅降级（`Builder`/`Independent Critic A`/`Optional Cross-Model Critic B`）；无视觉能力禁假装过审，标 `HUMAN_REVIEW_REQUIRED`。
   - V2A 与超分仅终剪锁帧后单次执行；录屏走 `screen_rec` 档位；含价格/SKU/文案/BGM/时间轴改动的 `$0` 返修必重跑专项核验。
