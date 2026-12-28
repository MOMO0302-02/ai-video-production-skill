# 能力抽象路由、实时查池调度与预算控制

> 冲突裁决：`用户本轮要求 > 项目规约 > 私域运维技能 > 本通用默认`。
> 本文模型名**仅作示例**，禁止凭记忆选旧模；开工前必实时查当日在架目录、报价、24h 成功率与 Schema（落 `live_model_probe.json`，`<=24h` 有效）。

## 一、10 类生产能力 + `video.sandbox_probe`

| 能力 ID | 适用边界与典型家族（参数细节见 [model-field-guide.md](./model-field-guide.md)） |
| :--- | :--- |
| `image.realism_reflock` | 素人真实感首帧、多图锁品：Nano Banana 3（汰 2.1）、Seedream 4.5、FLUX Kontext |
| `image.dense_text` | **无真人脸**密字包装/POD：GPT Image 2.6（NB3 `2×` 验字不稳升用，禁传真人脸）、Ideogram 4.6、Seedream 4.5/5.5、NB3 |
| `image.brand_commercial` | 精确 HEX/几何换景/商业微距：FLUX 3 Klein、FLUX.2/Kontext、Midjourney v7、Seedream 5.5、ComfyUI |
| `video.i2v_workhorse` | 常规手持/微动/桌面跑量：MiniMax H3（显式 `768P`）、Grok 1.5、Omni 1.2 Flash、Muse 2.0（仅 `720p`）、Kling 4.0 Flash-Keyframe（`720p` 无尾帧）、PixVerse V7、Wan 2.2 |
| `video.fl2v_physics` | 铰链/拉链/翻盖/旋钮/插拔双帧锁：Kling 4.0 Keyframe、Kling 4.5 Preview（仅 `480p/1080p`）、HappyWan Prime（`2–45s`）、MiniMax H3（`4–15s`）、Grok 1.5、Seedance 2 Mini/2.5 Flash/2.6 Flash、Veo 3.1 Lite FL2V（`4/6/8s`）、LTX-2 |
| `video.r2v_multiref` | 单一固定机位无快切多主体锁：HappyWan Prime（50 图）、PixVerse V7 R2V（30 图）、Vidu Q4 R2V（15 图）、Kling 4.0 Flash-Reference/R2V（10 图）、Omni 1.2 Flash（6 图）、Seedance 2.5/2.6、MiniMax H3 R2V（`<=5` 图免附加费） |
| `video.native_audio_cinema` | 流体高帧/原生音/复杂节拍：LTX 2.5 Pro/Fast（48/50fps，最低 `6s`）、Kling 4.0/4.5、Veo 3.1 Lite、Omni 1.2 Flash（`Seed Audio 1.5` 属终剪后 V2A；`OmniHuman 2.0` 属独立数字人亦受单模型约束） |
| `audio.tts` / `audio.bgm_sfx` | 商业/带货口播**严禁免费机械 TTS**，优先旗舰拟真神经配音（**ElevenLabs V4 / V4 Turbo / V3 Dialogue**、Gemini TTS、OpenAI TTS，付费前报批）；无版权纯音乐与 Foley（BGM 全流程交 **`ai-bgm-production`**） |
| `post.local_code` / `video.sandbox_probe` | 本地剪辑/光学/混音（`postprod_kit.py`）；新模型 3 镜隔离压测槽（`sandbox_probe_only: true`） |

## 二、产前 A/B/C 硬定级、实时比选、单模型锁与止损

0. **产前 A/B/C 三档硬分流（`K01` 前一锤定音，严禁“先用低模试一试”）**：
   - **决策公式**：按 **期望过审总成本（`单次成本 ÷ 一次通过率 + 审片与时间损耗`）** 选型，杜绝假省钱真浪费。
   - **A 档（仅允许旗舰高能力引擎，禁下探低模/免费池）**：精密卡扣、磁吸支架、铰链旋转、密字刺绣、多扣服装、明显手部交互或刚性几何锁形商品。
   - **B 档（允许低成本/免费视频引擎）**：仅限无密字、无精密卡扣、无复杂手部交互的大景慢推拉、氛围微动、简单服装摆拍。
   - **C 档（产前直定实拍图文/真人实拍或真机录屏，`0` AI 视频试错）**：预算不支持 A 档，或属强手工精密物理交互（单手掰卡扣穿线、拉链穿脱示范、多步拆装、透明强折射、微距刻字）；
     无真人实拍素材时严禁花付费额度拿纯 AI 推镜硬凑动作演示。
   - **机械拦截**：高难 `complexity_flags`（`precision_latch`/`magnetic_mount`/`dense_text_embroidery`/`multi_button`/`complex_hand_interaction`）配低模一律报 `UNDERPOWERED_MODEL_FOR_TASK`。
