<h1 align="center">🎬 ai-video-production-skill</h1>

<p align="center">
  Provider-agnostic AI &amp; hybrid e-commerce video production system for coding agents.
</p>

<p align="center">
  <strong>English</strong> · <a href="README_CN.md">简体中文</a>
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-v0.10.9--beta-orange" />
  <img alt="Stage" src="https://img.shields.io/badge/stage-Beta-yellow" />
  <img alt="Evals" src="https://img.shields.io/badge/evals-8%20scenarios%20%7C%2070%20%2B%2016%20triggers-brightgreen" />
  <img alt="SKILL.md" src="https://img.shields.io/badge/SKILL.md-67%20lines-informational" />
  <img alt="Stack" src="https://img.shields.io/badge/stack-API%20%7C%20MCP%20%7C%20ComfyUI%20%7C%20WebUI-orange" />
</p>

---

An end-to-end, provider-agnostic skill repository for **e-commerce and brand short-form video production** (including video keyframes `K01..Kn`, covers, and silent dynamic PDP videos). Standalone static product image suites (white-background main photos, static PDP image galleries, image-only carousels, static posters) belong to a dedicated static image workflow instead. The distributable video skill source lives in [skill/ai-video-production/](skill/ai-video-production/) and supports standard agent runtimes (Antigravity, Codex, Cursor, OpenCode, Magpie).

> **Public Beta (`v0.x-beta`)**: Currently in public Beta while evolving toward `v1.0.0`. All prior iterations are preserved in order under the `v0.x-beta` sequence (`v0.0.1-beta`–`v0.10.9-beta`).

## Core Capabilities (v0.10.9-beta)

- **Framing & Padding Probe, Audio/Review-Sheet Hardening & 40-Capability Validator (v0.10.7–v0.10.9-beta)**: Added deterministic `probe_framing_padding()` (v1.0.0) detecting letterbox, pillarbox, hard-seam blur-pad, and eccentric/single-sided/darkened feathered blur-pad (`42%` scan depth, `PASS`/`WARN`/`HARD_FAIL`/`INCOMPLETE`, cross-platform x264/AREA white-text halo masking with shallow title-bar protection, `rotation`/`SAR` normalization, 10-bit YUV, real temporal continuity, truncated-media `INCOMPLETE`); tightened `post_aac <= -2.0 dBTP`, streaming bicubic side-by-side `review-sheet`, per-SKU `sourcing_verification`, 40-capability public whitelist & 16-case semantic trigger anchors, and masked full-repo leak scanning (**781/781** strict tests passing).

- **Seedance 2.6 Flash, Blind-Slimmed Docs (`-45.0%`), Voiceover/Source/Replica Gates & Clean Scripts (v0.10.6-beta)**: Documented `ByteDance Seedance 2.6 Flash` (`4–30s`, `720p`/`1080p`, 10-bit HEVC note on `1080p`, `omni_reference_task_type` boundary); trimmed core Markdown from `99,152 B` to `54,486 B` (`SKILL.md` `48L / 3,478C`) validated via 18-trial cross-model blind benchmark with zero regression; prioritized realistic neural TTS (e.g. ElevenLabs V4/V4 Turbo/V3 Dialogue, actual-char billing) while forbidding free robotic TTS on commercial voiceover; required real in-stock physical products with verifiable source links; restored full pre-prod social-media high-heat viral benchmark workflow and added a 6-point 1:1 replica pre-prod/geometry/frame-by-frame audit gate; cleaned all `7` non-exempt inline comments in `scripts/postprod_kit.py` (`docs/ADR_SCRIPTS.md`, **229/229** strict tests passing).

- **BGM Workflow Delegated to `ai-bgm-production` (v0.10.5-beta)**: Replaced duplicated BGM sourcing, licensing, cooldown, hook cut, ducking, and `mono_fold_loss_db` QA rules with concise pointers to sibling skill `ai-bgm-production`, keeping video-only VO sync, Foley, Room Tone, and post-cut V2A/upscale intact.

