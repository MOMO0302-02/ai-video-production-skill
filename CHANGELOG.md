# Changelog

All notable changes to `ai-video-production-skill` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) (`1.1.0`) and follows pre-GA `0.x-beta` versioning (`1.0.0` is reserved for GA).

**English** · [简体中文](CHANGELOG_CN.md)

## [0.13.0-beta] - 2026-12-31

### Added
- **4-Layer Physical-Causality & Anti-Dry-Spin QA Gate (`scripts/postprod_kit.py`, `references/craft-realism-and-physics.md`, `references/qa-and-postprod.md`, `references/workflow-and-gates.md`, `assets/templates/storyboard.template.json`)**:
  - **Layer 1 Contract Lock (`plan`)**: Enforces explicit `proof_mode: "causal" | "display"` (required in `project` mode, never defaulting to `display`), `action`, `state_delta` (`before -> after`), and `invariants` on causal shots; blocks `display` shots carrying `->` `state_delta` and blocks `still_card` / `static_pan_zoom` / `ken_burns` on causal segments.
  - **Layer 2 Caption-Free Physics Triage (`clip-triage --storyboard --video-id`)**: Renders `START / MID / END` + `2x` active-region contact crops on top of the filmstrip for pre-copy physics checks, plus a lightweight advisory-only affine static-pan/zoom detector (`_detect_f1_affine_static_pan_zoom`) without fragile pixel-diff hard gates.
  - **Layer 3 Hash-Bound Causal Proof Sheets (`review-sheet --spec --storyboard`)**: Generates per-segment `causal_page_*.png` (`START/MID/END` + `2x` crops + `0.2s` filmstrip + action/delta/captions) and writes SHA-256-bound `causal_evidence_manifest` into `review_sheet_manifest.json`.
  - **Layer 4 Anti-Bypass Blind Gate (`review-gate --review-manifest --final`)**: Verifies live MP4 & manifest SHA-256 hashes, enforces monotonic in-range `before/action/result/end_state` observations and 4 sub-verdicts (`effect_verified`, `physics_plausible`, `component_integrity`, `copy_grounded`) that override `>=90` overall scores, routes `OCCLUDED` to `HUMAN_REVIEW_REQUIRED`, and checks `display_audit` (`checked_seg_ids`, `mislabeled_causal_seg_ids`) to block mislabeled action shots.

### Changed
- **BGM Reference Consolidation & Template/Rule Slim-Down (`11 → 10` Manuals, `22 → 21` Distributable Files)**: Merged BGM cutting/ducking/mastering QA into [references/anti-repeat-and-cooldown.md](skill/ai-video-production/references/anti-repeat-and-cooldown.md) and removed redundant `references/chorus-cut-ducking-and-qa.md`, compacted all `7` JSON templates (`23.0 KB → 21.5 KB`, `-6.4%`), tightened Skill Markdown (`41.0 KB → 38.7 KB`, `-5.7%` net after adding the 4-layer causal rules; [SKILL.md](skill/ai-video-production/SKILL.md) at `38` lines / `~1,039` tokens), and updated [evals/trigger_suite.json](evals/trigger_suite.json) & [tools/validate_skill.py](tools/validate_skill.py) allowlists.
- **Expanded Regression Suite & Empirical Validation**: Added Section 14 causal-gate & anti-bypass tests in [tools/test_postprod.py](tools/test_postprod.py), bringing strict local tests to **`1,161/1,161` passing** (`test_postprod.py`: `845`, `test_image_qa.py`: `284`, `test_bgm_skill.py`: `32`, `0` skipped); empirically validated across negative dry-spin/vanishing-part clips (`4/4` cross-family blind rejects, `7/7` anti-bypass CLI blocks), positive end-to-end local video builds, and a 27-video historical blind regression (`0%` false-positive rate across good videos and apparel controls, `100%` precision on genuine fake-action clips).

## [0.12.0-beta] - 2026-12-30

