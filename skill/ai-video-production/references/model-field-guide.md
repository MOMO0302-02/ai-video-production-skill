# 在役模型家族语法与避坑（`last_verified: 2026-12-26`）

> 下单前实查当日 Schema；单条视频锁单一 AI 视频主力模，仅看所选模型。

## 一、图像家族

- **Nano Banana 3（主力，汰 2.1）**：`<=14` 图与透明底（不混桌面词）；Identity 在 Scene 前，`"Exact Text"` 锁大字，`mask_url` 传实底，`K01` 放 `ref[0]`。
- **GPT Image（1.5/2.6）**：**无真人脸**极密英文包装/POD（禁外部人脸），NB3 `2×` 失真获批升 `2.6`，解码 `b64_json`。
- **Seedream（4.5–5.5） / FLUX / MJ v7**：`Seedream` 透明底仅 PNG（`5.5` 留意加价）；`Klein` `enhance_prompt=false`；`Kontext` 全正向；`MJ v7` `--oref --ow` 影楼感强不冒充素人。

## 二、视频家族与开源栈

- **Kling（4.0/4.5）**：`4.0 Keyframe` `720p` 拒 HDR；`4.5` 仅 `480p/1080p` 必传 `duration`；`4.0 Flash-Keyframe` **无尾帧**，`R2V` 传视频倍增费；
  必写静止终点；原地走仅首帧写 `FORWARD in-place treadmill walk` 掐起手帧并 X 平滑（`sigma≈2.5`）。
- **MiniMax H3**：最低 `4s`，仅 `768P/2K` 必显式 `768P`；R2V 纯图 `<=5` 免加价；FL2V 裁首尾 `0.3–0.6s`。
- **Seedance（2.0–2.6）**：FL2V 与参考互斥；`generate_audio=false` + 整数 `duration`；`2.5 Flash` FL2V 仅 `adaptive`；`2.6*` 无 `480p`；强 IP 拦截高；`2.0 mini` 近景易零眨眼/自长白标。
- **Veo 3.1 / Omni 1.2 Flash**：Veo `4/6/8s` `720p`；Omni `edit` 禁 `duration`；**字面解析否定词（禁 `no/don't/zero`）**全正向；Omni 锁固定机位。
- **Runway / HappyWan / PixVerse / Vidu / Wan 3.0**：Runway `<=1000` 字按 4 轨写；HappyWan/PixVerse/Wan 默认 `1080P`/`10s`/`-1` 必压回；PixVerse 用 `quality`+`generate_audio_switch`；I2V 无尾帧。
- **Grok 1.5 / LTX 2.5 / Muse / V2A / Upscale / OmniHuman**：`LTX 2.5` `48/50fps`（`>=6s` 干工具禁液）；`Muse 2.0` 仅 `720p`；`Seed Audio 1.5` 与 `Video Upscale`（大写 `1080P`）仅终剪后单次；`OmniHuman 2.0` `enable_watermark=false`。
- **本地开源**：ComfyUI（IC-Light/ControlNet）；Wan 2.2（`TI2V-5B`/`MoE A14B`）；LTX-2 帧数 `8n+1`、尺寸 32/64 倍数；后期首选 `$0` **HTML/CSS + 无头 Chromium + PyAV** + Faster-Whisper（避 Remotion 商用许可）。
