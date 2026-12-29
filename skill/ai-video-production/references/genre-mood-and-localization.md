# 全球市场曲风、显式角色与季节隔离

> 各国截单与披露见 [localization-cn-and-global.md](./localization-cn-and-global.md) §§一/二。

## 一、市场曲风速查

| 市场 | 适配曲风 | BPM | 避雷 |
| :--- | :--- | :---: | :--- |
| **北美（US/CA）** | 独立流行、干净 Hip-Hop/Trap-Lite、Lo-Fi/吉他 | `92–126` | 过时尤克里里拍手、密集说唱压口播 |
| **英联邦（GB/AU/NZ）** | 克制电子脉冲、轻 UK Garage、原声独立流行 | `96–122` | 夸张美式铜管与高频欢呼 |
| **西欧（FR/DE/ES）** | 极简都市律动、Soft House、通透原声 | `90–118` | 轰头过压舞曲、廉价卡通音 |
| **拉美（MX/BR）** | 现代流行、轻 Reggaeton/拉丁打击乐 | `100–128` | 慢吞无钩子、高频打击压语速 |
| **东南亚（SEA）** | 明快流行、前 2s 入拍节奏钩子 | `108–132` | 前奏 `>4s` 致划走 |
| **东亚（JP/KR/CN）** | City-Pop、精致轻流行、细腻钢琴/Lo-Fi | `88–120` | 刺耳电音配美妆、低频轰鸣 |
| **中东（MENA）** | 纯器乐流行、克制中东打击乐、质感电子 | `92–118` | 敏感外语歌词、宗教节庆禁忌 |

## 二、品类情绪、显式 `role` 与节日硬隔离

- **品类与 `role`（禁按文件名猜）**：痛点小家电用 `bgm_instrumental`（`108–124 BPM`，留空 `300Hz–3kHz`）；美妆家居穿搭用 `bgm_instrumental`/`ambient_bed`（`85–105 BPM`）；
  快节奏开箱用 `hero_hook`（`115–130 BPM`）；含唱词标 `bgm_with_vocals` 强制深闪避；`sfx_bed` 表底层声景；**`silent_pdp`/纯 ASMR/无乐口播禁塞 BGM**。
- **季节隔离**：节日曲必标 `is_holiday: true`（`excluded_holiday`）默认硬过滤；仅有效节前窗 + `--allow-holiday` 放行对应节日，过截单立即切回常态并释放未发队列。

## 三、AI 纯器乐扩库简报（仅 Tier 1–3 无合格曲时启用）

1. 开工前实拉当日音频目录、单价与 24h 成功率（`live_model_probe.json`，`<=24h`），Top 3 比选并报封顶获批再调（禁模仿在世艺人/受保护曲名）。
2. 简报 6 要素：市场情绪、时长 `>=35–45s`、BPM/拍号、乐器层次、**显式 `instrumental only, no vocals, no lyrics`**、中频留白自然收尾。
3. 生成后过 `audit-catalog` 并留存商用权属证明，方可标 `commercial_cleared` 入 Tier 2。