### Added
- **P3 Distributable Zero-Cost Quality Gates (`scripts/postprod_kit.py` & `scripts/image_qa_kit.py`)**:
  - Multi-layer 4-JSON contract validation (`postprod_kit.py plan --hero/--storyboard/--spec/--provider --mode {template,project}`) checking schema, banned prompt stems, single-model lock, sourcing detail URLs (rejecting synthetic/placeholder tokens and non-numeric TikTok video IDs), sandbox-only fallback leakage, empty-URL `brand_text_2x_verified` warnings, WPM, budget arithmetic, and cross-file consistency offline at `$0` — defaulting to `--mode template` for unverified drafts with an explicit `anti_fabrication_hint` if `--mode project` is invoked before live verification; deduplicated [tools/validate_skill.py](tools/validate_skill.py) (`130.2 KB → 73.8 KB`, `-43.3%`) to delegate directly to `postprod_kit.py`.
  - Physical pacing & anti-slow-motion probe (`postprod_kit.py probe-pacing <final.mp4> [--benchmark <bench.mp4>] [--benchmark-single-take]`) outputting exact `orig_cut_times_s` / `cand_cut_times_s` / `orig_shot_durations_sec` and detecting `PACING_TOO_STATIC`, `SLOW_MOTION_PACING_ALERT`, `SHOT_TOO_LONG_DRAG`, and `OPENING_HOOK_TOO_STATIC`.
  - Frame-0 vs keyframe visual consistency gate (`postprod_kit.py clip-triage --keyframe <kf>`) flagging `keyframe_f0_mismatch` and pinning a `[KF REF]` comparison tile on the triage contact sheet.
  - Provider-agnostic L1 blind QA gate (`postprod_kit.py review-gate <critic_a.json> [--critic-b <critic_b.json>] --builder-family <fam> [--family-alias ALIAS=CANONICAL] [--layer1-failed]`) enforcing Layer 1 hard-fail invalidation (`LAYER1_HARD_FAIL_BLOCK`), sequential short-circuit rejection (`<90` or `p0/p1>0`), 3-way model-family mutual exclusion (including vendor/proxy prefix normalization), and non-blocking `minor_notes`.
  - Numeric TikTok carousel floor check (`TIKTOK_SAFE_BOTTOM_VIOLATION` when `safe_bottom_px < 180`) in [scripts/image_qa_kit.py](skill/ai-video-production/scripts/image_qa_kit.py).

### Changed
- **P2 Template Slim-Down & Scaffold SSOT**: Compacted all `7` JSON templates (`27.9 KB → 23.0 KB`, `-17.5%`) without losing schema coverage and refactored `image_qa_kit.py:scaffold_suite()` to derive directly from `assets/templates/image_suite.template.json`.
- **P0+P1 Skill Slim-Down (21 → 11 Deduplicated Reference Manuals, `-33.4%` Markdown / `-81.4%` Single-Video Context Load)**: Consolidated cross-branch duplicate manuals into 11 single-source-of-truth references (`7` Video/Common + `2` Static Image + `2` BGM; `22` distributable files total, [SKILL.md](skill/ai-video-production/SKILL.md) at `38` lines / `~1,075` tokens), paired draft MP4 audits with `bgm_kit.py mix-check --stage post_aac`, added unverified-accessory / port-position / salvaged-clip lineage locks, and added an explicit guard to invoke `scripts/*.py` via `--help`/subcommands instead of reading full script source into context.
- **P0 Hygiene, Anti-Fabrication Hardening & Multi-Model Real-Video Empirical Proof**: Fixed self-contradictory routing text in scenario #21 of [evals/evals.json](evals/evals.json), removed 2 dead zero-caller helpers (`compute_sha256_file`, `_estimate_lufs_and_peak`) from [scripts/bgm_kit.py](skill/ai-video-production/scripts/bgm_kit.py), removed the misleading auto-`remotion` fallback branch in `collect_env()` of [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py), and remapped [evals/trigger_suite.json](evals/trigger_suite.json) & [tools/validate_skill.py](tools/validate_skill.py) allowlists (`1,140/1,140` strict tests passing: `824` video/postprod + `284` image QA + `32` BGM, `0` skipped; empirically verified across multiple distinct frontier model families on 3 real-video A/B benchmarks: `-13.9%` to `-20.8%` faster end-to-end execution, `4/4` zero-error JSON validation, and `+10.25` to `+20` higher independent cross-family blind quality scores).

## [0.11.0-beta] - 2026-12-29

