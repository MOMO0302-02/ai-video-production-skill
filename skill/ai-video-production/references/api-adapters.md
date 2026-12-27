# 通用 API 适配层、防双扣账本与零 API 手工交接

> 通道与手工单结构见 [provider_config.template.json](../assets/templates/provider_config.template.json) 与 [manual_webui_brief.template.md](../assets/templates/manual_webui_brief.template.md)。
> 本卡保留错误优先级、防双扣账本与后端差异要点。

## 一、5 类通道与自洽边界

支持单片跨模态混编（视频仍守**单片单 AI 视频模型锁**）：
- ① **聚合网关**（KIE/fal/Replicate/HeyGen）：提交前实时查目录与 Schema；
- ② **官方直连 API**；
- ③ **MCP 工具池**：先过画质/物理准入，禁把旗舰 IP/复杂物理/高帧率塞低配池；
- ④ **本地开源**（ComfyUI/Wan/LTX/Faster-Whisper）；
- ⑤ **零 API 手工单**：无可用 API/MCP 时自动切三阶段手工交接单。
- `capability_bindings` 仅引用已声明通道，凭据只引用环境变量名，严禁明文落盘。

## 二、5 原语、错误优先级与原子落盘

- **原语流**：`probe()` → `stage_asset(path, sha256)` → `submit()` → `poll()` → `fetch()`。
  - 远端素材名含 `<project>/<video_id>/<shot_id>_<media_sha256>` 防并发串图；先验 HTTP 200 内嵌 `business_code_path`。
- **错误分类优先级（高→低）**：
  1. **`safety_policy`**（`copyright`/`intellectual property`/`trademark`/`policy`/`moderation`，避短串 `"ip"` 误杀 `"clip"`）：0 重试；优先改 `fallback_prompt` 或拆镜，仅单模型例外获批才切 `fallback_models`。
  2. **`insufficient_credit`**（402/欠费）：立即熔断停发。
  3. **`rate_limit`**（429）：确认未扣费后按 `Retry-After` 与抖动退避重试。
  4. **`transient_net`**（5xx/超时）：仅连接/DNS 超时与只读 `poll`/`fetch` 可有限重试；**付费 `POST` 提交未知即锁 `submission_unknown`，查明前严禁重投**（TLS/401/403 不重试）。
  5. **`invalid_input`**（其余 4xx）：0 重试，核对接口 Schema 差异。
- **原子落盘与首帧核验**：先写 `.tmp`，核 HTTP 200、非空、非错误页、魔数与完整解码。
  - I2V/FL2V 须记录 **`clip_f0_vs_kf`** 第 0 帧对照证据并通过后再 `os.replace()` 落盘。

## 三、主流后端差异速查

| 后端 | 关键实操注意点 |
| :--- | :--- |
| **KIE** | 建单前查 `/api/v1/models` 与 `/models/{model}/schema` 核字段异名（`quality`/`ratio`/大写 `1080P`）、默认值与水印开关；先验 `code==200`；限流 `<=20次/10s`；兼容 `resultUrls` 与字符串化 `resultJson` |
| **fal.ai / Replicate / HeyGen** | fal `Authorization: Key` 各端点首尾帧字段名不同；Replicate 兼容单 URL/列表；HeyGen 每 10s 轮询可达 5–10m |
| **Gemini / Veo / OpenAI Images** | Veo 固定 `4/6/8s` 且**禁否定词**；OpenAI Images **禁传外部博主脸**并注意解码 `b64_json` |
| **Kling / MiniMax / ElevenLabs / Suno / ComfyUI** | Kling 必写静止收束终点，`Flash-Keyframe` 无尾帧；ElevenLabs 锁 `voice_id`；Suno 强制 Instrumental；ComfyUI 复用 Workflow API JSON |

## 四、幂等防双扣账本语义

- 以 `job_id + input_fingerprint_sha256` 为主键：POST 前先写 `submitting`，超时/断连锁 **`submission_unknown`** 拒绝重提。
- 目标文件哈希匹配即 `SKIP`，指纹变更归档重投；已有 `remote_task_id` 走 `RESUME_POLL`。
- 单镜累计 `<=3` 抽、同位 2 连败停抽（跨模不重置）；并发守 `settled + reserved_inflight + job_max_est <= cap_limit`。
