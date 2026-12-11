# 通用 API 适配层与多后端执行规范（Provider-Agnostic Layer）

本手册把视频生产执行层从任何单一供应商中彻底解耦。**不管使用者拥有哪种 API、聚合网关、MCP 服务、本地 ComfyUI、私有中转接口，甚至完全没有 API 只有网页版工具，都遵循同一套 5 原语契约与幂等状态账本。**

---

## 一、五类后端模式总览与自动探测顺序

启动任务时，先按以下维度识别用户环境并选择执行通道（支持同一条视频**混编多个通道**，例如：MCP 免费生图 + fal.ai 生视频 + ElevenLabs 配音 + 本地 PyAV/FFmpeg 合成）：

| 通道类型 | 典型代表 | 探测方式 | 典型优势 |
| :--- | :--- | :--- | :--- |
| **1. 聚合网关 HTTP API** | KIE、fal.ai、Replicate、HeyGen、Atlas Cloud 等 | 环境变量（`KIE_API_KEY` / `FAL_KEY` / `REPLICATE_API_TOKEN` / `HEYGEN_API_KEY` 等） | 一个 Key 调多家模型，最方便跨厂商回退 |
| **2. 官方直连 API** | Google Gemini/Veo、OpenAI Images/Sora、Kling Official、MiniMax、Runway、ElevenLabs、Suno | 对应官方 Env Var（`GEMINI_API_KEY` / `OPENAI_API_KEY` / `KLING_API_KEY` / `MINIMAX_API_KEY` / `RUNWAYML_API_SECRET` / `ELEVENLABS_API_KEY`） | 一手最新模型与完整参数、无中转加价 |
| **3. MCP 工具池桥接** | 多账号共享生图/生视频 MCP、聚合网关 MCP 或任意自定义媒体生成 MCP | 检查当前 Agent 会话可用 MCP 工具列表与池状态 | 免写 HTTP 脚手架，可享免费/多账号池自动调度 |
| **4. 本地算力 / 开源服务** | ComfyUI（`localhost:8188`）、本地 Wan/LTX、Faster-Whisper、本地 TTS | 探测本地端口心跳或本机 CLI 可执行性 | 0 边际成本、极强可控性（ControlNet/LoRA）、隐私数据不出本机 |
| **5. 零 API 网页手工模式** | 可灵/即梦/Runway/Midjourney/海螺/Suno/剪映网页版 | 无可用生成 API/MCP，或用户指定手动生成 | **零门槛通用兜底**，仍可 100% 享用方法论、分镜排雷、本地后期与 QA 体系 |

> **自定义未知 API 与配置自洽原则**：若用户使用的是文档未列出的小众网关、企业私有代理或新发布平台，直接复制 [provider_config.template.json](../assets/templates/provider_config.template.json)，填入 URL、鉴权头、请求体字段映射、状态轮询路径与产物提取路径即可复用同一协议。**生成具体项目的 `provider_config.json` 时，`capability_bindings` 必须只引用当前文件 `providers` 节点中真实已声明且用户实际拥有的后端（可附加 `manual_webui` 兜底），严禁残留未定义的其他网关前缀（悬空引用）；尚未通过 `/probe` 3 镜沙盒的新接口，应先隔离在 `video.sandbox_probe`（标 `sandbox_probe_only: true`），验完再晋升至生产主力槽位。**

---

## 二、统一适配器 5 原语契约（Adapter Contract）

无论手写临时调用脚本、封装工具类，还是由 Agent 逐步调用工具，所有生成后端都必须对齐这 5 个标准原语：

1. **`probe()` —— 能力与鲜度探查**
   - 检查鉴权、余额（若接口支持）、实时队列负载；对支持 Schema 发现的网关（如 KIE `/api/v1/models/{model}/schema`、Replicate OpenAPI、ComfyUI `/object_info`），**启动前自动拉取入参字段名与枚举值**，杜绝猜参数报错。
2. **`stage_asset(local_path, sha256)` —— 参考图自动就位与去重缓存**
   - 不同后端对参考图格式要求截然不同，统一在提交前转换并做 **SHA-256 本地缓存**：
     - 需公网/临时 CDN URL（如 KIE `file-base64-upload`、fal storage、Kling/MiniMax URL 模式）：上传并缓存 `{sha256: {url, expires_at}}`（例如 24h 临时链设 20h TTL 复用，高并发按 `<project>/<video_id>/` 隔离远端路径防同名串图）。
     - 需 Base64 / Data URI / Multipart（OpenAI / Gemini / Replicate 部分模型）：直接本地编码读取。
     - 需本地路径（MCP / ComfyUI `/upload/image`）：直接传合规路径或上传至本地 input 目录。
