# 11 能力路由、A/B/C 定级、计费与 API 账本

> 开工前实拉当日目录/报价/24h 成功率与 Schema（落 `live_model_probe.json`，`<=24h`）；
语法见 [model-field-guide.md](./model-field-guide.md)，模板见 [provider_config.template.json](../assets/templates/provider_config.template.json)。

## 一、11 能力 ID 路由

| 能力 ID | 典型家族与边界 |
| :--- | :--- |
| `image.realism_reflock` | 素人首帧/锁品：Nano Banana 3（汰 2.1）、Seedream 4.5、FLUX.1 Kontext |
| `image.dense_text` | **无真人脸**密字包装/信息图/POD：GPT Image 1.5/2.6（禁人脸）、Ideogram 4.6、Seedream 4.5/5.5、Kling Long-Image |
| `image.brand_commercial` | HEX/分层锁/换景/微距：ComfyUI、FLUX 3 Klein/Fill、Kontext、MJ v7、Qwen Edit、Recraft |
| `video.i2v_workhorse` | 常规微动：MiniMax H3(`768P`)、Omni 1.2 Flash、Muse 2.0(`720p`)、Kling 4.0 Flash-Keyframe(无尾帧)、PixVerse V7、Wan 2.2 |
| `video.fl2v_physics` | 铰链/拉链/翻盖/旋钮/插拔双锁：Kling 4.0/4.5、HappyWan Prime、MiniMax H3、Seedance 2–2.6、Veo 3.1 Lite FL2V、LTX-2 |
| `video.r2v_multiref` | 固定机位多主体：HappyWan(50)、PixVerse V7(30)、Kling 4.0 Flash-Ref/R2V(10)、Omni(6)、H3(`<=5` 免加价) |
| `video.native_audio_cinema` | 高帧/原生音：LTX 2.5(`48/50fps >=6s`)、Kling 4.0/4.5、Veo 3.1 Lite、Omni 1.2 Flash（`Seed Audio 1.5` 终剪 V2A；`OmniHuman 2.0` 单模） |
| `audio.tts` / `audio.bgm_sfx` | 商业口播禁机械 TTS（ElevenLabs V4/Turbo/V3、Gemini/OpenAI TTS）；BGM 见 [anti-repeat-and-cooldown.md](./anti-repeat-and-cooldown.md) |
| `post.local_code` / `video.sandbox_probe` | 本地探针（`postprod_kit.py`）；新模型 3 镜隔离压测（`sandbox_probe_only: true`） |

## 二、A/B/C、止损、10 防雷与 API 账本

- **A/B/C（按期望过审总成本）**：**A 档**（卡扣/磁吸/铰链/密字刺绣/多扣/手部交互/刚性锁形）仅旗舰禁低模/免费池；**B 档**（摆拍/慢推/微动）可用低模/免费池；
  **C 档**（预算不足或强手工拆装/折射/微距刻字）直定实拍图文/录屏。违配报 `UNDERPOWERED_MODEL_FOR_TASK`；缺/过期快照报 `STALE_OR_MISSING_LIVE_MODEL_PROBE`。
- **锁模与止损**：默认 `720p`/`768P`（无密字 `480p/540p`+终剪 `1080P`）；`model_count==1`；单镜 `<=3` 抽/同位 2 连败停抽；首轮硬伤整片升模或换路；
  共享池排队 `>=6` 急单报批切付费同宗，下架顺延重算。
- **10 防雷**：关多余音频开关；R2V 锁外观只传图不传视频防 `2×`；不超免费图数；`duration` 合法整数禁 `-1`（`edit` 省略）；显式压 `720p`/`768P`；按最低档(`4/6/8s`)算最坏价；
  V2A/超分仅锁帧后单次；核 TTS 最低档、`enable_watermark=false`、无尾帧端点与实时 Schema。
- **5 通道/5 原语**：聚合网关/官方直连/MCP 池（禁强 IP/复杂物理/高帧）/本地开源/零 API 两阶段手工单（Phase 1 首帧停顿→Phase 2 视频）。`capability_bindings` 只引已声明通道；
  `probe()→stage_asset(path,sha256)→submit()→poll()→fetch()`；先验内嵌 `business_code_path`；写 `.tmp` 核魔数/解码/`clip_f0_vs_kf` 后 `os.replace()`。
- **错误分级与幂等账本**：① `safety_policy`（`copyright`/`intellectual property`/`trademark`/`policy`/`moderation`，
  避 `"ip"` 误杀 `"clip"`）：0 重试改 `fallback_prompt` ② `insufficient_credit`(402)：熔断 ③ `rate_limit`(429)：核未扣费按 `Retry-After` 退避 ④ `transient_net`：仅连接超时与 `poll`/`fetch` 重试，
  **付费 POST 超时锁 `submission_unknown` 禁重投** ⑤ `invalid_input`：0 重试。
  主键 `job_id+input_fingerprint_sha256`，POST 前写 `submitting`，命中 `SKIP`、有 `remote_task_id` `RESUME_POLL`，守 `settled+reserved_inflight+job_max_est<=cap_limit`。
