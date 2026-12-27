# 3 步生产流程、爆款基准与局部返修

> 日常默认直接产出、轻量验片；命中**复杂机械 FL2V、高客单（`>=$50/¥300`）、强 IP 露脸、跨国多语母片或批量自动化**时开启完整三层 JSON 与多视角复核。

## 一、Step 1：产前定基与爆款找法

0. **形式先判**：先判短视频、纯静图（转 `ai-image-production`）或视频+图文双发（共享 `hero_refs` 各自验收）。
1. **先海外近期热品 + 真同款实拍对标 → 再锁 1:1 真同款在售货源**：
   - 禁照搬旧排期预填商品；开拍前先在目标国社媒与电商锁近期热品及真同款 `>=10k` 实拍对标，再反找在售 **1:1 真同款详情直链**（外形/反光/刻字位/配件一致）；无真同款或死链立即换品。
   - 用无水印原图（常规 `>=600px`，密字 `>=1000px`），提炼 `visual_lock_anchors`；保标与 `2×` 验字见 [craft-realism-and-physics.md](./craft-realism-and-physics.md) §一。
2. **产前账号对标 + 社媒高热爆款与结构锁（先锁对标，再出 `K01`）**：
   - **先拆结构**：锁原片真人占比（平铺/手拿禁塞模特）、房间数、光线与字幕样式，去假光见 [craft-realism-and-physics.md](./craft-realism-and-physics.md) §一。
   - **双锚定与禁空签**：先锁账号对标，`K01` 前抓目标单品高热对标、归一化 `bench_norm.mp4`（含黑帧/黑边扫描）并填 `benchmark_template.json`；证据齐备才置 `PASS`，禁事后补凑或同源造假。
   - **同平台社媒优先（TT / IG Reels / FB Reels / YT Shorts）**：检近 90 天（冷门 180 天）竖屏实拍，**已知播放硬底线 `>=10k`（目标 `>=50k` 或 `>=1k` 赞）**，`exact_same_sku` 优先于同机理。
   - 淘汰 `<10k`、黑边套壳、含黑帧、图文轮播、`>50%` 怼脸口播与无关品；遇登录墙切已登录浏览器**暂停等人工扫码**（禁绕过/降级）。
   - 仅海外缺位才回退国内高热参考（`>=10k` 或隐播等效互动）并 **100% 清零原像素/水印/UI/币种本地重拍**。
   - **评论痛点与双冷熔断**：提炼 1–2 个评论痛点入 `0–3s` 钩子；双端无合格对标置 `cold_sku_swap_candidate=true` 停拍换品。
   - **1:1 对标复刻逐帧骨架 6 条门禁**：
     1. 锁《逐帧骨架与几何坐标表》，保真实宽高比、裁原尾卡，禁擅改核心玩法或删拍点。
     2. 先锁货源直链与 `>=600px` 锚图再出 `K01`；原创避克隆不降级妆造与布景质感。
     3. 高难动作原生生成，禁 2D 硬贴与脚底悬空；接力控头顶极差 `<=16px`、鞋底 `<=10px`，标题锁单坐标；规律 3D 球/UI/轨道交代码算（3D 单位向量防极点黑叉），切场卡鼓点零重叠。
     4. 防抖位移 ROI 排除贴字区（漂移 `<=2px`）；定格变装用 `stop_motion_replica`（见 [qa-and-postprod.md](./qa-and-postprod.md) §一）。
     5. 卡点对齐底鼓瞬态；编码前/后真峰值复测见 [qa-and-postprod.md](./qa-and-postprod.md) §四。
     6. 交付前跑 `review-sheet` 左对标右终片审（见 [qa-and-postprod.md](./qa-and-postprod.md) §二），硬拦提前看镜、标题跳位、脚底悬空与穿帮。
3. **7 维本地化与单模型预算**：
   - `K01` 前按 [localization-cn-and-global.md](./localization-cn-and-global.md) 定稿七维与 WPM；按 [capability-routing.md](./capability-routing.md) §二锁单模型、`upscale_plan` 并报预算获批开工。

## 二、Step 2：先图后片、反假动态与后期顺序

1. **先锁 `K01` 再批产**：验真 `K01`（见 [craft-realism-and-physics.md](./craft-realism-and-physics.md) §一/§三）通过后放 `ref[0]` 批产 `K02..KN`；首帧瑕疵原地重出。
2. **单物理事件 + 防串图 + 禁 Ken Burns**：
   - 按模型最低时长生成并裁为 `2–5s` 单连续动作（逆向拆镜）；上传按 `<project>/<video_id>/<shot_id>_<media_sha256>` 隔离；强制核 `clip_f0_vs_kf` 第 0 帧与手部畸变。
   - 单镜失败须拆镜/调 Prompt 或按 [capability-routing.md](./capability-routing.md) §二例外审批回退，**禁静默降级 Ken Burns**。
3. **合成前 1:1 唯一动态审计与快筛**：
   - 每个新节拍绑独立动态片段（禁静帧冒充或跨文案复用），逐镜抽 12–16 帧查末段漂移，硬切 `0.00s`、相邻景别拉开 `>=15%` 或态变，微瑕优先平移裁窗。
4. **后期顺序**：
   - 0 帧硬切 → 仅 AI 素人镜 26mm 柔化 → 叠安全区花字 → 终剪锁帧后单次 V2A/超分 → 两遍 R128 混音与幽灵人声排查；
   - PyAV 色度避坑、音频压峰与 `silent_pdp` 校验细则见 [qa-and-postprod.md](./qa-and-postprod.md) §一/§四。

## 三、Step 3：探针验片、Wave 1–3 返修与洁净交付

1. **机检 + 眼检**：跑 `postprod_kit.py probe` 与 `review-sheet` 并过双模型盲审（见 [qa-and-postprod.md](./qa-and-postprod.md) §二），核录屏三一致与 `2×` 验字后放行。
2. **Wave 1–3 局部返修与差异驱动复审**：
   - Wave 1 改清单/文案/日期；Wave 2 重裁/重渲花字；Wave 3 重拍缺陷单镜（保单模型且计入 3 抽上限），替换后横查 **包装外观/底座配件/尺码参照/内部余件**。
   - 差异类型驱动复审边界见 [qa-and-postprod.md](./qa-and-postprod.md) §二（禁因 `$0` 跳过高危项核验）。
3. **止损与错题**：单镜/整片止损线见 [capability-routing.md](./capability-routing.md) §二（整片终审 `<=2` 轮）；同坑跨独立任务第 2 次复发记错题台账（剥离商品名）。
4. **洁净交付与原子同步**：打回旧版立即移出待发区；返修升版必原子同步 **① 包/目录版本与期号 ② 清单头尾版本与词数/引用 ③ 实际 BGM 文件名（静音标无）④ 负责人与目标区链接**。