- **Hardened Validator & `postprod_kit.py` QA Engine (v0.10.3-beta)**: Extended `validate_skill.py` leak scanning to top-level `evals/*.json`, enforced `>=2` positive trigger routes, tightened `--mode project` gates (market/benchmark/disclosure/WPM/est_cost/single-model/native-HD/`ai_clip` trim bounds); upgraded `postprod_kit.py` with `silent_pdp` non-silent audio hard-fail, `audio_coverage_sync`, exact planned `frame_count`, per-segment `web_recording` dup `<=1%`, `390x844` warning, unconditional `still_card` rules, `source_type` enum, and CTA `backdrop_scrim` checks (**229/229** strict tests passing).

- **Dual-Model Word-by-Word Audit, Dual-Tier Cap, Single-Model Lock & Schema-First Billing Guards (v0.10.2-beta)**: Applied 47 consensus edits across 20 files through 2 adversarial review rounds (`Gemini 4 Neon` × `codex/gpt-6.3-astra`), closing all dangling internal refs (`Rule 9`), unifying the cumulative 3-attempt cap across fallback paths, adding `poll_paused` to `provider_config.template.json`, requiring per-model `GET /api/v1/models/{model}/schema` checks with conditional watermark disabling, tightening `<10k` view rejection (engagement fallback only when views are hidden), unifying `silent_pdp` audio checks & AI-shot-only single-model enforcement (`0` allowed for pure live-action/recordings), and applying 2 surgical `postprod_kit.py` fixes (`SKILL.md` `67` lines / `4,185` chars; `153/153` strict tests passing).

- **Trigger/Exclusion Boundaries, Static-vs-Dynamic Disambiguation & 12-Case Routing Suite (v0.10.1-beta)**: Hardens [SKILL.md](skill/ai-video-production/SKILL.md) `description` and body callout to explicitly exclude standalone static product image suites and private ops portals/ad-code boxes/internal warehouses; disambiguates dynamic PDP videos (`静音动态主图视频` / dynamic MP4) across [ecom-verticals-and-conversion.md](skill/ai-video-production/references/ecom-verticals-and-conversion.md), [capability-routing.md](skill/ai-video-production/references/capability-routing.md), and [localization-cn-and-global.md](skill/ai-video-production/references/localization-cn-and-global.md); adds required sanitized 12-case [evals/trigger_suite.json](evals/trigger_suite.json) (`positive`/`negative`/`cross_boundary`/`regression`, `0%` negative false-trigger rate), aligns [validate_skill.py](tools/validate_skill.py) lean warnings (`>80` lines / `>4200` chars) + exclusion-boundary regex check, and grows [test_postprod.py](tools/test_postprod.py) (`--strict`) to **153/153** passing assertions.

- **Pre-Shoot Viral Heat Gate, 7D Cultural Localization & Postprod Integrity (v0.10.0-beta)**: Locks real vertical high-heat benchmarks (`bench_norm.mp4` + 1–2 comment pain points) BEFORE `K01` with authenticated browser login-pause fallback and `COLD_SKU_SWAP_CANDIDATE` escalation (forbidding post-hoc backfilling & RAW-vs-FX self-benchmarking); adds 7-dimension `market_context` (publish-date 7–21d holiday/cutoff windows, 10-market slang/false-friend table, BGM cultural fit/dedup/non-zero intro skip/seasonal quarantine, RHD/LHD driving-side & single-unit/currency rules, independent 3-track copy with upfront statutory ad disclosures, anti-MT cloning) and archetype `promo_requires_card` gating; bans AI tape-measure/dial numeric proof and impossible physics; enforces pre-render 1:1 beat-to-unique-asset audits, beat-synced captions with overflow/space/flag-emoji/scrim checks, exact-SKU/flag/currency web-recording checks, compliance-scanner false-positive guards, and atomic 4-spot revision sync; extends `storyboard.template.json` & [validate_skill.py](tools/validate_skill.py) (backward-compatible), grows `test_postprod.py --strict` to **144/144**, adds **Eval 8** (8 assertions; `8` scenarios / `70` total), and keeps [SKILL.md](skill/ai-video-production/SKILL.md) at `60` lines (`3,775` chars).

