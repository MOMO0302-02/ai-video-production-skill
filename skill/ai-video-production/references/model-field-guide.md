# 在役模型家族实战语法与避坑速查

> **`last_verified: 2026-12-22` 鲜度原则**：参数名与在役名单随官网直连及聚合网关变动（部分家族可能未在某聚合通道上架），提交前实查目标通道实时 Schema；单次成片锁定单一 AI 视频主力模型（见 `capability-routing.md` §二），仅查阅实际选用的生图与视频模型语法，防串味。

---

## 一、图像模型家族（公域生图基础语法单一真源；`ai-image-production` 仅单向引用本节并补充静图增量）

1. **Google Nano Banana 3（`NB3` 主力，淘汰同价旧 `NB 2.1`）**
   - 最多 **14 张参考图（最多 10 物体 + 最多 4 角色）** 与原生透明底。
   - **语序**：Identity 在 Scene 之前（6 层公式）。直双引号 `"Exact Text"` 锁大字；透明底抠图写 `isolated transparent background cutout`，不混写桌面场景词；局部 `mask_url` 编辑输入图用实底 JPEG/PNG，不用透明通道图；同房后续首帧把 `K01` 放 `ref[0]`。
2. **OpenAI GPT Image（如 `GPT Image 1 / 1.5 / 2.6`）**
   - 专攻**无真人脸**的极密英文包装、POD 印花、复杂插画（支持 16 图与局部遮罩；官方直连 `/v1/images/edits` 用 `mask` 文件返回 `b64_json`/URL，部分网关封装 `mask_url`）。
   - **避坑**：**绝对不传外部真人/博主脸**（视觉人脸权重会压倒文本否定导致肖像克隆）；仅当 `NB3` `2×` 放大验字仍出现错字/粘连且按目标通道实时核价获批时，才升用 `GPT Image 2.6`。
3. **ByteDance Seedream（`4.0 / 4.5 / 5.0 / 5.5`）**
   - `4.5` 强在中文大字（4–8 字最稳）与海报；`5.0/5.5` 强在电影暗调微距与透明底（**透明底仅限 PNG，选 JPEG 无效**）；参考图上限 `4.0/4.5/5.0-lite` 为 14 张，`5.0-pro/5.5` 多为 10 张；部分网关 `5.5` 图生图按参考图逐张加价。
   - **避坑**：`4.5+` 忌形容词堆砌，**不把 `4K`、`16:9`、`9:16` 写进 Prompt 正文**。
4. **FLUX（`2` / `Kontext` / `3 Klein`）& Midjourney v7**
   - **FLUX 3 Klein**：极低成本快图换景，精确改字或锁字时务必设 **`enhance_prompt=false`**。
   - **FLUX.2 / Kontext**：精确 HEX 色号与多角度锁品换景，**不响应 Negative Prompt**，全用正向描述写透。
   - **Midjourney v7**：`--oref <URL> --ow 400-1000` 强锁对象配 `--sref`；自带影楼精修感，不适合冒充粗糙素人手机抓拍。

---

## 二、视频模型家族

5. **快手可灵 Kling（`4.0 / 4.0 Flash / 4.5 Preview`）**
   - 强 IP 收藏品与高难 **FL2V 双帧/多关键帧物理**主力；`Kling 4.0 Keyframe` 支持首帧 + 最多 8 中间帧 + 尾帧（默认显式传 `720p`；`1080p`/`4K`/`dynamic_range=hdr` 须显式审批，`720p` 拒 HDR）；**`Kling 4.5 Preview`** 支持 `3–45s` FL2V 与真人步态长镜（**无 `720p` 档，仅 `480p`/`1080p`**，无密字镜头可走 `480p` + 终剪后单次 `1080P` 超分，直出 `1080p` 须显式审批；**漏传 `duration` 可能触发 30s 默认高价计费，必显式传时长**）；`Kling 4.0 R2V` 传参考视频按实查倍增规则（常见 `max(输出×2, 输入+输出)`）计费。
   - **端点分界防踩坑**：**`Kling 4.0 Flash-Keyframe`** 虽名含 Keyframe 但**锁定 `720p` 且仅支持单首帧（无尾帧与中间帧）**；多图参考用 **`Kling 4.0 Flash-Reference`**（支持 10 图锁角，亦非 FL2V）；做双帧物理必选 `Kling 4.0 Keyframe` 或 `4.5 Preview`。
   - **避坑**：I2V 只写变化量；**必写 Motion Endpoint 收束终点**（如 `camera settles into a static centered product shot`，不写易慢推）；ASMR/静物关原生音频并在后期铺真实 Foley。
