# 图像 / 视频 / 开源模型语法与后端差异（`last_verified: 2026-12-28`）

> 下单前实查当日 Schema；静图先 1 样图过 QA 再放量，画幅/分辨率/透明底一律走原生参数不写进 Prompt 正文。

## 一、图像家族（`image.realism_reflock` / `image.dense_text` / `image.brand_commercial`）

- **Nano Banana 3（汰 2.1）**：`1K/2K`（密字 `2K/4K`），`<=14` 图与透明底（不混桌面词）；Identity 在 Scene 前，`"Exact Text"` 锁字，`mask_url` 传实底，`K01`/`IMG01` 放 `ref[0]`。
- **GPT Image（1.5/2.6）**：**无真人脸**极密英文包装/信息图/POD（禁外部人脸），NB3 `2×` 失真升 `2.6`，解码 `b64_json`。
- **Seedream（4.5–5.5）/ FLUX / MJ v7**：`Seedream` 透明底仅 PNG（`5.5` 留意加价）；`FLUX Kontext/Fill` 只写环境光位，`Klein` `enhance_prompt=false`；`MJ v7` `--oref --ow <整数>` 禁冒充买家秀。
- **Kling Long-Image / Qwen / Recraft / ComfyUI**：`Kling 4.0 Long-Image` 零烘焙字（切片宽 `750/790`、高 `<=1500`）；`Qwen Edit` 保主体→换景→调光；`Recraft` 超分 `2×` 验字；`ComfyUI` 分层像素锁免费。

## 二、视频家族、开源栈与后端差异

- **Kling（4.0/4.5）**：`4.0` `720p` 拒 HDR；`4.5` 仅 `480p/1080p` 必传 `duration`；`4.0 Flash-Keyframe` 无尾帧，`R2V` 传视频 `2×`；写静止终点；
  原地走首帧 `FORWARD in-place treadmill walk` 掐起手并 X 平滑（`sigma≈2.5`）。
- **MiniMax H3 / Seedance（2.0–2.6）**：H3 最低 `4s` 显式 `768P`（R2V 图 `<=5` 免加价，FL2V 裁首尾 `0.3–0.6s`）；
  Seedance FL2V 与参考互斥，`generate_audio=false`+整数 `duration`，`2.5` FL2V 仅 `adaptive`，`2.6*` 无 `480p`。
- **Veo 3.1 / Omni 1.2 Flash**：Veo `4/6/8s` `720p`；Omni `edit` 禁 `duration` 锁固定机位；**字面解析否定词（禁 `no/don't/zero`）**全正向。
- **Runway / HappyWan / PixVerse / Wan / LTX 2.5 / Muse / OmniHuman**：Runway Gen-4.5（`RUNWAYML_API_SECRET`）`<=1000` 字按 4 轨；HappyWan/PixVerse/Wan 默认 `1080P/10s/-1` 必压回（PixVerse `quality`+`generate_audio_switch`）；
  `LTX 2.5` `48/50fps`(`>=6s` 干工具)；`Muse 2.0` 仅 `720p`；`Seed Audio 1.5`/`Video Upscale`(`1080P`) 终剪单次；`OmniHuman 2.0` `enable_watermark=false`。
- **开源与后端**：ComfyUI（IC-Light/ControlNet）；Wan 2.2（`TI2V-5B`/`MoE A14B`）；LTX-2 帧数 **`8n+1`**（5s 24fps=121 帧）、尺寸 32/64 倍数；后期 `$0` HTML/CSS+无头 Chromium+PyAV+Faster-Whisper（避 Remotion 商用许可）。
  KIE 查 `/api/v1/models` 先验 `code==200`(`<=20次/10s`) 兼容字符串化 `resultJson`；fal `Authorization: Key` 首尾帧异名；Replicate 兼容单值/列表；HeyGen 10s 轮询 5–10m；11Labs 锁 `voice_id`；Suno 强制 Instrumental。
