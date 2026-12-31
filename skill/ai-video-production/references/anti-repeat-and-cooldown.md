# 配乐授权、防撞冷却、副歌闪避与三段音频 QA

> 模板见 `assets/templates/bgm_{catalog,allocation}.template.json`；调度/锁/检测由 `scripts/bgm_kit.py`（`audit-catalog`/`detect-hook`/`allocate-batch`/`mix-check`）执行并自描述返回；
> L1–L3 听审见 [qa-and-postprod.md](./qa-and-postprod.md)。

## 一、三级曲库、`168h` 保鲜、投流硬拦与防撞

- **Tier 1–3**：T1 自然流热榜（明示商用归 `commercial_cleared`，余 `organic_trending`/`license_unknown`，**`168h`** 保鲜按带时区 `collected_at` 算）；T2 自有/买断商用主力；
  T3 免版税/公域（精标 `license_name` 禁统标 `CC0-1.0`）。
- **授权与转投 5 步**：`commercial_cleared`（凭据全备 `spark_ads_eligible:true`）全通道可用；
  `organic_trending` 仅 `organic_direct_mix`（必落 `mute_risk_level`+`clean_mix_path`/`clean_mix.wav`，可附不占位参考 `standby_commercial_track_id`），投流硬拦 `PAID_ADS_LICENSE_BLOCKED`（禁原地秒换/二次叠音）。
  转投：① 预约商用曲 ② 从 `clean_mix_path` 重混 R128 ③ `mix-check`+AAC 复测 ④ 升版更新台账 ⑤ 核广告后台授权。
- **防撞与台账**：授权按 `track_id`+`sha256`；防重按 `track_id`/`sha256`/`reuse_family_id`/文件名并集，账号剥 `#` 去零大写。
  硬滤：`active`、剔 `is_holiday`（仅有效窗+`--allow-holiday` 放行）、T1 `<=168h`、投流仅商用、越界抛 `OFFSET_OUT_OF_RANGE`（禁回退 `0.0s`/循环）、同号永久排除、跨号 **`336h`（14天）**（禁硬编码兜底曲）。
- **周策略与原子账本**：`max_organic_accounts_per_week`(`1|2|3` 默 `1`) 仅双边 `organic_direct_mix`+`commercial_cleared` 走 `<168h` 周窗，TK↔IG 豁免须互认 **`pair_proof`**+`video_sha256`（禁传递）；
  `reserved→committed→published`（`allocate-batch` 全有或全无），坏账本抛 `INVALID_LEDGER` 禁覆写，重放冲突抛 `REQUEST_ID_CONFLICT`。抓曲凭据走环境变量并支持 `--dry-run`/`--max-calls`。

## 二、副歌闪避、三段音频 QA、7 市场与 AI 扩库

- **副歌与闪避**：`detect-hook` 报 `hook_start_sec`+`confidence`（`low` 必人工听），三轴（原曲/视频/授权窗）越界抛 `OFFSET_OUT_OF_RANGE`。
  纯器乐(`has_vocals=false`) 闪避 **`-5.5~-6.0 dB`**(`20ms` RMS，`0.65/0.14`)；带人声 **`-8.0~-10.0 dB`** + **`300Hz–3kHz` EQ(`-2.5~-4.0 dB`)**；
  淡入 `50–80ms`、淡出 `1.0–1.8s`、`45Hz` 高通；VO 间隙 `-56~-48 dBFS` Room Tone(`stereo_corr<0.70`)。
- **三段 QA**：① **入库(`audit-catalog`)** 魔数/分声道独立 RMS，`mono_fold_loss_db` `>3.0` 复核/`>4.0 dB` 隔离，单声道拷贝 `>0.985` 警/`>0.9995` 拦，`pure_tone_ratio>=0.55` 复核，`45ms` 短蜂鸣检测，拒 `NaN/Inf`
  ② **终混(`mix-check --stage final_mix`)** 两遍 R128 **`[-16,-14] LUFS`**（越 `[-20,-12]` 失败）、编码前 **`<= -3.5 dBTP`** ③ **AAC 终验(`--stage post_aac`)** 实测 `.mp4` **`<= -2.0 dBTP`** 并单声道试听。
- **7 市场 BPM 与显式 `role`**：北美 独立流行/Lo-Fi(`92–126`)；英联邦 克制电子/原声(`96–122`)；西欧 极简/Soft House(`90–118`)；拉美 现代流行/轻 Reggaeton(`100–128`)；
  东南亚 前 2s 入拍(`108–132`)；东亚 City-Pop/钢琴(`88–120`)；中东 纯器乐(`92–118`，避敏感词)。
  小家电 `bgm_instrumental`(`108–124`)；美妆穿搭 `bgm_instrumental`/`ambient_bed`(`85–105`)；开箱 `hero_hook`(`115–130`)；**`silent_pdp`/纯 ASMR/无乐口播禁 BGM**。
- **AI 补录简报（T1–T3 无曲时）**：`<=24h` `live_model_probe.json` 获批再调（禁仿艺人/曲名），注明市场、`>=35–45s`、BPM、**`instrumental only, no vocals, no lyrics`**、中频留白，过 `audit-catalog` 留权属入 T2。
