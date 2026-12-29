# 三级曲源路由、保鲜窗与版权分级

| 层级 | 来源与授权 | 门禁与定位 |
| :--- | :--- | :--- |
| **Tier 1** | 社媒热榜；仅明示商用归 `commercial_cleared`，余归 `organic_trending`/`license_unknown` | **`168h`** 保鲜按带时区 `collected_at` 算（缓存不刷新）；自然流热度抓手 |
| **Tier 2** | 自有/买断商用 AI 器乐或版权库；`commercial_cleared`（留凭据） | 剔节日曲；负相 `>3–4 dB` 衍生轨隔离；`reuse_family_id` 防重、精确 `track_id`+`sha256` 核权；投流主力 |
| **Tier 3** | 复检免版税/公域库；精确标 `license_name`（禁免费商曲统标 `CC0-1.0`） | 剔节日/噪音/高损轨；`pure_tone_ratio >= 0.55` 复核；矩阵分散兜底 |
| **按需补录** | 付费 AI 生曲或商用单曲（含同步与广告权） | 付费先批、入库过声学体检；仅前三层无合格曲启用 |

- 先硬过滤合格池，再按权重（`1.5 > 1.2 > 1.0`）可复现混池抽样；库存告急绝不放宽商用授权；公域免署名严筛 `license_name=="CC0-1.0"`。
- **`commercial_cleared`** 允全通道；**`organic_trending`** 仅 `organic_direct_mix`（必落 `mute_risk_level` 与 `clean_mix_path`，可附非占位 `standby_commercial_track_id`），投流硬拦；
  **`license_unknown`** 强制 `review_required`。
- **转投 5 步（禁原地秒换/二次叠音）**：① 正式预约商用曲 ② 从 `clean_mix_path` 重混 R128 ③ 跑 `mix-check` 与 AAC 实测 ④ 升版更新台账 ⑤ 核广告后台授权。
- **抓取 5 准则**：凭据走环境变量（禁签名 URL）；支持 `--dry-run`/`--max-calls`；缓存不刷 `collected_at`；下载核魔数/解码/去噪音；支持离线脱敏快照。