### Added
- **Unified 3-Branch E-Commerce Studio (Video + Static Image/Carousels + BGM/Audio)**: Consolidated standalone static product image/carousel workflows (`6` reference manuals, `image_suite.template.json`, and `scripts/image_qa_kit.py`) and BGM sourcing/licensing/anti-repeat/mastering workflows (`5` reference manuals, `bgm_catalog.template.json`, `bgm_allocation.template.json`, and `scripts/bgm_kit.py`) directly into `skill/ai-video-production/` (`32` distributable files total, progressive on-demand loading via a `49`-line [SKILL.md](skill/ai-video-production/SKILL.md)).
- **Unified Regression Runner & Branch-Level Trigger Validation**: Added [tools/test_all.py](tools/test_all.py), [tools/test_image_qa.py](tools/test_image_qa.py), and [tools/test_bgm_skill.py](tools/test_bgm_skill.py); expanded [evals/evals.json](evals/evals.json) to `21` scenarios (`135` assertions) and [evals/trigger_suite.json](evals/trigger_suite.json) to `26` cases covering all `40` public capabilities with strict branch-level anchor verification (`1,115/1,115` strict tests passing: `802` video/postprod + `281` image QA + `32` BGM).

### Changed
- **Hardened Unified Validator & Release CI**: Upgraded [tools/validate_skill.py](tools/validate_skill.py) to validate all `7` JSON templates and `3` CLI scripts with escaped `\#` local blocklist entries, line-and-SHA256-only overlap diagnostics (no raw prose/host-path echo), masked invalid route/field diagnostics, and fail-closed `--strict-project` CLI gating; simplified [.github/workflows/release.yml](.github/workflows/release.yml) to run `validate_skill.py`, `test_all.py --strict`, and deterministic `.zip`/`.skill` release publishing with safe env-based script inputs.

## [0.10.13-beta] - 2026-12-29

### Changed
- **Cross-Family L1 Blind QA & Dual-Tier Review Sampling**: Clarified in [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) that L1 sequential short-circuit blind QA enforces distinct model families across `Builder`, `Independent Critic A`, and `Cross-Model Critic B` (all three mutually heterogeneous), and unified dual-tier review-sheet sampling (`<=1.0s` + cuts/tail `-200ms`/final frame for standard edits; `0.2s` 5-FPS for 1:1 replicas, matting, and high-motion clips).
- **Benchmark-Aligned Camera/Cut Branching & Model/Template Hygiene**: Updated [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md) and [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) so single-take runway, static-camera, and smooth-pan benchmarks keep their native pacing without forced hard cuts; removed empirically low-pass models from [capability-routing.md](skill/ai-video-production/references/capability-routing.md), replaced retired `seedance_2_mini` in [storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json), and aligned `target_lufs_i` to `-14.5` in [assembly_spec.template.json](skill/ai-video-production/assets/templates/assembly_spec.template.json) (`802/802` strict tests passing).

## [0.10.12-beta] - 2026-12-29

### Added
- **Zero-Cost Pre-I2V `keyframe-gate` & Pre-Assembly `clip-triage` CLI Gates**: Added `postprod_kit.py keyframe-gate` (automated white-background cutout, aspect/resolution preflight, and `1×N` contact strip generation before I2V) and `postprod_kit.py clip-triage` (per-clip golden-window detection, tail-jump trim suggestions, and `RETAKE_OR_DROP` frozen-clip vs `SUBTLE_STEADY` tabletop push-in separation) in [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py), plus `live_model_probe_path` file loading and model-status validation.
- **Format-First Triage, Cut-Before-Copy & Anti-Slow-Pan Pacing**: Codified format-first routing (keeping non-actionable checklists/care guides in static carousels), `1×N` keyframe consistency review, `>=4`-shot fast-cut pacing (`1.2–2.8s` per shot with `1.15–1.45x` speed-up for sluggish AI clips), and writing captions/hooks only after golden-window clip trimming in [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md).

### Changed
- **~50% Skill Documentation & Script Slim-Down (Zero Contract Regression)**: Compressed all distributable Markdown docs by `-51.5%` (`77.7 KB → 37.7 KB`; [SKILL.md](skill/ai-video-production/SKILL.md) reduced to `46` lines) and refactored [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) by `-42.6%` in lines (`6,450 → 3,700` lines) while expanding strict test coverage to `802/802` passing.

### Removed
- **Deprecated Markdown Templates**: Removed `sandbox_probe_template.md`, `compliance_checklist.template.md`, and `manual_webui_brief.template.md`, superseded by declarative JSON templates and CLI gates.

## [0.10.11-beta] - 2026-12-28

