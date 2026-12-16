# 在役模型家族实战语法与避坑速查

> **鲜度原则**：参数名随官网直连与聚合网关不同而异，提交前实查目标通道 Schema；单次出片只看实际选用的 1–2 个模型，防语法串味。

---

## 一、图像模型家族

1. **Google Nano Banana 3（`NB3` 主力，淘汰同价旧 `NB 2.1`）**
   - 最多 **14 张参考图（最多 10 物体 + 最多 4 角色）** 与原生透明底。
   - **语序**：Identity 在 Scene 之前（6 层公式）。直双引号 `"Exact Text"` 锁大字；透明底抠图写 `isolated transparent background cutout`，不混写桌面场景词；局部 `mask_url` 编辑输入图用实底 JPEG/PNG，不用透明通道图；同房后续首帧把 `K01` 放 `ref[0]`。
2. **OpenAI GPT Image（如 `GPT Image 1 / 1.5 / 2.6`）**
   - 专攻**无真人脸**的极密英文包装、POD 印花、复杂插画（支持 16 图与局部遮罩；官方直连 `/v1/images/edits` 用 `mask` 文件返回 `b64_json`/URL，部分网关封装 `mask_url`）。
   - **避坑**：**绝对不传外部真人/博主脸**（视觉人脸权重会压倒文本否定导致肖像克隆）；单价高于 NB3，仅 NB3 2K/4K 搞不定的极密字才升用。
3. **ByteDance Seedream（`4.0 / 4.5 / 5.0 / 5.5`）**
   - `4.5` 强在中文大字（4–8 字最稳）与海报；`5.0/5.5` 强在电影暗调微距与透明底（**透明底仅限 PNG，选 JPEG 无效**）；参考图上限 `4.0/4.5/5.0-lite` 为 14 张，`5.0-pro/5.5` 多为 10 张；部分网关 `5.5` 图生图按参考图逐张加价。
   - **避坑**：`4.5+` 忌形容词堆砌，**不把 `4K`、`16:9`、`9:16` 写进 Prompt 正文**。
4. **FLUX（`2` / `Kontext` / `3 Klein`）& Midjourney v7**
   - **FLUX 3 Klein**：极低成本快图换景，精确改字或锁字时务必设 **`enhance_prompt=false`**。
   - **FLUX.2 / Kontext**：精确 HEX 色号与多角度锁品换景，**不响应 Negative Prompt**，全用正向描述写透。
   - **Midjourney v7**：`--oref <URL> --ow 400-1000` 强锁对象配 `--sref`；自带影楼精修感，不适合冒充粗糙素人手机抓拍。

---

## 二、视频模型家族

5. **快手可灵 Kling（`2.6 / 3.0 / 4.0 / 4.0 Flash`）**
   - 强 IP 收藏品与高难 **FL2V 双帧物理**主力；`Kling 4.0` 支持多关键帧与 4K HDR（`dynamic_range=hdr` 仅支持 1080p/4K，`720p` 下会拒）。官方直连同时支持新版 Bearer API Key 与传统 AccessKey/SecretKey JWT。
   - **重要分界**：**`Kling 4.0 Flash` 仅支持单首帧，不支持尾帧与多关键帧**，做 FL2V 必须选标准 `Kling 4.0`。
   - **避坑**：I2V 只写变化量；**必写 Motion Endpoint 收束终点**（如 `camera settles into a static centered product shot`，不写易慢推）；ASMR/静物关原生音频并在后期铺真实 Foley。
6. **MiniMax Hailuo / H3（`02 / 2.3 / H3`）**
   - 高性价比稳态 I2V 与高版权容忍度；`Hailuo 02` 及部分网关支持 FL2V。时间轴分段写（`0-2s: ...; 2-4s: ...`），弱负向响应改正向描述。
   - **避坑**：① `H3 R2V` 纯图最多 9 张（通常前 5 张含基础价内，第 6–9 张另计费），**不盲传 `reference_video_urls`** 防输入+输出双边溢价；② 无口播人物写 `the character is mute with relaxed closed lips` 防张嘴；③ `walk` 补镜头运动矢量防原地踏步；④ FL2V 首尾常残 `0.3–0.6s` 定格，后期裁掉；⑤ 开源 `MiniMax-H3` 推理留意低中分辨率指令遵循度。
