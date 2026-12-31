<h1 align="center">🎬 ai-video-production-skill</h1>

<p align="center">
  面向 AI Coding Agent 的供应商无关<strong>电商内容一体化生产 Skill</strong>（短视频 · 纯静图与社媒图文轮播 · 配乐授权与混音）。
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong> · <a href="CHANGELOG_CN.md">更新日志</a> · <a href="https://github.com/MOMO0302-02/ai-video-production-skill/releases">发行版下载</a>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-v0.13.0--beta-orange" />
  <img alt="Stage" src="https://img.shields.io/badge/stage-Beta%20公测-yellow" />
  <img alt="Tests" src="https://img.shields.io/badge/严格测试-1161%2F1161%20全过-brightgreen" />
  <img alt="Evals" src="https://img.shields.io/badge/评测集-21%20场景%20%7C%20135%20断言%20%2B%2026%20路由题-brightgreen" />
  <img alt="SKILL.md" src="https://img.shields.io/badge/SKILL.md-38%20行-informational" />
</p>

---

一套 Skill 统一覆盖公域电商全形态内容生产：**带货短视频与静音动态商详主图 MP4**、**纯白底主图/场景图/商详套图与社媒图文轮播**、**三级配乐授权/多账号 336h 防撞冷却/副歌切点/人声闪避与 R128 母带**。兼容聚合网关 API、官方直连 API、MCP 工具池、本地 ComfyUI 开源栈及零 API 网页版工具。

唯一可分发真源位于 [skill/ai-video-production/](skill/ai-video-production/)（共 `21` 个文件，三分支 10 卡按需渐进加载），开箱支持 Magpie、Cursor、OpenCode 及各类兼容 Agent Skills 规范的客户端。

## 三分支职责与私域边界

| 交付分支 | 负责范围 | 内置零依赖 CLI 与契约模板 |
| :--- | :--- | :--- |
| **视频与后期** | 带货短视频、`K01..Kn` 关键帧、封面、静音动态商详 MP4、换装/混剪、网页录屏与 L1/L2/L3 盲审 | `scripts/postprod_kit.py` · `hero_refs` / `storyboard` / `assembly_spec` / `provider_config` |
| **静图与图文** | 纯白底主图（`#FFFFFF`）、场景主图、静态商详套图、社媒轮播（小红书/IG/TK/FB）、海报与多 SKU 锁色 | `scripts/image_qa_kit.py` · `image_suite.template.json` |
| **配乐与音频** | 三级曲库选曲、`spark_ads`/`paid_ads` 商用硬拦、同号禁重 + `336h` 跨号冷却、副歌切点、闪避与母带 | `scripts/bgm_kit.py` · `bgm_catalog` / `bgm_allocation` |
| **私域运维** | 团队内部运营后台、自定义审批发布流、云机运维与私有接口 | 团队自有私域 Skill（本公域 Skill 明确排除） |

## 快速开始（1 分钟）

### 方式一：Magpie 安装（推荐，支持自动追新）
1. 打开 Magpie **资源库 → 技能**，粘贴 `https://github.com/MOMO0302-02/ai-video-production-skill` 安装。
2. 勾选目标工具或项目并开启自动更新（或终端运行 `magpie.com library skill update ai-video-production && magpie.com library sync`）。

