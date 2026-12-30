# 三级曲源、授权硬闸与防撞冷却

> 模板见 `assets/templates/bgm_{catalog,allocation}.template.json`；调度、并发锁与错误码由 `scripts/bgm_kit.py` 执行并自描述返回。

## 一、三级曲库、`168h` 保鲜与投流硬拦

- **Tier 1（自然流热榜）**：仅明示商用归 `commercial_cleared`，余归 `organic_trending`/`license_unknown`；**`168h`** 保鲜按带时区 `collected_at` 算（缓存不刷新）。
- **Tier 2（自有/买断商用）**：`commercial_cleared`（留凭据），剔节日与负相 `>3–4 dB` 轨；投流主力。
- **Tier 3（免版税/公域）**：精确标 `license_name`（禁免费商曲统标 `CC0-1.0`），剔节日/噪音/高损，`pure_tone_ratio>=0.55` 复核；仅前三层无曲时获批补录付费商用纯器乐。
- **授权分级与转投 5 步**：`commercial_cleared`（凭据全备设 `spark_ads_eligible:true`）全通道可用；
  `organic_trending` 仅 `organic_direct_mix`（必落 `mute_risk_level`+`clean_mix_path`，可附仅参考、不占位预锁的 `standby_commercial_track_id`），投流硬拦 `PAID_ADS_LICENSE_BLOCKED`（禁承诺 10 秒原地秒换）；
  `license_unknown` 标 `review_required`。转投 5 步（禁原地秒换/二次叠音）：① 台账预约商用曲 ② 从 `clean_mix_path` 重混 R128 ③ `mix-check`+AAC 复测 ④ 升版更新台账 ⑤ 核广告后台授权。
- **抓取准则**：凭据走环境变量（禁签名 URL）、支持 `--dry-run`/`--max-calls`、缓存不刷 `collected_at`、验魔数去噪音、支持离线快照。

## 二、双索引、多键防重、`336h` 冷却与并发锁

- **双索引+7 步过滤**：授权按精确 `track_id`+`sha256`；
  防重按 `track_id`/`sha256`/`reuse_family_id`/文件名并集，账号剥 `#` 去零大写（`##007==7`）。
  硬过滤：① `active` ② 剔 `is_holiday` ③ Tier 1 `<=168h` ④ 投流仅 `commercial_cleared`+`spark_ads_eligible` ⑤ 越界抛 `OFFSET_OUT_OF_RANGE`（禁回退 `0.0s`/循环）⑥ 同号永久排除 ⑦ 跨号 **`336h`（14
  天）**冷却（禁硬编码兜底曲）。
- **周策略、抽样与 WAL**：`max_organic_accounts_per_week`(`1|2|3`，默认 `1`) 仅双方 `organic_direct_mix`+`commercial_cleared` 走 `<168h` 周窗，TK↔IG 豁免须互认 **`pair_proof`**+`video_sha256`（禁传递配对）。
  Tier 权重(`1.5>1.2>1.0`)+`random.Random(seed)`；`reserved→committed→published`（`committed`/`published` 永不过期且必传实时 `--catalog`）；
  写操作与 `scaffold` 共用 `os.link` 锁（Windows 权限受限 Fail-Closed 禁删锁），`allocate-batch` 全有或全无；坏账本抛 `INVALID_LEDGER` 禁覆写，重放冲突抛 `REQUEST_ID_CONFLICT`。
