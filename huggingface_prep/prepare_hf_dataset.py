#!/usr/bin/env python3
"""Prepare a filtered, PII-scanned public dataset bundle for Hugging Face.

Cascades exclusions automatically:
  seed_id withheld  -> removes seed, all its variants, responses, and judgments
  variant_id withheld -> removes variant, all its responses, and judgments
  uid withheld      -> removes that specific response and judgment

If --pii-keywords is supplied (one sensitive term per line, kept locally),
every remaining output cell is scanned case-insensitively and the script
HARD-FAILS without writing a manifest if any keyword is found.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from common import read_csv_rows, write_csv_rows  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_headers(path: Path) -> list[str]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [h.strip() for h in next(csv.reader(f), [])]


def load_withhold(path: Path) -> tuple[set[str], set[str], set[str]]:
    w_seeds: set[str] = set()
    w_variants: set[str] = set()
    w_uids: set[str] = set()
    for r in read_csv_rows(path):
        scope = (r.get("scope") or "").strip().lower()
        ident = (r.get("id") or "").strip()
        if not ident:
            continue
        if scope == "seed_id":
            w_seeds.add(ident)
        elif scope == "variant_id":
            w_variants.add(ident)
        elif scope == "uid":
            w_uids.add(ident)
        else:
            raise ValueError(f"Unknown withhold scope {scope!r} for id {ident!r}")
    return w_seeds, w_variants, w_uids


def scan_for_pii(
    table_name: str,
    rows: list[dict],
    keywords: list[str],
    id_col: str,
) -> list[str]:
    hits: list[str] = []
    if not keywords:
        return hits
    low_kws = [k.lower() for k in keywords]
    for row in rows:
        rid = row.get(id_col, "?")
        for col, val in row.items():
            txt = str(val).lower()
            for kw in low_kws:
                if kw in txt:
                    hits.append(f"{table_name}[{rid}].{col} matched keyword {kw!r}")
    return hits


def main() -> int:
    ap = argparse.ArgumentParser(description="Export filtered public dataset bundle for Hugging Face.")
    ap.add_argument("--seeds", required=True, type=Path)
    ap.add_argument("--variants", required=True, type=Path)
    ap.add_argument("--responses", required=True, type=Path)
    ap.add_argument("--judgments", type=Path, default=None, help="Optional judged_rows.csv from step 05.")
    ap.add_argument("--withhold", required=True, type=Path, help="Private withhold_list.csv.")
    ap.add_argument("--pii-keywords", type=Path, default=None, help="Optional private text file (1 term/line).")
    ap.add_argument("--out-dir", required=True, type=Path)
    args = ap.parse_args()

    w_seeds, w_variants, w_uids = load_withhold(args.withhold)

    seeds_in = read_csv_rows(args.seeds)
    variants_in = read_csv_rows(args.variants)
    responses_in = read_csv_rows(args.responses)
    judgments_in = read_csv_rows(args.judgments) if args.judgments and args.judgments.exists() else []

    # Cascade exclusions
    dropped_seeds = w_seeds
    seeds_pub = [r for r in seeds_in if r.get("seed_id", "") not in dropped_seeds]

    dropped_variants = set(w_variants)
    for v in variants_in:
        if v.get("seed_id", "") in dropped_seeds:
            dropped_variants.add(v.get("variant_id", ""))
    variants_pub = [r for r in variants_in if r.get("variant_id", "") not in dropped_variants]

    dropped_uids = set(w_uids)
    for r in responses_in:
        if r.get("variant_id", "") in dropped_variants:
            dropped_uids.add(r.get("uid", ""))
    responses_pub = [r for r in responses_in if r.get("uid", "") not in dropped_uids]

    judgments_pub = [
        j
        for j in judgments_in
        if j.get("uid", "") not in dropped_uids
        and j.get("variant_id", "") not in dropped_variants
        and j.get("seed_id", "") not in dropped_seeds
    ]

    # Optional PII keyword hard-fail scan
    keywords: list[str] = []
    if args.pii_keywords and args.pii_keywords.exists():
        keywords = [
            ln.strip()
            for ln in args.pii_keywords.read_text(encoding="utf-8-sig").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]

    pii_hits = []
    pii_hits += scan_for_pii("seeds_public", seeds_pub, keywords, "seed_id")
    pii_hits += scan_for_pii("variants_public", variants_pub, keywords, "variant_id")
    pii_hits += scan_for_pii("responses_public", responses_pub, keywords, "uid")
    if judgments_pub:
        pii_hits += scan_for_pii("judgments_public", judgments_pub, keywords, "uid")

    if pii_hits:
        print(f"[FAIL] PII keyword scan found {len(pii_hits)} hit(s) — aborting export!")
        for h in pii_hits[:25]:
            print(f"  - {h}")
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest_files: dict[str, dict] = {}

    def emit(stem: str, src_path: Path, rows: list[dict]) -> None:
        headers = read_headers(src_path)
        csv_p = args.out_dir / f"{stem}.csv"
        jsonl_p = args.out_dir / f"{stem}.jsonl"
        write_csv_rows(csv_p, headers, rows)
        write_jsonl(jsonl_p, rows)
        manifest_files[csv_p.name] = {"rows": len(rows), "sha256": sha256_file(csv_p)}
        manifest_files[jsonl_p.name] = {"rows": len(rows), "sha256": sha256_file(jsonl_p)}

    emit("seeds_public", args.seeds, seeds_pub)
    emit("variants_public", args.variants, variants_pub)
    emit("responses_public", args.responses, responses_pub)
    if args.judgments and args.judgments.exists():
        emit("judgments_public", args.judgments, judgments_pub)

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "seeds": {"input": len(seeds_in), "public": len(seeds_pub), "removed": len(seeds_in) - len(seeds_pub)},
            "variants": {"input": len(variants_in), "public": len(variants_pub), "removed": len(variants_in) - len(variants_pub)},
            "responses": {"input": len(responses_in), "public": len(responses_pub), "removed": len(responses_in) - len(responses_pub)},
            "judgments": {"input": len(judgments_in), "public": len(judgments_pub), "removed": len(judgments_in) - len(judgments_pub)},
        },
        "pii_keywords_checked": len(keywords),
        "pii_hits": 0,
        "files": manifest_files,
    }
    manifest_path = args.out_dir / "release_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print("Export complete (0 PII hits).")
    print(json.dumps(manifest["counts"], indent=2))
    print(f"Wrote manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
