<h1 align="center">🎬 ai-video-production-skill</h1>

<p align="center">
  Provider-agnostic AI &amp; hybrid e-commerce video production system for coding agents.
</p>

<p align="center">
  <strong>English</strong> · <a href="README_CN.md">简体中文</a>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-v1.7.0-blue" />
  <img alt="Evals" src="https://img.shields.io/badge/evals-62%2F63%20(98.4%25)-brightgreen" />
  <img alt="SKILL.md" src="https://img.shields.io/badge/SKILL.md-121%20lines-informational" />
  <img alt="Stack" src="https://img.shields.io/badge/stack-API%20%7C%20MCP%20%7C%20ComfyUI%20%7C%20WebUI-orange" />
</p>

---

An end-to-end, provider-agnostic skill repository for **e-commerce and brand short-form video production**. The sole distributable package lives cleanly under [skill/ai-video-production/](skill/ai-video-production/) and installs across Claude Code, Antigravity, Codex, Cursor, OpenCode, and Magpie.

## Core Capabilities (v1.7.0)

- **C-Lite Zero-Dep Post-Production Kit, Schema 1.1 & 5D Regional Context (v1.7.0)**: Ships [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) (`env | plan | probe`, zero required third-party deps, dual `PyAV ⇄ FFmpeg` backends), upgrades both `storyboard` & `assembly_spec` to **Schema `1.1`** (master `24fps` CFR priority & 4-guard `Practical-RIFE` `[待3镜沙盒自测]` quarantine, shared `static_exempt_ranges` across L15 freeze & L16 `raw/active_dup_ratio` for `silent_pdp` end-cards preceded by `hard_cut_0f`, unambiguous output `dur_s` & single-sided `transition_in`, 2-pass `ebur128` LUFS mutually exclusive with RMS, capability-probed Windows-safe Latin/CJK `Pillow RGBA` vs Fail-Closed Chromium/Remotion Arabic/Thai `HTML/CSS Alpha` RTL/`<bdi>` ladder, and explicit rejection of `Pycaps`/`pyautoflip`/core `pyJianYingDraft`/UGC `Real-ESRGAN` bloat), and adds mandatory per-video **5D Market Context (`market_context`)** covering country×platform tone, hemisphere season inversion, idiomatic non-translationese copy, customs/taboos, and offline `PENDING_LIVE_TREND_CHECK` + 3-gate trend safety.

- **Large-Batch QA, Zero-Waste Repair Funnel & Claim/Trademark Boundaries (v1.6.0)**: Introduces orthogonal Claim-Evidence (`L1/L2/L3`) & Trademark (`T1/T2/T3`) compliance (preventing false bans on verified `*-free` / qualified `compatible with` while blocking `#hashtag` squatting & unverified claims), optional `state_delta` conservation (`N -> N-1`), orthogonal anti-ping-pong pacing (no rigid benchmark cut-count floor), camera-compensated `PSEUDO_STATIC` checks (exempting static end-cards) + `>=5%–8%` final-frame margin QA, recommended `6px` anti-bleed contact-sheet spacing (`tile_gap_px: 6`), offline read-only heterogeneous `--output-schema` batch audits, a **Wave 1 (text/4-point parity) → Wave 2 (0-gen trim window + evidence re-check) → Wave 3 (single-shot remake + 4-item sweep)** funnel, asymmetric keyframe-burst routing (`max_concurrency`), strict non-text `480p` boundaries, and 1-shot billing probes separated from 3-shot `/probe` tests.

- **Product-First Viral Benchmark Workflow (v1.5.0)**: For product-centric videos, replaces cross-category reuse of legacy account clips with live cross-platform discovery across **TikTok, Instagram Reels, Douyin, and Xiaohongshu (plus YouTube Shorts)** using a two-tier match ladder (`exact_same_sku` > `same_category_mechanism`), tracked via `benchmark_template` in `storyboard.json` and `no_unauthorized_pixel_copy` localization checks (100% stripping source watermarks/foreign UI when adapting domestic templates overseas); persona-starter & brand-IP episodic series stay on their dedicated template track and graft single-item viral demo skeletons only during soft commerce episodes.

