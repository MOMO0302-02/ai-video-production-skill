<h1 align="center">🎬 ai-video-production-skill</h1>

<p align="center">
  面向 AI Coding Agent 的供应商无关<strong>电商与品牌短视频</strong>端到端生产 Skill。
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong> · <a href="CHANGELOG_CN.md">更新日志</a> · <a href="https://github.com/MOMO0302-02/ai-video-production-skill/releases">发行版下载</a>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-v0.10.12--beta-orange" />
  <img alt="Stage" src="https://img.shields.io/badge/stage-Beta%20公测-yellow" />
  <img alt="Tests" src="https://img.shields.io/badge/严格测试-802%2F802%20全过-brightgreen" />
  <img alt="Evals" src="https://img.shields.io/badge/评测集-8%20场景%20%7C%2070%20断言%20%2B%2016%20路由题-brightgreen" />
  <img alt="SKILL.md" src="https://img.shields.io/badge/SKILL.md-46%20行-informational" />
</p>

---

让 AI 从写脚本、找爆款对标、锁商品首帧、选模型生成到剪辑质检，一条龙产出**真品不跑偏、不假光穿帮、可直接发片的电商短视频与动态商详主图**。兼容聚合网关 API、官方直连 API、MCP 工具池、本地 ComfyUI 开源栈及零 API 网页版工具。

唯一可分发真源位于 [skill/ai-video-production/](skill/ai-video-production/)，开箱支持 Magpie、Cursor、OpenCode 及各类兼容 Agent Skills 规范的客户端。

## 电商三件套分工边界

