# 通用 API 适配层与多后端执行规范（Provider-Agnostic Layer）

本手册把视频生产执行层从任何单一供应商中彻底解耦，并作为**全部 5 类错误判定优先级、HTTP 200 业务码检查、幂等状态机与安全落盘校验的唯一真源（SSOT）**。

---

## 一、五类后端模式总览与自动探测顺序

启动任务时，先按以下维度识别用户环境并选择执行通道（支持同一条视频**混编多个通道**，例如：MCP 免费生图 + fal.ai 生视频 + ElevenLabs 配音 + 本地 PyAV/FFmpeg 合成）：

| 通道类型 | 典型代表 | 探测方式 | 典型优势 |
| :--- | :--- | :--- | :--- |
| **1. 聚合网关 HTTP API** | KIE、fal.ai、Replicate、HeyGen、Atlas Cloud 等 | 环境变量（`KIE_API_KEY` / `FAL_KEY` / `REPLICATE_API_TOKEN` / `HEYGEN_API_KEY` 等） | 一个 Key 调多家模型，最方便跨厂商回退 |
| **2. 官方直连 API** | Google Gemini/Veo、OpenAI Images、Kling Official（API Key / JWT）、MiniMax、Runway、ElevenLabs、Suno MCP | 官方 Env Var / MCP（`GEMINI_API_KEY` / `OPENAI_API_KEY` / `KLING_API_KEY` / `MINIMAX_API_KEY` / `RUNWAYML_API_SECRET` / `ELEVENLABS_API_KEY`） | 一手最新模型与完整参数、无中转加价 |
| **3. MCP 工具池桥接** | 多账号共享生图/生视频 MCP、聚合网关 MCP 或任意自定义媒体生成 MCP | 检查当前 Agent 会话可用 MCP 工具列表与池状态 | 免写 HTTP 脚手架，可享免费/多账号池自动调度 |
| **4. 本地算力 / 开源服务** | ComfyUI（`localhost:8188`）、本地 Wan/LTX、Faster-Whisper、本地 TTS | 探测本地端口心跳或本机 CLI 可执行性 | 0 边际成本、极强可控性（ControlNet/LoRA）、隐私数据不出本机 |
| **5. 零 API 网页手工模式** | 可灵/即梦/Runway/Midjourney/海螺/Suno/剪映网页版 | 无可用生成 API/MCP，或用户指定手动生成 | **零门槛通用兜底**，仍可 100% 享用方法论、分镜排雷、本地后期与 QA 体系 |

> **自定义未知 API 与配置自洽原则**：直接复制 [provider_config.template.json](../assets/templates/provider_config.template.json) 并填入 URL、鉴权头、请求/响应字段映射。**生成具体项目的 `provider_config.json` 时，`capability_bindings` 必须只引用当前文件 `providers` 节点中真实已声明且用户实际拥有的后端（可附加 `manual_webui` 兜底），严禁残留悬空前缀；未通过 `/probe` 3 镜沙盒的新接口统一先隔离在 `video.sandbox_probe`（`sandbox_probe_only: true`），3 镜达标后再晋升至生产槽位。**

---

## 二、统一适配器 5 原语契约（Adapter Contract）

无论临时脚本、工具类还是 Agent 分步调用，所有后端都必须对齐这 5 个标准原语：

1. **`probe()` —— 能力与鲜度探查**
   - 检查鉴权、余额（若接口支持）、实时队列负载；对支持列表/Schema 发现的接口（如网关模型目录、Replicate OpenAPI、ComfyUI `/object_info`），**启动前按官方文档或列表接口核对入参字段名与枚举值**，杜绝猜参数报错。
2. **`stage_asset(local_path, sha256)` —— 参考图自动就位与去重缓存**
   - 上传并维护 `{sha256: {url, expires_at}}` 缓存（例如 24h 临时链设 20h TTL，高并发按 `<project>/<video_id>/` 隔离远端路径防同名覆盖串图）；需要 Base64/Data URI/Multipart 或本地 `/upload/image` 的后端按对应格式编码提交。
3. **`submit(canonical_job)` —— 标准任务翻译与建单**
   - 把 `storyboard.json` 抽象参数翻译为目标接口字段。
   - **提交先写前置状态**：发起 POST 建单**之前**先写入 `job_ledger.json` 为 `submitting`；同步接口（如 OpenAI Images 返回 JSON `b64_json`/URL 或 ElevenLabs 返回音频流）落盘校验后记 `succeeded`；异步接口拿到 `remote_task_id` 记为 `queued/running`；**若提交超时或断连未知结果，记为 `submission_unknown`——严禁未查清就二次盲重提交导致双倍扣费**。
