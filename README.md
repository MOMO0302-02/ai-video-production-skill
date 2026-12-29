<h1 align="center">🎬 ai-video-production-skill</h1>

<p align="center">
  End-to-end, provider-agnostic AI &amp; hybrid <strong>e-commerce video production</strong> Skill for coding agents.
</p>

<p align="center">
  <strong>English</strong> · <a href="README_CN.md">简体中文</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="https://github.com/MOMO0302-02/ai-video-production-skill/releases">Releases</a>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-v0.10.12--beta-orange" />
  <img alt="Stage" src="https://img.shields.io/badge/stage-Public%20Beta-yellow" />
  <img alt="Tests" src="https://img.shields.io/badge/strict%20tests-802%2F802%20passing-brightgreen" />
  <img alt="Evals" src="https://img.shields.io/badge/evals-8%20scenarios%20%7C%2070%20%2B%2016%20triggers-brightgreen" />
  <img alt="SKILL.md" src="https://img.shields.io/badge/SKILL.md-46%20lines-informational" />
</p>

---

Teach your AI coding agent to plan, source, generate, edit, localize, and quality-check **commercial e-commerce short-form videos** — from pre-shoot viral benchmarking, 6-point pre-I2V first-frame gating, and 1:1 product fidelity to local assembly, framing/padding detection, and L1/L2/L3 graceful multi-tier blind QA. Works across aggregator APIs, direct vendor APIs, MCP tool pools, local ComfyUI/open-source stacks, and zero-API WebUIs.

The standalone distributable Skill lives in [skill/ai-video-production/](skill/ai-video-production/) and runs natively in Magpie, Cursor, OpenCode, and any Agent Skills-compatible client.

## E-Commerce Skill Suite & Scope

