# ai-video-production-skill

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

一个专注**电商与品牌短视频（并以通用底座预留扩展能力）**的独立 Skill 研发仓库。核心交付物是位于 [skill/ai-video-production/](skill/ai-video-production/) 的纯净、供应商无关、可跨客户端分发的 `ai-video-production` Skill。

---

## 核心特性（v1.5.0）

- **产品片爆款模板先找后做 + 双轨分流（v1.5.0）**：产品为主带货片彻底废弃“跨品类套用老账号历史原片”，开拍前强制跨 **TikTok、Instagram Reels、抖音、小红书（辅以 YouTube Shorts）** 检索热度最高的**同款（`exact_same_sku`）**或**同品类同机理（`same_category_mechanism`）**实拍爆款作为唯一结构模板，写入 `storyboard.json` 的 `benchmark_template` 与 `no_unauthorized_pixel_copy` 门禁（国内抖音/小红书模板出海时 100% 清零原水印、中文 UI 与原币种，仅 1:1 吸收钩子与动作骨架）；纯人设起号 / 品牌 IP 连续剧维持既有模板轨道，软带货期保留人设并嫁接单品爆款演示骨架。

- **工具链完全无关 + 自动探新汰旧**：不管使用者手头是聚合网关 API（KIE / fal.ai / Replicate / HeyGen）、官方直连 API（Google / OpenAI / Kling / MiniMax / Runway / ElevenLabs / Suno）、MCP 工具池、本地 ComfyUI、任意自定义 REST 接口，还是**零 API 的纯网页版工具（可灵/即梦/Midjourney/剪映网页版）**，均按同一套“能力抽象 → 四级选型与实时探新汰旧 → 5 原语适配 → 幂等账本 / 两阶段手工交接”跑通；遇新模型发布、关键参数/计费变化或同价汰旧自动联网查官方文档并在任务末递交更新/删旧补丁。
- **工业级防翻车工艺**：
  - 70% 首帧 + 30% 单镜 `2–5s` 微动/本地 0 帧硬切/真手机光学还原（禁用人为过锐化，先柔底片再叠锐字）；
  - 扁平星型母图锚定（防多跳色温漂移）、防否定句字面泄露、正版包装 2× 验字防白牌、单 SKU 纯净裁图防克隆、平铺↔对镜镜像手性与纯配乐闭口防对口型；
  - 6 大机械物理 FL2V 双帧锁 + 5–8cm 起手对准 + Gate 1 机械 6 项表 + 3 抽/2 连败止损；
  - 局部返修“全片横向 4 项扫表” + 确定性 Layer 1 技术探针 + 无剧透 Layer 2 盲审。
- **全品类、全制作形态与全球全市场覆盖（v1.2–v1.4）**：
  - 统一覆盖 **纯 AIGC、真人实拍、合规二创/混剪重构、实拍 + AI 混合流** 四大电商视频形态；
  - 5 大高难垂直品类专项（服饰 VTON、食品食欲感暖光例外、美妆试色与审核红线、家居大件尺度防微缩、**手办/潮玩/盲盒强 IP 路由与拆盒隔离**）；
  - 客单价分层脚本、商详 1:1 & 3:4 **静音主图视频**规范、投后核心指标（3s 留存 / 完播 / CTR / CVR）反推 0 成本改片矩阵；
  - **全球所有主流市场本地化规范**：中国大陆（抖音/千川、小红书、淘宝/天猫、视频号、《广告法》）、欧美澳新（TikTok/Meta/Amazon、FTC/`#ad`）、东南亚（TikTok Shop SEA/Shopee/Lazada 六国字形、Halal 红线、多国插头与 COD 留白）、日韩（《景品表示法》/《药机法》）、中东（阿语 RTL 连字与文化红线）及拉美（pt-BR/拉美西语）；
  - **12 大图像/视频模型家族避坑**（含 NB3 同价汰旧、FLUX 3 Klein、Kling 4.0 Flash 无尾帧红线、Runway Gen-4/4.5、HappyWan 2s 短镜/`edit`、PixVerse v6 / Vidu Q4 / Wan 3.0）与本地开源栈（ComfyUI / Wan 2.2 / LTX-2 `8n+1` / Faster-Whisper / Remotion），未实测项严守 `[待3镜沙盒自测]` 标注。