| 视频与内容交付物 | 负责的 Skill |
| :--- | :--- |
| 带货短视频、视频关键帧（`K01..Kn`）、视频封面、静音动态商详主图 MP4、换装与实拍混剪 | **`ai-video-production`** *(本仓库)* |
| 独立纯静态商品图（纯白底主图、场景主图、静态商详套图、纯静图轮播、活动海报） | [`ai-image-production`](https://github.com/MOMO0302-02/ai-image-production-skill) |
| 背景音乐选曲、商用授权拦截、多账号防撞曲冷却、人声闪避混音与音频质检 | [`ai-bgm-production`](https://github.com/MOMO0302-02/ai-bgm-production-skill) |
| 团队内部运营系统、自定义审批发布流与私有接口 | 团队自有私域 Skill |

> 纯静态商品图请交 `ai-image-production`；配乐选曲与版权管理请搭 `ai-bgm-production`。静音动态主图、纯 ASMR/拟音或无配乐口播直接在本 Skill 内完成。

## 快速开始（1 分钟）

### 方式一：Magpie 安装（推荐，支持自动追新）
1. 打开 Magpie **资源库 → 技能**，粘贴 `https://github.com/MOMO0302-02/ai-video-production-skill` 安装。
2. 勾选目标工具或项目并开启自动更新（或终端运行 `magpie.com library skill update ai-video-production && magpie.com library sync`）。

### 方式二：GitHub Releases 离线包
前往 [Releases 页面](https://github.com/MOMO0302-02/ai-video-production-skill/releases/latest) 下载最新版 `.skill` 或 `.zip`，导入或解压 `ai-video-production/` 到客户端的技能目录。

### 方式三：手动克隆安装
```bash
git clone https://github.com/MOMO0302-02/ai-video-production-skill.git
# 复制 skill/ai-video-production/ 到项目技能目录：
# .agents/skills/ai-video-production   (通用 Agent Skills 客户端 / OpenCode)
# .cursor/skills/ai-video-production   (Cursor)
```

## 常用提问示例

装好后直接用自然语言提需求，AI 会按任务自动加载对应参考手册：

- 「帮我给这款在售桌面灯做一条 15 秒英区 TikTok 9:16 带货短视频：先找 >=10k 播放的实拍爆款对标，按 720p 单模型锁出分镜 `storyboard.json` 和剪辑规格 `assembly_spec.json`。」
- 「给这款厨房小工具做一条 Amazon 3:4 静音动态主图视频，带合规静态尾卡，并用 `postprod_kit.py probe` 做画幅与静音复核。」
- 「跑 `/fix` 修一下 S03 镜头里手部穿模问题，先查 4 项跨镜一致性，优先零成本裁窗修复，实在不行再单镜重抽。」
- 「跑 `/probe` 给刚发布的新视频模型做 3 镜沙盒摸底，测通参数和单价再批量进产线。」

## 核心能力

- **产前真品核验与高热爆款对标**（[workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) · [archetypes.md](skill/ai-video-production/references/archetypes.md)）：强制在售实物与原始电商货源链核验；出 `K01` 前先锁 `>=10k` 实拍高热爆款与评论痛点；支持快车道（Fast Track）与全流程两档分流，并内置 6 点 1:1 复刻逐帧审片门禁。
- **工具链无关的四级选型与 12+ 模型实战避坑**（[capability-routing.md](skill/ai-video-production/references/capability-routing.md) · [model-field-guide.md](skill/ai-video-production/references/model-field-guide.md) · [api-adapters.md](skill/ai-video-production/references/api-adapters.md)）：统一抽象聚合网关、直连 API、MCP、本地 ComfyUI/Wan/LTX-2 与零 API 网页版；内置付费预算先批、Schema 先查防雷、单片单模型锁及实时模型探新（覆盖 Seedance 2.6 Flash、Kling 4.0、Runway Gen-4.5、Veo 3.1、Omni 1.2、MiniMax H3、ElevenLabs V4 等）。
- **工业级防翻车视觉工艺与物理锁**（[craft-realism-and-physics.md](skill/ai-video-production/references/craft-realism-and-physics.md)）：70% 首帧锁定 + `2–5s` 单动作微动、扁平星型母图防色温漂移、纯正向提示词防否定泄露、真手机光学还原、包装文字 `2×` 验字、6 大 FL2V 机械物理锁与 3 抽/2 连败止损。
- **6 大高难垂类与全球 7 维本地化**（[ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md) · [localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md)）：专项覆盖服饰换装、食品、美妆、大家电、潮玩盲盒与 POD 定制，适配欧美澳新、中国大陆、东南亚、日韩、中东（阿语 RTL 熔断）与拉美市场，配齐 7 维 `market_context`、`L1/L2/L3` 宣称分级与 `T1/T2/T3` 商标边界。
- **零必装依赖本地质检 CLI 与三层契约**（[qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) · [modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md)）：随包提供 [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py)，内置画幅黑边/羽化模糊垫边探针（`probe_framing_padding()`）、两遍 `ebur128` 响度与 `-2.0 dBTP` 导出防爆音真峰值校验、CFR/冻结/重复帧检测及左右同屏高密度审查图生成，并由 `hero_refs.json → storyboard.json → assembly_spec.json` 三层模板支撑零成本本地返修。

## 生产流水线与内置命令

```text
需求与真实货源链 ─▶ 爆款对标与 7 维本地化 ─▶ 真品资产锁定 (hero_refs.json)
                                                       │
Layer 1 探针 + 双盲审 ◀─ 本地确定性合成 (assembly_spec.json) ◀─ 分镜 DAG (storyboard.json)
```

| 子命令（`scripts/postprod_kit.py`） | 用途 |
| :--- | :--- |
| `env` | 检测本机 FFmpeg、PyAV、Pillow/raqm、Playwright 与安全字幕渲染器梯队 |
| `scaffold` | 一键生成三层声明式工程骨架（`hero_refs` / `storyboard` / `assembly_spec`） |
| `plan` | 校验 `assembly_spec.json` 并精确核算帧边界与源素材裁切消耗 |
| `probe` | 执行 Layer 1 全检：画幅黑边与模糊垫边、CFR 时序、黑/冻结/重复帧、响度与真峰值 |
| `review-sheet` | 流式输出左对标右终片、带时间戳的高密度审片图，支撑 L1/L2/L3 分级盲审 |
| `keyframe-gate` | I2V 前零成本首帧洁净门禁（拦白底抠图/画幅分辨率不符并生成 `1×N` 联审图） |
| `clip-triage` | 合成前逐镜抽帧快筛（给出黄金窗尾跳裁切建议，区分冻结废镜与微速推镜） |

**6 种触发模式**：`/create`（全流程生产）· `/probe`（3 镜新模型摸底）· `/fix`（Wave 1–3 定点修复）· `/digest`（爆款/错题提炼模板）· `/research`（联网核价与文档巡检）· `/init`（初始化工具配置）。

## 实测基准与本地验证

基于 [evals/evals.json](evals/evals.json)（**8 场景 / 70 项加严断言**）与 16 题 [evals/trigger_suite.json](evals/trigger_suite.json)（反例误触率 `0%`）回归验证。Iterations 2–5 盲评累计（7 场景 63 断言）：**带 Skill `62/63 (98.4%)` vs 无 Skill 基线 `6/63 (9.5%)`**（[Iter 1](evals/runs/iteration-1/benchmark.md) · [Iter 2](evals/runs/iteration-2/benchmark.md) · [Iter 3](evals/runs/iteration-3/benchmark.md) · [Iter 4](evals/runs/iteration-4/benchmark.md) · [Iter 5](evals/runs/iteration-5/benchmark.md) · [Iter 6](evals/runs/iteration-6/benchmark.md)）。

```powershell
python -B -X utf8 tools/validate_skill.py
python -B -X utf8 tools/test_postprod.py --strict
python -B -X utf8 tools/build_release.py --version 0.10.13-beta
```

`v0.10.13-beta` 实测：`validate_skill.py --check-overlap` **0 错 / 0 告警**、`test_postprod.py --strict` **`802/802` 全过（0 跳过）**，双构建 `.zip` / `.skill` 字节哈希一致。

## 仓库目录

```text
ai-video-production-skill/
├── skill/ai-video-production/         # 唯一纯净可分发 Skill 真源（16 文件）
│   ├── SKILL.md                       # 46 行精简总控与按需加载导航
│   ├── references/                    # 10 份按需专业参考手册（单次仅挂 1–3 份）
│   ├── assets/templates/              # 4 份标准 JSON 工程模板
│   └── scripts/postprod_kit.py        # 零必装依赖后期规划、探针与审图 CLI
├── evals/                             # 8 场景（70 断言）+ 16 题触发盲测集 + runs/
├── tools/                             # 全仓打码校验器、802 项严测套件、确定性打包器
├── .github/workflows/release.yml      # GitHub Tag 与 Release 自动化发版 CI
├── CHANGELOG.md / CHANGELOG_CN.md     # Keep a Changelog 1.1.0 双语版本演进日志
└── README.md / README_CN.md           # 中英双语门面文档
```

## 更新日志与演进路线

- **完整版本记录**：见 [CHANGELOG_CN.md](CHANGELOG_CN.md)（简体中文）或 [CHANGELOG.md](CHANGELOG.md)（English），完整收录 `v0.0.1-beta` 至 `v0.10.13-beta`。
- **迈向 `v1.0.0` 路线**：仅沉淀经 `/probe` 与 `/fix` 实测验证的新模型与垂类细则；补齐 10 份 `references/` 英文版手册；按需扩展 16:9 科普与实拍精剪插槽同时保持 `SKILL.md` 精简。