| Video & Media Deliverable | Responsible Skill |
| :--- | :--- |
| Short-form selling videos, video keyframes (`K01..Kn`), video covers, silent dynamic PDP MP4s, VTON & hybrid remixes | **`ai-video-production`** *(this repo)* |
| Standalone static product photos, white-bg main images, static PDP galleries, image-only carousels, posters | [`ai-image-production`](https://github.com/MOMO0302-02/ai-image-production-skill) |
| Background music curation, licensing gates, multi-account anti-repeat cooldown, vocal ducking & audio QA | [`ai-bgm-production`](https://github.com/MOMO0302-02/ai-bgm-production-skill) |
| Internal team admin portals, custom publishing pipelines & proprietary ops workflows | Private ops Skill |

> Pure static image suites belong to `ai-image-production`; music sourcing and licensing belong to `ai-bgm-production`. Music-free voiceovers, pure ASMR/Foley clips, and silent dynamic PDP videos stay directly in `ai-video-production`.

## Quick Start (1 Minute)

### 1. Magpie (Recommended · Auto-Updates)
1. Open **Library → Skills** in Magpie and search `https://github.com/MOMO0302-02/ai-video-production-skill`.
2. Install `ai-video-production` to your target agents/projects and enable **Auto-update** (or run `magpie.com library skill update ai-video-production && magpie.com library sync`).

### 2. GitHub Releases (`.skill` / `.zip`)
Download the latest `.skill` or `.zip` bundle from [Releases](https://github.com/MOMO0302-02/ai-video-production-skill/releases/latest) and import or extract `ai-video-production/` into your agent's skills directory.

### 3. Manual Git Install
```bash
git clone https://github.com/MOMO0302-02/ai-video-production-skill.git
# Copy skill/ai-video-production/ to your project:
# .agents/skills/ai-video-production   (standard Agent Skills clients / OpenCode)
# .cursor/skills/ai-video-production   (Cursor)
```

## Example Prompts

Once installed, natural-language requests trigger the workflow automatically:

- *"Produce a 15-second 9:16 TikTok UK selling video for this real 1688 desktop lamp: find a >=10k benchmark first, lock K01, route at 720p, and generate `storyboard.json` + `assembly_spec.json`."*
- *"Create a 3:4 silent dynamic PDP MP4 video for an Amazon kitchen gadget with a clean static end-card and verify it with `postprod_kit.py probe`."*
- *"Run `/fix` on shot S03 where hand physics broke — check 4-point cross-clip consistency and repair via zero-cost trim before spending credits."*
- *"Run `/probe` to benchmark a newly released video model over 3 shots before batch production."*

## Core Capabilities

- **Pre-Shoot Authenticity & Viral Benchmarking** ([workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) · [archetypes.md](skill/ai-video-production/references/archetypes.md)): Requires real in-stock physical products with verifiable original e-commerce links, locks real high-heat vertical benchmarks (`>=10k` views floor) and comment pain points before `K01`, and enforces a 6-point 1:1 replica audit gate plus Fast Track vs Full Pipeline routing.
- **Provider-Agnostic 4-Tier Routing & 12+ Model Field Guides** ([capability-routing.md](skill/ai-video-production/references/capability-routing.md) · [model-field-guide.md](skill/ai-video-production/references/model-field-guide.md) · [api-adapters.md](skill/ai-video-production/references/api-adapters.md)): Abstracts aggregator APIs, direct APIs, MCP pools, local ComfyUI/Wan/LTX-2 stacks, and zero-API WebUIs behind 5 standard primitives with upfront budget approval, schema-first checks, single-model lock per video, and live model radar (including Seedance 2.6 Flash, Kling 4.0, Runway Gen-4.5, Veo 3.1, Omni 1.2, MiniMax H3, ElevenLabs V4).
- **Anti-Failure Visual Craft & Physics Locks** ([craft-realism-and-physics.md](skill/ai-video-production/references/craft-realism-and-physics.md)): Enforces `70%` first-frame lock, `2–5s` micro-motion shots, star-topology master anchoring, positive-only prompts, authentic smartphone optics, `2×` native packaging text checks, 6 mechanical FL2V locks, and 3-roll / 2-consecutive-fail stop-loss.
- **6 High-Difficulty Verticals & Global Market Localization** ([ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md) · [localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md)): Covers Apparel/VTON, Food, Beauty, Large Appliances, Collectibles/Blind Boxes, and POD Custom Gifts across US/EU/ANZ, China, Southeast Asia, Japan/Korea, MENA (Arabic RTL Fail-Closed), and LATAM with 7-dimension `market_context`, `L1/L2/L3` claim-evidence rules, and `T1/T2/T3` trademark boundaries.
- **Deterministic Local QA Toolkit & Declarative Contracts** ([qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) · [modes-and-schemas.md](skill/ai-video-production/references/modes-and-schemas.md)): Ships zero-mandatory-dep [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) with framing/padding detection (`probe_framing_padding()` catching letterbox, pillarbox, hard-seam & darkened feathered blur-pad), `ebur128` LUFS + `-2.0 dBTP` post-AAC true-peak ceilings, CFR/freeze/dup probes, and streaming side-by-side `review-sheet` generation backed by 3-layer contracts (`hero_refs.json` → `storyboard.json` → `assembly_spec.json`).

## Pipeline & Built-In CLI

```text
Brief & Real Source Link ─▶ Viral Benchmark & 7D Market Context ─▶ Asset Lock (hero_refs.json)
                                                                           │
Layer 1 Probe + Dual Blind QA ◀─ Local Assembly (assembly_spec.json) ◀─ Shot DAG (storyboard.json)
```

| Command (`scripts/postprod_kit.py`) | Purpose |
| :--- | :--- |
| `env` | Probe local FFmpeg, PyAV, Pillow/raqm, Playwright & caption renderer readiness |
| `scaffold` | Generate 3-layer project contract skeletons (`hero_refs`, `storyboard`, `assembly_spec`) |
| `plan` | Validate `assembly_spec.json` and compute exact frame boundaries & source trim math |
| `probe` | Run Layer 1 QA: framing/padding, CFR timing, black/freeze/dup frames, LUFS & true peak |
| `review-sheet` | Render streaming side-by-side (benchmark vs final) timestamped sheets for L1/L2/L3 blind QA |
| `keyframe-gate` | Pre-I2V zero-cost first-frame cleanliness gate (blocks cutouts/aspect errors, emits `1×N` strip) |
| `clip-triage` | Pre-assembly per-clip triage (golden-window tail-jump trims, frozen vs subtle-steady separation) |

**6 Built-in Workflow Modes**: `/create` (full pipeline) · `/probe` (3-shot model sandbox) · `/fix` (localized Wave 1–3 repair) · `/digest` (template extraction) · `/research` (live vendor pricing/docs audit) · `/init` (provider setup).

## Empirical Benchmarks & Verification

Evaluated on [evals/evals.json](evals/evals.json) (**8 scenarios / 70 hardened assertions**) + 16-case [evals/trigger_suite.json](evals/trigger_suite.json) (`0%` negative false-trigger rate). Across Iterations 2–5 blind grading (7 scenarios, 63 assertions): **`62/63 (98.4%)` with Skill vs `6/63 (9.5%)` baseline** ([iteration-1](evals/runs/iteration-1/benchmark.md) · [iteration-2](evals/runs/iteration-2/benchmark.md) · [iteration-3](evals/runs/iteration-3/benchmark.md) · [iteration-4](evals/runs/iteration-4/benchmark.md) · [iteration-5](evals/runs/iteration-5/benchmark.md) · [iteration-6](evals/runs/iteration-6/benchmark.md)).

```powershell
python -B -X utf8 tools/validate_skill.py
python -B -X utf8 tools/test_postprod.py --strict
python -B -X utf8 tools/build_release.py --version 0.10.12-beta
```

Verified on `v0.10.12-beta`: `validate_skill.py --check-overlap` **0 errors / 0 warnings**, `test_postprod.py --strict` **`802/802` passing (0 skipped)**, byte-identical deterministic `.zip` & `.skill` builds.

## Repository Structure

```text
ai-video-production-skill/
├── skill/ai-video-production/         # Sole distributable Skill source (16 files)
│   ├── SKILL.md                       # 46-line master router & progressive-load index
│   ├── references/                    # 10 on-demand craft, model & compliance manuals
│   ├── assets/templates/              # 4 standard JSON templates
│   └── scripts/postprod_kit.py        # Zero-mandatory-dep post-production & QA CLI
├── evals/                             # 8 scenarios (70 assertions) + 16 trigger cases + runs/
├── tools/                             # Masked validator, 802-case strict tests, release builder
├── .github/workflows/release.yml      # Automated GitHub Tag & Release packaging CI
├── CHANGELOG.md / CHANGELOG_CN.md     # Keep a Changelog 1.1.0 bilingual release history
└── README.md / README_CN.md           # Bilingual landing pages
```

> **Note on Reference Language**: `SKILL.md` metadata and README are in English while deep-dive manuals in `references/` are authored in Simplified Chinese; frontier coding agents read and apply them natively regardless of prompt language. An English edition of `references/` is planned before `v1.0.0`.

## Release History & Roadmap

- **Release Notes**: See [CHANGELOG.md](CHANGELOG.md) (English) or [CHANGELOG_CN.md](CHANGELOG_CN.md) (简体中文) for full Keep a Changelog 1.1.0 history (`v0.0.1-beta`–`v0.10.12-beta`).
- **Roadmap to `v1.0.0`**: Field-verified model/vertical expansions only after `/probe` tests; English translation of the 10 `references/` manuals; modular opt-in slots for 16:9 explainers and live-action precision editing while keeping `SKILL.md` compact.
