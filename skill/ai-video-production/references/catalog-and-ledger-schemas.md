# 目录、台账语义契约与错误码

> 模板见 [bgm_catalog.template.json](../assets/templates/bgm_catalog.template.json) 与 [bgm_allocation.template.json](../assets/templates/bgm_allocation.template.json)；CLI 见 `bgm_kit.py --help`。

## 一、核心不变量

- `freshness_window_hours=168`、`cross_account_cooldown_hours=336`；带时区 ISO-8601，缓存不刷 `collected_at`。
- 精确标 `license_name`（禁普通免费商曲标 `CC0-1.0`）；仅 `commercial_cleared` 且凭据全备可设 `spark_ads_eligible: true`（`standby_commercial_track_id` 不占位）；缺凭据拒商用。
- **双索引分离**：授权按精确 `track_id`+`sha256` 防副本抢注；防重按 `track_id`/`sha256`/`reuse_family_id`/文件名并集。
- `role` 显式声明（`bgm_instrumental`/`bgm_with_vocals`/`ambient_bed`/`sfx_bed`/`hero_hook`）；`transition` 进 `committed`/`published` 必传 `--catalog`；
  坏账本/缺键/矛盾 ID 报 `INVALID_LEDGER` 禁覆写；重放参数冲突报 `REQUEST_ID_CONFLICT`。

## 二、错误码速查

| 错误码 | 处置 |
| :--- | :--- |
| `OFFSET_OUT_OF_RANGE` / `NO_ELIGIBLE_TRACK` | 调偏移或换长曲禁回退 `0.0s`；查 `details.rejections` 扩库 |
| `INVALID_LEDGER` / `REQUEST_ID_CONFLICT` | 先修备份禁覆写；对齐重放参数或换 `request_id` |
| `LOCK_TIMEOUT` / `CATALOG_REQUIRED` / `REVOKED` | 退避重试禁删锁；补实时 `--catalog` 或重选 |
| `CLEAN_MIX_PATH_REQUIRED` / `INVALID_PAIR_PROOF` / `STALE_TIER1_EXCEEDED_168H` | 补 `clean_mix.wav`、匹配 `video_sha256` 或刷新 Tier 1 |
| `NON_FINITE_AUDIO_SAMPLES` / `MONO_FOLD_LOSS_BLOCK` / `STEREO_MONO_COPY_FAIL` | 含 `NaN/Inf`、负相 `>4.0 dB` 或单声道 `>0.9995` 隔离 `quarantined` |
| `TRUE_PEAK_EXCEEDS_LIMIT` / `LUFS_HARD_FAIL` / `SHORT_BEEP_DETECTED` | 超 `-3.5/-2.0 dBTP`、越 `[-20,-12] LUFS` 或 `45ms` 短蜂鸣重混耳检 |