- **50.2% Size Reduction, Zero-Disclaimer Craft Focus & `scaffold` CLI (v0.9.0-beta)**: Streamlined [SKILL.md](skill/ai-video-production/SKILL.md) to `60` lines (`3,619` chars) and compressed the 10 reference manuals by `58.7%` (full 19-file skill `117,122 -> 58,342` chars, `-50.2%`) while stripping defensive CYA disclaimers (`PENDING_*`, `[待3镜沙盒自测]`, mandatory all-`false` compliance ceremony, and retired Sora 2 docs); added `postprod_kit.py scaffold --video-id <id> --out-dir <dir>`, `float64` `-32768` peak overflow protection, VFR jitter (`cfr_timing`), dual-backend `color_space_sdr`, `silent-pdp` spec conflict exit `2`, 9:16 bottom overflow & `room_tone_dbfs` bounds, capability whitelist & multi-file bundle validation in [validate_skill.py](tools/validate_skill.py), **127/127** passing tests in `test_postprod.py --strict`, and CI `av numpy` installation.

- **Dual-Model `GPT 6.3 Astra ⇄ Gemini` Cross-Reviewed Polish, Fast Track Switch, Hardened `postprod_kit.py` & Deterministic Builds (v0.8.0-beta)**: Audited every character across all 19 distributable files (plus Round-2 cross-arbitration on Fast Track & the 6 new rules), streamlined [SKILL.md](skill/ai-video-production/SKILL.md) to `117` lines (`6,983` chars) with converged SSOT ownership (`ecom` for VTON, `api-adapters` for 5-class precedence & `submission_unknown`/`poll_paused`, `workflow-and-gates` as routing SSOT) and a **Fast Track (3-line market/compliance/budget header + 5 non-negotiable floors + full `probe`) vs Full Pipeline** 2-tier routing switch, hardened [postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) (strict JSON, valid renderer tokens, `Fraction` timeline math, 36f@24fps freeze streak, pre-resample native `sample_peak` + FIR flush, FFmpeg CLI frame-order PTS, 9:16 `>=720x1280` & `y_px` safe-zone bounds, `silent_pdp` 3:4 width scaling, terminal `still_card` static-exemption lock, `probe --help` fix, honest `layer1_coverage_complete: false`), unified [validate_skill.py](tools/validate_skill.py) on `analyze_assembly_spec()` with `--storyboard/--hero/--provider/--mode` + mandatory paid-approval flag checks + matched-template cross-checks + masked blocklists, verified **108/108** regression assertions in `--strict` mode + byte-identical deterministic `ZIP_DEFLATED` packaging in [build_release.py](tools/build_release.py) + exact `target_sha` checkout guard in [release.yml](.github/workflows/release.yml), added pre-production VO unit budgets, non-synonym 2-line subtitle rules, and corrected live upstream model/regulatory specifics (`Sora 2` `2026-09-24` retirement, `Runway` ratio/seed, `Kling 4.0` HDR/auth, `MiniMax H3`, `NB3`, `LTX-2`, `Wan 2.2`, JP stealth-marketing rules, UK Mothering Sunday calendar, safe-zone `x_center=470px`).

