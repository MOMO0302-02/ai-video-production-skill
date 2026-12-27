# 手工网页版生成交接任务单（Zero-API Manual WebUI Brief）

> **使用说明**：专供网页版工具（可灵、即梦、Runway、Midjourney、Suno、ElevenLabs、剪映等）创作者。
> 按 **Phase 1（静帧）→ 肉眼看图通过 → Phase 2（视频与音频）** 执行，按精确文件名保存以接本地后期与 `postprod_kit.py probe`。

- **视频编号**：`<video_id>` ｜ **画幅与时长**：`<9:16 / 1080×1920 / Xs>` ｜ **基准光源**：`<如 5600K 冷白吸顶光>`
- **产前门禁与单模型锁**：已核真品参考图、同平台高热对标（`bench_norm.mp4` + `benchmark_template.json`）与预算审批（含网页积分消耗）。
  - **本片锁定单一 AI 视频模型**：`<model_name>`（跨镜不混模，失败禁静默退化 Ken Burns）

---

## Phase 1：生成全部首帧与尾帧（看图过关再生视频）

### 1. `<K01_closed_hero>`（★ 主首帧锚点）
- **网页工具**：`<如 Nano Banana / Seedream / Midjourney>` ｜ `9:16` / `1K+`
- **按顺序上传参考图**：`1. assets/refs/<SKU>/03_folded_flat.jpg` ｜ `2. assets/refs/<SKU>/04_retail_box.jpg`
- **Prompt**：
  ```text
  <粘贴完整 6 层 Prompt>
  ```
- **保存路径**：`production/<video_id>/keyframes/K01_closed_hero.png`
- **自检**：轮廓比例 / `2×` 验字与露脸 / 闭合态 / 5–8cm 起手位 / 无 AI 假光

### 2. `<K01_open_last>`（复用 `K01` 锚定同房光照）
- **按顺序上传参考图**：`1. production/<video_id>/keyframes/K01_closed_hero.png` ｜ `2. assets/refs/<SKU>/02_open_angle.jpg`
- **Prompt**：
  ```text
  <粘贴 Prompt>
  ```
- **保存路径**：`production/<video_id>/keyframes/K01_open_last.png`

---

## Phase 2：单镜视频与音频

### 1. `<V01_unfold_fl2v>`
- **工具与开关**：`<锁定支持 FL2V 的单一主力模型，如 Kling 4.0 Keyframe / MiniMax H3 / Seedance 2 Mini / Veo 3.1 Lite FL2V>` ｜ `首尾帧 (FL2V)` ｜ `<合法档位，如 4s/5s>`
  - **分辨率与开关**：默认 `720p`（MiniMax H3 `768P`；无密字可 `480p/540p` + 终剪单次 `1080P`；未批禁直出 `1080p+`）｜ **原生音频：关闭** ｜ **水印：关闭**
- **首帧 / 尾帧**：`keyframes/K01_closed_hero.png` → `keyframes/K01_open_last.png`
- **Prompt**：
  ```text
  <粘贴单镜微动作 + 物理锁句 Prompt>
  ```
- **保存路径**：`production/<video_id>/clips/V01_unfold_fl2v.mp4`（单镜最多 3 抽，同位连翻 2 次停抽改方案）

### 2. 配音、BGM 与 Foley（按需）
- **配音**：原始导出保存 `production/<video_id>/audio/vo_main.mp3`，裁紧气口并转 48kHz WAV 为 `production/<video_id>/audio/vo_main_tight.wav`（与 `assembly_spec.json` 对齐，实核扣尾卡静默后语速）
- **BGM（Suno 开 Instrumental / CC0）**：保存 `production/<video_id>/audio/bgm_lofi.mp3`
- **实录/CC0 Foley**：保存 `assets/sfx/<name>.wav`

---

## Phase 3：回收核对
- [ ] `keyframes/` 与 `clips/` 文件名对齐、逐镜核对第 0 帧与参考图一致（无错图/串图、无静态 Ken Burns 凑数）
- [ ] 核实全片仅使用单一 AI 视频模型且生成档位合规；如启用 V2A 拟音或 `1080P` 超分，均在终剪锁帧后单次执行并做 `2×` 验字
- [ ] `audio/`、`assets/web_recordings/` 与 `assets/benchmarks/<video_id>/` 已就位，成片跑通：
  `python -X utf8 scripts/postprod_kit.py probe deliverables/<video_id>/01_final.mp4 --spec production/<video_id>/assembly_spec.json`