1. **开工前实时目录快照与 Top 3 性价比比选（无快照禁开工）**：
   - 动工前实时拉取接入平台的当日在架目录、分档报价、24h 成功率与 Schema，落盘 `live_model_probe.json`（有效期 `<=24h`）。
   - 同能力档位横向比选当日 Top 3 候选：① 代际新旧 ② 分辨率/音频实价 ③ 24h 成功率 ④ 期望过审总成本，先写简短依据再开工；缺/超 `24h`/不在目录报 `STALE_OR_MISSING_LIVE_MODEL_PROBE`。
2. **画质优先 + 双档分辨率上限**：
   - 默认原生 **`720p`**（MiniMax H3 **`768P`**）；无密字/小标/美妆试色/细纹且型号支持时走 `480p/540p` + 终剪单次 `video/upscale` 大写 `1080P`；未批严禁直出 `1080p/1440p/2K/4K`。
   - 旗舰 IP、复杂机械/步态或高帧率禁塞低配免费池，禁静默退化 Ken Burns；同价新一代经验证即用新弃旧。
3. **单片单模型硬锁、第 2 轮整片升级与 3 抽/2 连败止损**：
   - 最终交付成片内部禁混模（所有 AI 镜 `model_count == 1`，非 AI 录屏/实拍可为 `0`）；单镜累计 `<=3` 抽、同位连败 `2` 次停抽改路（换模不重置抽数）。
   - **片内不混模 vs 失败整片升级**：首轮遇物理穿模、多指、密字糊或冻结时，**禁同模盲抽第 2 轮**；
     须在获批预算内整片升级全部 AI 镜至更强档位（如 `i2v_workhorse` → `fl2v_physics`/旗舰引擎）或转实拍图文。
   - 仅单镜安全拦截无法拆镜时，在预算与 3 抽上限内按例外审批回退；若会破坏终片单模型则统一整片换模或止损。
   - 重试前必过 Error-to-Fix 归因（见 [workflow-and-gates.md](./workflow-and-gates.md) §三.2），严禁完全相同 `(model, prompt, first_frame)` 重复提交。
4. **动态让路、预算与下架顺延**：
   - 共享池排队 `>=6` 时急单报批切同宗付费通道（禁混模），非急单呈报「切付费 vs 等免费」；片级按 `总实耗 ÷ 验收通过秒数` 复盘。
   - 免费池过准入 1 行报备直跑；一切付费调用先报基准+封顶获批，并发守 `settled + reserved_inflight + next_job_max_est <= cap_limit`。
   - 首选引擎下架或不可用时在同能力 ID 下顺延切下一在架引擎（禁硬撞停服端点），仍守单模型与双档分辨率并重算预算再提交。

## 三、热回退链与 10 大隐藏计费防雷

- **回退链**：高敏题材预填 `fallback_models` 与 `fallback_prompt`（切 Veo 换无否定词版；服从单模型例外与 3 抽上限），错误分级见 [api-adapters.md](./api-adapters.md)。
- **10 类计费与参数陷阱（下单前实查 Schema）**：
  1. 无原生音显式关音频开关（注意 `generate_audio` / `generate_audio_switch` / `audio` 异名）；
  2. R2V/编辑传参考视频常双边或 `2×` 计费，纯锁外观只传图；
  3. 超基础张数参考图逐张加价，不塞无关图；
  4. 接受 `duration` 时传合法整数禁 `-1`（防默认 10s/30s；`edit` 禁传时省略）；
  5. 服务端常默认 `1080P`/`2K` 且参数名/大小写各异（`quality`/`ratio`/`720P`/`768P`/`1080P`），严禁暗留高清；
  6. 按每镜需求与模型最低秒数/离散档（`4/6/8s`）最坏实耗逐镜算预算，禁均值漏算；
  7. **V2A 与 `video/upscale` 仅终剪锁帧后单次执行**，不给废片付费；
  8. **神经 TTS 计费核验**：商业口播禁免费机械 TTS；拆句前核实定价门槛（如 ElevenLabs V4 按实际字符计费无 1,000 字下限，旧代/部分网关有起算门槛）；
  9. 核查水印开关（支持时 `enable_watermark=false`）及 `Flash`/`I2V` 无尾帧端点防误建 FL2V；
  10. 聚合目录或含模态错标与停服残留（如 Veo 仅留 Lite），先查 Schema 按需跑获批 1-Shot 核账。
