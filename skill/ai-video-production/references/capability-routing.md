# 能力抽象路由、实时查池调度与预算控制

> 冲突裁决：`用户本轮要求 > 项目规约 > 私域运维技能 > 本通用默认`。模型名为通用参考，提交前以实时目录与接口 Schema 为准（用户批准不能创造接口不支持的分辨率或参数）。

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

## 二、四级选型裁决、单模型锁与实时查池

1. **画质与物理优先 + 双档分辨率上限**：先汇总全片最严物理、密字与帧率约束——默认原生 **`720p`**（MiniMax H3 **`768P`**），或**无密字/小标/细密纹理且型号支持时走 `480p/540p` + 终剪后单次 `video/upscale` 显式大写 `1080P`**；**含密字包装、小标、美妆试色或细密纹理严禁走 `480p/540p`**（保留原生 `720p/768P`，必要时后期叠字）；**未经显式审批严禁直出 `1080p/1440p/2K/4K`**。旗舰 IP、复杂机械/步态或高帧率微物理禁塞低配免费池，严禁静默退化为 Ken Burns；同价新一代经验证即用新弃旧。
2. **单片单引擎硬锁**：**同一条成片内所有 AI 视频镜头锁死单一主力视频模型**（保留真实录屏/实拍/矢量尾卡等非 AI 层；跨集可各选；仅单镜安全拦截或连败且无法拆镜时，在审批预算与累计 3 抽上限内走单镜异常回退）。
3. **动态让路（不破单模型锁）与合格有效秒成本**：共享池高优批跑占池或排队 `>=6` 时，急单报批可切底层版本一致的同宗付费通道（严禁混用不同模型），非急单呈报「切付费 vs 等免费」二选一；片级选优按 `总实耗 ÷ 验收通过秒数`（仅比通过秒数 `>0` 者）。
4. **开工查池与付费预算**：开工实查实时目录、报价与队列；免费池过画质准入后 1 行报备直跑；一切付费调用（含试跑/超分/V2A）先报基准+封顶预算获批再跑，并发守 `settled + reserved_inflight + next_job_max_est <= cap_limit`。

## 三、热回退链与 10 大隐藏计费防雷

- **回退链**：高敏题材在 `storyboard.json` 预填 `fallback_models` 与 `fallback_prompt`（切 Veo 同步换无否定词版本；视频侧严格服从单模型例外与累计 3 抽上限）。错误分类与状态机见 [api-adapters.md](./api-adapters.md)。
- **10 类计费与参数陷阱（下单前实查 Schema 核对）**：
  1. 无原生音需求显式关音频开关（注意 `generate_audio` / `generate_audio_switch` / `audio` 异名）；
  2. R2V/编辑传参考视频常双边或 `2×` 计费，纯锁外观只传图；
  3. 超基础张数参考图逐张加价，不塞无关图；
  4. 漏传 `duration` 或传 `-1` 可触发默认长时长（10s/30s），接受 `duration` 时必显式传合法整数（`edit` 禁传时省略）；
  5. 服务端常默认 `1080P`/`2K` 且参数名/大小写各异（`quality`/`ratio`/大写 `720P`/`768P`/`1080P`），严禁暗留 `1080p+`；
  6. 预算按每独立镜满足模型最低秒数/离散档位（`4/6/8s`）逐镜实算，不按总时长均值漏算；
  7. **V2A 拟音与 `video/upscale` 仅在终剪锁帧后单次执行**，不给未裁切废片付费；
  8. **神经 TTS 拟真准入与起算门槛区分**：商业/带货口播严禁使用免费机械合成 TTS，付费前核实实时定价——如 **ElevenLabs V4 系列按实际字符计费（无 1,000 字符起算下限）**，而旧代模型（如 V2/V2.5）或部分服务商仍存在单次最低字符起算门槛（如 1,000 字符），拆碎短句前须核对对应型号计费规则；
  9. 核查默认水印开关（支持时显式 `enable_watermark=false`）及 `Flash`/`I2V` 无尾帧端点防误建 FL2V；
  10. 聚合目录可能存在模态错标或停服残留（如旧 Veo Fast/Quality 停服仅留 Lite），先查 Schema 并按需跑获批 1-Shot 核账。
