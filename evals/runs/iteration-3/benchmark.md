# Skill Benchmark: ai-video-production (Iteration 3)

**Model**: Gemini 4 Neon
**Date**: 2026-12-11T02:46:38Z
**Evals**: cn-hybrid-pdp-and-ad-diag, global-multilang-food-and-appliance (1 run each per configuration, 9 tightened assertions per eval = 18 new assertions; cumulative suite = 45 assertions)

## Summary

| Metric | With Skill (Iter 3) | Without Skill (Baseline) | Delta |
|--------|---------------------|--------------------------|-------|
| Pass Rate | 100.0% ± 0.0% | 16.7% ± 7.8% | +0.8333 |
| Time | 625.0s ± 80.6s | 500.0s ± 195.2s | +125.0s |
| Output Chars (token proxy) | 106833 ± 32318 | 78948 ± 34677 | +27886 |

## Per-Eval Breakdown

| Eval | With Skill (Iter 3) | Without Skill | With-Skill Time | Baseline Time |
|------|---------------------|---------------|-----------------|---------------|
| cn-hybrid-pdp-and-ad-diag | 9/9 (100.0%) | 1/9 (11.1%) | 568.0s | 362.0s |
| global-multilang-food-and-appliance | 9/9 (100.0%) | 2/9 (22.2%) | 682.0s | 638.0s |

## Analyst Notes

- Iteration 3 adds 2 high-density vertical/localization/new-model evals (18 assertions) directly testing `references/ecom-verticals-and-conversion.md`, `references/localization-cn-and-global.md`, Runway Gen-4.5, and LTX-2 (`8n+1`) updates, achieving **18/18 (100.0%)** `with_skill` vs **3/18 (16.7%)** `without_skill` (`+83.3%` delta).
- Combined with Iteration 2's 27/27 (100.0%) on Eval 1–3, the full 5-eval regression suite covers **45 assertions** across cross-backend e-commerce, zero-API web promo, rescue/probe, CN real+AI hybrid/silent PDP, and trilingual (EN/DE/TH) global rollout.
- Automated Python verification confirmed: 11/11 JSON deliverables valid across Eval 4 & Eval 5 `with_skill` runs, 0 banned fake-light/deformation stems (even inside negative clauses), 0 dangling provider prefixes, explicit `disable_artificial_sharpen=true` & `apply_before_overlays=true`, and 100% `PENDING_...` / `false` pre-execution status hygiene.
- Non-discriminating check: 15 of 18 assertions cleanly separated skill value (`100%` vs `0%`); baseline only passed Eval 4 Q6 (0-cost Qianchuan A/B ad re-edit), Eval 5 Q5 (avoiding chipmunk VO speedup via elastic handles), and Eval 5 Q6 (plug/unit/hands/disclosure matrix).
- Feedback loop closure: cross-run review surfaced two practical Thai localization pitfalls (enforcing HarfBuzz/raqm shaping instead of bare FFmpeg `drawtext` + checking TTS model language support before batch runs), immediately folded into `references/localization-cn-and-global.md`.