7. **ByteDance Seedance（`2.0 Mini / 2.5 Flash / 2.5`）**
   - `first_frame / last_frame`（FL2V）与 `reference_image / reference_video / reference_audio` 在 API 中**严格互斥**。部分网关支持 `@Image_1 / @Video_1 / @Audio_1` 索引。
   - **避坑**：① 无原生音需求必传 `generate_audio=false`；② 漫威/迪士尼/动漫强 IP 拦截率极高，直接路由 `Kling` / `MiniMax H3`；③ 多色阶梯弹出物改同色或拆镜；④ 仅无字低客单短镜可试 `480p`。
8. **Google Veo 3.1 & Gemini/Flow Omni 1.2 Flash**
   - **参数边界**：`Veo 3.1` 固定支持 `4s / 6s / 8s`（多参/1080p/FL2V 常强制 `8s`）；`Omni 1.2 Flash` 云端 T2V/I2V 支持 `3–15s`、FL2V 支持 `3–10s`，`edit` 模式不传 `duration`，且 `first_frame/last_frame` 与 `reference_image_urls / character_ids` 互斥。
   - **避坑**：**字面解析否定词！写 `no text / no walls / zero cuts` 反而会画出文字/墙/切镜**，一律纯正向表达；`Omni` 横移易边缘增生，多件陈列锁固定机位，合片前抽帧定裁切窗。
9. **Runway Gen-4 Turbo / Gen-4.5**
   - 首帧硬锚定电影感 I2V（`<=1000` 字符按 `运镜 + 主体动作 + 环境微动 + 光影演进` 4 条变化轨道写）；`ratio` 仅用官方白名单（`1280:720`、`720:1280`、`1104:832`、`832:1104`、`960:960`、`1584:672`；**`Gen-4 Turbo` 不含 `672:1584`**）；硬机械双帧交 `Kling`/`Seedance`。
10. **Alibaba HappyWan / HappyWan Prime**
    - 5 合 1 引擎（支持最低 `duration=2s`、最多 50 图 / 10 视频 / 10 音频、`edit` 与 `extend`）。`first_frame/last_frame` 与 `reference_image_urls`/`edit` 互斥；`reference_task_type="edit"` 配 `duration=-1, aspect_ratio="adaptive"`；传参考视频双边计费，专攻 `2–3s` 难镜而非铺 `5s` 长镜。
11. **PixVerse v6 / Vidu Q4 / Wan 3.0 云端**
    - `PixVerse v6` 注意标准 I2V 与 `transition` 首尾帧接口分离，不需要音频时关 `generate_audio_switch`；`Vidu Q4` 支持最多 15 图 + 3 音频；`Wan 3.0` 传参考视频输入+输出总时长受限。

---

## 三、本地开源栈（0 边际成本）

- **ComfyUI**：ControlNet / IP-Adapter / IC-Light / Inpaint 精准重打光与抠像换景。
- **Wan 2.2**：`TI2V-5B` 原生 `1280×704@24fps`（24GB 显存跑稳加 `--offload_model True --convert_model_dtype --t5_cpu`）；`MoE A14B` FP8 约 24GB VRAM / GGUF+Offload 约 12–16GB VRAM。
- **LTX-2 / LTX-2.3 & FramePack**：`LTX-2` 支持音画联合与 FL2V，**帧数必须严格满足 `8n + 1`（如 `97`/`121` 帧），空间尺寸为 `32`/`64`（多阶段按流水线定）倍数**；Prompt 写 4–8 句现在时英文段落（`<200` 词，忌逗号堆词）；`FramePack` 适低显存长窗。
- **本地后期与长叙事**：`postprod_kit.py` + FFmpeg/PyAV + Faster-Whisper + `@remotion/captions`（详细路由见 [qa-and-postprod.md](./qa-and-postprod.md)）；长叙事参照 `HKUDS/ViMax`、`SkyReels-V2`。