3. **`submit(canonical_job)` —— 标准任务翻译与建单**
   - 将 `storyboard.json` 中的抽象参数（`aspect_ratio`、`duration_s`、`resolution`、`generate_audio`、`first_frame`、`last_frame`、`refs[]`）翻译为目标接口私有字段。
   - **同步接口**（如 OpenAI Images、ElevenLabs TTS）直接流式/二进制落盘并返回 `succeeded`；**异步接口**返回 `remote_task_id`。
4. **`poll(remote_task_id)` —— 状态机归一化与错误分类**
   - 把各家五花八门的状态码（`state`/`status`/`successFlag`）统一归一化为 4 态：`queued | running | succeeded | failed`。
   - 失败时必须把异常归入 5 个标准错误类，并**按明确优先级判定**（优先匹配响应体中的 `safety_policy` 关键词，再按 HTTP 状态码归类——避免当审核拦截与参数错误同返回 HTTP `400/422` 时被误判成 `invalid_input`）：
     1. `safety_policy`（最高优：命中版权/IP/安全审核关键词）：**0 重试，立即切换 `fallback_models` 与 `fallback_prompt`**；
     2. `insufficient_credit`（402 / 余额不足关键词）：触发预算熔断并保存账本暂停，绝不继续提交后续任务；
     3. `rate_limit`（429）：尊重 `Retry-After` 或退避 `2–5s` 重试；
     4. `transient_net`（5xx / 超时 / SSL / 连接抖动）：3–7 级指数退避重试（`1, 2, 3, 5, 8, 12, 15s`）；
     5. `invalid_input`（其余 4xx 参数/尺寸/分辨率错误）：立即快速失败并打印 Schema 差异。
5. **`fetch(artifact_ref, out_path)` —— 防过期原子落盘与校验**
   - 云端产物 URL 往往很快过期，拿到即立刻下载；**一律先写 `<out_path>.tmp` 再原子 `rename/replace` 替换**，防断网产生半截坏文件；落盘后立即记下文件字节数、SHA-256，并对 I2V 视频校验第 0 帧与输入首帧一致性（防串图）。

---

## 三、主流后端关键差异速查（防踩坑对照）

| 后端 | 提交与轮询模式 | 参考图输入 | 关键实操注意点 |
| :--- | :--- | :--- | :--- |
| **KIE** | `POST /api/v1/jobs/createTask` → 轮询 `GET /api/v1/jobs/recordInfo?taskId=`；先验顶层 `code==200` | 先走上传端点换临时 URL（20h TTL 缓存） | 限流 `<=20次/10s`（提交间隔 `0.3–0.7s`）；查余额 `/api/v1/chat/credit` 与 Schema `/api/v1/models/{model}/schema`；兼容 `resultUrls` 与字符串化 `resultJson`；Seedance 务必显式 `generate_audio=false` |
| **fal.ai** | 队列模式 `POST https://queue.fal.run/{model_id}` → 轮询 `status_url` → 拉 `response_url` | `fal.storage` 上传或公网 URL / Data URI | Auth 头 `Authorization: Key $FAL_KEY`；不同模型（Seedance / Kling / Veo / MiniMax）路径与首尾帧字段名各异，建单前务必查对应 endpoint schema |
| **Replicate** | `POST /v1/models/{owner}/{name}/predictions`（可加 `Prefer: wait` 短等）→ 轮询 `urls.get` | 公网 URL / Files API / Data URI | Auth 头 `Authorization: Bearer $REPLICATE_API_TOKEN`；下载产物注意检查是单个 URL 还是数组 |
| **HeyGen Gateway** | `POST /v1/workflows/executions`（`workflow_type="GenerateVideoNode"`）→ 轮询 `GET /v1/workflows/executions/{id}` | `reference_image_url` / `tail_image_url` | Auth 头 `X-Api-Key: $HEYGEN_API_KEY`；每 10s 轮询，单次最长允许 5–10 分钟 |
| **Google Gemini / Veo 官方** | Gemini 图像同步返回；Veo 走长耗时 Operation 轮询 | Inline Base64 或 Files API | 注意部分模式下 Veo 可能强制 8s 输出（需本地裁 3–5s）；Veo 提示词禁用 `no/don't` 否定词 |
| **OpenAI 官方** | Images API 同步返回；Sora 异步任务轮询 | Multipart / Base64 / Reference ID | 强人脸提示勿传外部博主脸做参考；异常信息注意脱敏不回显 Key |
| **Kling / MiniMax / Runway 官方** | 各自异步 create → task status 轮询（Kling 常用 JWT 签名；MiniMax/Runway Bearer Token） | URL 或 Base64（依接口） | 与聚合网关（如 fal/KIE 上的同名模型）参数名与配额**完全独立**，严禁混用请求体；Kling I2V 必写静止收束终点 |
| **ElevenLabs (TTS)** | `POST /v1/text-to-speech/{voice_id}` 同步返回音频流 | 文本 + `voice_settings` | 固定 `voice_id` 保持系列人声统一；先用短句核对语速与气口再批产；本地静音压缩保留轻辅音余量 |
| **MCP 工具池** | Agent 读 `storyboard.json` / `handoff_jobs.json` → 调 MCP 提交与等待 → 回填落盘路径到账本 | 本地相对/绝对路径 | 指定专属隔离输出目录（如 `production/<video_id>/keyframes/`），若工具默认落到共享目录则**落盘后立即移入项目目录防串片** |
| **ComfyUI 本地** | `POST /prompt` 提交工作流 JSON → 轮询 `/history/{prompt_id}` → `GET /view` 取图/片 | `POST /upload/image` | 提前保存可复用 Workflow API JSON 模板，用占位节点 ID 注入 prompt、seed、ref_image 与分辨率 |

