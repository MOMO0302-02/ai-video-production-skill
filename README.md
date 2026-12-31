<h1 align="center">🎬 ai-video-production-skill</h1>

<p align="center">
  Unified, provider-agnostic AI &amp; hybrid <strong>e-commerce content production</strong> Skill (Video · Static Image &amp; Carousels · BGM &amp; Audio).
</p>

<p align="center">
  <strong>English</strong> · <a href="README_CN.md">简体中文</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="https://github.com/MOMO0302-02/ai-video-production-skill/releases">Releases</a>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-v0.13.0--beta-orange" />
  <img alt="Stage" src="https://img.shields.io/badge/stage-Public%20Beta-yellow" />
  <img alt="Tests" src="https://img.shields.io/badge/strict%20tests-1161%2F1161%20passing-brightgreen" />
  <img alt="Evals" src="https://img.shields.io/badge/evals-21%20scenarios%20%7C%20135%20%2B%2026%20triggers-brightgreen" />
  <img alt="SKILL.md" src="https://img.shields.io/badge/SKILL.md-38%20lines-informational" />
</p>

---

Teach your AI coding agent to plan, source, generate, edit, localize, and quality-check **all public e-commerce production deliverables** in one unified Skill — covering **short-form selling videos & dynamic PDP MP4s**, **static product image suites & social carousels**, and **licensed BGM selection, multi-account anti-repeat cooldowns, vocal ducking & EBU R128 mastering**. Works across aggregator APIs, direct vendor APIs, MCP tool pools, local ComfyUI/open-source stacks, and zero-API WebUIs.

The standalone distributable Skill lives in [skill/ai-video-production/](skill/ai-video-production/) (`21` files, progressive on-demand loading across 3 branches) and runs natively in Magpie, Cursor, OpenCode, and any Agent Skills-compatible client.

## Scope & Branch Routing

| Deliverable Branch | Handled By | Built-in CLI & Contracts |
| :--- | :--- | :--- |
| **Video & Post-Prod**: short-form selling videos, `K01..Kn` keyframes, covers, silent dynamic PDP MP4s, VTON, live+AI remix, web screen rec, L1/L2/L3 blind QA | **`ai-video-production`** *(Video branch)* | `scripts/postprod_kit.py` · `hero_refs` / `storyboard` / `assembly_spec` / `provider_config` |
| **Static Images & Carousels**: pure white-bg main photos (`#FFFFFF`), scene hero photos, PDP galleries, social carousels (IG/TK/FB/XHS), posters, multi-SKU color lock | **`ai-video-production`** *(Image branch)* | `scripts/image_qa_kit.py` · `image_suite.template.json` |
| **BGM & Audio**: 3-tier music sourcing & licensing gates, per-account no-repeat + `336h` cross-account cooldown, hook detection, vocal ducking & R128 mastering | **`ai-video-production`** *(BGM branch)* | `scripts/bgm_kit.py` · `bgm_catalog` / `bgm_allocation` |
| **Private Operations**: internal team admin portals, custom publishing/approval pipelines, cloud-phone ops & proprietary APIs | Private ops Skill *(separate)* | Excluded from this public Skill |

## Quick Start (1 Minute)

### 1. Magpie (Recommended · Auto-Updates)
1. Open **Library → Skills** in Magpie and search `https://github.com/MOMO0302-02/ai-video-production-skill`.
2. Install `ai-video-production` to your target agents/projects and enable **Auto-update** (or run `magpie.com library skill update ai-video-production && magpie.com library sync`).