- **三层声明式数据契约**：`hero_refs.json`（真实资产锁定）→ `storyboard.json`（DAG 生成与合规/预算门禁）→ `assembly_spec.json`（0 成本本地无限次返修）。

---

## 目录结构

```text
ai-video-production-skill/
├── README.md                          # 英文主门面（English landing page）
├── README_CN.md                       # 中文完整说明（本文件）
├── AGENTS.md                          # 新开对话接棒总规与维护红线
├── CHANGELOG.md                       # 版本演进日志
├── skill/ai-video-production/         # ← 唯一纯净可分发真源
│   ├── SKILL.md                       # 精简总控入口（按需加载导航）
│   ├── references/                    # 10 份按需参考手册（单次仅挂 1–3 份防串味）
│   └── assets/                        # 7 份标准 JSON / Markdown 模板
├── evals/                             # 回归测试集与历次对照评估基准
│   ├── evals.json                     # 5 场景 45 项加严回归断言
│   └── runs/                          # iteration-1 / 2 / 3 基准与审阅页
├── tools/
│   ├── validate_skill.py              # 零第三方依赖全自动校验器
│   └── build_release.py               # 一键校验并打出 .zip 与 .skill 发行包
└── dist/                              # 本地打包输出（默认 gitignore）
```

---

## 快速命令（PowerShell / 任意 Python 3.10+）

### 1. 运行全自动校验（每次改完 Skill 必跑）
```powershell
python -X utf8 tools/validate_skill.py
```

### 2. 一键打包发行（生成 `.zip` 与 `.skill` 双格式）
```powershell
python -X utf8 tools/build_release.py --version 1.5.0
```
打包产物位于 `dist/`，保留顶层 `ai-video-production/` 目录层级：
- 解压 `.zip` 到任意客户端的 `skills/` 目录即可生效；
- 或将 `.skill` 直接导入支持 `.skill` 安装包的客户端。

---

## 回归评估实绩

基于 [evals/evals.json](evals/evals.json) 累计覆盖 **5 类高难实战场景、45 项加严断言**（`fal.ai` 机械带货、零 API 网站宣发矩阵、四坑翻车救援与私有 REST 探雷、国内多平台实拍混剪/静音主图/广告法/投后复盘、英德泰三语出海食品暖光/大件尺度/Runway 规范）：
- **Iteration 1（Eval 1–3，21 项断言）**：带 Skill `21/21 (100.0%)` vs 无 Skill 基线 `2/21 (9.5%)`（`+90.5%`），并通过隐含声明审计揪出 6 处微瑕疵；详见 [evals/runs/iteration-1/benchmark.md](evals/runs/iteration-1/benchmark.md)；
- **Iteration 2（Eval 1–3 加严至 27 项断言）**：带 Skill `27/27 (100.0%)` vs 无 Skill 基线 `3/27 (11.1%)`（`+88.9%`），6 项针对性打磨全部经 Python 自动化核验 0 违规通过。详见 [evals/runs/iteration-2/benchmark.md](evals/runs/iteration-2/benchmark.md)；
- **Iteration 3（Eval 4–5 新增 18 项专项断言）**：带 Skill `18/18 (100.0%)` vs 无 Skill 基线 `3/18 (16.7%)`（`+83.3%`），覆盖国内电商垂类、实拍混剪、静音商详、三语出海、Runway Gen-4.5 与 LTX-2。详见 [evals/runs/iteration-3/benchmark.md](evals/runs/iteration-3/benchmark.md)。

---

## 后续演进路线

1. **电商实战持续沉淀**：遇到新模型版本或新电商细分品类（如宠物活体、3C 拆机、直播切片）时，先通过 `/probe` 与 `/fix` 实测，确认规律后再追加原子条目，杜绝凭空编造规则。
2. **英文版参考手册（`references/*.md`）**：分阶段补齐 10 份深度手册的英文版，使英文主门面与内层手册保持一致。
3. **可选执行脚本扩展**：如后续高频批产需要开箱即用的本地工具，可在充分实测后按需向 `skill/ai-video-production/scripts/` 增补去业务化的通用 CLI（如确定性 QA 探针、A 档 2.0 光学与混音、Playwright 9:16 录屏器）。
4. **跨赛道插槽扩展**：保持电商为主线的同时，未来如需扩展 16:9 长科普、AI 漫剧或实拍精剪，统一以独立按需手册挂载，绝不破坏主控精简度。