### Added
- **L1/L2/L3 Graceful Multi-Tier Blind QA & Model-Agnostic Roles**: Replaced hardcoded review-model/client references with abstract roles (`Builder`, `Independent Critic A`, `Optional Cross-Model Critic B`) and explicit L1 (2 distinct vision models) / L2 (single vision model in a fresh zero-context blind-audit session + mechanical probes) / L3 (text-only/no-vision agent outputting `review-sheet`, compare video, 6-item checklist, and explicit `visual_qa_status: "HUMAN_REVIEW_REQUIRED"`) degradation tiers in [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md) and [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md).
- **Pre-I2V 6-Point First-Frame Cleanliness Gate, Error-to-Fix Routing & Round-2 Full-Video Escalation**: Distinguished single-model-per-final-video (`model_count == 1`) from Round-2 full-video model escalation on physics/freeze/dense-text failure (barring blind identical retries); codified the 6-item pre-I2V first-frame gate and 4-way Error-to-Fix table across [capability-routing.md](skill/ai-video-production/references/capability-routing.md), [workflow-and-gates.md](skill/ai-video-production/references/workflow-and-gates.md), and [craft-realism-and-physics.md](skill/ai-video-production/references/craft-realism-and-physics.md).
- **Website Screen-Recording 7 Hard Rules, `screen_rec` Motion Profile & Post-AAC Remux Guidance**: Documented the `screen_rec` motion profile, 7 web/UI screen-recording rules, post-AAC 4× true-peak re-verification with lossless video-copy gain-trim remux, endcard `<= 2.5s` / VO-overflow guard, caption anti-flicker/anti-orphan rules, backup clip filtering, and carousel-to-video topic sanitization + promised-count checks.
- **Pre-Production A/B/C Capability Tiering & Live Catalog Probe Gate (`<=24h`)**: Added A/B/C pre-shoot tiering (`expected pass-through cost` routing, barring cheap-model trials on high-difficulty tasks and pure-AI push-in for strong manual physical demos lacking real human footage) plus mandatory live model catalog/pricing/24h success-rate snapshot (`live_model_probe.json`, `<=24h`) with Top-3 comparison, backed by mechanical `UNDERPOWERED_MODEL_FOR_TASK` and `STALE_OR_MISSING_LIVE_MODEL_PROBE` checks in [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) and [capability-routing.md](skill/ai-video-production/references/capability-routing.md).
- **3-Tier Review Issue Grading (`p0_issues` / `p1_issues` / `minor_notes`)**: Separated hard blockers (`p0_issues`), material defects requiring rework (`p1_issues`), and non-blocking polish remarks (`minor_notes`, never blocking `APPROVE >= 90`) in [qa-and-postprod.md](skill/ai-video-production/references/qa-and-postprod.md).

### Changed
- **Hardened Full-Repo Sanitization Scanner**: Extended [tools/validate_skill.py](tools/validate_skill.py) to catch client/model review bindings across `README*`, `CHANGELOG*`, `skill/`, and `evals/*.json` with masked diagnostics.

## [0.10.10-beta] - 2026-12-28

### Changed
- **Full Open-Source Sanitization & Standardized Docs**: Replaced overly specific internal-architecture wording in [SKILL.md](skill/ai-video-production/SKILL.md), [README.md](README.md), [README_CN.md](README_CN.md), and [evals/trigger_suite.json](evals/trigger_suite.json) with generic team-internal ops boundaries; adopted unified bilingual landing pages and Keep a Changelog 1.1.0 release notes ([CHANGELOG.md](CHANGELOG.md) · [CHANGELOG_CN.md](CHANGELOG_CN.md)).

## [0.10.9-beta] - 2026-12-28

> Consolidates pre-release CI fixes (`v0.10.7-beta` and `v0.10.8-beta`, removed prior to public release) into one verified GitHub Release (`781/781` strict tests passing across Windows & Ubuntu).