- **100% Provider- & Stack-Agnostic + Live Model Radar**: Unified abstraction across aggregator APIs (KIE, fal.ai, Replicate, HeyGen), direct APIs (Google, OpenAI, Kling, MiniMax, Runway, ElevenLabs, Suno), MCP tool pools, local ComfyUI/Wan/LTX-2 stacks, custom REST endpoints, and **zero-API WebUI workflows** (Kling, Jimeng, Midjourney, CapCut Web via two-stage manual handoff). Automatically checks live vendor pricing/docs on model launches, parameter/billing changes, or same-price upgrades and proposes minimal patches at task completion.
- **4 Production Formats × 5 High-Difficulty Verticals × Global Markets**:
  - Covers **pure AIGC, live-action shooting, compliant remix/re-editing, and real+AI hybrid** pipelines;
  - Specialized playbooks for **Apparel/VTON, Food, Beauty, Large Appliances, and Collectibles/Blind Boxes**;
  - Market-specific compliance & typography for **US/EU/ANZ** (TikTok/Meta/Amazon, FTC `#ad`), **China** (Douyin/Qianchuan, Xiaohongshu, Taobao/Tmall, Ad Law), **Southeast Asia** (TikTok Shop SEA/Shopee/Lazada 6-market scripts, Halal rules, regional plugs, COD safe zones), **Japan/Korea**, **MENA** (Arabic RTL shaping), and **LATAM** (pt-BR/ES);
  - **12 image/video model family field guides** + local open-source stack (`ComfyUI`, `Wan 2.2`, `LTX-2 8n+1`, `Faster-Whisper`, `Remotion`). Unverified items are strictly tagged for 3-shot sandbox testing.
- **Battle-Tested Anti-Failure Craft**:
  - `70%` first-frame lock + `2–5s` single-action micro-motion + local `0`-frame hard cuts;
  - Authentic smartphone optics (optical plate softening before crisp text overlays), flat star-topology master anchor (no multi-hop color drift), positive-only prompting (zero negative-word leakage), `2×` packaging text verification, and single-SKU cropping;
  - `6` mechanical FL2V dual-frame physics locks, `5–8cm` hand-off alignment, `3`-roll / `2`-consecutive-fail stop-loss, Layer 1 deterministic technical probe, and Layer 2 spoiler-free blind QA.
- **Three-Layer Declarative Contracts**: `hero_refs.json` (real asset lock) → `storyboard.json` (DAG generation + compliance/budget gates) → `assembly_spec.json` (zero-cost infinite local re-edits).
- **Context-Efficient Modular Loading**: [SKILL.md](skill/ai-video-production/SKILL.md) is streamlined to `121` lines (`7,066` chars); agents mount only `1–3` of `10` reference manuals per task to prevent cross-model syntax bleed.

---

## End-to-End Pipeline

```text
Brief & Market Compliance ──▶ Asset Lock (hero_refs.json) ──▶ 4-Tier Routing & Live Model Radar
                                                                            │
Layer 1 Probe + Layer 2 Blind QA ◀── Local Assembly (assembly_spec.json) ◀── Shot DAG (storyboard.json) + Budget Gate
                                                                            │
                                                               API / MCP / ComfyUI / Zero-API WebUI
                                                                 └── Gate 1 Physics & Fidelity (3-roll stop-loss)
```

---

## Empirical Benchmarks

Evaluated against [evals/evals.json](evals/evals.json) across **7 real-world production scenarios and 63 hardened assertions** (`62/63 (98.4%)` with_skill vs `6/63 (9.5%)` baseline across Iterations 2–5):

| Iteration | Scope | With Skill | Baseline (No Skill) | Uplift | Report |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Iteration 1** | Eval 1–3 (21 assertions: fal.ai mechanical commerce, zero-API WebUI matrix, 4-pitfall rescue & custom REST) | `21/21 (100.0%)` | `2/21 (9.5%)` | `+90.5%` | [iteration-1/benchmark.md](evals/runs/iteration-1/benchmark.md) |
| **Iteration 2** | Eval 1–3 hardened to 27 assertions + automated Python audit | `27/27 (100.0%)` | `3/27 (11.1%)` | `+88.9%` | [iteration-2/benchmark.md](evals/runs/iteration-2/benchmark.md) |
| **Iteration 3** | Eval 4–5 (18 assertions: CN/SEA/global compliance, live-action remix, muted PDP video, Runway Gen-4.5 & LTX-2) | `18/18 (100.0%)` | `3/18 (16.7%)` | `+83.3%` | [iteration-3/benchmark.md](evals/runs/iteration-3/benchmark.md) |
| **Iteration 4** | Eval 6 (9 assertions: batch benchmark screening, `L1/L2/L3` & `T1/T2/T3`, Wave 1–3 triage, `state_delta`, offline schema QA) | `9/9 (100.0%)` | `0/9 (0.0%)` | `+100.0%` | [iteration-4/benchmark.md](evals/runs/iteration-4/benchmark.md) |
| **Iteration 5** | Eval 7 (9 assertions: C-Lite post-prod, Windows caption probe & Fail-Closed RTL, `24fps`/RIFE quarantine, `silent_pdp` exemption, LUFS, 5D market culture & offline trends) | `8/9 (88.9%, 0 audit errs)` | `0/9 (0.0%, 30 audit errs)` | `+88.9%` | [iteration-5/benchmark.md](evals/runs/iteration-5/benchmark.md) |

