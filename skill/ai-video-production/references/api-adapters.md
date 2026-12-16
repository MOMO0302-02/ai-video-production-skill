# 通用 API 适配层、防双扣账本与零 API 手工交接

本手册定义 5 类执行通道接口、错误分类优先级、防重复扣费状态机与零 API 网页手工交接规范。

---

## 一、5 类执行通道与配置原则

支持单片混编多通道（例如 MCP 免费生图 + fal.ai 视频 + ElevenLabs 配音 + 本地 PyAV 合成）：
1. **聚合网关 HTTP API**（KIE / fal.ai / Replicate / HeyGen / Atlas Cloud）：读对应 Env Var，方便跨厂商回退。
2. **官方直连 API**（Gemini/Veo、OpenAI Images、Kling、MiniMax、Runway、ElevenLabs、Suno MCP）：一手最新参数与无中转加价。
3. **MCP 工具池**：直接读可用 MCP 工具与实时队列状态，落盘到工程独立子目录防串片。
4. **本地开源服务**（ComfyUI `localhost:8188`、本地 Wan/LTX、Faster-Whisper）：0 边际成本。
5. **零 API 网页手工模式**：无 API 时自动切 `MANUAL_GENERATION_BRIEF.md` 两阶段交接。

> **配置自洽**：生成 `provider_config.json` 时，`capability_bindings` 只引用当前 `providers` 中已声明的通道（或 `manual_webui`），不留悬空前缀；Key 只引用环境变量名，绝不写明文。

---

## 二、5 原语适配契约与错误判定优先级

所有执行器对齐 5 个原语：**`probe()`**（查鉴权/余额/队列/Schema）→ **`stage_asset(path, sha256)`**（按 `<project>/<video_id>/` 隔离上传并缓存 URL）→ **`submit()`** → **`poll()`** → **`fetch()`**。

- **业务码优先**：许多网关拦截或欠费时返回 HTTP `200` 但 JSON 里 `code != 0/200`，必须先检查 `business_code_path`。
- **5 类错误优先级（从高到低）**：
  1. `safety_policy`（语义含 `copyright / intellectual property / ip_violation / trademark / policy / moderation`——不用极短 `"ip"` 防误杀 `"clip"`）：0 重试直接切 `fallback_models` 与 `fallback_prompt`；
  2. `insufficient_credit`（402/余额不足）：立即触发批次预算熔断，停发后续任务；
  3. `rate_limit`（429）：尊重 `Retry-After` 或抖动退避重试；
  4. `transient_net`（5xx/连接超时）：带抖动有限退避重试（TLS 校验失败或 401/403 不重试）；
  5. `invalid_input`（其余 4xx 参数错误）：0 重试立即打印 Schema 差异修参数。
- **原子校验落盘**：产物下载先写 `<out_path>.tmp`，校验 HTTP 200、非空字节、非 HTML/JSON 错误体、魔数与媒体可解码性（I2V 核对第 0 帧相似度）后再 `os.replace()` 落盘并记 `output_sha256`。

---

## 三、主流后端差异速查

| 后端 | 提交与轮询模式 | 关键实操注意点 |
| :--- | :--- | :--- |
| **KIE** | `POST /api/v1/jobs/createTask` → `GET /api/v1/jobs/recordInfo?taskId=`（先验 `code==200`） | 限流 `<=20次/10s`（全局发单间隔 `>=0.55s`）；查余额 `/api/v1/chat/credit`；兼容 `resultUrls` 与字符串化 `resultJson`；参考图先传临时文件端点缓存 20h |
| **fal.ai** | `POST https://queue.fal.run/{model_id}` → 轮询 `status_url` → `response_url` | `Authorization: Key $FAL_KEY`；各 endpoint 首尾帧字段名不同，建单前实查文档 |
| **Replicate** | `POST /v1/models/{owner}/{name}/predictions` → 轮询 `urls.get` | `Authorization: Bearer $REPLICATE_API_TOKEN`；输出可能是单 URL 或列表 |
| **HeyGen** | `POST /v1/workflows/executions` → 轮询 `GET /v1/workflows/executions/{id}` | `X-Api-Key: $HEYGEN_API_KEY`；每 10s 轮询，可等 5–10 分钟 |
| **Gemini / Veo** | Gemini 生图同步；Veo 长耗时 Operation 轮询 | Veo 固定 `4/6/8s`；**Prompt 禁写 `no/don't/zero` 否定词** |
| **OpenAI Images** | `/v1/images/edits` 同步返回 JSON（`b64_json` / URL） | **禁传外部博主脸**；记得解码 `b64_json` 而非直接当二进制图写盘 |
| **Kling / MiniMax / Runway** | 异步 create → status 轮询（Kling 支持 API Key 与 JWT） | 与聚合网关参数/配额独立；Kling 必写静止收束终点 |
| **ElevenLabs / Suno** | ElevenLabs `/v1/text-to-speech/{voice_id}` 同步流；Suno 走官方 MCP 或网页/CC0 | ElevenLabs 锁 `voice_id` 并留辅音余量；Suno 强制开启 Instrumental |
| **ComfyUI 本地** | `POST /prompt` → `/history/{prompt_id}` → `GET /view`（传图 `/upload/image`） | 保存可复用 Workflow API JSON 注入 prompt、seed 与参考图 |

---

## 四、幂等防双扣账本（`job_ledger.json`）

以 `job_id + input_fingerprint_sha256`（含模型、Prompt、参数、参考图哈希）为主键：
1. **POST 前先写 `submitting`**；超时或断连未知结果立刻锁为 **`submission_unknown`**，重跑拒绝二次盲提交（核账确认后再放行）；
2. 目标文件存在且 `output_sha256` 一致 → `SKIP`；指纹变更（如返修）归档旧记录重新提交；
3. `queued/running/poll_paused` 且有 `remote_task_id` → 走 `RESUME_POLL` 恢复轮询；
4. 单镜最多 3 次尝试（`budget_guard.max_generation_attempts_per_shot`），并发遵循 `settled + reserved_inflight + job_max_est <= cap_limit`。

---

## 五、零 API 手工网页交接模式

无可用 API/MCP 时，按 [manual_webui_brief.template.md](../assets/templates/manual_webui_brief.template.md) 输出 `MANUAL_GENERATION_BRIEF.md`：
- **Phase 1（静帧）**：列出网页工具、参考图上传顺序、成品 Prompt 与精确保存路径 `keyframes/*.png` → 肉眼看图全过再生视频；
- **Phase 2（视频/音频）** & **Phase 3（本地回收）**：按精确路径保存 `clips/*.mp4` 与 `audio/*`，无缝接入 `assembly_spec.json` 本地剪辑、光学柔化、混音与 `postprod_kit.py probe`。
