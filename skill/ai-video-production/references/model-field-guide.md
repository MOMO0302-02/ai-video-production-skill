# 在役模型家族实战语法与避坑速查

> `last_verified: 2026-12-26`。参数名与在役名单随官网/网关变动，提交前实查实时 Schema；单次成片锁单一 AI 视频主力模型，仅查阅所选模型语法防串味。

## 一、图像模型家族（公域生图基础语法单一真源）

1. **Nano Banana 3（主力，汰旧 2.1）**：最多 14 图（10 物+4 角色）与原生透明底；Identity 在 Scene 前，直双引号 `"Exact Text"` 锁大字。
   - 透明底不混桌面词，局部 `mask_url` 传实底 JPEG/PNG，后续首帧 `K01` 放 `ref[0]`。
2. **GPT Image（1.5 / 2.6）**：专攻**无真人脸**极密英文包装/POD（**严禁传外部真人/博主脸**防肖像克隆）；仅在 `NB3` `2×` 验字失真且核价获批时升用 `2.6`；直连注意解码 `b64_json`。
3. **Seedream（4.5 / 5.0 / 5.5）**：`4.5` 强中文大字，`5.0/5.5` 强暗调微距与透明底（**透明底仅限 PNG**；部分网关 `5.5` 逐图加价）；忌堆词，不把分辨率/画幅写正文。
4. **FLUX（2 / Kontext / 3 Klein）& Midjourney v7**：`Klein` 精确改字设 `enhance_prompt=false`；`Kontext` 不响应 Negative Prompt 全用正向写透；`MJ v7` `--oref --ow <单值>` 影楼感强，不冒充粗糙素人随手拍。

## 二、视频模型家族实战差异与避坑

5. **Kling（4.0 / 4.0 Flash / 4.5 Preview）**：
   - `4.0 Keyframe` 支持首尾+8 中间帧（默认 `720p`，`720p` 拒 HDR）；**`4.5 Preview`** 支持 `3–45s` FL2V 与步态（**仅 `480p`/`1080p` 无 `720p`**，必传 `duration` 防默认 `30s`）。
   - `4.0 R2V` 传参考视频倍增计费；**`4.0 Flash-Keyframe` 仅单首帧无尾帧**（`Flash-Reference` 10 图亦非 FL2V）。必写静止收束终点，ASMR 关原生音。
   - 连续原地步行（treadmill walk）优先标准版 4.0 Keyframe 且**仅传首帧不锁尾帧**，正向写 `FORWARD in-place treadmill walk` 并明禁后退停顿。
   - `4.0 Flash` 删步态锚词或叠抑制词易起手后退/冻结；后期掐掉起手异常帧（常 2–18 帧）并做躯干 X 轴高斯平滑居中（`sigma≈2.5`）。
6. **MiniMax H3**：最低 `4s`，**仅 `768P`/`2K`（无 `480p/540p/720p`）**，必显式 `768P` 防默认 `2K`。
   - R2V 纯图 `<=5` 张免费（6–9 张加价，不盲传 `reference_video_urls`）；无口播写闭口静音，`walk` 补镜头矢量，FL2V 裁掉首尾 `0.3–0.6s` 定格。
7. **ByteDance Seedance（2.0–2.6 全系）**：
   - FL2V 与参考图/视频/音频**严格互斥**；无原生音传 `generate_audio=false`；显式整数 `duration` 禁 `-1`；`2.5 Flash` FL2V 仅接受 `aspect_ratio="adaptive"`（上限 `720p`）。
   - **`2.6 Flash`（`720p`/`1080p`，无 `480p`，`omni_reference_task_type` 仅带参考素材时传）与 `2.6`（无 `480p`）**默认 `720p`；强 IP 版权拦截率高，开拍选型即避开。
   - 轻量档（如 `2.0 mini`）写实人物近景易现零眨眼、拉链瞬移与镜片自长白标；写实穿搭/配饰近景慎用，命中即改标准档或重拍。
8. **Veo 3.1 & Gemini/Flow Omni 1.2 Flash**：
   - Veo 固定 `4/6/8s` 默认 `720p`（部分网关仅留 `Lite`）；Omni T2V/I2V `3–15s`、FL2V `3–10s`、`edit` 禁传 `duration`、FL2V 与参考图/`character_ids` 互斥。
   - **字面解析否定词（禁写 `no`/`don't`/`zero`）**，一律纯正向；Omni 横移易边缘增生，锁固定机位。
9. **Runway Gen-4 Turbo / 4.5**：电影感 I2V（`<=1000` 字符按运镜/主体/环境/光影 4 轨写）；`ratio` 守白名单（`Gen-4 Turbo` 不含 `672:1584`）；硬机械双帧开拍选 Kling/Seedance。
10. **HappyWan / Prime**：`2–45s`、50 图；服务端默认 `1080P` + `duration=-1`，必显式传整数 `duration` 与 `720P`（无密字 `480P`+超分），关音频，非必要不传参考视频。
11. **PixVerse V7 / Vidu Q4 / Wan 3.0**：
    - `PixVerse` 用 `quality` + `generate_audio_switch`（默认 `10s+1080p` 必压回），I2V 无尾帧、R2V 30 图；
    - `Vidu Q4` 默认 `720p` 或无密字 `540p`+超分，I2V 无尾帧、R2V 15 图；`Wan 3.0` 默认 `1080P` 必压回。
12. **Grok 1.5 / LTX 2.5 / Muse 2.0 / Seed Audio 1.5 / Upscale / OmniHuman 2.0**：
    - `Grok 1.5` 支持 4 时间戳中间帧与 `loop_url`；**`LTX 2.5 Pro/Fast`** 原生 `48/50fps` 适流体微物理（最低 `6s`，无 `480p`，`Fast` 高帧上限 `10s`，**干用工具禁加液体**）。
    - `Muse 2.0` 仅 `720p` 用 `ratio`；`Seed Audio 1.5` 与 `Video Upscale`（显式大写 `1080P` 防默认 `2K`）**仅终剪后单次执行**；`OmniHuman 2.0` 必 `enable_watermark=false` 且受单模型约束。

## 三、本地开源栈（0 边际 API 费）

- **ComfyUI**：IC-Light / ControlNet / Inpaint 重打光与分层像素锁。
- **Wan 2.2**：`TI2V-5B` `1280×704@24fps`；`MoE A14B` FP8 约 24GB / GGUF+Offload 约 12–16GB VRAM。
- **LTX-2 / 2.3 & FramePack**：`LTX-2` 帧数须满足 **`8n + 1`**，空间尺寸为 `32`/`64` 倍数，4–8 句现在时英文段落（`<200` 词）。
- **零授权风险本地后期栈**：推荐 `postprod_kit.py` + **HTML/CSS + 无头 Chromium + PyAV/FFmpeg** + Faster-Whisper（`$0` 无商用人数限制）。
  - 存量 Remotion 项目保持兼容，但 **>3 人商用团队须留意 Remotion 商业许可**，新项目默认改用无头 Chromium + PyAV。
