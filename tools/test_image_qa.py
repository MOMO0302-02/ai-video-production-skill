#!/usr/bin/env python3
"""Zero-binary regression test suite for ai-image-production & image_qa_kit.py.

Suite A (stdlib only): validator, SSOT contracts, CLI env/plan/scaffold, and deterministic double-build.
Suite B (Pillow + NumPy synthesized fixtures in tempdir; fails under --strict if missing).
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parent.parent
KIT_PATH = REPO_ROOT / "skill" / "ai-video-production" / "scripts" / "image_qa_kit.py"
sys.path.insert(0, str(REPO_ROOT / "tools"))
sys.path.insert(0, str(KIT_PATH.parent))

import build_release  # noqa: E402
import image_qa_kit  # noqa: E402
import validate_skill  # noqa: E402


def _assert(cond: bool, msg: str, passed: list[int]) -> None:
    if not cond:
        raise AssertionError(msg)
    passed[0] += 1


def _copy_repo(dst: Path) -> None:
    shutil.copytree(REPO_ROOT / "skill", dst / "skill")
    shutil.copytree(REPO_ROOT / "evals", dst / "evals")


def run_suite_a(passed: list[int]) -> None:
    print("[Suite A] Validator, SSOT contracts, CLI env/plan/scaffold & deterministic build...")
    errs, warns = validate_skill.validate_repo(REPO_ROOT)
    _assert(not errs, f"Expected 0 errors, got {errs}", passed)
    _assert(not warns, f"Expected 0 warnings, got {warns}", passed)

    # CLI env check
    env_proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "env", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    env_data = json.loads(env_proc.stdout)
    _assert(
        env_data["typography_routing"]["complex_rtl_thai"] in ("pillow_raqm", "chromium_html_png", "fail_closed_refuse"),
        f"Unexpected complex_rtl_thai routing: {env_data}",
        passed,
    )

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)

        # CLI scaffold -> plan -> validate --suite
        scaf_dir = base / "scaf"
        scaf_proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "scaffold", "--platform", "amazon_us", "--out", str(scaf_dir)],
            capture_output=True,
            text=True,
            check=True,
        )
        scaf_file = Path(scaf_proc.stdout.strip())
        _assert(scaf_file.exists(), "scaffold did not create image_suite.json", passed)
        scaf_doc = json.loads(scaf_file.read_text(encoding="utf-8"))
        _assert(scaf_doc["benchmark_notes"]["pre_gen_checked"] is False, "scaffold must not pre-mark pre_gen_checked=true", passed)
        plan_proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "plan", str(scaf_file)],
            capture_output=True,
            text=True,
            check=False,
        )
        _assert(plan_proc.returncode == 0 and json.loads(plan_proc.stdout)["valid"] is True, f"plan failed: {plan_proc.stdout} {plan_proc.stderr}", passed)

        # Missing exclusion clause
        r1 = base / "no_excl"
        _copy_repo(r1)
        smd = r1 / "skill" / "ai-video-production" / "SKILL.md"
        txt = smd.read_text(encoding="utf-8")
        smd.write_text(txt.replace("Do NOT use for", "Also supports").replace("nor for non-e-commerce", "and non-e-commerce"), encoding="utf-8")
        e1, _ = validate_skill.validate_repo(r1)
        _assert(any("exclusion boundary" in x for x in e1), f"Missing exclusion should fail: {e1}", passed)

        # Anti-wall >260B line, token budget, and permanent forbidden agent-brand checks
        r2 = base / "wall_and_brand"
        _copy_repo(r2)
        smd2 = r2 / "skill" / "ai-video-production" / "SKILL.md"
        orig_smd2 = smd2.read_text(encoding="utf-8")
        smd2.write_text(orig_smd2 + "\n" + ("超长静图规范正文用于测试反文字墙单行字节上限" * 5) + "\n", encoding="utf-8")
        e2, _ = validate_skill.validate_repo(r2)
        _assert(any("260-byte wall-of-text limit" in x for x in e2), f"Expected >260B line error, got {e2}", passed)

        smd2.write_text(
            orig_smd2 + "\n" + "\n".join(f"Short line {i} testing token ceiling budget." for i in range(260)) + "\n",
            encoding="utf-8",
        )
        e_tok, _ = validate_skill.validate_repo(r2)
        _assert(any("token budget" in x for x in e_tok), f"Expected token budget error, got {e_tok}", passed)

        brand_tok = "Cl" + "aude"
        brand_dot = "." + "cl" + "aude"
        vendor_tok = "Anthr" + "opic"
        for label_b, snippet in [
            ("plain_brand", f"\nWorks with {brand_tok} Code.\n"),
            ("cjk_adjacent", f"\n使用{brand_tok}时注意规则。\n"),
            ("underscore_adjacent", f"\nUse {brand_tok}_API here.\n"),
            ("vendor_name", f"\nPowered by {vendor_tok}.\n"),
        ]:
            smd2.write_text(orig_smd2 + snippet, encoding="utf-8")
            e_br, _ = validate_skill.validate_repo(r2)
            _assert(any("Forbidden agent brand reference" in x for x in e_br), f"Expected forbidden brand error for {label_b}, got {e_br}", passed)
        smd2.write_text(orig_smd2, encoding="utf-8")

        (r2 / "README.md").write_text(f"Install under {brand_dot}/skills/demo\n", encoding="utf-8")
        e_rd, _ = validate_skill.validate_repo(r2)
        _assert(any("Forbidden agent brand reference" in x and "README.md" in x for x in e_rd), f"Expected README dot-brand error, got {e_rd}", passed)
        (r2 / "README.md").unlink()

        (r2 / "tools").mkdir(exist_ok=True)
        (r2 / "tools" / "probe_tmp.py").write_text(f"# helper for {brand_tok}_CLI\n", encoding="utf-8")
        e_tl, _ = validate_skill.validate_repo(r2)
        _assert(any("Forbidden agent brand reference" in x and "probe_tmp.py" in x for x in e_tl), f"Expected tools/ brand error, got {e_tl}", passed)

        # image_suite mutations
        suite_src = json.loads((REPO_ROOT / "skill" / "ai-video-production" / "assets" / "templates" / "image_suite.template.json").read_text(encoding="utf-8"))

        def _make_3hop(d: dict) -> None:
            s2 = copy.deepcopy(d["shots"][1])
            s2["id"] = "IMG04"
            s2["refs"] = ["@shot:IMG02"]
            s3 = copy.deepcopy(d["shots"][1])
            s3["id"] = "IMG05"
            s3["refs"] = ["@shot:IMG04"]
            d["shots"].extend([s2, s3])
            d["budget_summary"]["image_est"] = 0.25
            d["budget_summary"]["total_est"] = 0.25
            d["budget_summary"]["cap_limit"] = 0.30

        def _make_cycle(d: dict) -> None:
            d["shots"][0]["refs"] = ["@shot:IMG02"]

        for label, mutate, expected_sub in [
            ("banned_unbranded", lambda d: d["shots"][0].__setitem__("prompt", d["shots"][0]["prompt"] + " unbranded bottle"), "banned stem"),
            ("banned_warm_golden", lambda d: d["shots"][0].__setitem__("prompt", d["shots"][0]["prompt"] + " warm golden glow"), "banned stem"),
            ("video_cap", lambda d: d["capability_bindings"].__setitem__("video.i2v_workhorse", ["p:v"]), "ONLY image.*"),
            ("approval_false", lambda d: d["budget_summary"].__setitem__("require_user_approval_before_paid_run", False), "strictly be true"),
            ("bad_colorspace", lambda d: d.__setitem__("color_space", "CMYK"), "color_space"),
            ("bad_budget_sum", lambda d: d["budget_summary"].__setitem__("image_est", 9.99), "image_est"),
            ("missing_shot_ref", lambda d: d["shots"][1].__setitem__("refs", ["@shot:IMG99"]), "missing '@shot:IMG99'"),
            ("missing_cap_binding", lambda d: d["capability_bindings"].pop("image.dense_text"), "missing from capability_bindings"),
            ("missing_qa_key", lambda d: d["qa_checklist"].pop("logo_2x_verified"), "missing required keys"),
            ("white_bg_overlay", lambda d: d["shots"][0].__setitem__("text_overlays", [{"id": "X", "text": "SALE"}]), "empty text_overlays"),
            ("non_us_imperial", lambda d: d["market_context"].__setitem__("target_country", "DE"), "imperial unit_system forbidden"),
            ("overlay_overflow", lambda d: d["shots"][1]["text_overlays"][0].__setitem__("max_width_px", 1950), "exceeds 90% width limit"),
            ("missing_claim_evidence", lambda d: d["shots"][1]["text_overlays"][0].pop("claim_evidence"), "claim_evidence"),
            ("pct_claim_no_evidence", lambda d: d["shots"][1]["text_overlays"][0].update({"text": "99% Pure", "claim_evidence": ""}), "claim_evidence"),
            ("zh_ml_claim_no_evidence", lambda d: d["shots"][1]["text_overlays"][0].update({"text": "容量500ml", "claim_evidence": ""}), "claim_evidence"),
            ("three_hop_chain", _make_3hop, "exceeds max 2-hop"),
            ("circular_ref", _make_cycle, "circular @shot reference"),
        ]:
            mut = copy.deepcopy(suite_src)
            mutate(mut)
            me: list[str] = []
            validate_skill._validate_image_suite(mut, me, label=label)
            _assert(any(expected_sub in x for x in me), f"Mutation {label} should fail with {expected_sub!r}, got {me}", passed)

        # trigger_suite mutations
        trig_src = json.loads((REPO_ROOT / "evals" / "trigger_suite.json").read_text(encoding="utf-8"))

        for label, fn, expected_sub in [
            ("short", lambda arr: arr[:15], ">= 16"),
            ("dup_id", lambda arr: (arr[1].__setitem__("id", arr[0]["id"]), arr)[1], "duplicate id"),
            ("no_regression", lambda arr: [x.__setitem__("category", "positive") for x in arr if x["category"] == "regression"] and arr, "missing required categories"),
            ("empty_inc", lambda arr: (arr[0].__setitem__("must_include_concepts", []), arr)[1], "must_include_concepts"),
            ("empty_avoid", lambda arr: (arr[0].__setitem__("must_avoid", []), arr)[1], "must_avoid"),
            ("all_none", lambda arr: [x.__setitem__("expected_route", ["none"]) for x in arr] and arr, "positive ai-video-production"),
            ("empty_route_arr", lambda arr: (arr[0].__setitem__("expected_route", []), arr)[1], "non-empty"),
            ("dup_route", lambda arr: (arr[0].__setitem__("expected_route", ["ai-video-production", "ai-video-production"]), arr)[1], "duplicate route"),
            ("mix_none", lambda arr: (arr[0].__setitem__("expected_route", ["none", "ai-video-production"]), arr)[1], "combine 'none'"),
            ("nested_route", lambda arr: (arr[0].__setitem__("expected_route", [["ai-video-production"]]), arr)[1], "non-string"),
            ("neg_to_self", lambda arr: (next(x for x in arr if x["category"] == "negative").__setitem__("expected_route", ["ai-video-production"]), arr)[1], "negative case must not route"),
            ("extra_field", lambda arr: (arr[0].__setitem__("unknown_meta", "x"), arr)[1], "unexpected field"),
            ("fake_cap", lambda arr: (arr[0].__setitem__("capability_ids", ["fake.unknown_cap"]), arr)[1], "non-allowlisted or private capability"),
            ("synth_priv_cap", lambda arr: (arr[0].__setitem__("capability_ids", ["internal_private_stub"]), arr)[1], "non-allowlisted or private capability"),
            ("empty_caps", lambda arr: (arr[0].__setitem__("capability_ids", []), arr)[1], "capability_ids must be a non-empty list"),
            ("dup_caps", lambda arr: (arr[0].__setitem__("capability_ids", ["image_qa_kit.py", "image_qa_kit.py"]), arr)[1], "duplicate entry"),
            ("non_str_cap", lambda arr: (arr[0].__setitem__("capability_ids", [99]), arr)[1], "invalid entry"),
            ("wrong_branch_anchor", lambda arr: (arr[0].__setitem__("capability_ids", ["white_bg_main"]), arr[0].__setitem__("anchor_refs", ["references/archetypes.md"]), arr)[2], "lacks matching branch anchor_ref"),
            ("empty_anc", lambda arr: (arr[0].__setitem__("anchor_refs", []), arr)[1], "anchor_refs must be a non-empty list"),
            ("traversal_anc", lambda arr: (arr[0].__setitem__("anchor_refs", ["../SKILL.md"]), arr)[1], "invalid or unsafe path"),
            ("abs_anc", lambda arr: (arr[0].__setitem__("anchor_refs", ["/etc/hosts"]), arr)[1], "invalid or unsafe path"),
            ("script_anc", lambda arr: (arr[0].__setitem__("anchor_refs", ["scripts/image_qa_kit.py"]), arr)[1], "invalid or unsafe path"),
            ("priv_ref_anc", lambda arr: (arr[0].__setitem__("anchor_refs", ["references/internal-private-stub.md"]), arr)[1], "not an allowlisted anchor"),
            ("cap_text_missing", lambda arr: (arr[0].__setitem__("capability_ids", ["white_bg_main"]), arr[0].__setitem__("anchor_refs", ["SKILL.md"]), arr)[2], "anchor text not found"),
            ("priv_with_caps", lambda arr: (next(x for x in arr if x["expected_route"] == ["private-ops"]).__setitem__("capability_ids", ["image_qa_kit.py"]), arr)[1], "pure private-ops case must not declare capability_ids"),
            ("none_with_caps", lambda arr: (next(x for x in arr if x["expected_route"] == ["none"]).__setitem__("capability_ids", ["image_qa_kit.py"]), arr)[1], "must not carry non-empty capability_ids"),
            ("none_with_anc", lambda arr: (next(x for x in arr if x["expected_route"] == ["none"]).__setitem__("anchor_refs", ["SKILL.md"]), arr)[1], "must not carry non-empty anchor_refs"),
            ("none_bad_forb", lambda arr: (next(x for x in arr if x["expected_route"] == ["none"]).__setitem__("forbidden_routes", ["ai-video-production"]), arr)[1], "forbidden_routes covering all canonical routes"),
        ]:
            mut = copy.deepcopy(trig_src)
            res_arr = fn(mut)
            et: list[str] = []
            validate_skill._validate_trigger_suite(res_arr, et)
            _assert(any(expected_sub in x for x in et), f"Trigger mutation {label} failed: {et}", passed)

        _assert(validate_skill.normalize_expected_route("both_private_video")[0] == frozenset({"ai-video-production", "private-ops"}), "legacy both_private_video compat failed", passed)
        _assert(validate_skill.normalize_expected_route("both")[0] == frozenset({"ai-video-production", "private-ops"}), "legacy both compat failed", passed)
        _assert(validate_skill.normalize_expected_route("none")[0] == frozenset(), "legacy none str compat failed", passed)

        # Deterministic double-build SHA-256 test
        rb = base / "build_repo"
        _copy_repo(rb)
        rc1 = build_release.build_release(rb, "0.3.2-beta")
        h1 = build_release.sha256_file(rb / "dist" / "ai-video-production-v0.3.2-beta.zip")
        hs1 = build_release.sha256_file(rb / "dist" / "ai-video-production-v0.3.2-beta.skill")
        hl1 = build_release.sha256_file(rb / "dist" / "ai-video-production.zip")
        rc2 = build_release.build_release(rb, "0.3.2-beta")
        h2 = build_release.sha256_file(rb / "dist" / "ai-video-production-v0.3.2-beta.zip")
        _assert(rc1 == 0 and rc2 == 0, "Double build failed", passed)
        _assert(h1 == hs1 == hl1 == h2, f"Deterministic SHA-256 mismatch: {h1} {hs1} {hl1} {h2}", passed)

        # CODE-09: evals/ secret, host path, and local blocklist scanning
        r_ev_sec = base / "evals_secret"
        _copy_repo(r_ev_sec)
        fake_key = "sk-" + "A" * 24
        (r_ev_sec / "evals" / "leak.txt").write_text(f"token={fake_key}\n", encoding="utf-8")
        e_sec, _ = validate_skill.validate_repo(r_ev_sec)
        _assert(any("Potential plaintext secret" in x and "evals" in x for x in e_sec), f"evals secret leak missed: {e_sec}", passed)

        r_ev_path = base / "evals_hostpath"
        _copy_repo(r_ev_path)
        fake_hp = "C:\\" + "Users" + "\\alice\\secret.json"
        (r_ev_path / "evals" / "path_leak.txt").write_text(fake_hp, encoding="utf-8")
        e_hp, _ = validate_skill.validate_repo(r_ev_path)
        _assert(any("Potential host path" in x and "evals" in x for x in e_hp), f"evals host path leak missed: {e_hp}", passed)

        r_ev_bl = base / "evals_blocklist"
        _copy_repo(r_ev_bl)
        (r_ev_bl / ".local-blocklist.txt").write_text("SECRETPRIVTERM\n", encoding="utf-8")
        (r_ev_bl / "evals" / "bl_leak.txt").write_text("mention SECRETPRIVTERM here\n", encoding="utf-8")
        e_bl, _ = validate_skill.validate_repo(r_ev_bl)
        _assert(any("Blocked private term" in x and "evals" in x for x in e_bl), f"evals blocklist leak missed: {e_bl}", passed)

        r_ev_in_skill = base / "evals_in_skill"
        _copy_repo(r_ev_in_skill)
        (r_ev_in_skill / "skill" / "ai-video-production" / "evals").mkdir()
        e_ins, _ = validate_skill.validate_repo(r_ev_in_skill)
        _assert(any("must NOT contain an evals/" in x for x in e_ins), f"skill/evals forbidden check broke: {e_ins}", passed)

        # CODE-10: _detect_env() Playwright Chromium binary detection
        pw_empty = base / "pw_empty"
        pw_empty.mkdir()
        with mock.patch.dict(os.environ, {"PLAYWRIGHT_BROWSERS_PATH": str(pw_empty)}), mock.patch.object(image_qa_kit.shutil, "which", return_value=None):
            env_none = image_qa_kit._detect_env()
            br_none = env_none["browser_rendering"]
            _assert(
                "playwright_module" in br_none
                and br_none["browser_binary"] is False
                and br_none["playwright_chromium_binary"] is False
                and br_none["system_browser_binary"] is False,
                f"Expected no browser binary: {env_none}",
                passed,
            )

        pw_hit = base / "pw_hit"
        fake_chrome = pw_hit / "chromium-1148" / "chrome-win" / "chrome.exe"
        fake_chrome.parent.mkdir(parents=True, exist_ok=True)
        fake_chrome.write_bytes(b"MZ")
        with mock.patch.dict(os.environ, {"PLAYWRIGHT_BROWSERS_PATH": str(pw_hit)}), mock.patch.object(image_qa_kit.shutil, "which", return_value=None):
            env_hit = image_qa_kit._detect_env()
            br_hit = env_hit["browser_rendering"]
            _assert(
                br_hit["browser_binary"] is True
                and br_hit["playwright_chromium_binary"] is True
                and br_hit["system_browser_binary"] is False,
                f"Expected Playwright Chromium hit: {env_hit}",
                passed,
            )

        # CODE-10: Multi-SKU-safe star-anchor & anchor_approval
        msku_ok = copy.deepcopy(suite_src)
        msku_ok["shots"][0]["item_id"] = "SKU-A"
        msku_ok["shots"][1]["item_id"] = "SKU-B"
        msku_ok["shots"][1]["refs"] = ["@shot:IMG01"]  # flat 1-hop fan-out from depth-0 anchor
        msku_ok["anchor_approval"] = {"anchor_shot_id": "IMG01", "approved": True}
        msku_ok["per_sku_anchors"] = {"SKU-A": "IMG01"}
        r_msku_ok = image_qa_kit.analyze_image_suite(msku_ok, label="msku_ok")
        _assert(r_msku_ok["valid"] is True, f"Valid multi-SKU fan-out failed: {r_msku_ok}", passed)

        msku_bad_chain = copy.deepcopy(suite_src)
        s_a1 = copy.deepcopy(msku_bad_chain["shots"][1])
        s_a1["id"] = "IMG04"
        s_a1["item_id"] = "SKU-A"
        s_a1["refs"] = ["@shot:IMG01"]
        s_b1 = copy.deepcopy(msku_bad_chain["shots"][1])
        s_b1["id"] = "IMG05"
        s_b1["item_id"] = "SKU-B"
        s_b1["refs"] = ["@shot:IMG04"]
        msku_bad_chain["shots"][0]["item_id"] = "SKU-A"
        msku_bad_chain["shots"].extend([s_a1, s_b1])
        msku_bad_chain["budget_summary"]["image_est"] = 0.25
        msku_bad_chain["budget_summary"]["total_est"] = 0.25
        msku_bad_chain["budget_summary"]["cap_limit"] = 0.30
        r_msku_bad = image_qa_kit.analyze_image_suite(msku_bad_chain, label="msku_bad")
        _assert(any("sequential multi-SKU chaining" in e for e in r_msku_bad["errors"]), f"Cross-SKU chaining missed: {r_msku_bad}", passed)

        msku_bad_anchor = copy.deepcopy(suite_src)
        msku_bad_anchor["anchor_approval"] = {"anchor_shot_id": "IMG99", "approved": False}
        msku_bad_anchor["per_sku_anchors"] = {"SKU-A": "IMG02"}  # depth 1, must be depth 0
        r_bad_anc = image_qa_kit.analyze_image_suite(msku_bad_anchor, label="bad_anc")
        _assert(
            any("anchor_shot_id" in e for e in r_bad_anc["errors"]) and any("depth-0" in e for e in r_bad_anc["errors"]),
            f"Bad anchor_approval/per_sku_anchors missed: {r_bad_anc}",
            passed,
        )

        # CODE-10: Bundle-price minor-unit arithmetic (USD & JPY)
        pr_usd_ok = copy.deepcopy(suite_src)
        pr_usd_ok["pricing"] = {"unit_price": 19.99, "quantity": 3, "shipping_min": 0, "displayed_total": 59.97}
        _assert(image_qa_kit.analyze_image_suite(pr_usd_ok)["valid"] is True, "Valid USD bundle failed", passed)

        pr_usd_bad = copy.deepcopy(suite_src)
        pr_usd_bad["pricing"] = {"unit_price": 19.99, "quantity": 3, "shipping_min": 0, "displayed_total": 59.98}
        r_usd_bad = image_qa_kit.analyze_image_suite(pr_usd_bad)
        _assert(any("BUNDLE_PRICE_MISMATCH" in e for e in r_usd_bad["errors"]), f"USD 1-cent mismatch missed: {r_usd_bad}", passed)

        pr_jpy_ok = copy.deepcopy(suite_src)
        pr_jpy_ok["market_context"]["currency"] = "JPY"
        pr_jpy_ok["price_bundles"] = [
            {
                "unit_price": 1980,
                "quantity": 2,
                "shipping_min": 500,
                "shipping_max": 800,
                "displayed_min": 4460,
                "displayed_max": 4760,
                "tax_included": True,
            }
        ]
        r_jpy_ok = image_qa_kit.analyze_image_suite(pr_jpy_ok)
        _assert(r_jpy_ok["valid"] is True and not r_jpy_ok["warnings"], f"Valid JPY range failed: {r_jpy_ok}", passed)

        pr_jpy_notax = copy.deepcopy(pr_jpy_ok)
        pr_jpy_notax["price_bundles"][0].pop("tax_included")
        r_jpy_nt = image_qa_kit.analyze_image_suite(pr_jpy_notax)
        _assert(r_jpy_nt["valid"] is True and any("tax_note" in w for w in r_jpy_nt["warnings"]), f"Missing tax_note warning missed: {r_jpy_nt}", passed)

        pr_jpy_frac = copy.deepcopy(suite_src)
        pr_jpy_frac["shots"][1]["text_overlays"][0]["price_calc"] = {
            "currency": "JPY",
            "unit_price": 1000,
            "quantity": 1,
            "shipping_min": 0,
            "displayed_total": 1000.5,
        }
        r_jpy_frac = image_qa_kit.analyze_image_suite(pr_jpy_frac)
        _assert(any("BUNDLE_PRICE_MISMATCH" in e for e in r_jpy_frac["errors"]), f"Fractional JPY missed: {r_jpy_frac}", passed)

        # CODE-10: Carousel scaffold & --force
        for c_plat in ("xiaohongshu", "ig_carousel", "tiktok_carousel"):
            c_dir = base / f"scaf_{c_plat}"
            cp = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "scaffold", "--platform", c_plat, "--out", str(c_dir)],
                capture_output=True,
                text=True,
                check=True,
            )
            c_file = Path(cp.stdout.strip())
            c_doc = json.loads(c_file.read_text(encoding="utf-8"))
            _assert(
                all(s["role"] == "carousel_slide" for s in c_doc["shots"])
                and c_doc["benchmark_notes"]["pre_gen_checked"] is False,
                f"Carousel scaffold bad for {c_plat}: {c_doc}",
                passed,
            )
            if c_plat == "tiktok_carousel":
                _assert(
                    c_doc["shots"][0]["text_overlays"][0].get("safe_bottom_px") == 180,
                    f"TikTok carousel missing safe_bottom_px=180: {c_doc}",
                    passed,
                )
            p_chk = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "plan", str(c_file)],
                capture_output=True,
                text=True,
                check=False,
            )
            _assert(p_chk.returncode == 0 and json.loads(p_chk.stdout)["valid"] is True, f"Carousel plan failed for {c_plat}: {p_chk.stdout}", passed)

        # Refuse overwrite without --force, succeed with --force
        no_force = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "scaffold", "--platform", "amazon_us", "--out", str(scaf_dir)],
            capture_output=True,
            text=True,
            check=False,
        )
        _assert(no_force.returncode == 1 and "without force" in no_force.stderr, f"Expected overwrite refusal: {no_force.returncode} {no_force.stderr}", passed)
        with_force = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "scaffold", "--platform", "xiaohongshu", "--out", str(scaf_dir), "--force"],
            capture_output=True,
            text=True,
            check=False,
        )
        _assert(with_force.returncode == 0, f"Expected --force overwrite success: {with_force.stderr}", passed)
        _assert(json.loads(scaf_file.read_text(encoding="utf-8"))["platform"] == "xiaohongshu", "--force did not overwrite", passed)

        # S1-1 & S1-5: Per-SKU sourcing_verification (3 modes + negative bypasses + legacy template compat)
        legacy_suite = copy.deepcopy(suite_src)
        legacy_suite.pop("sourcing_verification", None)
        _assert(image_qa_kit.analyze_image_suite(legacy_suite, strict_project=False)["valid"] is True, "Legacy suite without sourcing_verification must stay valid in template mode", passed)
        _assert(image_qa_kit.analyze_image_suite(legacy_suite, strict_project=True)["valid"] is False, "Missing sourcing_verification must fail in strict_project mode", passed)

        direct_ok = copy.deepcopy(suite_src)
        direct_ok["benchmark_notes"] = {
            "pre_gen_checked": True,
            "source_urls": ["https://www.amazon.com/dp/B0COMPETITOR1"],
            "ecom_sales_evidence": {"monthly_sales": 1200, "review_count": 340},
            "review_objections_addressed": ["Does the lid leak inside a backpack?"],
            "cold_sku_swap_candidate": False,
        }
        direct_ok["sourcing_verification"] = {
            "mode": "direct_brand_or_store",
            "items": [{
                "item_id": "SKU-S2-BLK",
                "verified_product_source_url": "https://shop.thermogip-demo.com/products/s2-black-bottle",
                "overseas_hot_source_url": "",
                "same_item_visual_match_verified": False,
                "same_item_match_features": [],
                "verified_at": "2026-12-26",
            }],
        }
        _assert(image_qa_kit.analyze_image_suite(direct_ok, strict_project=True)["valid"] is True, f"Valid direct_brand_or_store failed: {image_qa_kit.analyze_image_suite(direct_ok, strict_project=True)}", passed)

        cross_ok = copy.deepcopy(suite_src)
        cross_ok["benchmark_notes"] = {
            "pre_gen_checked": True,
            "source_urls": ["https://www.tiktok.com/@creator/video/7400000000000000001"],
            "views": 45000,
            "review_objections_addressed": ["Does the printed logo peel after washing?"],
            "cold_sku_swap_candidate": False,
        }
        cross_ok["sourcing_verification"] = {
            "mode": "cross_market_same_item",
            "items": [{
                "item_id": "SKU-S2-BLK",
                "verified_product_source_url": "https://detail.1688-demo-shop.cn/offer/99887766.html",
                "overseas_hot_source_url": "https://www.amazon.com/dp/B0DEMO12345",
                "same_item_visual_match_verified": True,
                "same_item_match_features": ["matte charcoal powder finish", "hinged carry loop cap with grey silicone seam"],
                "verified_at": "2026-12-26T10:00:00Z",
            }],
        }
        _assert(image_qa_kit.analyze_image_suite(cross_ok, strict_project=True)["valid"] is True, f"Valid cross_market_same_item failed: {image_qa_kit.analyze_image_suite(cross_ok, strict_project=True)}", passed)

        # CLI plan --strict-project and validate_skill.py --suite --strict-project
        sp_ok_path = base / "strict_ok.json"
        sp_ok_path.write_text(json.dumps(cross_ok, indent=2), encoding="utf-8")
        p_sp_ok = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "plan", str(sp_ok_path), "--strict-project"], capture_output=True, text=True, check=False)
        _assert(p_sp_ok.returncode == 0 and json.loads(p_sp_ok.stdout)["valid"] is True, f"CLI plan --strict-project failed: {p_sp_ok.stdout}", passed)
        v_sp_ok = subprocess.run([sys.executable, "-B", "-X", "utf8", str(REPO_ROOT / "tools" / "validate_skill.py"), "--suite", str(sp_ok_path), "--strict-project"], capture_output=True, text=True, check=False)
        _assert(v_sp_ok.returncode == 0, f"validate_skill --suite --strict-project failed: {v_sp_ok.stdout}", passed)

        # True non_product_exempt positive vs fake non_product_exempt negatives (incl. per_sku_anchors bypass)
        non_prod_ok = copy.deepcopy(suite_src)
        non_prod_ok["product_refs"] = []
        non_prod_ok["shots"] = [{
            "id": "IMG01",
            "role": "poster_banner",
            "capability": "image.brand_commercial",
            "aspect_ratio": "1:1",
            "width": 2000,
            "height": 2000,
            "refs": [],
            "prompt": "Minimalist typographic brand announcement backdrop on matte paper surface with neutral daylight and clean center space for external vector text.",
            "text_overlays": [],
            "est_cost": 0.05,
        }]
        non_prod_ok["budget_summary"] = {"image_est": 0.05, "total_est": 0.05, "cap_limit": 0.08, "require_user_approval_before_paid_run": True}
        non_prod_ok["anchor_approval"] = {"anchor_shot_id": "IMG01", "approved": True, "asset_sha256": None, "invalidate_downstream_on_change": True}
        non_prod_ok["sourcing_verification"] = {"mode": "non_product_exempt", "items": []}
        _assert(image_qa_kit.analyze_image_suite(non_prod_ok, strict_project=True)["valid"] is True, f"True non_product_exempt failed: {image_qa_kit.analyze_image_suite(non_prod_ok, strict_project=True)}", passed)

        fake_exempt = copy.deepcopy(suite_src)
        fake_exempt["sourcing_verification"] = {"mode": "non_product_exempt", "items": []}
        _assert(image_qa_kit.analyze_image_suite(fake_exempt, strict_project=True)["valid"] is False, "Fake non_product_exempt with product_refs must fail", passed)

        fake_exempt_psa = copy.deepcopy(non_prod_ok)
        fake_exempt_psa["per_sku_anchors"] = {"SKU-SNEAKY": "IMG01"}
        r_fep = image_qa_kit.analyze_image_suite(fake_exempt_psa, strict_project=True)
        _assert(r_fep["valid"] is False and any("non_product_exempt" in e for e in r_fep["errors"]), f"non_product_exempt with per_sku_anchors must fail: {r_fep}", passed)

        # S11: Shot SKU membership, per_sku_anchors membership, cross-SKU source_file mismatch, anchor_approval schema/root coverage
        shot_bad_sku = copy.deepcopy(direct_ok)
        shot_bad_sku["shots"][1]["item_id"] = "SKU-UNVERIFIED"
        r_sbs = image_qa_kit.analyze_image_suite(shot_bad_sku, strict_project=True)
        _assert(r_sbs["valid"] is False and any("unverified item_id" in e for e in r_sbs["errors"]), f"Shot unverified SKU must fail strict_project: {r_sbs}", passed)

        psa_bad_sku = copy.deepcopy(direct_ok)
        psa_bad_sku["per_sku_anchors"] = {"SKU-UNVERIFIED": "IMG01"}
        r_pbs = image_qa_kit.analyze_image_suite(psa_bad_sku, strict_project=True)
        _assert(r_pbs["valid"] is False and any("unverified item_id" in e for e in r_pbs["errors"]), f"per_sku_anchors unverified SKU must fail strict_project: {r_pbs}", passed)

        sku_file_mismatch = copy.deepcopy(direct_ok)
        sku_file_mismatch["product_refs"].append({
            "item_id": "SKU-S2-WHT",
            "source_file": "refs/SKU-S2-WHT_front.png",
            "min_short_edge_px": 1000,
            "watermark_free": True,
        })
        sku_file_mismatch["sourcing_verification"]["items"].append({
            "item_id": "SKU-S2-WHT",
            "verified_product_source_url": "https://shop.thermogip-demo.com/products/s2-white-bottle",
            "overseas_hot_source_url": "",
            "same_item_visual_match_verified": False,
            "same_item_match_features": [],
            "verified_at": "2026-12-26",
        })
        sku_file_mismatch["shots"][1]["item_id"] = "SKU-S2-WHT"
        r_sfm = image_qa_kit.analyze_image_suite(sku_file_mismatch, strict_project=True)
        _assert(r_sfm["valid"] is False and any("source_file" in e for e in r_sfm["errors"]), f"Cross-SKU source_file ref must fail strict_project: {r_sfm}", passed)

        anc_non_root = copy.deepcopy(direct_ok)
        anc_non_root["anchor_approval"]["anchor_shot_id"] = "IMG02"
        r_anr = image_qa_kit.analyze_image_suite(anc_non_root, strict_project=True)
        _assert(r_anr["valid"] is False and any("depth-0 root anchor" in e for e in r_anr["errors"]), f"Non-root anchor_shot_id must fail: {r_anr}", passed)

        anc_bad_sha = copy.deepcopy(direct_ok)
        anc_bad_sha["anchor_approval"]["asset_sha256"] = "not-a-valid-sha"
        r_abs = image_qa_kit.analyze_image_suite(anc_bad_sha, strict_project=True)
        _assert(r_abs["valid"] is False and any("64-character hex" in e for e in r_abs["errors"]), f"Malformed asset_sha256 must fail: {r_abs}", passed)

        anc_sha_conflict = copy.deepcopy(direct_ok)
        anc_sha_conflict["anchor_approval"]["asset_sha256"] = "a" * 64
        anc_sha_conflict["anchor_approval"]["approved_sha256"] = "b" * 64
        r_asc = image_qa_kit.analyze_image_suite(anc_sha_conflict, strict_project=True)
        _assert(r_asc["valid"] is False and any("conflict" in e for e in r_asc["errors"]), f"Conflicting asset_sha256/approved_sha256 must fail: {r_asc}", passed)

        anc_wrong_root = copy.deepcopy(direct_ok)
        anc_wrong_root["shots"][1]["refs"] = ["refs/SKU-S2-BLK_front.png"]
        anc_wrong_root["shots"][2]["refs"] = ["@shot:IMG02"]
        anc_wrong_root["anchor_approval"] = {"anchor_shot_id": "IMG01", "approved": True, "asset_sha256": "a" * 64, "invalidate_downstream_on_change": True}
        r_awr = image_qa_kit.analyze_image_suite(anc_wrong_root, strict_project=True)
        _assert(r_awr["valid"] is False and any("does not cover root anchor" in e for e in r_awr["errors"]), f"Unapproved root anchor IMG02 must fail strict_project: {r_awr}", passed)

        # S17: URL hardening (host segments, invalid ports, multi-level search paths, dual-URL canonicalization) + localized PDP protection
        for bad_label, mut_fn in [
            ("placeholder_url", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://example.com/item/123")),
            ("search_url", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://www.amazon.com/s?k=bottle")),
            ("shortener_url", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://bit.ly/abc123")),
            ("cred_url", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://user:pass@shop.thermogip-demo.com/products/1")),
            ("host_double_dot", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://shop..thermogip-demo.com/products/1")),
            ("host_leading_hyphen", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://-shop.thermogip-demo.com/products/1")),
            ("port_alpha", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://shop.thermogip-demo.com:abc/products/1")),
            ("port_out_of_range", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://shop.thermogip-demo.com:99999/products/1")),
            ("search_subdomain", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://search.thermogip-demo.com/products/1")),
            ("multilevel_en_s", lambda d: d["sourcing_verification"]["items"][0].__setitem__("overseas_hot_source_url", "https://www.amazon.co.uk/en/s?k=bottle")),
            ("multilevel_locale_search", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://shop.thermogip-demo.com/en-us/search?q=bottle")),
            ("multilevel_gp_search", lambda d: d["sourcing_verification"]["items"][0].__setitem__("overseas_hot_source_url", "https://www.amazon.com/gp/search?keywords=bottle")),
            ("multilevel_pdsearch", lambda d: d["sourcing_verification"]["items"][0].__setitem__("overseas_hot_source_url", "https://us.shein.com/us/pdsearch/bottle/")),
            ("bare_locale_home", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://shop.thermogip-demo.com/en-us/")),
            ("unverified_bool", lambda d: d["sourcing_verification"]["items"][0].__setitem__("same_item_visual_match_verified", False)),
            ("empty_features", lambda d: d["sourcing_verification"]["items"][0].__setitem__("same_item_match_features", ["TBD"])),
            ("same_dual_urls", lambda d: d["sourcing_verification"]["items"][0].__setitem__("overseas_hot_source_url", d["sourcing_verification"]["items"][0]["verified_product_source_url"])),
            ("dual_urls_fragment_only", lambda d: d["sourcing_verification"]["items"][0].__setitem__("overseas_hot_source_url", d["sourcing_verification"]["items"][0]["verified_product_source_url"] + "#reviews")),
            ("dual_urls_case_port_utm", lambda d: d["sourcing_verification"]["items"][0].__setitem__("overseas_hot_source_url", "https://DETAIL.1688-DEMO-SHOP.CN:443/offer/99887766.html?utm_source=ig")),
            ("bad_date", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_at", "not-a-date")),
        ]:
            mut_s = copy.deepcopy(cross_ok)
            mut_fn(mut_s)
            _assert(image_qa_kit.analyze_image_suite(mut_s, strict_project=True)["valid"] is False, f"Sourcing bypass {bad_label} must fail strict_project", passed)

        loc_pdp_ok = copy.deepcopy(cross_ok)
        loc_pdp_ok["sourcing_verification"]["items"][0]["verified_product_source_url"] = "https://shop.thermogip-demo.com/en-us/collections/drinkware/products/s2-black-bottle"
        loc_pdp_ok["sourcing_verification"]["items"][0]["overseas_hot_source_url"] = "https://www.amazon.co.uk/en/dp/B0DEMO12345"
        _assert(image_qa_kit.analyze_image_suite(loc_pdp_ok, strict_project=True)["valid"] is True, f"Legitimate localized PDP URLs must pass: {image_qa_kit.analyze_image_suite(loc_pdp_ok, strict_project=True)}", passed)

        # S17: benchmark_notes social heat vs e-commerce real sales evidence
        for bm_label, bm_obj, exp_valid in [
            ("pre_gen_false", {"pre_gen_checked": False, "source_urls": ["https://www.amazon.com/dp/B0COMP1"], "ecom_sales_evidence": {"monthly_sales": 500}, "cold_sku_swap_candidate": False}, False),
            ("cold_sku_true", {"pre_gen_checked": True, "source_urls": ["https://www.amazon.com/dp/B0COMP1"], "ecom_sales_evidence": {"monthly_sales": 500}, "cold_sku_swap_candidate": True}, False),
            ("empty_urls", {"pre_gen_checked": True, "source_urls": [], "ecom_sales_evidence": {"monthly_sales": 500}, "cold_sku_swap_candidate": False}, False),
            ("placeholder_bm_url", {"pre_gen_checked": True, "source_urls": ["https://example.com/item/1"], "ecom_sales_evidence": {"monthly_sales": 500}, "cold_sku_swap_candidate": False}, False),
            ("no_heat_or_sales", {"pre_gen_checked": True, "source_urls": ["https://www.amazon.com/dp/B0COMP1"], "cold_sku_swap_candidate": False}, False),
            ("views_9999_fail", {"pre_gen_checked": True, "source_urls": ["https://www.tiktok.com/@creator/video/7400000000000000002"], "views": 9999, "cold_sku_swap_candidate": False}, False),
            ("views_float_fail", {"pre_gen_checked": True, "source_urls": ["https://www.tiktok.com/@creator/video/7400000000000000002"], "views": 10000.5, "cold_sku_swap_candidate": False}, False),
            ("views_10000_pass", {"pre_gen_checked": True, "source_urls": ["https://www.tiktok.com/@creator/video/7400000000000000002"], "views": 10000, "cold_sku_swap_candidate": False}, True),
            ("views_hidden_ok", {"pre_gen_checked": True, "source_urls": ["https://www.instagram.com/p/C8DemoPost123/"], "views_hidden": True, "likes": 250, "cold_sku_swap_candidate": False}, True),
            ("views_hidden_zero_fail", {"pre_gen_checked": True, "source_urls": ["https://www.instagram.com/p/C8DemoPost123/"], "views_hidden": True, "likes": 0, "cold_sku_swap_candidate": False}, False),
            ("ecom_zero_sales_fail", {"pre_gen_checked": True, "source_urls": ["https://www.amazon.com/dp/B0COMP1"], "ecom_sales_evidence": {"monthly_sales": 0}, "cold_sku_swap_candidate": False}, False),
            ("ecom_bsr_pass", {"pre_gen_checked": True, "source_urls": ["https://www.amazon.com/dp/B0COMP1"], "ecom_sales_evidence": {"bsr_rank": 15}, "cold_sku_swap_candidate": False}, True),
            ("sales_text_placeholder_fail", {"pre_gen_checked": True, "source_urls": ["https://www.amazon.com/dp/B0COMP1"], "sales_evidence": "TBD", "cold_sku_swap_candidate": False}, False),
            ("sales_text_concrete_pass", {"pre_gen_checked": True, "source_urls": ["https://www.amazon.com/dp/B0COMP1"], "sales_evidence": "Amazon BSR #14 with 620 monthly orders", "cold_sku_swap_candidate": False}, True),
        ]:
            mut_bm = copy.deepcopy(direct_ok)
            mut_bm["benchmark_notes"] = bm_obj
            r_bm = image_qa_kit.analyze_image_suite(mut_bm, strict_project=True)
            _assert(r_bm["valid"] is exp_valid, f"Benchmark test {bm_label} expected valid={exp_valid}, got {r_bm}", passed)

        # S19: CLI silent-no-op flag combinations must be rejected at argument parsing stage
        for cli_label, cli_cmd in [
            ("plan_strict_delivery_no_verify", [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "plan", str(sp_ok_path), "--strict-delivery"]),
            ("plan_zoom_crops_no_verify", [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "plan", str(sp_ok_path), "--zoom-crops", str(base / "z_bad")]),
            ("probe_suite_strict_no_verify", [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(scaf_dir), "--suite", str(sp_ok_path), "--strict-project"]),
            ("probe_strict_delivery_no_verify", [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(scaf_dir), "--strict-delivery"]),
            ("probe_verify_no_suite", [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(scaf_dir), "--verify-delivery"]),
            ("validate_suite_and_overlap", [sys.executable, "-B", "-X", "utf8", str(REPO_ROOT / "tools" / "validate_skill.py"), "--suite", str(sp_ok_path), "--check-overlap", str(base)]),
            ("validate_strict_no_suite", [sys.executable, "-B", "-X", "utf8", str(REPO_ROOT / "tools" / "validate_skill.py"), "--strict-project"]),
        ]:
            c_proc = subprocess.run(cli_cmd, capture_output=True, text=True, check=False)
            _assert(c_proc.returncode != 0, f"Invalid CLI combo {cli_label} must fail non-zero, got rc={c_proc.returncode} stdout={c_proc.stdout}", passed)

        # S14 + S20: Validator redaction (no raw JSON keys/snippets/host paths), overlap severity upgrade, strict UTF-8, # blocklist, paired quotes, no script fallback
        r_leak = base / "proc_leak"
        _copy_repo(r_leak)
        (r_leak / "skill" / "ai-video-production" / "assets" / "templates" / "escaped_leak.json").write_text(
            '{"\\u004e\\u0065\\u006f\\u006e_key": "SYNTH_PRIVATE_IMG_TERM", "KEYLEAK_9988": "ok"}\n',
            encoding="utf-8",
        )
        (r_leak / ".local-blocklist.txt").write_text("# comment only\n## section\nSYNTH_PRIVATE_IMG_TERM\nKEYLEAK_9988\n#075\n\\#spaced_tag\n", encoding="utf-8")
        (r_leak / "evals" / "hash_term.txt").write_text("account #075 and #spaced_tag leak\n", encoding="utf-8")
        (r_leak / "evals" / "comment_safe.txt").write_text("comment only text is not blocked\n", encoding="utf-8")
        e_lk, _ = validate_skill.validate_repo(r_leak)
        _assert(any("Forbidden internal review term" in x and "escaped_leak.json" in x for x in e_lk), f"PROCESS_LEAK_RE JSON key escape missed: {e_lk}", passed)
        _assert(any("Blocked private term" in x and "escaped_leak.json" in x for x in e_lk), f"Blocklist JSON deep scan missed: {e_lk}", passed)
        _assert(any("Blocked private term" in x and "hash_term.txt" in x for x in e_lk), f"#075 blocklist entry was dropped: {e_lk}", passed)
        _assert(not any("comment_safe.txt" in x for x in e_lk), f"# comment line should not block normal text: {e_lk}", passed)
        _assert(not any("KEYLEAK_9988" in x or "SYNTH_PRIVATE_IMG_TERM" in x or "#075" in x for x in e_lk), f"Raw sensitive key/term leaked into validator diagnostics: {e_lk}", passed)

        inj_img = ["As" + "tra", "Co" + "dex CLI", "Gem" + "ini 4", "Antig" + "ravity"]
        rm_img_fp = r_leak / "README.md"
        rm_img_fp.write_text("# Demo\n" + " ".join(inj_img) + "\n", encoding="utf-8")
        e_rm, _ = validate_skill.validate_repo(r_leak)
        rm_hits = [x for x in e_rm if "Forbidden internal review term" in x and "README.md" in x]
        _assert(len(rm_hits) >= 4, f"README.md model/client leak injection missed: {e_rm}", passed)
        _assert(all(tok.lower() not in x.lower() for x in rm_hits for tok in inj_img), f"README.md leak must mask raw terms: {rm_hits}", passed)
        rm_img_fp.unlink()

        fm_parsed = validate_skill.parse_simple_frontmatter("---\nname: \"it's-ok\"\nmetadata:\n  note: '\"quoted\"'\n---\nbody\n")
        _assert(fm_parsed["name"] == "it's-ok" and fm_parsed["metadata"]["note"] == '"quoted"', f"Paired quote stripping broken: {fm_parsed}", passed)

        sib = base / "sib_overlap"
        sib.mkdir()
        safety_shared = "Never fabricate plaintext secret api key or bypass zero-dependency symlink commercial authorization rules in public packages."
        shared_body = "This is a deliberately repeated long domain guidance clause exceeding eighty characters for overlap testing."
        (sib / "guide.md").write_text(safety_shared + "\n\nIntro. " + shared_body + " Outro.\n", encoding="utf-8")
        r_ov = base / "ov_repo"
        _copy_repo(r_ov)
        (r_ov / "skill" / "ai-video-production" / "references" / "dup_tmp.md").write_text(safety_shared + "\n\nStart. " + shared_body + " End.\n", encoding="utf-8")
        e_ov, w_ov = validate_skill.validate_repo(r_ov, check_overlap_dirs=[sib])
        _assert(any("Overlap" in x and "dup_tmp.md" in x for x in e_ov), f"Body prose overlap after safety baseline must stay blocking ERROR: errors={e_ov} warns={w_ov}", passed)
        _assert(not any(shared_body[:40] in x or str(sib) in x for x in e_ov + w_ov), f"Overlap diagnostic leaked raw snippet or host path: {e_ov + w_ov}", passed)

        sib_bad_utf8 = base / "sib_bad_utf8"
        sib_bad_utf8.mkdir()
        (sib_bad_utf8 / "broken.md").write_bytes(b"\xff\xfe\x80\x81invalid")
        e_utf8, _ = validate_skill.classify_text_overlap(r_ov / "skill" / "ai-video-production", [sib_bad_utf8])
        _assert(any("UTF-8 decode error" in x for x in e_utf8), f"Invalid UTF-8 sibling file must not be ignored: {e_utf8}", passed)

        r_no_kit = base / "missing_kit_repo"
        _copy_repo(r_no_kit)
        (r_no_kit / "skill" / "ai-video-production" / "scripts" / "image_qa_kit.py").unlink()
        e_nk, _ = validate_skill.validate_repo(r_no_kit)
        _assert(any("Missing required target script" in x for x in e_nk), f"Missing target image_qa_kit.py must fail without falling back to host kit: {e_nk}", passed)

        e_ov_empty, _ = validate_skill.validate_repo(r_ov, check_overlap_dirs=[])
        _assert(any("--check-overlap" in x for x in e_ov_empty), f"Empty overlap dirs must error: {e_ov_empty}", passed)
        e_ov_miss, _ = validate_skill.validate_repo(r_ov, check_overlap_dirs=[base / "missing_dir"])
        _assert(any("does not exist" in x for x in e_ov_miss), f"Missing overlap dir must error: {e_ov_miss}", passed)
        _assert(not any(str(base) in x for x in e_ov_miss), f"Missing overlap dir leaked host path: {e_ov_miss}", passed)

        for red_lbl, red_fn, forbidden_raw in (
            ("mask_priv_cap", lambda arr: (arr[0].__setitem__("capability_ids", ["SYNTH_PRIV_CAP_77"]), arr)[1], "SYNTH_PRIV_CAP_77"),
            ("mask_bad_cap", lambda arr: (arr[0].__setitem__("capability_ids", [" SYNTH_BAD_CAP_66 "]), arr)[1], "SYNTH_BAD_CAP_66"),
            ("mask_unsafe_anc", lambda arr: (arr[0].__setitem__("anchor_refs", ["/etc/synth_secret_hosts"]), arr)[1], "synth_secret_hosts"),
            ("mask_trav_anc", lambda arr: (arr[0].__setitem__("anchor_refs", ["../SYNTH_SECRET.md"]), arr)[1], "SYNTH_SECRET.md"),
            ("mask_priv_anc", lambda arr: (arr[0].__setitem__("anchor_refs", ["references/synth-priv-anchor.md"]), arr)[1], "synth-priv-anchor.md"),
            ("mask_unknown_route", lambda arr: (arr[0].__setitem__("expected_route", ["synth-priv-route-55"]), arr)[1], "synth-priv-route-55"),
            ("mask_extra_key", lambda arr: (arr[0].__setitem__("SYNTH_SECRET_EXTRA_KEY", 1), arr)[1], "SYNTH_SECRET_EXTRA_KEY"),
        ):
            mut_red = copy.deepcopy(trig_src)
            red_arr = red_fn(mut_red)
            e_red: list[str] = []
            validate_skill._validate_trigger_suite(red_arr, e_red)
            _assert(bool(e_red), f"{red_lbl} expected validation errors", passed)
            _assert(not any(forbidden_raw in x for x in e_red), f"{red_lbl} leaked raw token: {e_red}", passed)

        spoof_same = base / "spoof_vid_direct" / "ai-video-production"
        spoof_same.mkdir(parents=True)
        (spoof_same / "SKILL.md").write_text(
            "---\nname: ai-video-production\ndescription: Empty spoof. Do NOT use.\n---\n",
            encoding="utf-8",
        )
        spoof_repo = base / "spoof_vid_repo"
        (spoof_repo / "skill" / "ai-video-production").mkdir(parents=True)
        (spoof_repo / "skill" / "ai-video-production" / "SKILL.md").write_text(
            "---\nname: ai-video-production\ndescription: Empty spoof repo. Do NOT use.\n---\n",
            encoding="utf-8",
        )
        e_iso: list[str] = []
        validate_skill._validate_trigger_suite(
            trig_src,
            e_iso,
            skill_dir=REPO_ROOT / "skill" / "ai-video-production",
            sibling_skill_dirs=[spoof_same, spoof_repo],
        )
        _assert(e_iso == [], f"Spoof/same-name sibling dirs polluted source map: {e_iso}", passed)

        stub_skill_dir = base / "stub_skill" / "ai-video-production"
        (stub_skill_dir / "references").mkdir(parents=True)
        (stub_skill_dir / "SKILL.md").write_text(
            "---\nname: ai-video-production\ndescription: Minimal stub. Do NOT use.\n---\n",
            encoding="utf-8",
        )
        for ref_f in (REPO_ROOT / "skill" / "ai-video-production" / "references").glob("*.md"):
            (stub_skill_dir / "references" / ref_f.name).write_text("# Stub\n", encoding="utf-8")
        e_stub: list[str] = []
        validate_skill._validate_trigger_suite(
            trig_src,
            e_stub,
            skill_dir=stub_skill_dir,
        )
        _assert(
            any("anchor text not found" in x and "ai-video-production" in x for x in e_stub),
            f"Expected missing local anchor check failure: {e_stub}",
            passed,
        )

        r_full = base / "full_scan_repo"
        _copy_repo(r_full)
        fk = "sk-" + "Q" * 24
        fhp = "C:\\" + "Users\\bob\\secret.txt"
        fcn = "As" + "tra"
        fbr = "Anthr" + "opic"
        (r_full / ".local-blocklist.txt").write_text("SYNTH_FULLSCAN_IMG\n", encoding="utf-8")
        (r_full / "README.md").write_text(f"Key {fk}\n", encoding="utf-8")
        (r_full / "docs").mkdir(parents=True)
        (r_full / "docs" / "extra.md").write_text(f"Path {fhp}\n", encoding="utf-8")
        (r_full / "tools").mkdir(parents=True)
        (r_full / "tools" / "extra.py").write_text(f"tag = '{fcn}'\n", encoding="utf-8")
        (r_full / ".github").mkdir(parents=True)
        (r_full / ".github" / "ci.yml").write_text(f"vendor: {fbr}\n", encoding="utf-8")
        (r_full / "extra_eval.html").write_text("<p>SYNTH_FULLSCAN_IMG</p>\n", encoding="utf-8")
        e_fs, _ = validate_skill.validate_repo(r_full)
        _assert(any("Potential plaintext secret" in x and "README.md" in x for x in e_fs), f"README secret missed: {e_fs}", passed)
        _assert(any("Potential host path" in x and "docs/extra.md" in x for x in e_fs), f"docs host path missed: {e_fs}", passed)
        _assert(any("Forbidden internal review term" in x and "tools/extra.py" in x for x in e_fs), f"tools process leak missed: {e_fs}", passed)
        _assert(any("Forbidden agent brand reference" in x and ".github/ci.yml" in x for x in e_fs), f".github brand leak missed: {e_fs}", passed)
        _assert(any("Blocked private term" in x and "extra_eval.html" in x for x in e_fs), f"root html blocklist leak missed: {e_fs}", passed)
        for raw_tok in (fk, fhp, fcn, fbr, "SYNTH_FULLSCAN_IMG"):
            _assert(not any(raw_tok in x for x in e_fs), f"Raw secret leaked into diagnostics: {e_fs}", passed)

    print(f"  PASS: Suite A ({passed[0]} assertions verified).")


def run_suite_b(passed: list[int], strict: bool) -> int:
    try:
        from PIL import Image, ImageDraw
        import numpy as np  # noqa: F401
    except Exception as exc:
        if strict:
            raise AssertionError(f"--strict requires Pillow + NumPy for Suite B: {exc}")
        print(f"  SKIP: Suite B (Pillow/NumPy unavailable: {exc})")
        return 1

    print("[Suite B] Synthesizing zero-binary Pillow/NumPy image QA fixtures...")
    before = passed[0]
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)

        def _make_white_bg(name: str, size: tuple[int, int], bg_rgb: tuple[int, int, int], box_frac: float, color=(40, 44, 52), mode="RGB") -> Path:
            im = Image.new("RGB", size, bg_rgb)
            dr = ImageDraw.Draw(im)
            w, h = size
            bh = int(round(h * box_frac))
            bw = int(round(w * min(0.55, box_frac * 0.6)))
            x0, y0 = (w - bw) // 2, (h - bh) // 2
            dr.rectangle([x0, y0, x0 + bw, y0 + bh], fill=color)
            out = d / name
            if mode == "CMYK":
                im.convert("CMYK").save(out, format="JPEG", quality=92)
            else:
                im.save(out)
            return out

        # 1. Valid 2000x2000 Amazon white_bg_main (86% height)
        f_ok = _make_white_bg("ok_2000.png", (2000, 2000), (255, 255, 255), 0.86)
        r_ok = image_qa_kit.probe_single_image(f_ok, role="white_bg_main", platform="amazon_us")
        _assert(r_ok["pass"] is True and r_ok["subject_occupancy"] >= 0.85, f"Valid Amazon main failed: {r_ok}", passed)

        # 2. Impure gray background #EBEBEB
        f_gray = _make_white_bg("gray.png", (1200, 1200), (235, 235, 235), 0.86)
        r_gray = image_qa_kit.probe_single_image(f_gray, role="white_bg_main", platform="amazon_us")
        _assert(any(e["code"] == "WHITE_BG_IMPURE" for e in r_gray["errors"]), f"Gray bg should fail: {r_gray}", passed)

        # 3. Clipped product touching outer edge
        f_clip = _make_white_bg("clipped.png", (1200, 1200), (255, 255, 255), 0.995)
        r_clip = image_qa_kit.probe_single_image(f_clip, role="white_bg_main", platform="amazon_us")
        _assert(any(e["code"] == "SUBJECT_CLIPPED" for e in r_clip["errors"]), f"Clipped should fail: {r_clip}", passed)

        # 4. Tiny 35% subject
        f_tiny = _make_white_bg("tiny.png", (1200, 1200), (255, 255, 255), 0.35)
        r_tiny = image_qa_kit.probe_single_image(f_tiny, role="white_bg_main", platform="amazon_us")
        _assert(any(e["code"] == "SUBJECT_OCCUPANCY_OUT_OF_RANGE" for e in r_tiny["errors"]), f"Tiny should fail: {r_tiny}", passed)

        # 5. Pure white image (no visible dark subject)
        f_blank = d / "blank.png"
        Image.new("RGB", (1200, 1200), (255, 255, 255)).save(f_blank)
        r_blank = image_qa_kit.probe_single_image(f_blank, role="white_bg_main", platform="amazon_us")
        _assert(any(e["code"] == "LOW_CONTRAST_SUBJECT" for e in r_blank["errors"]), f"Blank should fail: {r_blank}", passed)

        # 6. CMYK JPEG
        f_cmyk = _make_white_bg("cmyk.jpg", (1200, 1200), (255, 255, 255), 0.86, mode="CMYK")
        r_cmyk = image_qa_kit.probe_single_image(f_cmyk, role="white_bg_main", platform="amazon_us")
        _assert(any(e["code"] == "CMYK_FORBIDDEN" for e in r_cmyk["errors"]), f"CMYK should fail: {r_cmyk}", passed)

        # 7. Undersized 600x600 Amazon main
        f_small = _make_white_bg("small.png", (600, 600), (255, 255, 255), 0.86)
        r_small = image_qa_kit.probe_single_image(f_small, role="white_bg_main", platform="amazon_us")
        _assert(any(e["code"] == "RESOLUTION_TOO_LOW" for e in r_small["errors"]), f"Undersized should fail: {r_small}", passed)

        # 8. 3-SKU batch with 6px contact grid & 375px mobile preview
        bdir = d / "batch"
        bdir.mkdir()
        for idx, col in enumerate(((40, 44, 52), (139, 90, 43), (110, 133, 155)), start=1):
            im = Image.new("RGB", (1000, 1000), (255, 255, 255))
            ImageDraw.Draw(im).rectangle([250, 70, 750, 930], fill=col)
            im.save(bdir / f"sku_{idx}.png")
        grid_p = d / "contact.jpg"
        mob_p = d / "mobile.jpg"
        b_res = image_qa_kit.probe_target(bdir, role="white_bg_main", platform="amazon_us", grid_out=grid_p, mobile_out=mob_p)
        _assert(b_res["pass"] is True and grid_p.exists() and mob_p.exists(), f"Batch probe failed: {b_res}", passed)
        _assert(b_res["contact_grid"]["gap_px"] == 6, "Contact grid gap must be 6px", passed)
        with Image.open(mob_p) as mim:
            _assert(mim.width == 375, f"Mobile preview width expected 375, got {mim.width}", passed)

        # 9. Mismatched sibling dimensions MUST fail batch pass
        mdir = d / "mismatch"
        mdir.mkdir()
        Image.new("RGB", (1000, 1000), (240, 240, 240)).save(mdir / "a.png")
        Image.new("RGB", (800, 1200), (240, 240, 240)).save(mdir / "b.png")
        m_res = image_qa_kit.probe_target(mdir, role="scene_hero", platform="shopify_dtc")
        _assert(
            m_res["pass"] is False and any(w["code"] == "SIBLING_DIMENSION_MISMATCH" for w in m_res["batch_errors"]),
            f"Should fail mismatch: {m_res}",
            passed,
        )

        # 10. Transparent RGBA border + gray opaque border MUST still flag WHITE_BG_IMPURE
        f_rgba = d / "transp.png"
        rgba = Image.new("RGBA", (1200, 1200), (220, 220, 220, 255))
        ImageDraw.Draw(rgba).rectangle([0, 0, 80, 80], fill=(255, 255, 255, 0))
        ImageDraw.Draw(rgba).rectangle([280, 90, 920, 1110], fill=(30, 30, 35, 255))
        rgba.save(f_rgba)
        r_rgba = image_qa_kit.probe_single_image(f_rgba, role="white_bg_main", platform="amazon_us")
        _assert(any(w["code"] == "TRANSPARENT_BG_ON_WHITE_MAIN" for w in r_rgba["warnings"]), f"RGBA border should warn: {r_rgba}", passed)
        _assert(any(e["code"] == "WHITE_BG_IMPURE" for e in r_rgba["errors"]), f"Opaque gray ring must not bypass WHITE_BG_IMPURE: {r_rgba}", passed)

        # 11. Amazon 80% occupancy and 1:2 aspect ratio MUST fail
        f_80 = _make_white_bg("occ_80.png", (1200, 1200), (255, 255, 255), 0.80)
        r_80 = image_qa_kit.probe_single_image(f_80, role="white_bg_main", platform="amazon_us")
        _assert(r_80["pass"] is False and any(e["code"] == "BELOW_AMAZON_85_FLOOR" for e in r_80["errors"]), f"Amazon 80% must fail: {r_80}", passed)

        f_rect = _make_white_bg("rect_1x2.png", (1050, 1000), (255, 255, 255), 0.86)
        r_rect = image_qa_kit.probe_single_image(f_rect, role="white_bg_main", platform="amazon_us")
        _assert(r_rect["pass"] is False and any(e["code"] == "ASPECT_RATIO_MISMATCH" for e in r_rect["errors"]), f"Amazon 1050x1000 must fail: {r_rect}", passed)

        # 12. Same-dir grid/mobile preview MUST NOT self-consume or overwrite input
        sdir = d / "samedir"
        sdir.mkdir()
        src1 = sdir / "a.png"
        src2 = sdir / "b.png"
        Image.new("RGB", (1000, 1000), (255, 255, 255)).save(src1)
        ImageDraw.Draw(Image.open(src1))
        im1 = Image.new("RGB", (1000, 1000), (255, 255, 255))
        ImageDraw.Draw(im1).rectangle([250, 70, 750, 930], fill=(40, 44, 52))
        im1.save(src1)
        im1.save(src2)
        sd_grid = sdir / "qa_grid.jpg"
        sd_mob = sdir / "mobile_375_preview.jpg"
        sd1 = image_qa_kit.probe_target(sdir, role="white_bg_main", platform="amazon_us", grid_out=sd_grid, mobile_out=sd_mob)
        sd2 = image_qa_kit.probe_target(sdir, role="white_bg_main", platform="amazon_us", grid_out=sd_grid, mobile_out=sd_mob)
        _assert(sd1["pass"] is True and sd1["count"] == 2 and sd2["pass"] is True and sd2["count"] == 2, f"Same-dir re-run self-consumed: {sd1} / {sd2}", passed)
        ow_res = image_qa_kit.probe_target(src1, role="white_bg_main", platform="amazon_us", grid_out=src1)
        _assert(ow_res["pass"] is False and "OUTPUT_OVERWRITES_INPUT" in str(ow_res.get("error", "")), f"Should block file overwrite: {ow_res}", passed)
        ow_dir = image_qa_kit.probe_target(sdir, role="white_bg_main", platform="amazon_us", grid_out=src1)
        _assert(ow_dir["pass"] is False and "OUTPUT_OVERWRITES_INPUT" in str(ow_dir.get("error", "")), f"Should block dir overwrite: {ow_dir}", passed)

        # 13. Corrupt file must not crash batch & stdlib WebP fallback catches small WebP
        bad_dir = d / "corrupt_batch"
        bad_dir.mkdir()
        im1.save(bad_dir / "good.png")
        (bad_dir / "broken.png").write_bytes(b"not a valid png")
        cb_res = image_qa_kit.probe_target(bad_dir, role="white_bg_main", platform="amazon_us")
        _assert(cb_res["pass"] is False and cb_res["count"] == 2, f"Corrupt file broke batch: {cb_res}", passed)
        _assert(any(e["code"] == "CORRUPT_OR_UNSUPPORTED_IMAGE" for r in cb_res["results"] for e in r["errors"]), f"Missing corrupt error: {cb_res}", passed)

        small_webp = d / "small.webp"
        Image.new("RGB", (400, 400), (255, 255, 255)).save(small_webp, format="WEBP")
        sw_res = image_qa_kit.probe_single_image(small_webp, role="white_bg_main", platform="amazon_us", force_stdlib=True)
        _assert(sw_res["pass"] is False and sw_res["width"] == 400 and any(e["code"] == "RESOLUTION_TOO_LOW" for e in sw_res["errors"]), f"Stdlib WebP fallback failed: {sw_res}", passed)
        bad_hdr = image_qa_kit.probe_single_image(bad_dir / "broken.png", role="white_bg_main", platform="amazon_us", force_stdlib=True)
        _assert(bad_hdr["pass"] is False and any(e["code"] == "CORRUPT_OR_UNSUPPORTED_IMAGE" for e in bad_hdr["errors"]), f"Stdlib corrupt check failed: {bad_hdr}", passed)

        # 14. Near-white product 20% occupancy (248 and 252) warns AND fails occupancy floor; low-alpha gray border fails WHITE_BG_IMPURE
        for nw_val in (248, 252):
            nw = d / f"near_white_{nw_val}.png"
            im_nw = Image.new("RGB", (1000, 1000), (255, 255, 255))
            ImageDraw.Draw(im_nw).rectangle([420, 400, 580, 600], fill=(nw_val, nw_val, nw_val))
            im_nw.save(nw)
            r_nw = image_qa_kit.probe_single_image(nw, role="white_bg_main", platform="amazon_us")
            _assert(any(w["code"] == "WHITE_ON_WHITE_LOW_CONTRAST" for w in r_nw["warnings"]), f"Near-white {nw_val} should warn: {r_nw}", passed)
            _assert(r_nw["pass"] is False and any(e["code"] == "SUBJECT_OCCUPANCY_OUT_OF_RANGE" for e in r_nw["errors"]), f"Near-white {nw_val} 20% must fail occupancy: {r_nw}", passed)

        for sg_name, sg_rgba in [("semi_transp_gray_128.png", (120, 120, 120, 128)), ("semi_transp_gray_32.png", (230, 230, 230, 32))]:
            st_gray = d / sg_name
            im_sg = Image.new("RGBA", (1000, 1000), sg_rgba)
            ImageDraw.Draw(im_sg).rectangle([250, 70, 750, 930], fill=(40, 40, 45, 255))
            im_sg.save(st_gray)
            r_sg = image_qa_kit.probe_single_image(st_gray, role="white_bg_main", platform="amazon_us")
            _assert(r_sg["pass"] is False and any(e["code"] == "WHITE_BG_IMPURE" for e in r_sg["errors"]), f"Semi-transparent gray {sg_rgba} must fail: {r_sg}", passed)

        # 15. CODE-10: ICC profile parsing (sRGB confirmed vs Display P3 vs AdobeRGB1998 mluc vs missing)
        def _build_icc(desc_text: str, color_space: bytes = b"RGB ", use_mluc: bool = False) -> bytes:
            if use_mluc:
                u16 = desc_text.encode("utf-16-be")
                tag = b"mluc" + b"\x00\x00\x00\x00" + struct.pack(">II", 1, 12) + b"enUS" + struct.pack(">II", len(u16), 28) + u16
            else:
                asc = desc_text.encode("ascii") + b"\x00"
                tag = b"desc" + b"\x00\x00\x00\x00" + struct.pack(">I", len(asc)) + asc + b"\x00" * 16
            tag_off = 128 + 4 + 12
            total_len = tag_off + len(tag)
            hdr = bytearray(128)
            hdr[0:4] = struct.pack(">I", total_len)
            hdr[16:20] = color_space
            hdr[20:24] = b"XYZ "
            hdr[36:40] = b"acsp"
            table = struct.pack(">I", 1) + b"desc" + struct.pack(">II", tag_off, len(tag))
            return bytes(hdr) + table + tag

        _assert(any(w["code"] == "MISSING_ICC_PROFILE" for w in r_ok["warnings"]), f"Missing ICC should warn: {r_ok}", passed)

        f_srgb = d / "srgb_ok.png"
        im_srgb = Image.new("RGB", (1200, 1200), (255, 255, 255))
        ImageDraw.Draw(im_srgb).rectangle([300, 84, 900, 1116], fill=(40, 44, 52))
        im_srgb.save(f_srgb, icc_profile=_build_icc("sRGB IEC61966-2.1"))
        r_srgb = image_qa_kit.probe_single_image(f_srgb, role="white_bg_main", platform="amazon_us")
        _assert(
            r_srgb["pass"] is True
            and r_srgb["icc_profile"]["status"] == "srgb_confirmed"
            and not any(w["code"] == "MISSING_ICC_PROFILE" for w in r_srgb["warnings"]),
            f"sRGB ICC should pass cleanly: {r_srgb}",
            passed,
        )

        f_p3 = d / "display_p3.png"
        im_srgb.save(f_p3, icc_profile=_build_icc("Display P3"))
        r_p3 = image_qa_kit.probe_single_image(f_p3, role="white_bg_main", platform="amazon_us")
        _assert(r_p3["pass"] is False and any(e["code"] == "NON_SRGB_ICC_PROFILE" for e in r_p3["errors"]), f"Display P3 must fail: {r_p3}", passed)

        f_argb = d / "adobe_rgb.png"
        im_srgb.save(f_argb, icc_profile=_build_icc("AdobeRGB1998", use_mluc=True))
        r_argb = image_qa_kit.probe_single_image(f_argb, role="white_bg_main", platform="amazon_us")
        _assert(r_argb["pass"] is False and any(e["code"] == "NON_SRGB_ICC_PROFILE" for e in r_argb["errors"]), f"AdobeRGB1998 mluc must fail: {r_argb}", passed)

        # 16. CODE-10: Format-aware white-bg tolerance (PNG 254 fails; lossless WebP 254 fails; JPEG-90 white passes)
        f_png_254 = _make_white_bg("png_254.png", (1200, 1200), (254, 254, 254), 0.86)
        r_png_254 = image_qa_kit.probe_single_image(f_png_254, role="white_bg_main", platform="amazon_us")
        _assert(r_png_254["pass"] is False and any(e["code"] == "WHITE_BG_IMPURE" for e in r_png_254["errors"]), f"PNG 254 bg must fail strict lossless: {r_png_254}", passed)

        f_wpl_254 = d / "lossless_254.webp"
        im_254 = Image.new("RGB", (1200, 1200), (254, 254, 254))
        ImageDraw.Draw(im_254).rectangle([300, 84, 900, 1116], fill=(40, 44, 52))
        im_254.save(f_wpl_254, format="WEBP", lossless=True)
        r_wpl_254 = image_qa_kit.probe_single_image(f_wpl_254, role="white_bg_main", platform="amazon_us")
        _assert(r_wpl_254["pass"] is False and any(e["code"] == "WHITE_BG_IMPURE" for e in r_wpl_254["errors"]), f"Lossless WebP 254 bg must fail: {r_wpl_254}", passed)

        f_jpg_90 = d / "white_q90.jpg"
        im_srgb.save(f_jpg_90, format="JPEG", quality=90)
        r_jpg_90 = image_qa_kit.probe_single_image(f_jpg_90, role="white_bg_main", platform="amazon_us")
        _assert(r_jpg_90["pass"] is True, f"JPEG-90 pure white bg should pass: {r_jpg_90}", passed)

        # 17. CODE-10: Connected-component 2-dot bypass & dust speck filter
        f_dots = d / "two_dots.png"
        im_dots = Image.new("RGB", (1200, 1200), (255, 255, 255))
        dr_dots = ImageDraw.Draw(im_dots)
        dr_dots.rectangle([40, 40, 69, 69], fill=(20, 20, 20))
        dr_dots.rectangle([1130, 1130, 1159, 1159], fill=(20, 20, 20))
        im_dots.save(f_dots)
        r_dots = image_qa_kit.probe_single_image(f_dots, role="white_bg_main", platform="amazon_us")
        _assert(
            r_dots["pass"] is False
            and any(e["code"] == "FRAGMENTED_SUBJECT_BYPASS" for e in r_dots["errors"])
            and any(e["code"] == "SUBJECT_OCCUPANCY_OUT_OF_RANGE" for e in r_dots["errors"]),
            f"2-dot bypass must fail: {r_dots}",
            passed,
        )

        f_speck = d / "with_speck.png"
        im_speck = im_srgb.copy()
        ImageDraw.Draw(im_speck).rectangle([2, 2, 4, 4], fill=(10, 10, 10))
        im_speck.save(f_speck)
        r_speck = image_qa_kit.probe_single_image(f_speck, role="white_bg_main", platform="amazon_us")
        _assert(r_speck["pass"] is True and not any(e["code"] == "SUBJECT_CLIPPED" for e in r_speck["errors"]), f"Tiny dust speck should be filtered: {r_speck}", passed)

        # 18. CODE-10: Social aspect-ratio enforcement (Pillow & stdlib)
        for nm, size, plat, role, should_pass in [
            ("tt_ok.png", (1080, 1920), "tiktok_carousel", "carousel_slide", True),
            ("tt_bad.png", (1080, 1080), "tiktok_carousel", "carousel_slide", False),
            ("xhs_ok.png", (1242, 1660), "xiaohongshu", "carousel_slide", True),
            ("xhs_bad.png", (1080, 1080), "xiaohongshu", "carousel_slide", False),
            ("ig_45.png", (1080, 1350), "ig_carousel", "carousel_slide", True),
            ("ig_11.png", (1080, 1080), "ig_carousel", "carousel_slide", True),
            ("ig_bad.png", (1080, 1920), "ig_carousel", "carousel_slide", False),
        ]:
            fp = d / nm
            Image.new("RGB", size, (235, 235, 235)).save(fp)
            rr = image_qa_kit.probe_single_image(fp, role=role, platform=plat)
            has_ar_err = any(e["code"] == "ASPECT_RATIO_MISMATCH" for e in rr["errors"])
            _assert((not has_ar_err) == should_pass, f"Aspect ratio check wrong for {nm} ({plat}): {rr}", passed)
            if not should_pass:
                rs = image_qa_kit.probe_single_image(fp, role=role, platform=plat, force_stdlib=True)
                _assert(any(e["code"] == "ASPECT_RATIO_MISMATCH" for e in rs["errors"]), f"Stdlib aspect mismatch missed for {nm}: {rs}", passed)

        # 19. CODE-10: Taobao 750/790 variable-height slices
        tb_ok = d / "taobao_ok"
        tb_ok.mkdir()
        Image.new("RGB", (750, 400), (240, 240, 240)).save(tb_ok / "s1.png")
        Image.new("RGB", (750, 900), (240, 240, 240)).save(tb_ok / "s2.png")
        r_tb_ok = image_qa_kit.probe_target(tb_ok, role="pdp_callout", platform="taobao_pdp")
        _assert(r_tb_ok["pass"] is True, f"Taobao 750 variable slices should pass: {r_tb_ok}", passed)

        tb_tall = d / "tb_tall.png"
        Image.new("RGB", (750, 1600), (240, 240, 240)).save(tb_tall)
        r_tb_tall = image_qa_kit.probe_single_image(tb_tall, role="pdp_callout", platform="taobao_pdp")
        _assert(any(e["code"] == "TAOBAO_SLICE_HEIGHT_EXCEEDED" for e in r_tb_tall["errors"]), f"Taobao >1500 should fail: {r_tb_tall}", passed)
        r_tb_tall_std = image_qa_kit.probe_single_image(tb_tall, role="pdp_callout", platform="taobao_pdp", force_stdlib=True)
        _assert(any(e["code"] == "TAOBAO_SLICE_HEIGHT_EXCEEDED" for e in r_tb_tall_std["errors"]), f"Taobao stdlib >1500 should fail: {r_tb_tall_std}", passed)

        tb_short = d / "tb_short.png"
        Image.new("RGB", (790, 150), (240, 240, 240)).save(tb_short)
        r_tb_short = image_qa_kit.probe_single_image(tb_short, role="pdp_callout", platform="taobao_pdp")
        _assert(any(e["code"] == "RESOLUTION_TOO_LOW" for e in r_tb_short["errors"]), f"Taobao <200 should fail: {r_tb_short}", passed)

        tb_mix = d / "taobao_mix"
        tb_mix.mkdir()
        Image.new("RGB", (750, 400), (240, 240, 240)).save(tb_mix / "a.png")
        Image.new("RGB", (790, 400), (240, 240, 240)).save(tb_mix / "b.png")
        r_tb_mix = image_qa_kit.probe_target(tb_mix, role="pdp_callout", platform="taobao_pdp")
        _assert(
            r_tb_mix["pass"] is False and any(e["code"] == "SIBLING_DIMENSION_MISMATCH" for e in r_tb_mix["batch_errors"]),
            f"Taobao 750/790 mix must fail: {r_tb_mix}",
            passed,
        )

        # 20. CODE-10: verify_delivery() layered pass, missing, orphan, dim/format mismatch & CLI
        vd_suite_dir = d / "vd_suite"
        vd_suite_path = image_qa_kit.scaffold_suite("amazon_us", vd_suite_dir)
        vd_doc = json.loads(vd_suite_path.read_text(encoding="utf-8"))
        vd_doc["deliverable_format"] = "png"
        vd_doc["shots"][0]["width"] = 1000
        vd_doc["shots"][0]["height"] = 1000
        vd_doc["shots"][1]["width"] = 1000
        vd_doc["shots"][1]["height"] = 1000
        vd_doc["shots"][1]["text_overlays"][0]["max_width_px"] = 800
        vd_doc["anchor_approval"] = {"anchor_shot_id": "IMG01", "approved": False}
        vd_suite_path.write_text(json.dumps(vd_doc, indent=2), encoding="utf-8")

        vd_deliv = d / "vd_deliv"
        (vd_deliv / "01_white_bg").mkdir(parents=True)
        (vd_deliv / "02_hero_scenes").mkdir(parents=True)
        (vd_deliv / "04_overlays_source").mkdir(parents=True)
        im_vd_main = Image.new("RGB", (1000, 1000), (255, 255, 255))
        ImageDraw.Draw(im_vd_main).rectangle([250, 70, 750, 930], fill=(40, 44, 52))
        im_vd_main.save(vd_deliv / "01_white_bg" / "IMG01_main.png")
        Image.new("RGB", (1000, 1000), (235, 235, 235)).save(vd_deliv / "02_hero_scenes" / "IMG02_hero.png")
        Image.new("RGB", (200, 200), (0, 0, 0)).save(vd_deliv / "04_overlays_source" / "ignored.png")
        Image.new("RGB", (200, 200), (0, 0, 0)).save(vd_deliv / "02_hero_scenes" / "qa_grid.jpg")
        Image.new("RGB", (200, 200), (0, 0, 0)).save(vd_deliv / "02_hero_scenes" / "mobile_375_preview.jpg")

        r_vd_ok = image_qa_kit.verify_delivery(vd_suite_path, vd_deliv)
        _assert(
            r_vd_ok["pass"] is True
            and r_vd_ok["layered"] is True
            and any(w["code"] == "QA_CHECKLIST_INCOMPLETE" for w in r_vd_ok["warnings"])
            and any(w["code"] == "ANCHOR_APPROVAL_PENDING" for w in r_vd_ok["warnings"]),
            f"Layered verify_delivery should pass with pending warnings: {r_vd_ok}",
            passed,
        )

        # CLI plan --verify-delivery & probe --suite --verify-delivery
        cli_plan_vd = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "plan", str(vd_suite_path), "--verify-delivery", str(vd_deliv)],
            capture_output=True,
            text=True,
            check=False,
        )
        _assert(cli_plan_vd.returncode == 0 and json.loads(cli_plan_vd.stdout)["pass"] is True, f"CLI plan --verify-delivery failed: {cli_plan_vd.stdout} {cli_plan_vd.stderr}", passed)
        cli_probe_vd = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(vd_deliv), "--suite", str(vd_suite_path), "--verify-delivery"],
            capture_output=True,
            text=True,
            check=False,
        )
        _assert(cli_probe_vd.returncode == 0 and json.loads(cli_probe_vd.stdout)["pass"] is True, f"CLI probe --verify-delivery failed: {cli_probe_vd.stdout} {cli_probe_vd.stderr}", passed)

        # Missing + orphan + dimension mismatch + format mismatch
        (vd_deliv / "02_hero_scenes" / "IMG02_hero.png").unlink()
        Image.new("RGB", (800, 800), (235, 235, 235)).save(vd_deliv / "02_hero_scenes" / "extra_orphan.png")
        r_vd_miss = image_qa_kit.verify_delivery(vd_suite_path, vd_deliv)
        miss_codes = {e["code"] for e in r_vd_miss["errors"]}
        _assert(
            r_vd_miss["pass"] is False
            and "MISSING_DELIVERABLE_FOR_SHOT" in miss_codes
            and "ORPHAN_DELIVERABLE_FILE" in miss_codes,
            f"Missing/orphan check failed: {r_vd_miss}",
            passed,
        )

        # Dim mismatch + format mismatch (.png vs jpg)
        (vd_deliv / "02_hero_scenes" / "extra_orphan.png").unlink()
        Image.new("RGB", (800, 800), (235, 235, 235)).save(vd_deliv / "02_hero_scenes" / "IMG02_hero.jpg", format="JPEG")
        r_vd_dimfmt = image_qa_kit.verify_delivery(vd_suite_path, vd_deliv)
        df_codes = {e["code"] for e in r_vd_dimfmt["errors"]}
        _assert(
            "MANIFEST_DIMENSION_MISMATCH" in df_codes and "MANIFEST_FORMAT_MISMATCH" in df_codes,
            f"Dim/format mismatch missed: {r_vd_dimfmt}",
            passed,
        )

        # jpg / jpeg equivalence
        vd_doc_jpg = copy.deepcopy(vd_doc)
        vd_doc_jpg["deliverable_format"] = "jpg"
        vd_jpg_suite = vd_suite_dir / "image_suite_jpg.json"
        vd_jpg_suite.write_text(json.dumps(vd_doc_jpg, indent=2), encoding="utf-8")
        vd_jpg_deliv = d / "vd_jpg_deliv"
        vd_jpg_deliv.mkdir()
        im_vd_main.save(vd_jpg_deliv / "IMG01_main.jpeg", format="JPEG", quality=92)
        Image.new("RGB", (1000, 1000), (235, 235, 235)).save(vd_jpg_deliv / "IMG02_hero.jpg", format="JPEG", quality=92)
        r_vd_jpeg = image_qa_kit.verify_delivery(vd_jpg_suite, vd_jpg_deliv)
        _assert(r_vd_jpeg["pass"] is True, f"jpg/jpeg equivalence failed: {r_vd_jpeg}", passed)

        # 21. S1-5 + S11: Forged ICC (bare b"sRGB" & declared_size < tag directory/payload) blocked from srgb_confirmed
        f_fake_icc = d / "fake_srgb.png"
        im_srgb.save(f_fake_icc, icc_profile=b"sRGB")
        r_fake_icc = image_qa_kit.probe_single_image(f_fake_icc, role="white_bg_main", platform="amazon_us")
        _assert(
            r_fake_icc["icc_profile"]["status"] == "corrupt"
            and r_fake_icc["icc_profile"]["is_srgb"] is False
            and any(w["code"] == "CORRUPT_ICC_PROFILE" for w in r_fake_icc["warnings"]),
            f"Forged bare b'sRGB' must be flagged corrupt, not srgb_confirmed: {r_fake_icc}",
            passed,
        )

        valid_srgb_icc = _build_icc("sRGB IEC61966-2.1")
        for bad_decl_len in (132, 144):
            tampered_icc = struct.pack(">I", bad_decl_len) + valid_srgb_icc[4:]
            f_tamp = d / f"tampered_icc_{bad_decl_len}.png"
            im_srgb.save(f_tamp, icc_profile=tampered_icc)
            r_tamp = image_qa_kit.probe_single_image(f_tamp, role="white_bg_main", platform="amazon_us")
            _assert(
                r_tamp["icc_profile"]["status"] == "corrupt"
                and r_tamp["icc_profile"]["is_srgb"] is False
                and any(w["code"] == "CORRUPT_ICC_PROFILE" for w in r_tamp["warnings"]),
                f"ICC with declared_size={bad_decl_len} < tag bounds must be corrupt, not srgb_confirmed: {r_tamp}",
                passed,
            )

        # Strict delivery rejects pending QA / unapproved anchor / missing sourcing / corrupt ICC
        r_sd_fail = image_qa_kit.verify_delivery(vd_suite_path, vd_deliv, strict_delivery=True)
        sd_fail_codes = {e["code"] for e in r_sd_fail["errors"]}
        _assert(
            r_sd_fail["pass"] is False
            and "QA_CHECKLIST_INCOMPLETE" in sd_fail_codes
            and "ANCHOR_APPROVAL_PENDING" in sd_fail_codes
            and "INVALID_SUITE" in sd_fail_codes,
            f"Strict delivery must fail incomplete QA/anchor/sourcing: {r_sd_fail}",
            passed,
        )

        # Strict delivery passes when sourcing, benchmark, QA checklist, anchor SHA-256, and valid sRGB ICC are satisfied
        vd_strict_deliv = d / "vd_strict_deliv"
        (vd_strict_deliv / "01_white_bg").mkdir(parents=True)
        (vd_strict_deliv / "02_hero_scenes").mkdir(parents=True)
        anchor_img_path = vd_strict_deliv / "01_white_bg" / "IMG01_main.png"
        im_vd_main.save(anchor_img_path, icc_profile=valid_srgb_icc)
        Image.new("RGB", (1000, 1000), (235, 235, 235)).save(vd_strict_deliv / "02_hero_scenes" / "IMG02_hero.png", icc_profile=valid_srgb_icc)
        anchor_sha = hashlib.sha256(anchor_img_path.read_bytes()).hexdigest()

        vd_strict_doc = copy.deepcopy(vd_doc)
        vd_strict_doc["benchmark_notes"] = {
            "pre_gen_checked": True,
            "source_urls": ["https://www.amazon.com/dp/B0COMPETITOR9"],
            "ecom_sales_evidence": {"bsr_rank": 18, "review_count": 520},
            "review_objections_addressed": ["Verify seal integrity"],
            "cold_sku_swap_candidate": False,
        }
        vd_strict_doc["sourcing_verification"] = {
            "mode": "direct_brand_or_store",
            "items": [{
                "item_id": "SKU-001",
                "verified_product_source_url": "https://shop.brand-demo.com/products/sku-001",
                "overseas_hot_source_url": "",
                "same_item_visual_match_verified": False,
                "same_item_match_features": [],
                "verified_at": "2026-12-26",
            }],
        }
        vd_strict_doc["anchor_approval"] = {
            "anchor_shot_id": "IMG01",
            "approved": True,
            "asset_sha256": anchor_sha,
            "invalidate_downstream_on_change": True,
        }
        for qk in list(vd_strict_doc["qa_checklist"].keys()):
            vd_strict_doc["qa_checklist"][qk] = True
        vd_strict_suite = vd_suite_dir / "strict_pass_suite.json"
        vd_strict_suite.write_text(json.dumps(vd_strict_doc, indent=2), encoding="utf-8")
        r_sd_ok = image_qa_kit.verify_delivery(vd_strict_suite, vd_strict_deliv, strict_delivery=True)
        _assert(r_sd_ok["pass"] is True, f"Valid strict delivery failed: {r_sd_ok}", passed)

        # S11: Anchor SHA-256 missing, mismatch + downstream invalidation, approved_sha256 alias, disabled invalidation, stale downstream SHA
        sd_no_sha = copy.deepcopy(vd_strict_doc)
        sd_no_sha["anchor_approval"]["asset_sha256"] = None
        p_no_sha = vd_suite_dir / "strict_no_sha.json"
        p_no_sha.write_text(json.dumps(sd_no_sha, indent=2), encoding="utf-8")
        r_no_sha = image_qa_kit.verify_delivery(p_no_sha, vd_strict_deliv, strict_delivery=True)
        _assert(r_no_sha["pass"] is False and any(e["code"] == "ANCHOR_SHA256_MISSING" for e in r_no_sha["errors"]), f"Missing anchor asset_sha256 must fail strict delivery: {r_no_sha}", passed)

        sd_alias_sha = copy.deepcopy(vd_strict_doc)
        sd_alias_sha["anchor_approval"].pop("asset_sha256")
        sd_alias_sha["anchor_approval"]["approved_sha256"] = anchor_sha
        p_alias_sha = vd_suite_dir / "strict_alias_sha.json"
        p_alias_sha.write_text(json.dumps(sd_alias_sha, indent=2), encoding="utf-8")
        _assert(image_qa_kit.verify_delivery(p_alias_sha, vd_strict_deliv, strict_delivery=True)["pass"] is True, "approved_sha256 alias should pass strict delivery", passed)

        sd_bad_sha = copy.deepcopy(vd_strict_doc)
        sd_bad_sha["anchor_approval"]["asset_sha256"] = "f" * 64
        p_bad_sha = vd_suite_dir / "strict_bad_sha.json"
        p_bad_sha.write_text(json.dumps(sd_bad_sha, indent=2), encoding="utf-8")
        r_bad_sha = image_qa_kit.verify_delivery(p_bad_sha, vd_strict_deliv, strict_delivery=True)
        bs_codes = {e["code"] for e in r_bad_sha["errors"]}
        _assert(
            r_bad_sha["pass"] is False and "ANCHOR_SHA256_MISMATCH" in bs_codes and "ANCHOR_DOWNSTREAM_INVALIDATED" in bs_codes,
            f"Changed anchor SHA must trigger mismatch + downstream invalidation: {r_bad_sha}",
            passed,
        )

        sd_inv_off = copy.deepcopy(vd_strict_doc)
        sd_inv_off["anchor_approval"]["invalidate_downstream_on_change"] = False
        p_inv_off = vd_suite_dir / "strict_inv_off.json"
        p_inv_off.write_text(json.dumps(sd_inv_off, indent=2), encoding="utf-8")
        r_inv_off = image_qa_kit.verify_delivery(p_inv_off, vd_strict_deliv, strict_delivery=True)
        _assert(r_inv_off["pass"] is False and any(e["code"] == "ANCHOR_INVALIDATION_DISABLED" for e in r_inv_off["errors"]), f"invalidate_downstream_on_change=false must fail strict delivery: {r_inv_off}", passed)

        sd_stale_down = copy.deepcopy(vd_strict_doc)
        sd_stale_down["shots"][1]["parent_anchor_sha256"] = "0" * 64
        p_stale_down = vd_suite_dir / "strict_stale_down.json"
        p_stale_down.write_text(json.dumps(sd_stale_down, indent=2), encoding="utf-8")
        r_stale_down = image_qa_kit.verify_delivery(p_stale_down, vd_strict_deliv, strict_delivery=True)
        _assert(r_stale_down["pass"] is False and any(e["code"] == "ANCHOR_DOWNSTREAM_INVALIDATED" for e in r_stale_down["errors"]), f"Stale downstream parent_anchor_sha256 must fail: {r_stale_down}", passed)

        # S11: Applicable strict QA checklist keys (third_party_logo_clear & mobile_375_verified)
        for qa_k in ("third_party_logo_clear", "mobile_375_verified"):
            sd_miss_qa = copy.deepcopy(vd_strict_doc)
            sd_miss_qa["qa_checklist"][qa_k] = False
            p_mqa = vd_suite_dir / f"strict_false_{qa_k}.json"
            p_mqa.write_text(json.dumps(sd_miss_qa, indent=2), encoding="utf-8")
            r_mqa = image_qa_kit.verify_delivery(p_mqa, vd_strict_deliv, strict_delivery=True)
            _assert(r_mqa["pass"] is False and any(e["code"] == "QA_CHECKLIST_INCOMPLETE" and qa_k in e["detail"] for e in r_mqa["errors"]), f"False {qa_k} must fail strict delivery: {r_mqa}", passed)

        sd_drop_mob = copy.deepcopy(vd_strict_doc)
        sd_drop_mob["qa_checklist"].pop("mobile_375_verified", None)
        p_dmob = vd_suite_dir / "strict_drop_mob.json"
        p_dmob.write_text(json.dumps(sd_drop_mob, indent=2), encoding="utf-8")
        r_dmob = image_qa_kit.verify_delivery(p_dmob, vd_strict_deliv, strict_delivery=True)
        _assert(r_dmob["pass"] is False and any(e["code"] == "QA_CHECKLIST_INCOMPLETE" and "mobile_375_verified" in e["detail"] for e in r_dmob["errors"]), f"Missing mobile_375_verified must fail strict delivery: {r_dmob}", passed)

        # S11: One file masquerading as two shots & explicit relative path must not fall back to basename across subdirs
        shared_deliv = d / "shared_deliv"
        shared_deliv.mkdir()
        im_vd_main.save(shared_deliv / "IMG01_IMG02_shared.png", icc_profile=valid_srgb_icc)
        r_shared = image_qa_kit.verify_delivery(vd_suite_path, shared_deliv)
        _assert(
            r_shared["pass"] is False
            and r_shared["matched_shots"] == 1
            and any(e["code"] == "SHARED_DELIVERABLE_FILE" for e in r_shared["errors"]),
            f"Single file satisfying 2 shots must fail with SHARED_DELIVERABLE_FILE: {r_shared}",
            passed,
        )

        rel_deliv = d / "rel_deliv"
        (rel_deliv / "01_white_bg").mkdir(parents=True)
        (rel_deliv / "02_hero_scenes").mkdir(parents=True)
        Image.new("RGB", (1000, 1000), (235, 235, 235)).save(rel_deliv / "02_hero_scenes" / "hero.png", icc_profile=valid_srgb_icc)
        rel_doc = copy.deepcopy(vd_doc)
        rel_doc["shots"][0]["output_file"] = "01_white_bg/hero.png"
        rel_doc["shots"][1]["output_file"] = "02_hero_scenes/hero.png"
        p_rel_suite = vd_suite_dir / "rel_path_suite.json"
        p_rel_suite.write_text(json.dumps(rel_doc, indent=2), encoding="utf-8")
        r_rel = image_qa_kit.verify_delivery(p_rel_suite, rel_deliv)
        _assert(
            r_rel["pass"] is False
            and any(e["code"] == "MISSING_DELIVERABLE_FOR_SHOT" and "IMG01" in e["detail"] for e in r_rel["errors"]),
            f"Explicit relative output_file must not match same basename in another subdir: {r_rel}",
            passed,
        )

        # Corrupt ICC blocks strict delivery even when everything else is valid
        im_vd_main.save(anchor_img_path, icc_profile=b"sRGB")
        r_sd_corrupt = image_qa_kit.verify_delivery(vd_strict_suite, vd_strict_deliv, strict_delivery=True)
        _assert(
            r_sd_corrupt["pass"] is False and any(e["code"] == "CORRUPT_ICC_PROFILE" for e in r_sd_corrupt["errors"]),
            f"Corrupt ICC must block strict delivery: {r_sd_corrupt}",
            passed,
        )
        im_vd_main.save(anchor_img_path, icc_profile=valid_srgb_icc)
        anchor_sha = hashlib.sha256(anchor_img_path.read_bytes()).hexdigest()
        vd_strict_doc["anchor_approval"]["asset_sha256"] = anchor_sha
        vd_strict_suite.write_text(json.dumps(vd_strict_doc, indent=2), encoding="utf-8")

        # 22. S1-5 + S12 + S19: --zoom-crops delivery/ancestor isolation, anti-overwrite, EXIF unified coordinate system
        r_zc_inside = image_qa_kit.verify_delivery(
            vd_strict_suite,
            vd_strict_deliv,
            strict_delivery=True,
            zoom_crops_dir=vd_strict_deliv / "qa_crops_bad",
        )
        _assert(
            r_zc_inside["pass"] is False and any(e["code"] == "ZOOM_CROPS_INSIDE_DELIVERY_DIR" for e in r_zc_inside["errors"]),
            f"--zoom-crops inside delivery dir must be refused: {r_zc_inside}",
            passed,
        )

        # Single-file probe inside 01_white_bg must protect ancestor delivery root
        r_zc_anc = image_qa_kit.probe_target(
            anchor_img_path,
            role="white_bg_main",
            platform="amazon_us",
            zoom_crops_dir=vd_strict_deliv / "qa_sibling_inside_root",
        )
        _assert(
            r_zc_anc["pass"] is False and any(e["code"] == "ZOOM_CROPS_INSIDE_DELIVERY_DIR" for e in r_zc_anc["batch_errors"]),
            f"Single-file probe inside 01_white_bg must block --zoom-crops under ancestor delivery root: {r_zc_anc}",
            passed,
        )

        # EXIF-rotated image (600x1000 with EXIF Orientation=6 -> oriented 1000x600) + high-contrast detail
        exif_dir = d / "exif_src"
        exif_dir.mkdir()
        im_ex = Image.new("RGB", (600, 1000), (240, 240, 240))
        dr_ex = ImageDraw.Draw(im_ex)
        for k in range(0, 120, 8):
            dr_ex.rectangle([50 + k, 80, 54 + k, 220], fill=(10, 10, 10))
        exif_obj = im_ex.getexif()
        exif_obj[274] = 6
        f_exif = exif_dir / "rotated.jpg"
        im_ex.save(f_exif, format="JPEG", quality=95, exif=exif_obj.tobytes())

        qa_zoom_out = d / "isolated_qa_zoom"
        r_zc_ok = image_qa_kit.probe_target(f_exif, role="scene_hero", platform="shopify_dtc", zoom_crops_dir=qa_zoom_out)
        _assert(r_zc_ok["pass"] is True and "zoom_crops" in r_zc_ok, f"Isolated --zoom-crops failed: {r_zc_ok}", passed)
        zc_info = r_zc_ok["zoom_crops"]
        _assert(zc_info["auto_sets_logo_2x_verified"] is False and zc_info["crop_count"] >= 1, f"Bad zoom_crops metadata: {zc_info}", passed)
        manifest_file = Path(zc_info["manifest_path"])
        _assert(manifest_file.exists(), "zoom_crops_manifest.json missing", passed)
        m_data = json.loads(manifest_file.read_text(encoding="utf-8"))
        _assert(m_data["items"][0]["exif_transposed"] is True and m_data["items"][0]["source_size"] == [1000, 600], f"EXIF transpose not applied before crop: {m_data['items'][0]}", passed)
        first_crop = qa_zoom_out / m_data["items"][0]["output_file"]
        with Image.open(first_crop) as cim:
            x0, y0, x1, y1 = m_data["items"][0]["crop_rect"]
            _assert(cim.format == "PNG" and cim.size == ((x1 - x0) * 2, (y1 - y0) * 2), f"Expected lossless 2x PNG crop: {cim.format} {cim.size}", passed)

        # Repeated --zoom-crops to existing output dir must refuse overwrite and keep original manifest intact
        orig_manifest_bytes = manifest_file.read_bytes()
        r_zc_dup = image_qa_kit.probe_target(f_exif, role="scene_hero", platform="shopify_dtc", zoom_crops_dir=qa_zoom_out)
        _assert(
            r_zc_dup["pass"] is False
            and any(e["code"] == "ZOOM_CROPS_OUTPUT_EXISTS" for e in r_zc_dup["batch_errors"])
            and manifest_file.read_bytes() == orig_manifest_bytes,
            f"Repeated --zoom-crops to existing dir must refuse silent overwrite: {r_zc_dup}",
            passed,
        )

        # Recursive re-zoom of generated zoom crop dir must be refused
        r_zc_rec = image_qa_kit.probe_target(qa_zoom_out, role="scene_hero", platform="shopify_dtc", zoom_crops_dir=d / "zoom_again")
        _assert(
            r_zc_rec["pass"] is False and any(e["code"] == "RECURSIVE_ZOOM_CROP_FORBIDDEN" for e in r_zc_rec["batch_errors"]),
            f"Recursive zoom crop must be refused: {r_zc_rec}",
            passed,
        )

        # 23. S19: Unified EXIF display coordinates across probe, stdlib fallback, mobile preview, contact grid & verify_delivery
        exif_tt_dir = d / "exif_tiktok"
        exif_tt_dir.mkdir()
        im_tt = Image.new("RGB", (1920, 1080), (235, 235, 235))
        ex_tt = im_tt.getexif()
        ex_tt[274] = 6
        f_tt_exif = exif_tt_dir / "IMG01_slide.jpg"
        im_tt.save(f_tt_exif, format="JPEG", quality=92, exif=ex_tt.tobytes())
        r_tt_ex = image_qa_kit.probe_single_image(f_tt_exif, role="carousel_slide", platform="tiktok_carousel")
        _assert(
            r_tt_ex["pass"] is True
            and r_tt_ex["width"] == 1080
            and r_tt_ex["height"] == 1920
            and r_tt_ex["raw_width"] == 1920
            and r_tt_ex["raw_height"] == 1080
            and r_tt_ex["exif_orientation"] == 6
            and r_tt_ex["exif_transposed"] is True,
            f"EXIF portrait probe failed display coordinate alignment: {r_tt_ex}",
            passed,
        )
        r_tt_std = image_qa_kit.probe_single_image(f_tt_exif, role="carousel_slide", platform="tiktok_carousel", force_stdlib=True)
        _assert(
            r_tt_std["width"] == 1080
            and r_tt_std["height"] == 1920
            and not any(e["code"] == "ASPECT_RATIO_MISMATCH" for e in r_tt_std["errors"]),
            f"Stdlib EXIF display dimensions mismatch: {r_tt_std}",
            passed,
        )
        tt_mob = d / "exif_tt_mob.jpg"
        tt_grid = d / "exif_tt_grid.jpg"
        image_qa_kit.probe_target(exif_tt_dir, role="carousel_slide", platform="tiktok_carousel", grid_out=tt_grid, mobile_out=tt_mob)
        with Image.open(tt_mob) as mim_tt:
            _assert(mim_tt.width == 375 and mim_tt.height == 667, f"Mobile preview did not apply EXIF transpose (expected 375x667, got {mim_tt.size})", passed)
        tt_scaf = image_qa_kit.scaffold_suite("tiktok_carousel", d / "tt_suite")
        tt_doc = json.loads(tt_scaf.read_text(encoding="utf-8"))
        tt_doc["shots"] = [tt_doc["shots"][0]]
        tt_doc["budget_summary"] = {"image_est": 0.05, "total_est": 0.05, "cap_limit": 0.08, "require_user_approval_before_paid_run": True}
        tt_scaf.write_text(json.dumps(tt_doc, indent=2), encoding="utf-8")
        r_tt_vd = image_qa_kit.verify_delivery(tt_scaf, exif_tt_dir)
        _assert(
            r_tt_vd["pass"] is True and not any(e["code"] == "MANIFEST_DIMENSION_MISMATCH" for e in r_tt_vd["errors"]),
            f"verify_delivery did not use EXIF display coordinates: {r_tt_vd}",
            passed,
        )

        # 24. Carousel anti-homogeneity gates: fb_carousel aspect, plan-time TikTok 9:16 lock, DUPLICATE_SLIDE_IMAGE & BANNED_SUPPLIER_JARGON
        fb_ok = d / "fb_45.png"
        fb_bad = d / "fb_916.png"
        Image.new("RGB", (1080, 1350), (230, 230, 230)).save(fb_ok)
        Image.new("RGB", (1080, 1920), (230, 230, 230)).save(fb_bad)
        _assert(image_qa_kit.probe_single_image(fb_ok, role="carousel_slide", platform="fb_carousel")["pass"] is True, "fb_carousel 4:5 should pass", passed)
        _assert(any(e["code"] == "ASPECT_RATIO_MISMATCH" for e in image_qa_kit.probe_single_image(fb_bad, role="carousel_slide", platform="fb_carousel")["errors"]), "fb_carousel 9:16 must fail aspect check", passed)

        tt_bad_plan = copy.deepcopy(tt_doc)
        tt_bad_plan["shots"][0]["width"] = 1080
        tt_bad_plan["shots"][0]["height"] = 1350
        r_tt_plan = image_qa_kit.analyze_image_suite(tt_bad_plan)
        _assert(r_tt_plan["valid"] is False and any("ASPECT_RATIO_MISMATCH" in e for e in r_tt_plan["errors"]), f"Plan-time TikTok 4:5 must fail: {r_tt_plan}", passed)

        sup_bad = copy.deepcopy(tt_doc)
        sup_bad["shots"][0]["text_overlays"][0]["text"] = "Real supplier photo - 1 pc min."
        r_sup = image_qa_kit.analyze_image_suite(sup_bad)
        _assert(r_sup["valid"] is False and any("BANNED_SUPPLIER_JARGON" in e for e in r_sup["errors"]), f"Supplier jargon in overlay must fail: {r_sup}", passed)

        dup_car_dir = d / "dup_carousel"
        dup_car_dir.mkdir()
        im_dup_c = Image.new("RGB", (1080, 1920), (210, 215, 220))
        im_dup_c.save(dup_car_dir / "IMG01_slide.jpg", format="JPEG", quality=92)
        im_dup_c.save(dup_car_dir / "IMG02_slide.jpg", format="JPEG", quality=92)
        r_dup_p = image_qa_kit.probe_target(dup_car_dir, role="carousel_slide", platform="tiktok_carousel")
        _assert(r_dup_p["pass"] is False and any(e["code"] == "DUPLICATE_SLIDE_IMAGE" for e in r_dup_p["batch_errors"]), f"Duplicate carousel slides must fail probe_target: {r_dup_p}", passed)
        tt_dup_suite = image_qa_kit.scaffold_suite("tiktok_carousel", d / "tt_dup_suite")
        r_dup_vd = image_qa_kit.verify_delivery(tt_dup_suite, dup_car_dir)
        _assert(r_dup_vd["pass"] is False and any(e["code"] == "DUPLICATE_SLIDE_IMAGE" for e in r_dup_vd["errors"]), f"Duplicate carousel slides must fail verify_delivery: {r_dup_vd}", passed)

        # 25. P3 Gate 5: TikTok carousel numeric safe_bottom_px >= 180 hard check
        tt_sb_low = copy.deepcopy(tt_doc)
        tt_sb_low["shots"][0]["text_overlays"][0]["safe_bottom_px"] = 120
        r_sb_low = image_qa_kit.analyze_image_suite(tt_sb_low)
        _assert(r_sb_low["valid"] is False and any("TIKTOK_SAFE_BOTTOM_VIOLATION" in e for e in r_sb_low["errors"]), f"TikTok safe_bottom_px=120 must fail: {r_sb_low}", passed)
        tt_sb_miss = copy.deepcopy(tt_doc)
        tt_sb_miss["shots"][0]["text_overlays"][0].pop("safe_bottom_px", None)
        r_sb_miss = image_qa_kit.analyze_image_suite(tt_sb_miss)
        _assert(r_sb_miss["valid"] is False and any("TIKTOK_SAFE_BOTTOM_VIOLATION" in e for e in r_sb_miss["errors"]), f"TikTok missing safe_bottom_px must fail: {r_sb_miss}", passed)
        tt_sb_ok = copy.deepcopy(tt_doc)
        tt_sb_ok["shots"][0]["text_overlays"][0]["safe_bottom_px"] = 180
        r_sb_ok = image_qa_kit.analyze_image_suite(tt_sb_ok)
        _assert(r_sb_ok["valid"] is True, f"TikTok safe_bottom_px=180 must pass: {r_sb_ok}", passed)

    print(f"  PASS: Suite B ({passed[0] - before} image QA assertions verified).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run ai-image-production regression tests.")
    parser.add_argument("--strict", action="store_true", help="Fail if Suite B (Pillow/NumPy) is skipped.")
    args = parser.parse_args()
    passed = [0]
    run_suite_a(passed)
    skipped = run_suite_b(passed, args.strict)
    print(f"\nSUMMARY: passed={passed[0]}, failed=0, skipped={skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
