# API 适配层、防双扣账本与零 API 交接

> 通道模板见 [provider_config.template.json](../assets/templates/provider_config.template.json)。支持跨模态混编，终片 AI 视频仍守**单片单模型锁**。

## 一、5 类通道与 5 原语

- **通道**：① 聚合网关（KIE/fal/Replicate/HeyGen，提交前实查目录/Schema）② 官方直连 ③ MCP 池（禁塞旗舰 IP/复杂物理/高帧率）
  ④ 本地开源（ComfyUI/Wan/LTX）⑤ 零 API 手工单。`capability_bindings` 只引已声明通道，凭据仅走环境变量。
- **原语流**：`probe()` → `stage_asset(path, sha256)` → `submit()` → `poll()` → `fetch()`。远端路径含 `<project>/<video_id>/<shot_id>_<media_sha256>` 防串图；先验 HTTP 200 内嵌 `business_code_path`。
- **原子落盘**：先写 `.tmp`，核 HTTP 200、非空、魔数、可解码与 **`clip_f0_vs_kf`** 第 0 帧一致性后再 `os.replace()`。

## 二、错误分类优先级与防双扣账本

1. **`safety_policy`**（`copyright`/`intellectual property`/`trademark`/`policy`/`moderation`，避 `"ip"` 误杀 `"clip"`）：0 重试，改 `fallback_prompt` 或拆镜，仅单模型例外获批切 `fallback_models`。
2. **`insufficient_credit`**（402）：立即熔断。
3. **`rate_limit`**（429）：确认未扣费后按 `Retry-After` 退避。
4. **`transient_net`**（5xx/超时）：仅连接超时与只读 `poll`/`fetch` 有限重试；**付费 `POST` 超时锁 `submission_unknown`，查明前禁重投**（TLS/401/403 不重试）。
5. **`invalid_input`**（其余 4xx）：0 重试，核 Schema。
- **幂等账本**：主键 `job_id + input_fingerprint_sha256`；POST 前写 `submitting`；哈希命中 `SKIP`，已有 `remote_task_id` `RESUME_POLL`；
  单镜 `<=3` 抽/同位 2 连败停抽；并发守 `settled + reserved_inflight + job_max_est <= cap_limit`。

## 三、主流后端注意点

| 后端 | 关键差异 |
| :--- | :--- |
| **KIE** | 查 `/api/v1/models` 与 Schema 核字段异名/默认值/水印；先验 `code==200`；`<=20次/10s`；兼容 `resultUrls` 与字符串化 `resultJson` |
| **fal / Replicate / HeyGen** | fal `Authorization: Key` 各端点首尾帧异名；Replicate 兼容单值/列表；HeyGen 10s 轮询可达 5–10m |
| **Gemini / Veo / OpenAI / Kling / MiniMax / 11Labs** | Veo 禁否定词；OpenAI Images 禁外部人脸并解码 `b64_json`；Kling `Flash-Keyframe` 无尾帧；11Labs 锁 `voice_id`；Suno 强制 Instrumental |