4. **`poll(remote_task_id)` —— 业务码优先检查、9 态归一化与 5 类错误分级**
   - **先查业务响应体再看 HTTP 状态码**：许多网关在余额不足/风控拦截时仍返回 HTTP `200` 但 JSON 里带 `code != 0/200` 或错误信息，**必须先按 `response_mapping.business_code_path` 检查业务码，再判定状态**。
   - 归一化状态为 9 态：`pending | submitting | submission_unknown | queued | running | succeeded | failed | poll_paused | canceled`（其中单轮轮询超上限进入 **`poll_paused`**，人工/断点续传可直接从 `remote_task_id` 恢复轮询而不重扣费）。
   - **5 类错误严格判定优先级（从高到低，避免 HTTP 400/422 吞掉审核拦截）**：
     1. `safety_policy`（最高优：命中语义关键词如 `copyright / intellectual property / ip_violation / trademark / policy / moderation`——**不用极短模糊子串 `"ip"` 免误杀 `"clip"/"script"`**）：**区分真违规 vs 误伤**：若素材存在未授权侵权或平台红线问题 **立即硬停**；仅当确认已获合法授权/合规且属模型对常规人物/IP 的误拦截时，**0 重试秒切 `fallback_models` 与 `fallback_prompt`**；
     2. `insufficient_credit`（402 / 余额或积分不足业务码）：触发预算熔断并保存账本暂停，绝不继续提交后续任务；
     3. `rate_limit`（429）：尊重 `Retry-After` 或加抖动退避重试；
     4. `transient_net`（5xx / 临时连接超时）：有上限的带抖动指数退避重试（`1, 2, 4, 8, 12s` 等，**注意：TLS 证书校验失败或 401/403 鉴权错误禁止无意义重试**）；
     5. `invalid_input`（其余 4xx 参数/尺寸/分辨率错误）：立即快速失败并打印 Schema 差异修参数，不重试烧钱。
5. **`fetch(artifact_ref, out_path)` —— 防过期原子落盘与内容校验**
   - 拿到产物链接立刻下载（防临时链接过期）；先写 `<out_path>.tmp`，**校验 HTTP 200、非空字节、MIME/文件头魔数及媒体可解码性（I2V 同时校验第 0 帧与输入首帧相似度防串图）**，全部通过后才原子 `os.replace()` 落盘并记录 `output_sha256`（注意 OpenAI Images 默认返回含 `b64_json` 或 URL 的 JSON，需解析解码而非直接当作二进制流落盘）。

---

## 三、主流后端关键差异速查（防踩坑对照）