---

## 四、幂等断点续传账本（`job_ledger.json`）与安全底线

### 1. 绝不重复扣费的执行状态机
每次发起批量生成，在视频工程目录维护原子落盘的 `job_ledger.json`（每条任务以 `job_id + input_fingerprint(sha256)` 为主键）：
- **重跑检查规则**：
  1. 目标文件已存在且 SHA-256 校验通过 → `SKIP`（0 成本跳过）；
  2. 状态为 `submitted` / `running` 且存在 `remote_task_id` → 优先 `RESUME_POLL` 回收结果，**严禁直接重提交导致双重扣费**；
  3. 仅状态为 `pending` 或可重试失败时才新提交，且受单镜 `<= 3` 次与总预算上限 `cap_cost` 硬熔断约束。
- **凭据绝对安全**：所有 API Key 仅从环境变量或系统安全凭据读取；**严禁写入任何项目文件、Prompt、日志或账本**；报错日志输出前对 Key 做正则脱敏（`[REDACTED_KEY]`）。

---

## 五、零 API 用户的“手工网页版交接模式”（First-Class Manual Mode）

当使用者**没有任何付费 API 或 MCP**（只有可灵、即梦、Runway、Midjourney、Suno、ElevenLabs、剪映等网页版免费/会员额度）时，本系统绝不降级成“随便给点建议”，而是按标准工程交接闭环执行：

1. **自动生成交接任务单**：依据 [manual_webui_brief.template.md](../assets/templates/manual_webui_brief.template.md) 输出 `production/<video_id>/MANUAL_GENERATION_BRIEF.md`，按 **Phase 1 静帧 →（用户回传 Gate 1 眼检）→ Phase 2 视频/音频** 分阶段列出：
   - 每镜推荐的网页工具、画幅/时长/音频关闭开关；
   - 要上传的精确本地参考图路径（含主首帧锚点顺序）；
   - 一键可复制的原生英文/中文 Prompt；
   - **必须保存的精确目标文件名**（如 `keyframes/K01.png`、`clips/V01.mp4`、`audio/vo_main.mp3`）。
2. **两阶段回收衔接**：
   - 用户先放好 `keyframes/` 文件 → Agent 立刻执行 Gate 1 静态检查（核字、核脸、核机械 6 项），全过后再让用户去网页生成 `clips/`，避免白浪费网页积分。
   - 用户放齐 `clips/` 与 `audio/` 后 → **直接无缝接管本地确定性合成（`assembly_spec.json`）、真手机光学还原、广播级混音与 Gate 2 技术/视觉质检**，最终交付质量与全自动 API 管线完全一致。
