# 副歌切点、闪避、三段音频 QA 与市场曲风

> 声学检测由 `scripts/bgm_kit.py`（`audit-catalog`/`detect-hook`/`mix-check`）执行；L1/L2/L3 异构听审见 [qa-and-postprod.md](./qa-and-postprod.md) §二（L3 标 `HUMAN_LISTENING_REQUIRED`）。

## 一、副歌、分级闪避与三段音频 QA

- **副歌与三轴越界**：`detect-hook` 报 `hook_start_sec`+`confidence`（`low` 必人工听检）；核原曲/视频/授权窗三轴，越界抛 `OFFSET_OUT_OF_RANGE`。
- **分级闪避**：纯器乐(`has_vocals=false`) 闪避 **`-5.5~-6.0 dB`**(`20ms` RMS，`0.65/0.14`)；带人声(`has_vocals=true`) **`-8.0~-10.0 dB`** + **`300Hz–3kHz` 口袋 EQ(`-2.5~-4.0 dB`)**；
  头 `50–80ms` 淡入、尾 `1.0–1.8s` 淡出、`45Hz` 高通；VO 间隙 `-56~-48 dBFS` Room Tone(`stereo_corr<0.70`)；`organic_direct_mix` 必留 `clean_mix.wav`。
- **三段 QA**：① **入库(`audit-catalog`)** 魔数/双声道/分声道独立 RMS（禁 `(L+R)/2` 掩盖负相），`mono_fold_loss_db` `>3.0 dB` 复核、`>4.0 dB` 隔离，单声道拷贝 `>0.985` 预警/`>0.9995` 阻断，
  `pure_tone_ratio>=0.55` 复核，`45ms` 短蜂鸣（`25–250ms`）检测，拒 `NaN/Inf`，三态分储，
  锁 `44100/48000Hz` 分析采样率 ② **终混(`mix-check --stage final_mix`)** 两遍 R128 **`[-16,-14] LUFS`**（越 `[-20,-12]` 硬失败）、
  编码前 **`<= -3.5 dBTP`** ③ **AAC 终验(`--stage post_aac`)** 实测 `.mp4` **`<= -2.0 dBTP`** 并单声道试听。

## 二、7 市场曲风、显式 `role`、季节隔离与 AI 扩库

- **7 市场 BPM 与避雷**：**北美** 独立流行/Trap-Lite/Lo-Fi(`92–126`，避尤克里里/密说唱)；**英联邦** 克制电子/轻 UK Garage/原声(`96–122`，避夸张铜管)；
  **西欧** 极简都市/Soft House(`90–118`，避轰头舞曲)；**拉美** 现代流行/轻 Reggaeton(`100–128`，避慢无钩)；**东南亚** 明快前 2s 入拍(`108–132`，避前奏 `>4s`)；
  **东亚** City-Pop/钢琴 Lo-Fi(`88–120`，避刺耳电音)；**中东** 纯器乐流行/克制打击(`92–118`，避敏感歌词/宗教禁忌)。
- **显式 `role` 与节日（禁猜文件名）**：小家电 `bgm_instrumental`(`108–124`)；美妆穿搭 `bgm_instrumental`/`ambient_bed`(`85–105`)；开箱 `hero_hook`(`115–130`)；唱词 `bgm_with_vocals`；底噪 `sfx_bed`；
  **`silent_pdp`/纯 ASMR/无乐口播禁 BGM**。节日曲 `is_holiday:true` 默认硬过滤，仅有效窗+`--allow-holiday` 放行，过截单立即切常态。
- **AI 补录简报（Tier 1–3 无曲时）**：拉 `<=24h` `live_model_probe.json` Top 3 获批预算再调（禁仿在世艺人/受保护曲名）；
  写明市场情绪、`>=35–45s`、BPM、乐器、**`instrumental only, no vocals, no lyrics`**、中频留白，生成后过 `audit-catalog` 留权属入 Tier 2。