| 后端 | 提交与轮询模式 | 参考图输入 | 关键实操注意点 |
| :--- | :--- | :--- | :--- |
| **KIE** | `POST /api/v1/jobs/createTask` → 轮询 `GET /api/v1/jobs/recordInfo?taskId=`；先验顶层 `code==200` | 先走上传端点换临时 URL（20h TTL 缓存） | 限流 `<=20次/10s` → **全局发单间隔 `>=0.55s` 配合账户级滑动窗口限流**；查余额 `/api/v1/chat/credit`，参数以官方文档为准；兼容 `resultUrls` 与字符串化 `resultJson`；Seedance 务必显式 `generate_audio=false` |
| **fal.ai** | 队列 `POST https://queue.fal.run/{model_id}` → 轮询 `status_url` → `response_url` | `fal.storage` 上传或公网 URL / Data URI | Auth 头 `Authorization: Key $FAL_KEY`；不同模型首尾帧字段名各异，建单前查对应 endpoint 官方文档 |
| **Replicate** | `POST /v1/models/{owner}/{name}/predictions` → 轮询 `urls.get` | 公网 URL / Files API / Data URI | Auth 头 `Authorization: Bearer $REPLICATE_API_TOKEN`；产物可能是单 URL 或数组 |
| **HeyGen Gateway** | `POST /v1/workflows/executions` → 轮询 `GET /v1/workflows/executions/{id}` | `reference_image_url` / `tail_image_url` | Auth 头 `X-Api-Key: $HEYGEN_API_KEY`；每 10s 轮询，单次可允许 5–10 分钟 |
| **Google Gemini / Veo 官方** | Gemini 图像同步；Veo 走长耗时 Operation 轮询 | Inline Base64 或 Files API | Veo 官方输出固定 `4/6/8s`（多参/FL2V 常 `8s`，需本地裁剪）；Veo 禁写 `no/don't` 否定词 |
| **OpenAI 官方** | Images API 同步返回 JSON（`b64_json`/URL） | Multipart / Base64 / Reference ID | 禁传外部博主脸；异常脱敏不回显 Key；注：Sora 2 已于 `2026-09-24` 下线 |
| **Kling / MiniMax / Runway 官方** | 异步 create → status 轮询（Kling 支持新版 API Key 与传统 JWT；MiniMax/Runway Bearer） | URL 或 Base64（依接口） | 与聚合网关（fal/KIE 同名模型）参数与配额**完全独立**；Kling I2V 写静止收束终点 |
| **ElevenLabs / Suno** | ElevenLabs `POST /v1/text-to-speech/{voice_id}` 同步流；**Suno 走官方 MCP（如 `suno.com/mcp`）或网页版/CC0**（无公开标准官方 REST） | 文本 + `voice_settings` / 纯音乐描述与 `negative_tags` | ElevenLabs 锁 `voice_id` 保统一并做辅音安全裁切；Suno 强制勾选/开启纯音乐 Instrumental，入库前筛正弦率 |
| **MCP 工具池** | Agent 读 `storyboard.json` → 调 MCP 提交等待 → 写入 `job_ledger.json` | 本地相对/绝对路径 | 输出隔离到 `production/<video_id>/inbox/` 或 `keyframes/`；若默认落共享目录则校验后立即移入项目目录防串片 |
| **ComfyUI 本地** | `POST /prompt` → `/history/{prompt_id}` → `GET /view` | `POST /upload/image` | 保存可复用 Workflow API JSON 模板，注入 prompt、seed、ref_image 与分辨率 |

---

## 四、幂等断点续传账本（`job_ledger.json`）与并发安全底线

### 1. 绝不重复扣费的执行状态机
每次发起批量生成，在视频工程目录维护原子落盘的 `job_ledger.json`（每条任务以 `job_id + input_fingerprint_sha256` 为主键）：
- **重跑恢复规则**：
  1. 目标文件存在且 `output_sha256` 校验通过 → `SKIP`（0 成本跳过）；
  2. 状态为 `queued` / `running` / `poll_paused` 且存在 `remote_task_id` → **必须走 `RESUME_POLL` 恢复轮询**，严禁新建提交；
  3. 状态为 `submission_unknown` → 先查近邻远端列表或人工确认未生成后才可重发；
  4. 仅 `pending` 或可重试失败允许新提交，且严格受单镜 `<= 3` 次（`budget_guard.max_generation_attempts_per_shot`）及并发预算预留硬公式 `settled + reserved_inflight + job_max_est <= cap_limit` 硬熔断约束。
- **凭据绝对安全**：所有 API Key 仅从环境变量或系统安全凭据读取；**严禁写入任何项目文件、Prompt、日志或账本**；报错日志输出前对 Key 做正则脱敏（`[REDACTED_KEY]`）。

---

## 五、零 API 用户的“手工网页版交接模式”（First-Class Manual Mode）

当使用者**没有任何付费 API 或 MCP**（只有可灵、即梦、Runway、Midjourney、Suno、ElevenLabs、剪映等网页版免费/会员额度）时，按标准工程交接闭环执行：

1. **自动生成交接任务单**：依据 [manual_webui_brief.template.md](../assets/templates/manual_webui_brief.template.md) 输出 `production/<video_id>/MANUAL_GENERATION_BRIEF.md`，严格按 **Phase 1 静帧 →（用户回传 Gate 1 眼检）→ Phase 2 视频/音频 → Phase 3 本地回收** 分阶段列出推荐工具、开关、上传参考图顺序、原生 Prompt 与**精确保存文件名**。
2. **两阶段回收衔接**：
   - Phase 1 `keyframes/` 到齐 → Agent 立刻执行 Gate 1 静态检查（核字、核脸、核机械 6 项），全过后再放行 Phase 2 视频生成，省积分不浪费；
   - Phase 2/3 素材放齐后 → 无缝接入 `assembly_spec.json` 确定性后期、真手机光学还原、广播级混音与 Gate 2 质检。
