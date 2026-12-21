# 能力抽象路由、实时查池调度与预算控制

分镜只声明**抽象能力 ID**，具体选用哪家模型根据当下可用池、队列负载与实时单价动态映射。

> **项目覆写优先**：本手册模型名为通用参考；若项目有私域禁用表或实盘报价（如特定通道 404 停派），一律以项目规则和当期官网实查为准。

---

## 一、10 类生产能力 + `video.sandbox_probe`

| 能力 ID | 适用场景与边界 | 常见可用模型家族参考 |
| :--- | :--- | :--- |
| `image.realism_reflock` | 素人真实感首帧、多图锁品、原创换脸 | Nano Banana 3（淘汰同价旧 2.1）、Seedream 4.5、FLUX Kontext |
| `image.dense_text` | **无真人脸**的密字包装、POD 印花、静物锚图（禁传外部真人脸防肖像克隆） | GPT Image 2.6（NB3 搞不定的极密包装）、Seedream 4.5/5.5、NB3 |
| `image.brand_commercial` | 精确 HEX 色号、几何硬锁换景、商业微距棚拍、低价快图 | FLUX 3 Klein（改字关 `enhance_prompt`）、FLUX.2/Kontext、Midjourney v7（`--oref --ow 400-1000`）、Seedream 5.5、ComfyUI |
| `video.i2v_workhorse` | 常规手持展示、微动 B-roll、走量与高容忍度通道 | MiniMax H3 / Hailuo 2.3、Gemini Omni 1.2 Flash、Kling 4.0 Flash（仅首帧）、PixVerse v6、本地 Wan 2.2 |
| `video.fl2v_physics` | 铰链、拉链、翻盖、旋钮、插拔、2s 短镜（必须支持首尾帧双锁） | Kling 4.0 标准版、Seedance 2 Mini FL2V（关音频）、HappyWan、Veo 3.1 FL2V、PixVerse v6 FL2V、开源 LTX-2 |
| `video.r2v_multiref` | 单一固定机位、无快切、保复杂地砖倒影（禁用于多切镜/换装） | Gemini/Flow Omni 1.2 Flash、HappyWan、Vidu Q4、Seedance 2.0/2.5、MiniMax H3 R2V（纯图 `<=5` 张） |
| `video.native_audio_cinema` | 原生同步电影音效、流体微距、复杂情绪节拍 | Veo 3.1、Kling 4.0（原生 SFX）、Omni 1.2 Flash |
| `audio.tts` | 地道本土口播（自然气口） | ElevenLabs、OpenAI TTS、GPT-SoVITS / ChatTTS |
| `audio.bgm_sfx` | 无版权纯音乐 BGM + 真实/CC0 Foley（前景声不用正弦合成） | Suno（开 Instrumental）、CC0 商用曲库、Freesound CC0 |
| `post.local_code` | 0 帧硬切、裁窗、26mm 光学退化、花字/CTA、R128 混音 | `postprod_kit.py` + PyAV/FFmpeg + Playwright + Faster-Whisper + Remotion |
| `video.sandbox_probe` | 新接口/新模型 3 镜压测隔离槽（`sandbox_probe_only: true`） | 待测通道 |

---

## 二、四级选型裁决与动态让路

### 1. 四级选型顺序
1. **本片物理与合规要求 + 同价汰旧**：按镜头难度选最稳模型；同价新一代上线（如 NB3 vs NB 2.1）立刻用新弃旧。
2. **动态算力让路**：共享免费池/本地 GPU 忙时切同宗付费平替（如共享 NB3 ↔ 付费 `nano-banana-3`，共享 Omni ↔ 付费 `omni-1-2`），保持画风一致。
3. **同号主引擎连贯**：不违背 1、2 顺位时，同账号尽量沿用同一主力引擎与 TTS 音色。
4. **单位合格有效秒成本选优**：按 `总实耗 ÷ 验收通过秒数` 比较；若单个模型全面胜出，直接单引擎量产，不强行混切。

### 2. 实时查池与动态分流
- **开工先查池**：实查官方定价/目录与当前队列长度，不靠旧记忆报价或选已下线型号；遇到新版上线直接用新版，任务末附 3 行补丁建议更新手册。
- **忙态阈值（Spillover）**：共享池在跑 **P0 批量线** 或 **活跃排队 `>=6` 条** 时触发让路：
  - 急单切高性价比付费 API 并写明原因；
  - 非急单给「切付费立即跑 vs 等免费池空闲」二选一；
  - 仅生图节点超时拥堵时，只把生图突发切到并发付费 API（视频仍留免费池）。
- **0 成本与付费边界**：纯免费池 1 行报备负载直跑；付费接口先报基准 + 20% 封顶预算获批再跑，并发提交遵守 `settled_cost + reserved_inflight_cost + next_job_max_est <= cap_limit`。

---

## 三、热回退链与 5 大隐藏计费防雷

- **预填回退链**：高敏题材或跨网关任务在 `storyboard.json` 预填 `fallback_models` 与 `fallback_prompt`（例如 `GPT Image` 误拦切 `NB3`/`Seedream`；普通 FL2V `Seedance 2 Mini` 切 `Kling 4.0` 标准版或 `MiniMax H3`；切 `Veo` 同步换无 `zero` 的 `fallback_prompt`）。错误判定优先级与重跑状态机见 [api-adapters.md](./api-adapters.md)。
- **五大计费防雷**：
  1. **原生音频开关**：计划本地配音/配乐/静音时，务必显式关闭模型自带音频生成（如 `generate_audio=false`），防单价翻倍。
  2. **参考视频双边计费**：向 R2V/编辑模型传参考视频时输入+输出秒数都会计费；纯锁外观只传图，必须传视频时先裁至最短有效片段。
  3. **按参考图张数加价**：部分生图模型超出基础张数按张收费，不塞无关参考图。
  4. **默认高时长/高分辨率与 `480p` 边界**：常规 UGC 选 `720p/768p` 与 `2–5s` 控费；**中高客单（`>=$50`）、带标密字、美妆试色、精工纹理与商详动态主图视频不用 `480p`**，仅无字无精细纹理的低客单辅助短镜可用 `480p` 试投。
  5. **1-Shot 核价探针 vs 3 镜 `/probe`**：新模型或新分辨率批跑前先发 1 条核对实扣账单；需要摸底物理/文字废片率时跑 3 镜 `/probe`。