- **C-Lite Zero-Dep Post-Production Kit, Schema 1.1 & 5D Regional Context (v0.7.0-beta)**: Ships [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) (`env | plan | probe`, zero required third-party deps, dual `PyAV ⇄ FFmpeg` backends), upgrades both `storyboard` & `assembly_spec` to **Schema `1.1`** (master `24fps` CFR priority & 4-guard `Practical-RIFE` `[待3镜沙盒自测]` quarantine, shared `static_exempt_ranges` across L15 freeze & L16 `raw/active_dup_ratio` for `silent_pdp` end-cards preceded by `hard_cut_0f`, unambiguous output `dur_s` & single-sided `transition_in`, 2-pass `ebur128` LUFS mutually exclusive with RMS, capability-probed Windows-safe Latin/CJK `Pillow RGBA` vs Fail-Closed Chromium/Remotion Arabic/Thai `HTML/CSS Alpha` RTL/`<bdi>` ladder, and explicit rejection of `Pycaps`/`pyautoflip`/core `pyJianYingDraft`/UGC `Real-ESRGAN` bloat), and adds mandatory per-video **5D Market Context (`market_context`)** covering country×platform tone, hemisphere season inversion, idiomatic non-translationese copy, customs/taboos, and offline `PENDING_LIVE_TREND_CHECK` + 3-gate trend safety.

- **Large-Batch QA, Zero-Waste Repair Funnel & Claim/Trademark Boundaries (v0.6.0-beta)**: Introduces orthogonal Claim-Evidence (`L1/L2/L3`) & Trademark (`T1/T2/T3`) compliance (preventing false bans on verified `*-free` / qualified `compatible with` while blocking `#hashtag` squatting & unverified claims), optional `state_delta` conservation (`N -> N-1`), orthogonal anti-ping-pong pacing (no rigid benchmark cut-count floor), camera-compensated `PSEUDO_STATIC` checks (exempting static end-cards) + `>=5%–8%` final-frame margin QA, recommended `6px` anti-bleed contact-sheet spacing (`tile_gap_px: 6`), offline read-only heterogeneous `--output-schema` batch audits, a **Wave 1 (text/4-point parity) → Wave 2 (0-gen trim window + evidence re-check) → Wave 3 (single-shot remake + 4-item sweep)** funnel, asymmetric keyframe-burst routing (`max_concurrency`), strict non-text `480p` boundaries, and 1-shot billing probes separated from 3-shot `/probe` tests.

- **Product-First Viral Benchmark Workflow (v0.5.0-beta)**: For product-centric videos, replaces cross-category reuse of legacy account clips with live cross-platform discovery across **TikTok, Instagram Reels, Douyin, and Xiaohongshu (plus YouTube Shorts)** using a two-tier match ladder (`exact_same_sku` > `same_category_mechanism`), tracked via `benchmark_template` in `storyboard.json` and `no_unauthorized_pixel_copy` localization checks (100% stripping source watermarks/foreign UI when adapting domestic templates overseas); persona-starter & brand-IP episodic series stay on their dedicated template track and graft single-item viral demo skeletons only during soft commerce episodes.

