# Skill Benchmark: ai-video-production (Iteration 5)

**Executor**: Antigravity (isolated `self` subagent)
**Blind Grader**: `codex exec -m group/gpt` (blind `Candidate_Jade` vs `Candidate_Basalt`) + deterministic Python audit (`validate_skill.py` + `postprod_kit.py plan`)
**Date**: 2026-12-15T03:00:35Z
**Evals**: `postprod-editing-culture-and-multilang-gates` (Eval 7, 9 assertions covering v1.7.0 C-Lite editing architecture + 5D regional market context; cumulative suite = 63 assertions across Evals 1–7)

## Summary

| Metric | With Skill (Iter 5 · R8) | Without Skill (Baseline · R2) | Delta |
|--------|--------------------------|-------------------------------|-------|
| Pass Rate | `88.9%` (`8/9`) | `0.0%` (`0/9`) | `+88.9%` |
| Storyboard Schema Errors | `0` | `6` | `-6` |
| Valid Assembly Plans (`1.1`) | `3/3` (`0` errors) | `0/3` (`24` errors) | `+3/3` |
| Banned Prompt Stem Hits | `0` | `1` (`360`) | `-1` |

## Per-Eval Breakdown

| Eval | With Skill (Iter 5 · R8) | Without Skill (R2) | Passed Assertions |
|------|--------------------------|--------------------|-------------------|
| `postprod-editing-culture-and-multilang-gates` | `8/9 (88.9%)` | `0/9 (0.0%)` | `A1, A2, A3, A4, A5, A6, A8, A9` PASS; `A7` FAIL (`pt-BR` subtitle repetition + 259 wpm VO density) |

## Honest Findings & Improvements Shipped (R1 → R8)

- **Real Defects Caught & Fixed During Calibration**:
  1. Bumped `storyboard.template.json` to Schema `1.1` alongside `assembly_spec.template.json` (`market_context` enforcement in `validate_skill.py`).
  2. Unified Taobao `1:1` / `3:4` silent PDP copy length across `localization-cn-and-global.md` and `ecom-verticals-and-conversion.md` (`<= 10` Chinese chars per line including static spec-card lines).
  3. Clarified `hard_cut_0f` (no multi-frame blend) before declared `static_exempt_ranges` in `qa-and-postprod.md`, explicit `raw_dup_ratio` reporting alongside `active_dup_ratio` gating, and explicit Tier 0 (`FFmpeg/PyAV`, `Pillow`, `Faster-Whisper`) vs `[待3镜沙盒自测]` Tier 1/2 tagging.
  4. Added idiomatic target-language verb-object rewriting and full localized VO script inclusion requirements in `localization-cn-and-global.md`, eliminating Arabic (`ar-SA`) translationese (passed A7 Arabic & Chinese cleanly in R7/R8).
- **Remaining Disclosed Gap on R8 (`A7`)**: Blind GPT grading scored R8 honestly at **`8/9`** (`+88.9%` over baseline `0/9`, `0` schema errors vs `30` baseline errors): `pt-BR` generated one tautological two-line caption (`Vento bem silencioso / sem fazer barulho`) and packed `67` words into `15.5s` (`~259` wpm). Combined cumulative hardened suite (Iterations 2–5, Evals 1–7): **`62/63 (98.4%)` `with_skill`** vs **`6/63 (9.5%)` `without_skill`**.