6. **MiniMax Hailuo / H3（`02 / 2.3 / H3`）**
   - `MiniMax H3` 最低 `4s`，**仅支持 `768P`/`2K`（无 `480p/540p/720p` 档）**，常规默认显式传 **`768P`**（严禁沿用服务端默认 `2K`；直出 `2K` 须显式审批）；FL2V 甚至支持单传尾帧。时间轴分段写（`0-2s: ...; 2-4s: ...`），弱负向响应改正向描述。
   - **避坑**：① `H3 R2V` 纯图最多 9 张（通常前 5 张免参考图附加费，第 6–9 张另计费），**不盲传 `reference_video_urls`** 防双边溢价；② 无口播人物写 `the character is mute with relaxed closed lips` 防张嘴；③ `walk` 补镜头运动矢量防原地踏步；④ FL2V 首尾常残 `0.3–0.6s` 定格，后期裁掉；⑤ 开源 `MiniMax-H3` 推理留意低中分辨率指令遵循度。
7. **ByteDance Seedance（`2.0 Mini / 2.0 Fast / 2.0 / 2.5 Flash / 2.5 / 2.6`）**
   - `first_frame / last_frame`（FL2V）与 `reference_image / reference_video / reference_audio` 在 API 中**严格互斥**。部分网关支持 `@Image_1 / @Video_1 / @Audio_1` 索引。
   - **避坑**：① 无原生音需求必传 `generate_audio=false`；② **`2.5 Flash` 首帧/首尾帧请求 `aspect_ratio` 仅支持 `adaptive`**，最高 `720p`；③ `2.0 Mini`（上限 `15s`）与 `2.0 Fast`/`2.0`/`2.5 Flash`/`2.5`（上限 `30s`）默认 `720p` 或无密字 `480p` + 终剪后单次 `1080P` 超分；**`2.6` 无 `480p` 档**，默认显式传 `720p`（`1080p`/`4K` 须显式审批）；④ 显式传整数 `duration` 禁传 `-1`；⑤ 版权过滤对漫威/迪士尼/动漫等强 IP 拦截率高，开拍选型阶段即提前评估改走 `Kling` 或 `MiniMax H3`（片中不随意混模）。
8. **Google Veo 3.1 & Gemini/Flow Omni 1.2 Flash**
   - **参数边界**：`Veo 3.1` 固定支持 `4s / 6s / 8s`，默认显式传 `720p`（`1080p` 须显式审批；**部分聚合网关已下线 Fast/Quality 仅留 `Lite` 档，调用前先查 Schema**）；`Omni 1.2 Flash` 云端 T2V/I2V 支持 `3–15s`、FL2V 支持 `3–10s`，`edit` 模式不传 `duration`，且 `first_frame/last_frame` 与 `reference_image_urls / character_ids` 互斥。
   - **避坑**：**字面解析否定词！写 `no text / no walls / zero cuts` 反而会画出文字/墙/切镜**，一律纯正向表达；`Omni` 横移易边缘增生，多件陈列锁固定机位，合片前抽帧定裁切窗。
9. **Runway Gen-4 Turbo / Gen-4.5**
   - 首帧硬锚定电影感 I2V（`<=1000` 字符按 `运镜 + 主体动作 + 环境微动 + 光影演进` 4 条变化轨道写）；`ratio` 仅用官方白名单（`1280:720`、`720:1280`、`1104:832`、`832:1104`、`960:960`、`1584:672`；**`Gen-4 Turbo` 不含 `672:1584`**）；硬机械双帧开拍前即选 `Kling`/`Seedance`。
