#!/usr/bin/env python3
"""Zero-dependency validator for the ai-video-production skill repository.

Checks:
1. SKILL.md YAML frontmatter compliance (stdlib parser) & line/char lean budget.
2. Markdown relative link integrity across all files in skill/ai-video-production/.
3. Strict JSON syntax & evals/evals.json structural integrity.
4. Strict template contracts (hero_refs, storyboard, assembly_spec, provider_config):
   required blocks, strict booleans, arithmetic, internal keyframe refs/star hops,
   word-boundary banned prompt stems, and narrow unambiguous template copy sanity.
5. Business-leakage, host-path, and masked plaintext-secret scan across skill/.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

VALID_FPS = {24, 25, 30, 60}
VALID_AUDIO_MODES = {
    "vo_plus_bgm",
    "zero_vo_pure_asmr",
    "cinema_sfx_only",
    "bgm_plus_foley",
    "silent_pdp",
}
VALID_FRAME_INTERP = {"off", "rife_quarantine"}
VALID_FPS_POLICIES = {"match_master_cfr", "native_24_cfr", "live_action_30_cfr"}
VALID_CAPTION_RENDERERS = {
    "auto_probe",
    "pillow_rgba",
    "pillow_raqm",
    "libass",
    "chromium_png",
    "remotion",
    "manual_cue_only",
}

ALLOWED_FRONTMATTER_KEYS = {
    "name",
    "description",
    "license",
    "allowed-tools",
    "metadata",
    "compatibility",
}

SECRET_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})"
)
HOST_PATH_PATTERN = re.compile(
    r"[A-Za-z]:\\(?:Users|Workspace|Toolbox|Infra|Desktop|Documents)\\",
    re.IGNORECASE,
)

BANNED_PROMPT_PATTERNS = [
    re.compile(r"\bwarm\s+golden\b", re.IGNORECASE),
    re.compile(r"\bstudio\s+fill\s+light\b", re.IGNORECASE),
    re.compile(r"\bfairy[- ]light\b", re.IGNORECASE),
    re.compile(r"\bcozy\s+warm\s+glow\b", re.IGNORECASE),
    re.compile(r"\bporcelain\s+skin\b", re.IGNORECASE),
    re.compile(r"\bunbranded\b", re.IGNORECASE),
    re.compile(r"\bmorph(?:ing|ed|s)?\b", re.IGNORECASE),
    re.compile(r"\bfast\s+zoom\b", re.IGNORECASE),
    re.compile(r"\b8k\b", re.IGNORECASE),
    re.compile(r"\bdslr\b", re.IGNORECASE),
    re.compile(r"\bspin(?:ning|s)?\b", re.IGNORECASE),
    re.compile(r"\b360(?:\s*°|\s*deg(?:ree)?s?)?\b", re.IGNORECASE),
    re.compile(r"\b(?:TBD|TODO)\b|待补充", re.IGNORECASE),
]

NARROW_TEMPLATE_COPY_PATTERNS = [
    re.compile(r"(?<![A-Za-z0-9_])#(?:magsafe|apple\s*watch|applewatch|ipod|lego)\b", re.IGNORECASE),
    re.compile(r"\bin\s+(?:1|one)\s+second\b", re.IGNORECASE),
    re.compile(r"\bcompletely\s+flat\b", re.IGNORECASE),
    re.compile(r"\b(?:TBD|TODO)\b|待补充", re.IGNORECASE),
]


def mask_secret(val: str) -> str:
    if len(val) <= 8:
        return "***"
    return f"{val[:4]}***{val[-2:]}"


def is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def is_strict_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def load_local_blocklist(repo_root: Path) -> re.Pattern[str] | None:
    """Optionally load private business terms from gitignored .local-blocklist.txt."""
    bl_path = repo_root / ".local-blocklist.txt"
    if not bl_path.exists():
        return None
    terms = [
        line.strip()
        for line in bl_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not terms:
        return None
    return re.compile("(" + "|".join(re.escape(t) for t in terms) + ")", re.IGNORECASE)


def parse_simple_frontmatter(text: str) -> dict[str, str]:
    """Parse standard SKILL.md YAML frontmatter using stdlib only."""
    match = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.DOTALL)
    if not match:
        raise ValueError("Missing or malformed YAML frontmatter delimiters (--- ... ---).")

    lines = match.group(1).splitlines()
    data: dict[str, str] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not kv:
            raise ValueError(f"Unrecognized frontmatter line: {line!r}")
        key, val = kv.group(1), kv.group(2).strip()
        if val in (">-", ">", "|-", "|"):
            fold = val.startswith(">")
            block: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            data[key] = (" ".join(b for b in block if b) if fold else "\n".join(block)).strip()
            continue
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        data[key] = val
        i += 1
    return data


def _validate_evals(evals_obj: object, errors: list[str]) -> None:
    if not isinstance(evals_obj, dict):
        errors.append("evals/evals.json root must be a JSON object.")
        return
    evals_list = evals_obj.get("evals")
    if not isinstance(evals_list, list) or not evals_list:
        errors.append("evals/evals.json must contain a non-empty 'evals' array.")
        return
    seen_ids: set[int] = set()
    for idx, entry in enumerate(evals_list):
        if not isinstance(entry, dict):
            errors.append(f"evals/evals.json evals[{idx}] must be an object.")
            continue
        eid = entry.get("id")
        if not is_strict_int(eid):
            errors.append(f"evals/evals.json evals[{idx}].id must be an integer.")
        elif eid in seen_ids:
            errors.append(f"evals/evals.json duplicate id: {eid}.")
        else:
            seen_ids.add(eid)
        for field in ("name", "prompt"):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                errors.append(f"evals/evals.json evals[{idx}].{field} must be a non-empty string.")
        exps = entry.get("expectations")
        if not isinstance(exps, list) or not exps or not all(isinstance(x, str) and x.strip() for x in exps):
            errors.append(f"evals/evals.json evals[{idx}].expectations must be a non-empty list of strings.")


def _validate_hero(hero: object, errors: list[str]) -> None:
    if not isinstance(hero, dict):
        errors.append("hero_refs.template.json must be a JSON object.")
        return
    items = hero.get("items")
    if not isinstance(items, list) or not items:
        errors.append("hero_refs.template.json must contain a non-empty 'items' array.")
        return
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"hero_refs.template.json items[{idx}] must be an object.")
            continue
        if not str(item.get("live_status", "")).startswith("PENDING"):
            errors.append(f"hero_refs.template.json items[{idx}].live_status must start with 'PENDING'.")
        if item.get("watermark_free") is not False:
            errors.append(f"hero_refs.template.json items[{idx}].watermark_free must strictly be boolean false.")
        min_edge = item.get("min_short_edge_px")
        if not is_num(min_edge) or min_edge < 600:
            errors.append(f"hero_refs.template.json items[{idx}].min_short_edge_px must be >= 600.")


def _validate_storyboard(sb: object, errors: list[str]) -> None:
    if not isinstance(sb, dict):
        errors.append("storyboard.template.json must be a JSON object.")
        return

    bt = sb.get("benchmark_template")
    if not isinstance(bt, dict) or not bt:
        errors.append("storyboard.template.json must contain a non-empty 'benchmark_template' object.")
    else:
        if not str(bt.get("status", "")).startswith("PENDING"):
            errors.append(f"storyboard.template.json benchmark_template.status must start with 'PENDING', got {bt.get('status')!r}.")
        if bt.get("suitability_status") != "PENDING":
            errors.append(f"storyboard.template.json benchmark_template.suitability_status must be 'PENDING', got {bt.get('suitability_status')!r}.")
        if bt.get("pixel_copy_free_verified") is not False:
            errors.append("storyboard.template.json benchmark_template.pixel_copy_free_verified must strictly be boolean false.")

    ver_tuple = _parse_ver(str(sb.get("schema_version", "1.0")))
    mc = sb.get("market_context")
    if ver_tuple >= (1, 1):
        if not isinstance(mc, dict) or not mc:
            errors.append("storyboard.template.json schema >= 1.1 must contain a non-empty 'market_context' object.")
    if isinstance(mc, dict) and mc:
        for req_s in ("target_country", "target_platform", "language_locale"):
            if not isinstance(mc.get(req_s), str) or not mc[req_s].strip():
                errors.append(f"storyboard.template.json market_context.{req_s} must be a non-empty string.")
        ths = mc.get("trend_hook_strategy")
        if ths not in ("evergreen_core", "timely_trend_hook"):
            errors.append(f"storyboard.template.json market_context.trend_hook_strategy invalid: {ths!r}.")
        if not str(mc.get("trend_check_status", "")).startswith("PENDING"):
            errors.append(
                f"storyboard.template.json market_context.trend_check_status must start with 'PENDING', got {mc.get('trend_check_status')!r}."
            )

    cc = sb.get("compliance_check")
    if not isinstance(cc, dict) or not any(not k.startswith("_") for k in cc):
        errors.append("storyboard.template.json must contain a non-empty 'compliance_check' object.")
    else:
        for k, v in cc.items():
            if not k.startswith("_") and v is not False:
                errors.append(f"storyboard.template.json compliance_check.{k} must strictly be boolean false.")

    bs = sb.get("budget_summary")
    if not isinstance(bs, dict):
        errors.append("storyboard.template.json must contain a 'budget_summary' object.")
    else:
        if bs.get("approval_status") != "PENDING_USER_APPROVAL":
            errors.append("storyboard.template.json budget_summary.approval_status must be 'PENDING_USER_APPROVAL'.")
        nums = [bs.get(k) for k in ("image_est", "video_est", "audio_est", "total_est", "cap_limit")]
        if not all(is_num(x) for x in nums):
            errors.append("storyboard.template.json budget_summary est/cap fields must be numeric.")
        else:
            expected_total = bs["image_est"] + bs["video_est"] + bs["audio_est"]
            if abs(expected_total - bs["total_est"]) > 1e-6:
                errors.append(f"storyboard.template.json budget_summary.total_est ({bs['total_est']}) != sum ({expected_total}).")
            if bs["cap_limit"] < bs["total_est"]:
                errors.append("storyboard.template.json budget_summary.cap_limit must be >= total_est.")

    vo = sb.get("voiceover")
    if isinstance(vo, dict) and vo.get("enabled") is True:
        script = str(vo.get("script", ""))
        cc_val = vo.get("char_count")
        if not is_strict_int(cc_val) or cc_val != len(script):
            errors.append(f"storyboard.template.json voiceover.char_count ({cc_val!r}) != len(script) ({len(script)}).")
        for pat in NARROW_TEMPLATE_COPY_PATTERNS:
            m = pat.search(script)
            if m:
                errors.append(f"storyboard.template.json voiceover.script contains banned template phrase: '{m.group(0)}'.")

    kfs = sb.get("keyframes")
    kf_ids: set[str] = set()
    kf_parents: dict[str, list[str]] = {}
    if not isinstance(kfs, list) or not kfs:
        errors.append("storyboard.template.json must contain a non-empty 'keyframes' array.")
    else:
        for idx, kf in enumerate(kfs):
            if not isinstance(kf, dict):
                continue
            kid = kf.get("id")
            if not isinstance(kid, str) or not kid.strip():
                errors.append(f"storyboard.template.json keyframes[{idx}].id must be non-empty.")
            elif kid in kf_ids:
                errors.append(f"storyboard.template.json duplicate keyframe id '{kid}'.")
            else:
                kf_ids.add(kid)
                parents: list[str] = []
                for ref in kf.get("refs", []):
                    if isinstance(ref, str) and ref.startswith("@keyframe:"):
                        parents.append(ref.split(":", 1)[1])
                kf_parents[kid] = parents

        for kid, parents in kf_parents.items():
            for p in parents:
                if p not in kf_ids:
                    errors.append(f"storyboard.template.json keyframe '{kid}' references missing '@keyframe:{p}'.")

        def hop_depth(node: str, visiting: set[str]) -> int:
            if node in visiting:
                errors.append(f"storyboard.template.json circular @keyframe reference involving '{node}'.")
                return 99
            ps = [p for p in kf_parents.get(node, []) if p in kf_ids]
            if not ps:
                return 0
            visiting.add(node)
            d = 1 + max(hop_depth(p, visiting) for p in ps)
            visiting.remove(node)
            return d

        for kid in kf_ids:
            if hop_depth(kid, set()) > 2:
                errors.append(f"storyboard.template.json keyframe '{kid}' exceeds max 2-hop star anchor chain.")

    la = sb.get("lighting_anchor", {})
    anchor_id = la.get("anchor_keyframe_id") if isinstance(la, dict) else None
    if not isinstance(anchor_id, str) or anchor_id not in kf_ids:
        errors.append(f"storyboard.template.json lighting_anchor.anchor_keyframe_id '{anchor_id}' not found in keyframes.")

    vids = sb.get("videos", [])
    if isinstance(vids, list):
        for idx, v in enumerate(vids):
            if not isinstance(v, dict):
                continue
            ff = v.get("first_frame")
            if not isinstance(ff, str) or ff not in kf_ids:
                errors.append(f"storyboard.template.json videos[{idx}].first_frame '{ff}' not found in keyframes.")
            lf = v.get("last_frame")
            if lf is not None and lf != "":
                if not isinstance(lf, str) or lf not in kf_ids:
                    errors.append(f"storyboard.template.json videos[{idx}].last_frame '{lf}' not found in keyframes.")

    prompt_blobs = [str(kf.get("prompt", "")) for kf in (kfs or []) if isinstance(kf, dict)] + [
        f"{v.get('prompt', '')}\n{v.get('fallback_prompt', '')}" for v in (vids or []) if isinstance(v, dict)
    ]
    joined = "\n".join(prompt_blobs)
    for pat in BANNED_PROMPT_PATTERNS:
        m = pat.search(joined)
        if m:
            errors.append(f"storyboard.template.json prompt contains banned stem: '{m.group(0)}'.")


def _parse_ver(ver: object) -> tuple[int, ...]:
    if not isinstance(ver, str):
        return (1, 0)
    parts: list[int] = []
    for p in ver.strip().split("."):
        if p.isdigit():
            parts.append(int(p))
        else:
            break
    return tuple(parts) if parts else (1, 0)


def _validate_assembly(asm: object, errors: list[str], warnings: list[str], label: str = "assembly_spec.template.json") -> None:
    if not isinstance(asm, dict):
        errors.append(f"{label} must be a JSON object.")
        return

    schema_ver = str(asm.get("schema_version", "1.0"))
    ver_tuple = _parse_ver(schema_ver)
    audio_mode = asm.get("audio_mode")
    if ver_tuple >= (1, 1):
        if not isinstance(audio_mode, str) or audio_mode not in VALID_AUDIO_MODES:
            errors.append(f"{label} schema {schema_ver} requires audio_mode in {sorted(VALID_AUDIO_MODES)}, got {audio_mode!r}.")
    elif audio_mode is not None and (not isinstance(audio_mode, str) or audio_mode not in VALID_AUDIO_MODES):
        errors.append(f"{label} audio_mode must be in {sorted(VALID_AUDIO_MODES)}, got {audio_mode!r}.")

    out = asm.get("output")
    width = out.get("width") if isinstance(out, dict) else None
    height = out.get("height") if isinstance(out, dict) else None
    fps = out.get("fps") if isinstance(out, dict) else None
    if not is_strict_int(width) or width <= 0 or not is_strict_int(height) or height <= 0:
        errors.append(f"{label} output.width/height must be positive integers.")
        width = 1080
    if not is_strict_int(fps) or fps not in VALID_FPS:
        errors.append(f"{label} output.fps must be one of {sorted(VALID_FPS)}, got {fps!r}.")
    if isinstance(out, dict):
        fp = out.get("fps_policy")
        if fp is not None and fp not in VALID_FPS_POLICIES:
            errors.append(f"{label} output.fps_policy must be in {sorted(VALID_FPS_POLICIES)}, got {fp!r}.")
        cr = out.get("caption_renderer")
        if cr is not None and cr not in VALID_CAPTION_RENDERERS:
            errors.append(f"{label} output.caption_renderer must be in {sorted(VALID_CAPTION_RENDERERS)}, got {cr!r}.")

    optics = asm.get("optics_profile")
    if not isinstance(optics, dict) or optics.get("apply_before_overlays") is not True or optics.get("disable_artificial_sharpen") is not True:
        errors.append(f"{label} optics_profile must set apply_before_overlays=true and disable_artificial_sharpen=true.")

    segs = asm.get("segments")
    total_dur_s = 0.0
    if not isinstance(segs, list) or not segs:
        errors.append(f"{label} must contain a non-empty 'segments' array.")
    else:
        for idx, seg in enumerate(segs):
            if not isinstance(seg, dict) or not is_num(seg.get("dur_s")) or seg["dur_s"] <= 0 or not is_num(seg.get("speed")):
                errors.append(f"{label} segments[{idx}] must have dur_s > 0 and numeric speed.")
                continue
            spd = float(seg["speed"])
            if not (0.90 <= spd <= 1.10):
                errors.append(f"{label} segments[{idx}].speed must be within [0.90, 1.10], got {spd!r}.")
            fi = seg.get("frame_interp")
            if fi is not None and fi not in VALID_FRAME_INTERP:
                errors.append(f"{label} segments[{idx}].frame_interp must be in {sorted(VALID_FRAME_INTERP)}, got {fi!r}.")
            total_dur_s += float(seg["dur_s"])
            if idx + 1 < len(segs) and isinstance(segs[idx + 1], dict):
                t_out = seg.get("transition_out")
                t_in = segs[idx + 1].get("transition_in")
                if t_out is not None and t_in is not None and str(t_out) != str(t_in):
                    errors.append(f"{label} boundary conflict: segments[{idx}].transition_out ({t_out!r}) != segments[{idx+1}].transition_in ({t_in!r}).")

    exempts = asm.get("static_exempt_ranges")
    if exempts is not None:
        if not isinstance(exempts, list):
            errors.append(f"{label} static_exempt_ranges must be a list of {{t0, t1}} objects.")
        else:
            for idx, ex in enumerate(exempts):
                if not isinstance(ex, dict) or not is_num(ex.get("t0")) or not is_num(ex.get("t1")):
                    errors.append(f"{label} static_exempt_ranges[{idx}] must have numeric t0 and t1.")
                    continue
                et0, et1 = float(ex["t0"]), float(ex["t1"])
                if et0 < 0 or et1 <= et0 or (total_dur_s > 0 and et1 > total_dur_s + 1e-6):
                    errors.append(f"{label} static_exempt_ranges[{idx}] ({et0}..{et1}) exceeds [0, {total_dur_s:.4f}].")

    am = asm.get("audio_mix")
    if not isinstance(am, dict):
        errors.append(f"{label} must contain an 'audio_mix' object.")
    else:
        if am.get("whisper_phantom_speech_checked") is not False:
            errors.append(f"{label} audio_mix.whisper_phantom_speech_checked must strictly be boolean false.")
        has_lufs = "target_lufs_i" in am and am.get("target_lufs_i") is not None
        has_rms = "target_rms_dbfs" in am and am.get("target_rms_dbfs") is not None
        if has_lufs and has_rms:
            errors.append(f"{label} audio_mix cannot set both target_lufs_i and target_rms_dbfs.")
        if has_lufs:
            lufs = am.get("target_lufs_i")
            if not is_num(lufs) or not (-18.0 <= float(lufs) <= -13.0):
                errors.append(f"{label} audio_mix.target_lufs_i must be within [-18.0, -13.0], got {lufs!r}.")
        if ver_tuple >= (1, 1) and audio_mode != "silent_pdp" and not has_lufs:
            errors.append(f"{label} schema {schema_ver} requires audio_mix.target_lufs_i unless audio_mode='silent_pdp'.")
        if audio_mode != "silent_pdp":
            tp = am.get("true_peak_ceiling_dbtp")
            if not is_num(tp) or float(tp) > -2.0:
                errors.append(f"{label} audio_mix.true_peak_ceiling_dbtp must be <= -2.0, got {tp!r}.")

    max_allowed_w = round(width * 0.88)
    for ov in asm.get("overlays", []):
        if not isinstance(ov, dict):
            continue
        t0, t1 = ov.get("t0"), ov.get("t1")
        if not is_num(t0) or not is_num(t1) or float(t0) < 0 or float(t1) <= float(t0):
            errors.append(f"{label} overlay '{ov.get('id')}' must have 0 <= t0 < t1.")
        elif total_dur_s > 0 and float(t1) > total_dur_s + 1e-6:
            errors.append(f"{label} overlay '{ov.get('id')}' t1 ({t1}) exceeds total segment duration ({total_dur_s:.4f}s).")
        if ov.get("style") == "bold_callout_badge":
            if ov.get("auto_wrap") is not True or not is_num(ov.get("max_width_px")) or ov["max_width_px"] > max_allowed_w:
                errors.append(f"{label} overlay '{ov.get('id')}' must set auto_wrap=true and max_width_px<={max_allowed_w}.")
        for field in ("text", "headline", "button_text"):
            val = str(ov.get(field, ""))
            for pat in NARROW_TEMPLATE_COPY_PATTERNS:
                m = pat.search(val)
                if m:
                    errors.append(f"{label} overlay '{ov.get('id')}' {field} contains banned template phrase: '{m.group(0)}'.")

    qcs = asm.get("qa_contact_sheet")
    if isinstance(qcs, dict) and "tile_gap_px" in qcs:
        gap = qcs["tile_gap_px"]
        if not is_strict_int(gap) or gap < 0:
            errors.append(f"{label} qa_contact_sheet.tile_gap_px must be a non-negative integer.")
        elif gap == 0:
            warnings.append(f"{label} qa_contact_sheet.tile_gap_px is 0 (recommended default: 6 to avoid cross-tile bleed).")


def _validate_provider_config(pc: object, errors: list[str]) -> None:
    if not isinstance(pc, dict):
        errors.append("provider_config.template.json must be a JSON object.")
        return
    providers = pc.get("providers", {})
    if not isinstance(providers, dict):
        errors.append("provider_config.template.json providers must be an object.")
        return
    declared = set(providers.keys())
    sandbox_only = {k for k, v in providers.items() if isinstance(v, dict) and v.get("sandbox_probe_only") is True}

    for k, v in providers.items():
        if isinstance(v, dict) and isinstance(v.get("error_classification_precedence"), list):
            prec = v["error_classification_precedence"]
            if "safety_policy" in prec and "invalid_input" in prec and prec.index("safety_policy") > prec.index("invalid_input"):
                errors.append(f"provider_config.template.json providers['{k}'] must rank 'safety_policy' before 'invalid_input'.")

    for cap, bindings in pc.get("capability_bindings", {}).items():
        if not isinstance(bindings, list):
            continue
        for entry in bindings:
            prefix = str(entry).split(":", 1)[0]
            if prefix not in declared:
                errors.append(f"provider_config.template.json capability_bindings['{cap}'] references undeclared provider '{prefix}'.")
            if prefix in sandbox_only and cap != "video.sandbox_probe":
                errors.append(f"provider_config.template.json sandbox_probe_only provider '{prefix}' used outside 'video.sandbox_probe' (found in '{cap}').")


def validate_repo(repo_root: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    skill_dir = repo_root / "skill" / "ai-video-production"
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return [f"Missing SKILL.md at {skill_md}"], warnings

    # 1. Frontmatter & lean line/char budget
    raw = skill_md.read_text(encoding="utf-8")
    lines = raw.splitlines()
    if len(lines) > 500:
        errors.append(f"SKILL.md exceeds hard 500-line limit ({len(lines)} lines).")
    elif len(lines) > 200:
        warnings.append(f"SKILL.md is {len(lines)} lines (recommended <= 200).")
    if len(raw) > 7500:
        warnings.append(f"SKILL.md is {len(raw)} chars (recommended <= 7500 for lean context).")

    try:
        fm = parse_simple_frontmatter(raw)
    except ValueError as exc:
        errors.append(f"SKILL.md frontmatter error: {exc}")
        fm = {}

    unexpected = set(fm.keys()) - ALLOWED_FRONTMATTER_KEYS
    if unexpected:
        errors.append(f"Unexpected frontmatter keys: {sorted(unexpected)}")

    name = fm.get("name", "").strip()
    if not name:
        errors.append("Missing required frontmatter field: 'name'.")
    elif not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", name) or len(name) > 64:
        errors.append(f"Invalid skill name '{name}' (must be kebab-case <= 64 chars).")
    elif name != skill_dir.name:
        errors.append(f"Skill name '{name}' does not match directory name '{skill_dir.name}'.")

    desc = fm.get("description", "").strip()
    if not desc:
        errors.append("Missing required frontmatter field: 'description'.")
    else:
        if "<" in desc or ">" in desc:
            errors.append("Frontmatter 'description' must not contain '<' or '>'.")
        if len(desc) > 1024:
            errors.append(f"Frontmatter 'description' too long ({len(desc)} > 1024 chars).")

    # 2. Relative Markdown link integrity
    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    for md_file in sorted(skill_dir.rglob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        for target in link_re.findall(content):
            if target.startswith(("http://", "https://", "mailto:", "#", "file://")):
                continue
            clean_target = target.split("#", 1)[0].strip()
            if not clean_target:
                continue
            resolved = (md_file.parent / clean_target).resolve()
            if not resolved.exists():
                errors.append(f"Broken relative link in {md_file.relative_to(repo_root)}: {target}")

    # 3. Strict JSON syntax & evals/evals.json structure
    json_files = sorted((skill_dir / "assets").rglob("*.json"))
    evals_json = repo_root / "evals" / "evals.json"
    if evals_json.exists():
        json_files.append(evals_json)
    else:
        errors.append("Missing evals/evals.json.")

    parsed_templates: dict[str, object] = {}
    for jf in json_files:
        try:
            obj = json.loads(jf.read_text(encoding="utf-8"))
            parsed_templates[jf.name] = obj
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {jf.relative_to(repo_root)}: {exc}")

    if "evals.json" in parsed_templates:
        _validate_evals(parsed_templates["evals.json"], errors)

    # 4. Strict template contracts
    for req_name in (
        "hero_refs.template.json",
        "storyboard.template.json",
        "assembly_spec.template.json",
        "provider_config.template.json",
    ):
        if req_name not in parsed_templates:
            errors.append(f"Missing or unparseable required template: {req_name}.")

    if "hero_refs.template.json" in parsed_templates:
        _validate_hero(parsed_templates["hero_refs.template.json"], errors)
    if "storyboard.template.json" in parsed_templates:
        _validate_storyboard(parsed_templates["storyboard.template.json"], errors)
    if "assembly_spec.template.json" in parsed_templates:
        _validate_assembly(parsed_templates["assembly_spec.template.json"], errors, warnings)
    if "provider_config.template.json" in parsed_templates:
        _validate_provider_config(parsed_templates["provider_config.template.json"], errors)

    # 5. Business leakage, host path & masked secret scan across skill/
    local_bl = load_local_blocklist(repo_root)
    for f in sorted(skill_dir.rglob("*")):
        if not f.is_file():
            continue
        if "__pycache__" in f.parts or f.suffix in (".pyc", ".pyo", ".tmp") or f.name in (".DS_Store", "Thumbs.db"):
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        rel_f = f.relative_to(repo_root)
        for m in SECRET_PATTERN.finditer(text):
            errors.append(f"Potential plaintext secret '{mask_secret(m.group(0))}' in {rel_f}")
        for m in HOST_PATH_PATTERN.finditer(text):
            errors.append(f"Potential host path '{m.group(0)}' in {rel_f}")
        if local_bl is not None:
            for m in local_bl.finditer(text):
                errors.append(f"Blocked private term '{m.group(0)}' in {rel_f}")

    # 6. Ensure no evals/ inside distributable skill/
    if (skill_dir / "evals").exists():
        errors.append("Distributable skill/ai-video-production/ must NOT contain an evals/ directory.")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ai-video-production skill repo or a specific assembly_spec JSON.")
    parser.add_argument("--spec", default=None, help="Optional path to an assembly_spec JSON file to validate standalone.")
    args = parser.parse_args()

    if args.spec:
        spec_path = Path(args.spec)
        errors: list[str] = []
        warnings: list[str] = []
        if not spec_path.exists():
            errors.append(f"Spec not found: {spec_path}")
        else:
            try:
                spec_obj = json.loads(spec_path.read_text(encoding="utf-8"))
                _validate_assembly(spec_obj, errors, warnings, label=spec_path.name)
            except json.JSONDecodeError as exc:
                errors.append(f"Invalid JSON in {spec_path}: {exc}")
        for w in warnings:
            print(f"[WARN] {w}")
        if errors:
            print("SPEC VALIDATION FAILED:")
            for e in errors:
                print(f"  [FAIL] {e}")
            return 1
        print(f"SPEC VALIDATION PASSED: 0 errors ({spec_path.name}).")
        return 0

    repo_root = Path(__file__).resolve().parent.parent
    errors, warnings = validate_repo(repo_root)

    skill_dir = repo_root / "skill" / "ai-video-production"
    skill_raw = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    file_count = sum(
        1
        for p in skill_dir.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo", ".tmp") and p.name not in (".DS_Store", "Thumbs.db")
    )
    skill_lines = len(skill_raw.splitlines())

    print(f"Skill root : {skill_dir}")
    print(f"SKILL.md   : {skill_lines} lines ({len(skill_raw)} chars)")
    print(f"Skill files: {file_count} files")

    for w in warnings:
        print(f"[WARN] {w}")

    if errors:
        print("\nVALIDATION FAILED:")
        for e in errors:
            print(f"  [FAIL] {e}")
        return 1

    print("\nVALIDATION PASSED: 0 errors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())