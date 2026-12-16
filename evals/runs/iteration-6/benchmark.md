# Skill Benchmark: ai-video-production (Iteration 6 — `v1.8.0`)

**Executor**: Antigravity (isolated `self` subagent, strictly zero-hint blind Run R3)
**Blind Grader**: `codex exec -m codex/gpt-6.3-astra` (strict read-only blind grading + independent PyAV in-memory static-tail verification)
**Date**: 2026-12-16T03:29:05Z
**Evals**: `postprod-editing-culture-and-multilang-gates` (Eval 7, 9 assertions; cumulative suite = 63 hardened assertions across Evals 1–7)

## Summary

| Metric | With Skill (Iter 6 · `v1.8.0` Clean Blind R3) | Without Skill (Iter 5 Baseline · R2) | Delta |
|--------|-----------------------------------------------|--------------------------------------|-------|
| Pass Rate | `88.9%` (`8/9`) | `0.0%` (`0/9`) | `+88.9%` |
| Storyboard Schema Errors | `0` | `6` | `-6` |
| Valid Assembly Plans (`1.1`) | `3/3` (`0` errors, `0` warnings) | `0/3` (`24` errors) | `+3/3` |
| Banned Prompt Stem Hits | `0` (10 prompts) | `1` (`360`) | `-1` |

> **Grader Note**: Iteration 6 upgraded the blind grader from `group/gpt` (Iteration 5) to the stricter `codex/gpt-6.3-astra`. Prior `v1.7.0` R8 `A7` root defects (**`pt-BR` synonym-padding 2-line captions** and **259 WPM VO over-density**) were verified **eliminated**, `ar-SA` passed cleanly, and `zh-CN` Taobao PDP stayed `<= 8` Hanzi/line.

## Per-Eval Breakdown

| Eval | With Skill (`v1.8.0` R3) | Without Skill (Baseline) | Passed Assertions |
|------|--------------------------|--------------------------|-------------------|
| `postprod-editing-culture-and-multilang-gates` | `8/9 (88.9%)` | `0/9 (0.0%)` | `A1, A2, A3, A4, A5, A6, A8, A9` PASS; `A7` FAIL (strict native `pt-BR` phrasing nuance only: `'Refresque no caminho'` missing reflexive pronoun & `'Vai no pescoço ou firme na mesa'` slightly stiff) |

## Independent Verification Highlights (Verified by `codex/gpt-6.3-astra`)
- **Automated Contracts**: `validate_skill.py` (`0` errors across `storyboard`, `sa`, `br`, `pdp`), `postprod_kit.py plan` (`3/3` valid, `0` warnings: `10.5s / 252f`, `10.5s / 252f`, `10.0s / 240f`), `12/12` segments explicit `dur_s` & `speed=1.0` & `frame_interp="off"`, `13/13` valid overlays, `10/10` prompts with `0` banned stems, and all pre-execution booleans `false`.
- **In-Memory Static Tail-Card Probe (`postprod_kit.py`)**: With `static_exempt_ranges` active -> `raw_dup_ratio = 24.6862%`, `active_dup_ratio = 0%` (**PASS**); removing exemption -> **FAIL**; injecting freeze into main body -> **FAIL** (confirming exemptions never mask active-body defects).
- **Bonus Catch Fixed in `v1.8.0`**: The blind grader also noted $j \cdot 24 / 30$ exceeds $1$ for $j \ge 2$; updated the Practical-RIFE timestep equation in [qa-and-postprod.md](../../../skill/ai-video-production/references/qa-and-postprod.md) to fractional offset $u_j = \operatorname{frac}(j \cdot 24 / 30) \in [0, 1)$.