10. **Alibaba HappyWan / HappyWan Prime**
    - 5 合 1 引擎（支持最低 `duration=2s`、最多 50 图 / 10 视频 / 10 音频、最长 `45s` 与 `edit`/`extend`）。**服务端默认 `resolution=1080P` 且 `duration=-1` 自动选长**，调用必显式指定合法 `duration` 与 `720P`（无密字可走 `480P` + 终剪后单次 `1080P` 超分；直出 `1080P` 须显式审批），无原生音需求显式关音频开关；传参考视频按实查费率另计输入秒费，非必要不传参考视频。
11. **PixVerse V7 / Vidu Q4 / Wan 3.0 云端**
    - **`PixVerse V7`**：单镜最长 `60s`、分辨率字段名为 **`quality`**（服务端默认 `10s+1080p`，务必显式传 `duration` 与 `quality="720p"` 或无密字 `480p`+超分，无原生音需求关 `generate_audio_switch`），**`I2V` 版无尾帧**、`R2V` 支持 30 图（传参考视频叠加 `ceil(秒数)`）。**`Vidu Q4`**：`R2V` 支持 15 图 + 3 音频，默认 `720p` 或无密字 **`540p`** + 终剪后单次 `1080P` 超分，**`I2V` 版无尾帧**。`Wan 3.0` 默认 `1080P`（常规须显式压回 `720p` 或无密字低档+超分），传参考视频输入+输出总时长受限。
12. **新代跑量、高帧与后期专用家族（`Grok 1.5 / LTX 2.5 / Muse 2.0 / Seed Audio 1.5 / Upscale / OmniHuman 2.0`）**
    - **`Grok Imagine 1.5 Preview`**：支持首尾帧 + 最多 4 个带时间戳中间帧 + 无缝循环 `loop_url`；常规按目标通道实查显式传 `720p` 或无密字低档+超分（直出 `1080p` 须显式审批）。
    - **云端 `LTX 2.5 Pro / Fast`**：原生 **`48/50fps`** 高帧率适于水流/喷雾/油泡等液体与颗粒微物理（费率以实时核价为准；**干用工具 Dry-Tools 严禁凭空加液体动作**），最低 **`6s`**，无 `480p/540p` 档，常规显式传 `720p`（`Fast` 虽支持 `1440p` 须额外审批，且 `48/50fps` 时上限 **`10s`**）。
    - **`Muse 2.0`**：仅支持 `720p`（传其他分辨率报 `422`），画幅字段名为 **`ratio`**（默认 `16:9` + `10s`，竖屏必显式传 `9:16` 与 `duration`）；原生 `720p` 交付时不额外超分，仅当平台要求 `1080p` 且终剪锁帧获批后再单次追加超分。
    - **`Seed Audio 1.5`**：`video-to-audio`（画面拟音，**先终剪锁帧再单次配音防给废片付费**）与 `video-dubbing`（30 语种配音）。
    - **`Video Upscale` / `OmniHuman 2.0`**：超分工具默认仅在终剪锁帧后单次执行并显式传大写 **`1080P`**（防服务端默认 `2K`；`2K`/`4K` 须额外审批）；数字人 `OmniHuman 2.0` Schema 默认 **`enable_watermark=true`**，商片必传 `false`（且作为视频生成模型受单片单模型约束）。

---

## 三、本地开源栈（0 边际成本）

- **ComfyUI**：ControlNet / IP-Adapter / IC-Light / Inpaint 精准重打光与抠像换景。
- **Wan 2.2**：`TI2V-5B` 原生 `1280×704@24fps`（24GB 显存跑稳加 `--offload_model True --convert_model_dtype --t5_cpu`）；`MoE A14B` FP8 约 24GB VRAM / GGUF+Offload 约 12–16GB VRAM。
- **LTX-2 / LTX-2.3 & FramePack**：`LTX-2` 支持音画联合与 FL2V，**帧数必须严格满足 `8n + 1`（如 `97`/`121` 帧），空间尺寸为 `32`/`64`（多阶段按流水线定）倍数**；Prompt 写 4–8 句现在时英文段落（`<200` 词，忌逗号堆词）；`FramePack` 适低显存长窗。
- **本地后期与长叙事**：`postprod_kit.py` + FFmpeg/PyAV + Faster-Whisper + `@remotion/captions`（详细路由见 [qa-and-postprod.md](./qa-and-postprod.md)）；长叙事参照 `HKUDS/ViMax`、`SkyReels-V2`。
