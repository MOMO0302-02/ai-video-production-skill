# 副歌检测、闪避与三段音频 QA

> 声学计算由 `scripts/bgm_kit.py`（`detect-hook` / `mix-check` / `audit-catalog`）执行。

## 一、副歌检测与分级闪避

- `detect-hook` 报 `hook_start_sec` 与 `confidence`（`low` 必人工听检）；核原曲/视频/授权窗三条轴，越界硬抛 `OFFSET_OUT_OF_RANGE`。
- **纯器乐（`has_vocals=false`）**：VO 闪避 **`-5.5 ~ -6.0 dB`**（`20ms` RMS，起/释音 `0.65/0.14`）；
  **带人声（`has_vocals=true`）**：**`-8.0 ~ -10.0 dB`** + **`300Hz–3kHz` 口袋 EQ（`-2.5 ~ -4.0 dB`）**。
- 头 `50–80ms` 淡入、尾 `1.0–1.8s` 淡出、`45Hz` 高通；VO 间隙铺 `-56 ~ -48 dBFS` Room Tone（`stereo_corr < 0.70`）；`organic_direct_mix` 必留 `clean_mix.wav`。

## 二、三段分层 QA 与 L1/L2/L3 听审

1. **原曲入库（`audit-catalog`）**：魔数/双声道/分声道独立 RMS；`mono_fold_loss_db` `>3.0 dB` 复核、`>4.0 dB` 隔离；单声道拷贝 `>0.9995` 阻断；`pure_tone_ratio >= 0.55` 复核；
   离线剔噪音轨与 `45ms` 短蜂鸣；授权/声学/终混三态分储；拒 `NaN/Inf`，短音频禁静默放行。
2. **母带终混（`mix-check --stage final_mix`）**：两遍 EBU R128 **`[-16, -14] LUFS`**（越 `[-20, -12]` 硬失败），编码前真峰值 **`<= -3.5 dBTP`**。
3. **AAC 后终验（`mix-check --stage post_aac`）**：必实测 `.mp4` 确认 `[-16, -14] LUFS` 且未舍入 **`<= -2.0 dBTP`**，单声道试听防削波。
4. **L1/L2/L3 异构听审**：L1 须异模型家族双审（与制作方及彼此均异族）顺序短接 + 三段探针；L2 零历史盲听；L3 标 `HUMAN_LISTENING_REQUIRED`；缺陷分 `p0_issues`/`p1_issues`/`minor_notes`。