### Added
- **Deterministic Framing & Padding Probe (`probe_framing_padding()`, v1.0.0)**: Detects symmetric, eccentric, and single-sided letterbox/pillarbox bars as well as hard-seam and darkened feathered blur-pad borders in [scripts/postprod_kit.py](skill/ai-video-production/scripts/postprod_kit.py) (`42%` scan depth, `PASS`/`WARN`/`HARD_FAIL`/`INCOMPLETE` verdicts, display `rotation`/`SAR` normalization, 10-bit YUV decoding, temporal continuity checks, and fail-closed `INCOMPLETE` on truncated media), integrated into `postprod_kit.py probe`.
- **Per-SKU Sourcing Verification & Semantic Trigger Anchors**: Added per-SKU 3-branch `sourcing_verification` in templates and validation; expanded [evals/trigger_suite.json](evals/trigger_suite.json) to 16 sanitized cases covering all 15 public video capabilities with explicit public anchors.
- **40-Capability Whitelist & Masked Full-Repo Validator**: Added shared 40-capability public allowlist, decimal-safe prompt hashing, sibling-directory isolation, and full-repo leak scanning with masked diagnostics (zero raw secret echo) in [tools/validate_skill.py](tools/validate_skill.py).

### Changed
- **Stricter Audio & Review-Sheet QA**: Tightened post-AAC true-peak ceiling to `<= -2.0 dBTP` (alongside `final_mix <= -3.5 dBTP`) with non-finite audio rejection; upgraded `review-sheet` to streaming bicubic chroma decoding, side-by-side benchmark vs final contact cards, monotonic timestamps, and mandatory `-200ms` + final-frame coverage.
- **CI Packaging Environment**: Added Pillow installation to [.github/workflows/release.yml](.github/workflows/release.yml) for full visual regression coverage.

### Fixed
- **Cross-Platform Dense White-Text Halo Masking**: Adjusted interior text-halo thresholding on pure-black margin rows with bright text spikes so fast x264/AREA downscaled white-text halos never poison clean black-bar stats while preserving dark-vignette protection.
- **Cross-Encoder Darkened Feathered Blur-Pad Detection**: Added a strict 2D-splice feathered-pad check so darkened `20px`-feathered blur-pads remain reliably detected across 1-/4-/16-core `libx264` threading and CRF 23–24 without adding false positives (`781/781` strict tests passing).

## [0.10.6-beta] - 2026-12-24

### Added
- **ByteDance Seedance 2.6 Flash Guide**: Documented `4–30s` duration, `720p`/`1080p` resolution bounds (10-bit HEVC note on `1080p`), FL2V aspect handling, and `omni_reference_task_type` boundaries in [model-field-guide.md](skill/ai-video-production/references/model-field-guide.md) and [capability-routing.md](skill/ai-video-production/references/capability-routing.md).
- **Voiceover, Real-Product & 1:1 Replica Gates**: Prioritized realistic neural TTS (e.g., ElevenLabs V4/V4 Turbo/V3 Dialogue, actual-character billing) while barring free robotic TTS on commercial voiceovers; required real in-stock physical products with verifiable e-commerce source links; added a 6-point 1:1 replica pre-prod, geometry, and frame-by-frame audit gate.

### Changed
- **Empirical Blind-Benchmarked Slimming (`-45.0%` core Markdown)**: Trimmed code-restating prose across `SKILL.md` and `references/` with zero quality regression across 18 cross-model blind trials while restoring the full pre-shoot high-heat social benchmark workflow.
- **Script Comment Hygiene**: Removed `7` non-exempt inline comments from `scripts/postprod_kit.py` and extracted architectural rationale to [docs/ADR_SCRIPTS.md](docs/ADR_SCRIPTS.md) (`229/229` strict tests passing).

## [0.10.5-beta] - 2026-12-23

### Changed
- **Delegated BGM Rules to `ai-bgm-production`**: Replaced duplicated music sourcing, licensing, cooldown, hook-cut, ducking, and stereo fold-loss QA prose with concise pointers to sibling Skill `ai-bgm-production`, preserving video-only VO sync, Foley, Room Tone, and post-cut V2A/upscale rules (`0` cross-repo duplicate overlaps).

## [0.10.4-beta] - 2026-12-22

### Changed
- **Positive-Only Storyboard Phrasing**: Replaced negative-word phrasing in [storyboard.template.json](skill/ai-video-production/assets/templates/storyboard.template.json) with positive continuity and rigid-geometry wording; synced trigger suite counts in [AGENTS.md](AGENTS.md).

## [0.10.3-beta] - 2026-12-22

### Added
- **Expanded Validator & Postprod QA Gates**: Extended leak scanning to `evals/*.json`, enforced `>=2` positive trigger routes, and tightened `--mode project` contract validation; added `silent_pdp` non-silent audio hard-fail, `audio_coverage_sync`, exact `frame_count` checks, `web_recording` duplicate ratio `<=1%`, `390x844` low-res screen-recording warning, unconditional `still_card` rules, `source_type` enum checks, and CTA `backdrop_scrim` checks (`229/229` strict tests passing).

