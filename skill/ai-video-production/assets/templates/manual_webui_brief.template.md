# 手工网页版生成交接任务单（Zero-API Manual WebUI Brief）

> **使用说明**：本任务单专供**无 API / 使用网页版工具**（可灵、即梦、Runway、Midjourney、Suno、ElevenLabs、剪映等）的创作者。严格按 **Phase 1（静帧）→ 静帧眼检通过 → Phase 2（视频与音频）** 两阶段执行，并**务必按下方指定的精确文件名保存**，保存完毕后告知 Agent 即可无缝进入本地确定性剪辑、真手机光学还原与 Gate 2 质检。

- **视频编号**：`<video_id>`
- **目标画幅与时长**：`<9:16 / 1080×1920 / 目标时长 Xs>`
- **基准光源锚点**：`<如 5600K 冷白室内吸顶光，自然阴影，禁暖黄假光>`

---

## Phase 1：先生成全部首帧与尾帧（完成后暂停，提交 Gate 1 眼检！）

### 1. `<K01_closed_hero>`（★ 主首帧锚点）
- **推荐网页工具**：`<如 Nano Banana / Seedream / Midjourney / 任意支持多参考图的生图网页>`
- **参数设置**：画幅 `9:16`，清晰度 `1K+`
- **需上传参考图（按顺序）**：
  1. `assets/refs/<SKU>/03_folded_flat.jpg`（闭合/主视图）
  2. `assets/refs/<SKU>/04_retail_box.jpg`（零售包装盒）
- **一键复制 Prompt**：
  ```text
  <粘贴完整 6 层英文/中文 Prompt>
  ```
- **精确保存路径**：`production/<video_id>/keyframes/K01_closed_hero.png`
- **自检要点**：<轮廓比例 / 2×放大核字与露脸 2× 验五官 / 闭合态 / 5–8cm 起手位 / 无 AI 假光>

### 2. `<K01_open_last>`（复用主首帧锚定同房光照！）
- **需上传参考图（按顺序）**：
  1. `production/<video_id>/keyframes/K01_closed_hero.png`（★ 先等第 1 张验收通过再上传！）
  2. `assets/refs/<SKU>/02_open_angle.jpg`
- **一键复制 Prompt**：
  ```text
  <粘贴 Prompt>
  ```
- **精确保存路径**：`production/<video_id>/keyframes/K01_open_last.png`

---

## Phase 2：首帧全过 Gate 1 后，再生成单镜视频与音频

### 1. `<V01_unfold_fl2v>`
- **推荐网页工具**：`<如 可灵 Kling 网页版 / 即梦 / Hailuo / Veo / Runway>`
- **模式与开关**：`首尾帧模式 (FL2V)` ｜ 时长 `4–5s` ｜ 分辨率 `720p+` ｜ **原生音频：关闭（OFF）**
- **上传首帧**：`production/<video_id>/keyframes/K01_closed_hero.png`
- **上传尾帧**：`production/<video_id>/keyframes/K01_open_last.png`
- **一键复制 Prompt**：
  ```text
  <粘贴单镜微动作 + 物理锁句 Prompt>
  ```
- **已核验商用授权素材遭误拦截时备选工具**：`<如切 MiniMax 海螺 / 可灵网页版（仅限合法授权且合规素材误伤时切换；授权缺失或确属违规须立即硬停，严禁换工具绕行）>`
- **精确保存路径**：`production/<video_id>/clips/V01_unfold_fl2v.mp4`
- **止损红线**：单镜最多生成 3 次；同一部位连翻 2 次立刻停抽并回报 `/fix` 改方案。

### 2. 配音、BGM 与可选音效（按需）
- **配音（TTS / 真人录音）**：保存至 `production/<video_id>/audio/vo_main.mp3`（本地后期经辅音安全裁切输出 `production/<video_id>/audio/vo_main_tight.wav`）
  - 文案：`<粘贴去广告腔定稿口播>`
- **纯音乐 BGM（Suno 网页版开 Instrumental / CC0 曲库）**：保存至 `production/<video_id>/audio/bgm_lofi.mp3`
  - 风格词：`<粘贴纯音乐风格与负向词>`
- **可选实录/CC0 拟音（Foley）**：如有则保存至 `assets/sfx/<name>.wav`

---

## Phase 3：本地回收检查清单（放齐文件后回复“素材已就位”）
- [ ] `keyframes/` 全部文件齐备并已通过 Gate 1 眼检
- [ ] `clips/` 全部单镜视频已按精确文件名保存
- [ ] `audio/` 配音（`vo_main.mp3`）与 BGM（`bgm_lofi.mp3`）已保存（按需）
- [ ] `assets/web_recordings/` 真实网页录屏（按需）与 `assets/benchmarks/<video_id>/` 对标模板（产品片）已就位