- **100% Provider- & Stack-Agnostic + Live Model Radar**: Unified abstraction across aggregator APIs (KIE, fal.ai, Replicate, HeyGen), direct APIs (Google, OpenAI, Kling, MiniMax, Runway, ElevenLabs, Suno), MCP tool pools, local ComfyUI/Wan/LTX-2 stacks, custom REST endpoints, and **zero-API WebUI workflows** (Kling, Jimeng, Midjourney, CapCut Web via two-stage manual handoff). Automatically checks live vendor pricing/docs on model launches, parameter/billing changes, or same-price upgrades and proposes minimal patches at task completion.
- **4 Production Formats × 6 High-Difficulty Verticals × Global Markets**:
  - Covers **pure AIGC, live-action shooting, compliant remix/re-editing, and real+AI hybrid** pipelines (plus a small-gadget shortcut using real handheld action + AI multilingual voiceovers, and an optional 3–5 creator A/B/C workflow-validation protocol);
  - Specialized playbooks for **Apparel/VTON (fit/fabric/sheer fidelity), Food, Beauty (4-surface ad/PDP compliance), Large Appliances, Collectibles/Blind Boxes, and POD Custom Gifts** (3 universal formats + mandatory Mockup/Preview & IP/likeness guards);
  - 6s conversion front-loading rule (`0–3s` pain hook + `3–6s` contrast/result before `6s+` tutorials) and 48–72h organic `80/20` conversion-pool screening (sample-size gated);
  - Market-specific compliance & typography for **US/EU/ANZ** (TikTok/Meta/Amazon, FTC `#ad`), **China** (Douyin/Qianchuan, Xiaohongshu, Taobao/Tmall, Ad Law), **Southeast Asia** (TikTok Shop SEA/Shopee/Lazada 6-market scripts, Halal rules, regional plugs, COD safe zones), **Japan/Korea**, **MENA** (Arabic RTL shaping), and **LATAM** (pt-BR/ES);
  - **12 image/video model family field guides** + local open-source stack (`ComfyUI`, `Wan 2.2`, `LTX-2 8n+1`, `Faster-Whisper`, license-free `HTML/CSS + Headless Chromium + PyAV`, plus optional legacy `Remotion` noting its >3-person commercial license). Unverified items are strictly tagged for 3-shot sandbox testing.
- **Battle-Tested Anti-Failure Craft**:
  - `70%` first-frame lock + `2–5s` single-action micro-motion + local `0`-frame hard cuts;
  - Authentic smartphone optics (optical plate softening before crisp text overlays), flat star-topology master anchor (no multi-hop color drift), positive-only prompting (zero negative-word leakage), `2×` packaging text verification, and single-SKU cropping;
  - `6` mechanical FL2V dual-frame physics locks, `5–8cm` hand-off alignment, `3`-roll / `2`-consecutive-fail stop-loss, Layer 1 deterministic technical probe, and Layer 2 spoiler-free blind QA.
- **Three-Layer Declarative Contracts**: `hero_refs.json` (real asset lock) → `storyboard.json` (DAG generation + compliance/budget gates) → `assembly_spec.json` (zero-cost infinite local re-edits).
- **Context-Efficient Modular Loading**: [SKILL.md](skill/ai-video-production/SKILL.md) is streamlined to `48` lines (`3,478` chars); agents mount only `1–3` of `10` reference manuals per task to prevent cross-model syntax bleed.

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

Evaluated against [evals/evals.json](evals/evals.json) (**8 scenarios, 70 hardened assertions**) plus the 12-case routing & exclusion blind suite in [evals/trigger_suite.json](evals/trigger_suite.json) (historical cumulative table below covers Iterations 1–6 / 7 scenarios & 63 assertions: `62/63 (98.4%)` with_skill vs `6/63 (9.5%)` baseline across Iterations 2–5; Fast Track is verified by unit/contract assertions in `test_postprod.py`):

| Iteration | Scope | With Skill | Baseline (No Skill) | Uplift | Report |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Iteration 1** | Eval 1–3 (21 assertions: fal.ai mechanical commerce, zero-API WebUI matrix, 4-pitfall rescue & custom REST) | `21/21 (100.0%)` | `2/21 (9.5%)` | `+90.5%` | [iteration-1/benchmark.md](evals/runs/iteration-1/benchmark.md) |
| **Iteration 2** | Eval 1–3 hardened to 27 assertions + automated Python audit | `27/27 (100.0%)` | `3/27 (11.1%)` | `+88.9%` | [iteration-2/benchmark.md](evals/runs/iteration-2/benchmark.md) |
| **Iteration 3** | Eval 4–5 (18 assertions: CN/SEA/global compliance, live-action remix, muted PDP video, Runway Gen-4.5 & LTX-2) | `18/18 (100.0%)` | `3/18 (16.7%)` | `+83.3%` | [iteration-3/benchmark.md](evals/runs/iteration-3/benchmark.md) |
| **Iteration 4** | Eval 6 (9 assertions: batch benchmark screening, `L1/L2/L3` & `T1/T2/T3`, Wave 1–3 triage, `state_delta`, offline schema QA) | `9/9 (100.0%)` | `0/9 (0.0%)` | `+100.0%` | [iteration-4/benchmark.md](evals/runs/iteration-4/benchmark.md) |
| **Iteration 5** | Eval 7 (`v0.7.0-beta`, `group/gpt` blind) | `8/9 (88.9%, 0 audit errs)` | `0/9 (0.0%, 30 audit errs)` | `+88.9%` | [iteration-5/benchmark.md](evals/runs/iteration-5/benchmark.md) |
| **Iteration 6** | Eval 7 (`v0.8.0-beta` clean blind, stricter `codex/gpt-6.3-astra`: eliminates `pt-BR` repetition & 259 WPM density, 0 audit errors) | `8/9 (88.9%, 0 audit errs)` | `0/9 (0.0%, 30 audit errs)` | `+88.9%` | [iteration-6/benchmark.md](evals/runs/iteration-6/benchmark.md) |

