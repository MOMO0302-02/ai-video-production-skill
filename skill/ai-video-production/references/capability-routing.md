# 能力路由、A/B/C 定级、查池与计费防雷

> 模型名仅示例；开工前实拉当日目录/报价/24h 成功率与 Schema（落 `live_model_probe.json`，`<=24h`）。

## 一、能力 ID 路由（语法见 [model-field-guide.md](./model-field-guide.md)）

| 能力 ID | 边界与典型家族 |
| :--- | :--- |
| `image.realism_reflock` | 素人首帧与锁品：Nano Banana 3（汰 2.1）、Seedream 4.5、FLUX Kontext |
| `image.dense_text` | **无真人脸**密字包装/POD：GPT Image 2.6（禁传真人脸）、Ideogram 4.6、Seedream 4.5/5.5 |
| `image.brand_commercial` | 精确 HEX/换景/微距：FLUX 3 Klein、Kontext、MJ v7、Seedream 5.5、ComfyUI |
| `video.i2v_workhorse` | 常规微动跑量：MiniMax H3（`768P`）、Omni 1.2 Flash、Muse 2.0（`720p`）、Kling 4.0 Flash-Keyframe（无尾帧）、PixVerse V7、Wan 2.2 |
| `video.fl2v_physics` | 铰链/拉链/翻盖/旋钮/插拔双锁：Kling 4.0/4.5、HappyWan Prime、MiniMax H3、Seedance 2–2.6、Veo 3.1 Lite FL2V、LTX-2 |
| `video.r2v_multiref` | 固定机位多主体：HappyWan（50 图）、PixVerse V7（30）、Kling 4.0 Flash-Ref/R2V（10）、Omni（6）、H3（`<=5` 免加价） |
| `video.native_audio_cinema` | 高帧/原生音/节拍：LTX 2.5（48/50fps `>=6s`）、Kling 4.0/4.5、Veo 3.1 Lite、Omni 1.2 Flash（`Seed Audio 1.5` 终剪后 V2A；`OmniHuman 2.0` 守单模型） |
| `audio.tts` / `audio.bgm_sfx` | 商业口播禁机械 TTS，优先 ElevenLabs V4/Turbo/V3、Gemini/OpenAI TTS；BGM 见 [trending-sourcing-and-licensing.md](./trending-sourcing-and-licensing.md) |
| `post.local_code` / `video.sandbox_probe` | 本地后期探针（`postprod_kit.py`）；新模型 3 镜隔离压测（`sandbox_probe_only: true`） |

## 二、A/B/C 定级、单模型锁与止损

- **A/B/C 硬分流（按期望过审总成本选型）**：
  - **A 档（仅旗舰，禁下探低模/免费池）**：卡扣/磁吸/铰链/密字刺绣/多扣/手部交互/刚性锁形。
  - **B 档（低成本/免费）**：仅简单摆拍/大景慢推/氛围微动。
  - **C 档（`0` AI 试错）**：预算不足 A 档或强手工交互（掰卡扣/拉链/多步拆装/透明折射/微距刻字）→ 直定实拍图文/真机录屏。
  - 高难 `complexity_flags` 配低模报 `UNDERPOWERED_MODEL_FOR_TASK`；缺/过期快照报 `STALE_OR_MISSING_LIVE_MODEL_PROBE`。
- **分辨率与单模型**：默认 `720p`（H3 `768P`），无密字可用 `480p/540p` + 终剪单次 `1080P` 超分，未批禁直出高清；
  终片 AI 镜 `model_count == 1`，单镜 `<=3` 抽/同位 2 连败停抽；首轮硬伤禁同模盲抽，须整片升级或换路（重试落 `retry_diagnosis`）。
- **预算与让路**：共享池排队 `>=6` 急单报批切付费同宗；并发守 `settled + reserved_inflight + next_job_max_est <= cap_limit`；引擎下架同能力顺延重算。

## 三、10 大计费防雷（高敏预填 `fallback_models`/`fallback_prompt`，错误分级见 [api-adapters.md](./api-adapters.md)）

1. 无原生音显式关音频（`generate_audio`/`generate_audio_switch`/`audio`）；2. R2V 锁外观只传图不传视频防 `2×` 费；
3. 不塞超基础张数无关参考图；4. `duration` 传合法整数禁 `-1`（`edit` 省略）；5. 显式压 `720p`/`768P` 防默认 `1080P`/`2K`；
6. 按最低计费档（`4/6/8s`）逐镜算最坏成本；7. V2A 与 `video/upscale` 仅终剪锁帧后单次执行；
8. 核 TTS 最低计费门槛（如 ElevenLabs V4 按实字）；9. 核 `enable_watermark=false` 与无尾帧端点；10. 查实时 Schema 防模态错标与停服残留。