---

## Quick Start (1 Minute)

### Option 1: Magpie (Recommended, supports auto-updates)
1. Open **Library → Skills** in Magpie.
2. Paste `https://github.com/MOMO0302-02/ai-video-production-skill` into the **Find Skills** search bar.
3. Install `ai-video-production` to your target clients/projects and enable **Auto-update**.

### Option 2: Claude Code / Antigravity / Codex / Cursor
```bash
git clone https://github.com/MOMO0302-02/ai-video-production-skill.git
# Copy skill/ai-video-production into your project's skills directory:
# .agents/skills/ai-video-production  (Antigravity / Codex / OpenCode)
# .claude/skills/ai-video-production  (Claude Code / Cursor)
```

### Option 3: Validate, Test & Build Release Locally (Python 3.10+, zero required third-party deps)
```powershell
python -X utf8 tools/validate_skill.py
python -X utf8 tools/test_postprod.py
python -X utf8 tools/build_release.py --version 1.7.0
```
Outputs both `.zip` and `.skill` packages in `dist/` with the top-level `ai-video-production/` layout preserved.

---

## 6 Triggerable Modes

| Mode | Purpose |
| :--- | :--- |
| `/create` | Full brief-to-delivery pipeline (asset lock → routing → budget gate → shot DAG → local assembly → 2-layer QA) |
| `/probe` | 3-shot sandbox test for any new model, provider, or custom REST endpoint before production batching |
| `/fix` | Targeted localized repair with 4-point cross-clip consistency scan (zero-cost re-edit first) |
| `/digest` | Distill viral reference videos or failed shoots into reusable shot templates & craft guards |
| `/research` | Live vendor doc/pricing audit for new releases, deprecations, and market compliance changes |
| `/init` | Initialize `provider_config.json` (API / MCP / local ComfyUI / zero-API WebUI bindings) |

---

## Repository Structure

```text
ai-video-production-skill/
├── README.md                          # English landing page (this file)
├── README_CN.md                       # Full Chinese documentation
├── AGENTS.md                          # Maintainer rules & single-source boundary
├── CHANGELOG.md                       # Release history
├── skill/ai-video-production/         # ← Pure, distributable skill source of truth (19 files)
│   ├── SKILL.md                       # Master router (121 lines, progressive loading)
│   ├── references/                    # 10 on-demand domain & model manuals
│   ├── assets/                        # 7 standard JSON & Markdown templates
│   └── scripts/postprod_kit.py        # Zero-dep env/plan/probe deterministic CLI
├── evals/                             # 7 scenarios, 63 hardened assertions & benchmarks
├── tools/                             # Validator, zero-binary media tests & release packager
└── .github/workflows/release.yml      # Automated GitHub Tag & Release packaging workflow
```

> **Note on Reference Language**: `SKILL.md` metadata and README are in English, while the 10 deep-dive manuals in `skill/ai-video-production/references/` are currently authored in Simplified Chinese. Frontier coding agents (Claude, Gemini, GPT) read and apply them natively regardless of your prompt language; an English edition of the reference manuals is on the roadmap below.

---

## Roadmap

1. **Field-Verified Model & Vertical Rules**: Expand model and niche category coverage only after `/probe` and `/fix` verification — zero unverified rules.
2. **English Reference Manuals**: Translate all 10 `skill/ai-video-production/references/*.md` manuals into English for seamless human readability.
3. **Optional Local Production Toolkit (`scripts/`)**: Core deterministic `env / plan / probe` CLI shipped in `v1.7.0` (`scripts/postprod_kit.py`); future additions only after multi-shot sandbox verification (e.g., optional optics/mixing helper or Playwright 9:16 recorder).
4. **Cross-Format Expansion Slots**: Modular opt-in manuals for 16:9 explainers, AI comic dramas, and live-action precision editing while keeping `SKILL.md` compact.

For full historical details and Chinese documentation, see [README_CN.md](README_CN.md) and [CHANGELOG.md](CHANGELOG.md).