---

## Quick Start (1 Minute)

### Option 1: Magpie (Recommended, supports auto-updates)
1. Open **Library → Skills** in Magpie.
2. Paste `https://github.com/MOMO0302-02/ai-video-production-skill` into the **Find Skills** search bar.
3. Install `ai-video-production` to your target clients/projects and enable **Auto-update**.

### Option 2: Antigravity / Codex / Cursor / OpenCode
```bash
git clone https://github.com/MOMO0302-02/ai-video-production-skill.git
# Copy skill/ai-video-production into your project's skills directory:
# .agents/skills/ai-video-production  (Antigravity / Codex / OpenCode)
# .cursor/skills/ai-video-production  (Cursor)
```

### Option 3: Validate, Test & Build Release Locally (Python 3.10+, zero required third-party deps)
```powershell
python -B -X utf8 tools/validate_skill.py
python -B -X utf8 tools/test_postprod.py --strict
python -B -X utf8 tools/build_release.py --version 0.10.9-beta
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
│   ├── SKILL.md                       # Master router (67 lines, progressive loading)
│   ├── references/                    # 10 on-demand domain & model manuals
│   ├── assets/                        # 7 standard JSON & Markdown templates
│   └── scripts/postprod_kit.py        # Zero-dep env/plan/probe/review-sheet/scaffold + framing/padding probe CLI
├── evals/                             # 8 scenarios (70 assertions) + 16-case trigger_suite.json & benchmarks
├── tools/                             # Validator, zero-binary media tests & release packager
└── .github/workflows/release.yml      # Automated GitHub Tag & Release packaging workflow
```

> **Note on Reference Language**: `SKILL.md` metadata and README are in English, while the 10 deep-dive manuals in `skill/ai-video-production/references/` are currently authored in Simplified Chinese. Frontier coding agents (Gemini, GPT, and other frontier models) read and apply them natively regardless of your prompt language; an English edition of the reference manuals is on the roadmap below.

---

## Roadmap

1. **Field-Verified Model & Vertical Rules**: Expand model and niche category coverage only after `/probe` and `/fix` verification — zero unverified rules.
2. **English Reference Manuals**: Translate all 10 `skill/ai-video-production/references/*.md` manuals into English for seamless human readability.
3. **Optional Local Production Toolkit (`scripts/`)**: Core deterministic `env / plan / probe` CLI shipped in `v0.7.0-beta` (`scripts/postprod_kit.py`); future additions only after multi-shot sandbox verification (e.g., optional optics/mixing helper or Playwright 9:16 recorder).
4. **Cross-Format Expansion Slots**: Modular opt-in manuals for 16:9 explainers, AI comic dramas, and live-action precision editing while keeping `SKILL.md` compact.

For full historical details and Chinese documentation, see [README_CN.md](README_CN.md) and [CHANGELOG.md](CHANGELOG.md).