### 2. GitHub Releases (`.skill` / `.zip`)
Download the latest `.skill` or `.zip` bundle from [Releases](https://github.com/MOMO0302-02/ai-video-production-skill/releases) and import or extract `ai-video-production/` into your agent's skills directory.

### 3. Manual Git Install
```bash
git clone https://github.com/MOMO0302-02/ai-video-production-skill.git
# Copy skill/ai-video-production/ to your project:
# .agents/skills/ai-video-production   (standard Agent Skills clients / OpenCode)
# .cursor/skills/ai-video-production   (Cursor)
```

## Example Prompts

Once installed, natural-language requests automatically load only the needed branch manuals:

- **Video**: *"Produce a 15-second 9:16 TikTok UK selling video for this real in-stock desktop lamp: lock a >=10k benchmark first, run `keyframe-gate`, route at 720p single-model, and generate `storyboard.json` + `assembly_spec.json`."*
- **Static Image / Carousel**: *"Create an Amazon static product image suite (`2000x2000` pure white-bg main photo `RGB(255,255,255)` + 4 PDP detail shots) in PNG-24 sRGB and verify via `image_qa_kit.py probe`."*
- **BGM & Audio**: *"Allocate next week's commercial-cleared BGM across 6 accounts with `bgm_kit.py allocate-batch` enforcing `336h` cross-account cooldown, `detect-hook` entry points, vocal ducking, and post-AAC `<= -2.0 dBTP` verification."*
- **Cross-Branch Combo**: *"Plan a single SKU's 9:16 selling video, matching 4:5 Instagram carousel, and licensed BGM mix sharing one `hero_refs.json`."*

## Built-In Zero-Dependency CLIs

| CLI Tool | Subcommands & Purpose |
| :--- | :--- |
| [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) | `env` · `scaffold` · `plan` (1–4 JSON bundle + `proof_mode` causal lock) · `probe` (CFR/framing/padding/R128) · `probe-pacing` · `review-sheet` (`--spec --storyboard` causal proof sheets) · `keyframe-gate` · `clip-triage` (`--keyframe`/`--storyboard` + 2x crops & F1 advisory) · `review-gate` (`--review-manifest --final`) |
| [scripts/image_qa_kit.py](skill/ai-video-production/scripts/image_qa_kit.py) | `env` · `scaffold` · `plan` (`safe_bottom_px>=180` & carousel guards) · `probe` (sRGB/white-bg `#FFFFFF`/dimensions/zoom crops/delivery audit) |
| [scripts/bgm_kit.py](skill/ai-video-production/scripts/bgm_kit.py) | `env` · `scaffold` · `audit-catalog` (DSP/mono-fold/beeps) · `detect-hook` · `allocate-batch` (atomic ledger & `336h` lock) · `mix-check` |

**6 Built-in Workflow Modes**: `/create` (full pipeline) · `/probe` (3-shot model sandbox) · `/fix` (localized Wave 1–3 repair) · `/digest` (template extraction) · `/research` (live vendor pricing/docs audit) · `/init` (provider setup).

## Verification & Benchmarks

Evaluated on [evals/evals.json](evals/evals.json) (**21 scenarios / 135 assertions** across Video, Image, and BGM) + 26-case [evals/trigger_suite.json](evals/trigger_suite.json) covering all 40 allowlisted public capabilities with branch-level anchor verification. Historical video blind-grading runs (`Iterations 1–6`) remain archived in [evals/runs/](evals/runs/).

```powershell
python -B -X utf8 tools/validate_skill.py
python -B -X utf8 tools/test_all.py --strict
python -B -X utf8 tools/build_release.py --version 0.13.0-beta
```

Verified locally (`v0.13.0-beta`):
- `validate_skill.py`: **0 errors** (`SKILL.md` 38 lines / ~1,039 tokens; 21 distributable files; 0 overlap errors)
- `test_all.py --strict`: **`1,161/1,161` passing** (`test_postprod.py`: `845/845`, `test_image_qa.py`: `284/284`, `test_bgm_skill.py`: `32/32`, `0` skipped)
- Deterministic double-build: byte-identical `.zip` and `.skill` SHA-256 hashes verified

## Repository Structure

```text
ai-video-production-skill/
├── skill/ai-video-production/         # Sole distributable Skill source (21 files)
│   ├── SKILL.md                       # 38-line unified router & progressive-load index
│   ├── references/                    # 10 deduplicated on-demand manuals (7 Video/Common · 2 Image · 1 BGM)
│   ├── assets/templates/              # 7 standard JSON templates
│   └── scripts/                       # postprod_kit.py · image_qa_kit.py · bgm_kit.py
├── evals/                             # 21 scenarios (135 assertions) + 26 triggers + runs/
├── tools/                             # Hardened validator, 3 strict test suites, release builder
├── .github/workflows/release.yml      # Automated GitHub Tag & Release packaging CI
├── CHANGELOG.md / CHANGELOG_CN.md     # Keep a Changelog 1.1.0 bilingual release history
└── README.md / README_CN.md           # Bilingual landing pages
```

> **Note on Reference Language**: `SKILL.md` metadata and README are in English while deep-dive manuals in `references/` are authored in Simplified Chinese; frontier coding agents read and apply them natively regardless of prompt language.

## Release History

See [CHANGELOG.md](CHANGELOG.md) (English) or [CHANGELOG_CN.md](CHANGELOG_CN.md) (简体中文) for full Keep a Changelog 1.1.0 history (`v0.0.1-beta`–`v0.13.0-beta`).