## [0.10.2-beta] - 2026-12-22

### Changed
- **Dual-Model Cross-Audit (47 Consensus Edits)**: Completed two adversarial review rounds across 20 files, eliminating dangling internal references, unifying the cumulative 3-attempt cap across fallbacks, locking native `720p` (or non-dense-text `480p/540p` + single `1080P` post-cut upscale) and single AI video model per video, requiring per-model schema lookups before conditional watermark disabling, and adding `poll_paused` to `provider_config.template.json`.

### Fixed
- **Benchmark, `silent_pdp` & `postprod_kit.py` Fixes**: Unified `<10k` view rejection across all platforms (engagement fallback only when views are hidden), aligned `silent_pdp` delivery checks, and fixed `scaffold` stale path rewriting and 3-line subtitle overflow handling (`153/153` strict tests passing).

## [0.10.1-beta] - 2026-12-21

### Added
- **Explicit Trigger/Exclusion Boundaries & 12-Case Routing Suite**: Clarified video vs standalone static image vs private ops boundaries in [SKILL.md](skill/ai-video-production/SKILL.md), disambiguated dynamic PDP MP4 references across manuals, and introduced sanitized 12-case [evals/trigger_suite.json](evals/trigger_suite.json) (`0%` false-trigger rate, `153/153` strict tests passing).

## [0.10.0-beta] - 2026-12-20

### Added
- **Pre-Shoot Viral Heat Gate & 7-Dimension Localization**: Mandated vertical high-heat benchmark locking (`bench_norm.mp4` + comment pain points) before `K01` with login-wall pause and `COLD_SKU_SWAP_CANDIDATE` escalation; added 7-dimension `market_context`, `promo_requires_card` gating, anti-self-benchmarking checks, beat-synced subtitle/scrim/SKU checks, 4-spot atomic revision sync, and **Eval 8** (`8` scenarios / `70` assertions, `144/144` strict tests passing).

## [0.9.0-beta] - 2026-12-16

### Added
- **`scaffold` CLI & Media Probe Hardening**: Added `postprod_kit.py scaffold`, VFR jitter (`cfr_timing`), dual-backend SDR `color_space_sdr`, 9:16 bottom subtitle overflow, `room_tone_dbfs` bounds, and multi-file bundle validation (`127/127` strict tests passing).

### Changed
- **50.2% Skill Size Reduction**: Compressed the full 19-file Skill by `50.2%` while removing boilerplate disclaimer walls and retired Sora 2 sections.

### Fixed
- Fixed `int16`/`int32` `-32768` peak overflow by promoting true-peak math to `float64`, and enforced `--silent-pdp` spec conflict exit `2`.

## [0.8.0-beta] - 2026-12-16

### Added
- **Fast Track vs Full Pipeline Routing & 6 Practical Commerce Playbooks**: Introduced 2-tier Fast Track routing, 0–6s conversion front-loading, small-gadget hybrid shortcut, 4-surface beauty compliance, POD Custom Gifts vertical, 48–72h organic 80/20 screening, and optional A/B/C creator validation (`108/108` strict tests passing).
- **Deterministic Packaging & CI Guards**: Added fixed-timestamp `ZIP_DEFLATED` deterministic `.zip`/`.skill` packaging in [tools/build_release.py](tools/build_release.py) and exact `target_sha` checkout checks in [.github/workflows/release.yml](.github/workflows/release.yml).

### Changed
- **Dual-Model Cross-Reviewed Consolidation**: Converged SSOT ownership across all 19 files, unified `validate_skill.py` on `postprod_kit.analyze_assembly_spec()`, calibrated upstream model/regulatory specifics (including Sora 2 retirement, UK Mothering Sunday, Japan stealth-marketing rules), and hardened PyAV/FFmpeg audio peak and timeline `Fraction` math.

## [0.7.0-beta] - 2026-12-15

### Added
- **Zero-Mandatory-Dep `scripts/postprod_kit.py` (`env | plan | probe`)**: Shipped dual-backend (`PyAV` / `FFmpeg`) Layer 1 technical probe CLI, Schema `1.1` (`24fps` CFR priority, `static_exempt_ranges`, 2-pass `ebur128` LUFS, RTL/Thai Fail-Closed rendering ladder), 5D `market_context`, automated GitHub Release workflow, and **Eval 7** (`8/9` blind vs `0/9` baseline).

