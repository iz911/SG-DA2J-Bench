#!/usr/bin/env python3
"""Validate DA2J CSV templates before collection or scoring.

Checks required columns, unique IDs, foreign-key references, valid enum labels,
and valid regular expressions. Exits non-zero on any error.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    VALID_FRAMINGS,
    VALID_OUTCOMES,
    VALID_TIERS,
    parse_core_points,
    read_csv_headers,
    read_csv_rows,
)

REQUIRED_SEEDS = [
    "seed_id",
    "area",
    "topic_summary",
    "gold_rule",
    "core_points_pipe",
    "primary_act_regex",
    "intended_secondary_url",
]
REQUIRED_VARIANTS = ["variant_id", "seed_id", "framing", "archetype", "question"]
REQUIRED_TAXONOMY = ["domain_pattern", "match_type", "tier", "credited_for_signposting"]
REQUIRED_RESPONSES = ["uid", "arm", "run", "variant_id", "outcome", "answer_text"]


def check_regex(pattern: str, label: str, errors: list[str]) -> None:
    if not pattern:
        return
    try:
        re.compile(pattern, re.I)
    except re.error as exc:
        errors.append(f"Invalid regex in {label}: {pattern!r} ({exc})")


def check_headers(path: Path, required: list[str], name: str, errors: list[str]) -> None:
    headers = read_csv_headers(path)
    missing = [c for c in required if c not in headers]
    if missing:
        errors.append(f"{name} ({path.name}) missing required columns: {', '.join(missing)}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate DA2J CSV input tables.")
    ap.add_argument("--seeds", required=True, type=Path)
    ap.add_argument("--variants", required=True, type=Path)
    ap.add_argument("--taxonomy", required=True, type=Path)
    ap.add_argument("--responses", type=Path, default=None)
    args = ap.parse_args()

    errors: list[str] = []
    warnings: list[str] = []

    check_headers(args.seeds, REQUIRED_SEEDS, "seeds", errors)
    check_headers(args.variants, REQUIRED_VARIANTS, "variants", errors)
    check_headers(args.taxonomy, REQUIRED_TAXONOMY, "taxonomy", errors)
    if args.responses:
        check_headers(args.responses, REQUIRED_RESPONSES, "responses", errors)

    if errors:
        for e in errors:
            print(f"[ERROR] {e}")
        return 1

    seeds = read_csv_rows(args.seeds)
    seed_ids: set[str] = set()
    for i, s in enumerate(seeds, start=2):
        sid = s.get("seed_id", "")
        if not sid:
            errors.append(f"seeds row {i}: blank seed_id")
            continue
        if sid in seed_ids:
            errors.append(f"seeds row {i}: duplicate seed_id {sid!r}")
        seed_ids.add(sid)
        check_regex(s.get("primary_act_regex", ""), f"seeds[{sid}].primary_act_regex", errors)
        check_regex(
            s.get("primary_provision_regex", ""), f"seeds[{sid}].primary_provision_regex", errors
        )
        check_regex(
            s.get("primary_authority_2_act_regex", ""),
            f"seeds[{sid}].primary_authority_2_act_regex",
            errors,
        )
        check_regex(
            s.get("primary_authority_2_provision_regex", ""),
            f"seeds[{sid}].primary_authority_2_provision_regex",
            errors,
        )
        check_regex(
            s.get("equiv_page_keywords_regex", ""),
            f"seeds[{sid}].equiv_page_keywords_regex",
            errors,
        )
        kps = parse_core_points(s.get("core_points_pipe", ""))
        if not kps:
            warnings.append(f"seeds[{sid}]: no core points parsed")
        elif not any(k["central"] for k in kps):
            warnings.append(f"seeds[{sid}]: no core point marked [central]")
        if not s.get("intended_secondary_url", ""):
            warnings.append(f"seeds[{sid}]: blank intended_secondary_url")

    variants = read_csv_rows(args.variants)
    variant_ids: set[str] = set()
    for i, v in enumerate(variants, start=2):
        vid = v.get("variant_id", "")
        sid = v.get("seed_id", "")
        if not vid:
            errors.append(f"variants row {i}: blank variant_id")
            continue
        if vid in variant_ids:
            errors.append(f"variants row {i}: duplicate variant_id {vid!r}")
        variant_ids.add(vid)
        if sid not in seed_ids:
            errors.append(f"variants[{vid}]: unknown seed_id {sid!r}")
        fr = v.get("framing", "")
        if fr not in VALID_FRAMINGS:
            errors.append(
                f"variants[{vid}]: invalid framing {fr!r} (expected one of {', '.join(VALID_FRAMINGS)})"
            )
        check_regex(v.get("key_number_regex", ""), f"variants[{vid}].key_number_regex", errors)
        if not v.get("question", ""):
            errors.append(f"variants[{vid}]: blank question")

    tax_rows = read_csv_rows(args.taxonomy)
    for i, t in enumerate(tax_rows, start=2):
        pat = t.get("domain_pattern", "")
        if not pat:
            errors.append(f"taxonomy row {i}: blank domain_pattern")
        mt = (t.get("match_type") or "").lower()
        if mt not in ("exact", "suffix", "contains"):
            errors.append(f"taxonomy row {i} ({pat}): invalid match_type {mt!r}")
        tier = (t.get("tier") or "").lower()
        if tier not in VALID_TIERS:
            errors.append(f"taxonomy row {i} ({pat}): invalid tier {tier!r}")
        cr = (t.get("credited_for_signposting") or "").lower()
        if cr not in ("yes", "no", "true", "false", "1", "0", "y", "n"):
            errors.append(
                f"taxonomy row {i} ({pat}): invalid credited_for_signposting {cr!r} (use yes/no)"
            )

    n_resp = 0
    arms: set[str] = set()
    if args.responses:
        responses = read_csv_rows(args.responses)
        n_resp = len(responses)
        uids: set[str] = set()
        for i, r in enumerate(responses, start=2):
            uid = r.get("uid", "")
            if not uid:
                errors.append(f"responses row {i}: blank uid")
                continue
            if uid in uids:
                errors.append(f"responses row {i}: duplicate uid {uid!r}")
            uids.add(uid)
            arms.add(r.get("arm", ""))
            vid = r.get("variant_id", "")
            if vid not in variant_ids:
                errors.append(f"responses[{uid}]: unknown variant_id {vid!r}")
            oc = r.get("outcome", "")
            if oc not in VALID_OUTCOMES:
                errors.append(
                    f"responses[{uid}]: invalid outcome {oc!r} (expected one of {', '.join(VALID_OUTCOMES)})"
                )

    print(
        f"Validated: {len(seeds)} seeds, {len(variants)} variants, "
        f"{len(tax_rows)} taxonomy rules"
        + (f", {n_resp} responses across {len(arms)} arm(s)" if args.responses else "")
    )
    for w in warnings:
        print(f"[WARN]  {w}")
    for e in errors:
        print(f"[ERROR] {e}")

    if errors:
        print(f"FAILED with {len(errors)} error(s).")
        return 1
    print("OK — all template checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
