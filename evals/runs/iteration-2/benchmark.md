# Skill Benchmark: ai-video-production (Iteration 2)

**Model**: Gemini 4 Neon
**Date**: 2026-12-10T09:40:25Z
**Evals**: ecom-mechanical-fal-api, website-promo-zero-api-manual, rescue-fix-and-custom-api-probe (1 run each per configuration, 9 tightened assertions per eval = 27 total)

## Summary

| Metric | With Skill (Iter 2) | Without Skill (Baseline) | Delta |
|--------|---------------------|--------------------------|-------|
| Pass Rate | 100.0% ± 0.0% | 11.1% ± 11.1% | +0.8889 |
| Time | 501.0s ± 85.0s | 402.3s ± 85.3s | +98.7s |
| Output Chars (token proxy) | 80953 ± 40504 | 73041 ± 28630 | +7913 |

## Per-Eval Breakdown

| Eval | With Skill (Iter 2) | Without Skill | With-Skill Time | Baseline Time |
|------|---------------------|---------------|-----------------|---------------|
| ecom-mechanical-fal-api | 9/9 (100.0%) | 1/9 (11.1%) | 587.0s | 464.0s |
| website-promo-zero-api-manual | 9/9 (100.0%) | 0/9 (0.0%) | 499.0s | 438.0s |
| rescue-fix-and-custom-api-probe | 9/9 (100.0%) | 2/9 (22.2%) | 417.0s | 305.0s |

## Analyst Notes

- Iteration 2 raised the bar from 21 to 27 assertions (+6 tightened checks targeting every Iteration-1 claim defect) and achieved 27/27 (100.0%) with_skill vs 3/27 (11.1%) without_skill (+88.9% delta).
- All 6 targeted refinements succeeded cleanly under programmatic Python verification: (1) 100% PENDING/false pre-execution statuses across Eval 1 & Eval 2; (2) 0 banned fake-light/deformation stems even inside negative clauses across Eval 1 & Eval 3; (3) flat star anchoring <=2 hops in Eval 1 (eliminating the 4-hop chain); (4) 0 dangling provider prefixes + explicit safety_policy precedence + sandbox_probe isolation across all 3 evals; (5) explicit max_width_px<=868 & auto_wrap=true on every caption overlay; (6) honest occurrence_count=1 on 1st-occurrence KB entries in Eval 3.
- Efficiency improved alongside quality: with_skill mean execution time dropped from 516.7s (Iter 1) to 501.0s (Iter 2, -15.7s) and output chars became tighter (~81.0k vs ~89.4k), while SKILL.md stayed at 133 lines.
- Non-discriminating check: only 3 of 27 assertions passed in baseline (Eval 1 fal.ai budget, Eval 3 failure classification/stop-loss, and Eval 3 3-shot sandbox plan); 24 of 27 assertions cleanly separated skill value (100% vs 0%).
- Minor residual nuances logged in claims (non-blocking): Eval 1 had a $0.06 TTS double-count in an optional prose calculation and omitted one defined fallback key from capability_bindings; Eval 2 kept 'zero extra struts/rubber-like bending' (structural locks, not banned stems) alongside a 'zero residual' prose remark; Eval 3's K01 rewrite block included inline Chinese layer tags that should be stripped before pasting into English models.