### 方式二：GitHub Releases 离线包
前往 [Releases 页面](https://github.com/MOMO0302-02/ai-video-production-skill/releases) 下载最新版 `.skill` 或 `.zip`，导入或解压 `ai-video-production/` 到客户端的技能目录。

### 方式三：手动克隆安装
```bash
git clone https://github.com/MOMO0302-02/ai-video-production-skill.git
# 复制 skill/ai-video-production/ 到项目技能目录：
# .agents/skills/ai-video-production   (通用 Agent Skills 客户端 / OpenCode)
# .cursor/skills/ai-video-production   (Cursor)
```

## 常用提问示例

装好后直接用自然语言提需求，AI 会按任务自动只加载对应分支的参考手册：

- **视频**：「帮我给这款在售桌面灯做一条 15 秒英区 TikTok 9:16 带货短视频：先锁 >=10k 实拍爆款对标，过 `keyframe-gate`，按 720p 单模型输出 `storyboard.json` 和 `assembly_spec.json`。」
- **静图与轮播**：「给不锈钢保温杯做一套 Amazon 纯静态主图（`2000x2000` 纯白底 `RGB(255,255,255)` + 4 张商详卖点图），PNG-24 sRGB 输出并跑 `image_qa_kit.py probe`。」
- **配乐与音频**：「用 `bgm_kit.py allocate-batch` 给 6 个海外账号排下周商用 BGM，严守 `336h` 跨号冷却、副歌切点、VO 闪避和导出后 `<= -2.0 dBTP` 复验。」
- **跨形态联动**：「给同一款便携咖啡机共享一份 `hero_refs.json`，一站式输出 9:16 带货视频 + 配套 4:5 IG 图文轮播 + 商用配乐方案。」

## 内置零依赖 CLI 工具

| CLI 工具 | 核心子命令与用途 |
| :--- | :--- |
| [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) | `env` · `scaffold` · `plan`（4 层 JSON 与 `proof_mode` 因果锁）· `probe`（画幅/黑边/模糊垫边/CFR/R128）· `probe-pacing` · `review-sheet`（`--spec --storyboard` 因果审片页）· `keyframe-gate` · `clip-triage`（`--keyframe`/`--storyboard` + 2× 放大与 F1 提示）· `review-gate`（`--review-manifest --final`） |
| [scripts/image_qa_kit.py](skill/ai-video-production/scripts/image_qa_kit.py) | `env` · `scaffold` · `plan`（`safe_bottom_px>=180` 等轮播门禁）· `probe`（sRGB/纯白底 `#FFFFFF`/像素尺寸/局部放大/交付核验） |
| [scripts/bgm_kit.py](skill/ai-video-production/scripts/bgm_kit.py) | `env` · `scaffold` · `audit-catalog`（单声道折叠/负相/蜂鸣）· `detect-hook` · `allocate-batch`（原子锁与 `336h` 冷却）· `mix-check` |

**6 种触发模式**：`/create`（全流程生产）· `/probe`（3 镜新模型摸底）· `/fix`（Wave 1–3 定点修复）· `/digest`（爆款/错题提炼模板）· `/research`（联网核价与文档巡检）· `/init`（初始化工具配置）。

## 实测基准与本地验证

基于 [evals/evals.json](evals/evals.json)（**21 场景 / 135 项断言**，完整覆盖视频/静图/配乐三分支）与 26 题 [evals/trigger_suite.json](evals/trigger_suite.json)（覆盖全部 40 项公开能力白名单及分支级锚点核验）。历史视频盲评记录（`Iterations 1–6`）保留于 [evals/runs/](evals/runs/)。

```powershell
python -B -X utf8 tools/validate_skill.py
python -B -X utf8 tools/test_all.py --strict
python -B -X utf8 tools/build_release.py --version 0.13.0-beta
```

本地最新严测（`v0.13.0-beta`）：
- `validate_skill.py`：**0 错误**（`SKILL.md` 38 行 / ~1,039 tokens；21 个可分发文件；与私域重叠校验 0 错）
- `test_all.py --strict`：**`1,161/1,161` 全过**（视频 `845/845` + 静图 `284/284` + 配乐 `32/32`，`0` 跳过）
- 双构建确定性校验：`.zip` 与 `.skill` 字节级 SHA-256 完全一致

## 仓库目录

```text
ai-video-production-skill/
├── skill/ai-video-production/         # 唯一纯净可分发 Skill 真源（21 文件）
│   ├── SKILL.md                       # 38 行统一总控与三分支按需加载导航
│   ├── references/                    # 10 份去重按需参考手册（视频与共通 7 · 静图 2 · 配乐 1）
│   ├── assets/templates/              # 7 份标准 JSON 工程模板
│   └── scripts/                       # postprod_kit.py · image_qa_kit.py · bgm_kit.py
├── evals/                             # 21 场景（135 断言）+ 26 路由题 + runs/
├── tools/                             # 全仓加固校验器、3 套严测与确定性打包器
├── .github/workflows/release.yml      # GitHub Tag 与 Release 自动化发版 CI
├── CHANGELOG.md / CHANGELOG_CN.md     # Keep a Changelog 1.1.0 双语版本演进日志
└── README.md / README_CN.md           # 中英双语门面文档
```

## 更新日志

完整版本记录见 [CHANGELOG_CN.md](CHANGELOG_CN.md)（简体中文）或 [CHANGELOG.md](CHANGELOG.md)（English），收录 `v0.0.1-beta` 至 `v0.13.0-beta`。