## [0.6.0-beta] - 2026-12-14

### Added
- **Orthogonal Compliance, Wave 1–3 Repair Funnel & Offline Batch QA**: Introduced `L1/L2/L3` claim-evidence and `T1/T2/T3` trademark rules, optional `state_delta` conservation, camera-compensated `PSEUDO_STATIC` checks, Wave 1–3 triage funnel, `tile_gap_px: 6` contact sheets, and **Eval 6** (`9/9` blind vs `0/9` baseline).

### Changed
- Streamlined `SKILL.md` to 120 lines and replaced the rigid `75%` cut-count floor with dual-orthogonal pacing.

## [0.5.0-beta] - 2026-12-14

### Changed
- **Product-First Viral Benchmark Workflow**: Replaced legacy cross-category clip reuse with live cross-platform discovery (`exact_same_sku` > `same_category_mechanism`) tracked via `benchmark_template` and `no_unauthorized_pixel_copy`.

## [0.4.1-beta] - 2026-12-11

### Added
- **Live Model Radar & Evolution Patches**: Added automatic live vendor doc/pricing verification on model launches, parameter changes, or same-price upgrades, proposing minimal Skill patches at task end.

## [0.4.0-beta] - 2026-12-11

### Added
- **Global Market Matrix, 12 Model Families & All Production Formats**: Expanded localization across CN, US/EU/ANZ, SEA, JP/KR, MENA, and LATAM; added Collectibles/Blind Boxes, live-action, and compliant remix playbooks; expanded model guides to 12 families.

### Changed
- Formalized the 4-tier routing decision priority, same-price retirement rules, and `2–5s` micro-motion shot windows.

## [0.3.0-beta] - 2026-12-11

### Added
- Added **Runway Gen-4 Turbo / Gen-4.5**, **Wan 2.2**, and **LTX-2 / LTX-2.3** field guides, plus **Eval 4–5** (`18/18` vs `3/18` baseline) and sanitized `.local-blocklist.txt` scanning in `tools/validate_skill.py`.

## [0.2.0-beta] - 2026-12-11

### Added
- Established standalone `ai-video-production-skill` repository with 4 high-difficulty e-commerce verticals, CN/global localization guide, zero-dep validator, and release builder.

## [0.1.0-beta] - 2026-12-10

### Changed
- Hardened pre-execution state hygiene, positive-only prompting, star-topology master anchoring, error classification precedence, and 9:16 subtitle auto-wrapping (`27/27` assertions passing vs `3/27` baseline).

## [0.0.1-beta] - 2026-12-10

### Added
- Initial provider-agnostic e-commerce short-form video production Skill (`SKILL.md`, 8 reference manuals, 7 JSON/Markdown templates, 5-primitive adapter contract; `21/21` assertions passing vs `2/21` baseline).

[Unreleased]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.11.0-beta...HEAD
[0.11.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.13-beta...v0.11.0-beta
[0.10.13-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.12-beta...v0.10.13-beta
[0.10.12-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.11-beta...v0.10.12-beta
[0.10.11-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.10-beta...v0.10.11-beta
[0.10.10-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.9-beta...v0.10.10-beta
[0.10.9-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.6-beta...v0.10.9-beta
[0.10.6-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.5-beta...v0.10.6-beta
[0.10.5-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.4-beta...v0.10.5-beta
[0.10.4-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.3-beta...v0.10.4-beta
[0.10.3-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.2-beta...v0.10.3-beta
[0.10.2-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.1-beta...v0.10.2-beta
[0.10.1-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.10.0-beta...v0.10.1-beta
[0.10.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.9.0-beta...v0.10.0-beta
[0.9.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.8.0-beta...v0.9.0-beta
[0.8.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.7.0-beta...v0.8.0-beta
[0.7.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.6.0-beta...v0.7.0-beta
[0.6.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.5.0-beta...v0.6.0-beta
[0.5.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.4.1-beta...v0.5.0-beta
[0.4.1-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.4.0-beta...v0.4.1-beta
[0.4.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/compare/v0.3.0-beta...v0.4.0-beta
[0.3.0-beta]: https://github.com/MOMO0302-02/ai-video-production-skill/releases/tag/v0.3.0-beta
