# Skill Benchmark: ai-video-production

**Model**: Gemini 4 Neon
**Date**: 2026-12-10T09:15:58Z
**Evals**: ecom-mechanical-fal-api, website-promo-zero-api-manual, rescue-fix-and-custom-api-probe (1 run each per configuration, 7 assertions per eval = 21 total)

## Summary

| Metric | With Skill | Without Skill | Delta |
|--------|------------|---------------|-------|
| Pass Rate | 100.0% ± 0.0% | 9.5% ± 8.2% | +0.9047 |
| Time | 516.7s ± 175.2s | 402.3s ± 85.3s | +114.3s |
| Output Chars (token proxy) | 89369 ± 45135 | 73041 ± 28630 | +16328 |

## Per-Eval Breakdown

| Eval | With Skill | Without Skill | With-Skill Time | Baseline Time |
|------|------------|---------------|-----------------|---------------|
| ecom-mechanical-fal-api | 7/7 (100.0%) | 1/7 (14.3%) | 570.0s | 464.0s |
| website-promo-zero-api-manual | 7/7 (100.0%) | 0/7 (0.0%) | 659.0s | 438.0s |
| rescue-fix-and-custom-api-probe | 7/7 (100.0%) | 1/7 (14.3%) | 321.0s | 305.0s |

## Analyst Notes

- Overall pass rate jumped from 9.5% (2/21) without skill to 100.0% (21/21) with skill (+90.5% delta) across all 3 toolchains: fal.ai+ElevenLabs API, zero-API Midjourney/Kling WebUI, and custom private REST API troubleshooting.
- Discrimination check: only 2 of 21 assertions passed in baseline (Eval 1 fal.ai budget adherence and Eval 3 failure classification/stop-loss); 19 of 21 assertions cleanly discriminated skill value (100% pass with skill, 0% without).
- Concrete real-world failures avoided by the skill: Eval 1 baseline added artificial sharpening (unsharp=3:3:0.25) to AI video and omitted FL2V mechanical locking; Eval 2 baseline recorded blank loading screens before goto and placed subtitles outside its own declared 9:16 safe zone; Eval 3 baseline mixed case-specific SKUs into KB rules and lacked safety-policy 0-retry fallback and resumable job_ledger.
- Resource tradeoff: with_skill averaged 516.7s vs 402.3s baseline (+114.3s, +28.4%) and generated denser structured artifacts (~89.4k vs ~73.0k output chars, +22.4%). Note: token metric uses output_chars as proxy because subagent logs do not emit token totals.
- Actionable Iteration-2 polish signals caught by strict claim auditing on with_skill runs: (1) Pre-execution JSON templates should default verification flags/statuses to false/PENDING rather than true/verified (Eval 2); (2) Warn against literal-word leakage inside negative prompt phrases like 'zero morphing' or 'zero warm golden cast' (Eval 3); (3) Recommend flat star anchoring (ref[0]=K01) over 4-hop keyframe chains (Eval 1); (4) Restrict provider_config capability_bindings to declared/available providers (Eval 3).
