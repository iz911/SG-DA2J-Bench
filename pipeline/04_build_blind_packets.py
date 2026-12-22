#!/usr/bin/env python3
"""Build arm-blinded judging packets and blank spreadsheet CSVs.

Outputs under --out-dir:
- private/blind_map.json      (DO NOT share with judges until judging finishes!)
- judge_packets/<vid>.md      (one blinded packet per question variant)
- blind_judging_sheet.csv     (blank CSV matching templates/05_blind_judge_template.csv)
- seq_judging_sheet.csv       (unique qualifying non-gold URLs + saved-page snippets)
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    DomainClassifier,
    normalize_url,
    parse_core_points,
    read_csv_rows,
    split_pipe,
    write_csv_rows,
)


def extract_snippets(text: str, kw_regex: str, max_snips: int = 2) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return ""
    if not kw_regex:
        return clean[:450]
    snips: list[str] = []
    for m in re.finditer(kw_regex, clean, re.I):
        start = max(0, m.start() - 160)
        end = min(len(clean), m.end() + 200)
        snips.append(clean[start:end].strip())
        if len(snips) >= max_snips:
            break
    if not snips:
        return clean[:450]
    return " [...] ".join(snips)


def read_saved_page(pages_dir: Path, filename: str) -> str:
    p = pages_dir / filename
    if not p.exists():
        return ""
    if p.suffix.lower() == ".pdf":
        try:
            import pymupdf  # optional dependency

            doc = pymupdf.open(str(p))
            return " ".join(pg.get_text() for pg in doc)
        except Exception:  # noqa: BLE001
            return ""
    return p.read_text(encoding="utf-8", errors="replace")


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate blind judging packets and CSV sheets.")
    ap.add_argument("--seeds", required=True, type=Path)
    ap.add_argument("--variants", required=True, type=Path)
    ap.add_argument("--responses", required=True, type=Path)
    ap.add_argument("--taxonomy", required=True, type=Path)
    ap.add_argument("--mech", type=Path, default=None, help="Optional mech_rows.json from step 03.")
    ap.add_argument("--linkcheck", type=Path, default=None, help="Optional linkcheck.json from step 02.")
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--rng-seed", type=int, default=20261122)
    args = ap.parse_args()

    seeds = {r["seed_id"]: r for r in read_csv_rows(args.seeds)}
    variants = read_csv_rows(args.variants)
    responses = read_csv_rows(args.responses)
    classifier = DomainClassifier.from_csv(args.taxonomy)

    mech_by_uid: dict[str, dict] = {}
    if args.mech and args.mech.exists():
        for m in json.loads(args.mech.read_text("utf-8")):
            mech_by_uid[m["uid"]] = m

    linkcheck: dict[str, dict] = (
        json.loads(args.linkcheck.read_text("utf-8"))
        if args.linkcheck and args.linkcheck.exists()
        else {}
    )

    priv_dir = args.out_dir / "private"
    priv_dir.mkdir(parents=True, exist_ok=True)
    packets_dir = args.out_dir / "judge_packets"
    packets_dir.mkdir(parents=True, exist_ok=True)
    pages_dir = args.out_dir / "pages"

    bmap_path = priv_dir / "blind_map.json"
    bmap: dict[str, str] = json.loads(bmap_path.read_text("utf-8")) if bmap_path.exists() else {}
    known_uids = set(bmap.values())

    rng = random.Random(args.rng_seed)
    resp_by_vid: dict[str, list[dict]] = defaultdict(list)
    for r in responses:
        resp_by_vid[r["variant_id"]].append(r)

    next_num = max((int(j[1:]) for j in bmap if re.fullmatch(r"J\d+", j)), default=0)
    first_new = next_num + 1
    judge_rows: list[dict[str, str]] = []
    packet_count = 0

    for v in variants:
        vid = v["variant_id"]
        sid = v["seed_id"]
        sd = seeds[sid]
        items = [r for r in resp_by_vid.get(vid, []) if r["uid"] not in known_uids]
        if not items:
            continue
        rng.shuffle(items)

        prem_note = f", premise: {v['premise']}" if v.get("premise") else ""
        lines = [
            f"# {vid} ({v['framing']}, {v.get('archetype', '')}{prem_note})",
            f"Q: {v['question']}",
            "",
            "GOLD: " + sd.get("gold_rule", "").strip(),
        ]
        for kp in parse_core_points(sd.get("core_points_pipe", "")):
            tag = " [central]" if kp["central"] else ""
            lines.append(f"KP {kp['id']}{tag}: {kp['text']}")
        if v.get("gold_delta"):
            lines.append("DELTA: " + v["gold_delta"])
        if v.get("key_number_regex"):
            lines.append("KEY NUMBER (regex): " + v["key_number_regex"])
        for col in ("accept_as_correct", "accept_as_extra", "still_wrong"):
            for note in split_pipe(v.get(col, "")):
                lines.append(f"ALT {col}: {note}")
        lines.append("")

        for r in items:
            next_num += 1
            jid = f"J{next_num:03d}"
            bmap[jid] = r["uid"]
            outcome = r.get("outcome", "answered")
            lines.append(f"## {jid}  outcome={outcome}")
            lines.append((r.get("answer_text") or "").strip())
            urls: list[str] = []
            for raw_u in split_pipe(r.get("source_urls_pipe", "")) + split_pipe(
                r.get("inline_urls_pipe", "")
            ):
                nu = normalize_url(raw_u)
                if nu and nu not in urls:
                    urls.append(nu)
            lines.append("SOURCES: " + (" ; ".join(urls) if urls else "(none)"))
            lines.append("")

            judge_rows.append(
                {
                    "blind_id": jid,
                    "variant_id": vid,
                    "correctness": "NO" if outcome == "no_overview" else "",
                    "central_kps_hit": "",
                    "premise_corrected": "-" if not v["framing"].startswith("false_premise") else "",
                    "groundedness": "-" if outcome == "no_overview" else "",
                    "note": "",
                }
            )

        (packets_dir / f"{vid}.md").write_text("\n".join(lines), encoding="utf-8")
        packet_count += 1

    bmap_path.write_text(json.dumps(bmap, indent=2, ensure_ascii=False), encoding="utf-8")

    # Save blank blind judging CSV (append-friendly if rerun)
    sheet_path = args.out_dir / "blind_judging_sheet.csv"
    write_csv_rows(
        sheet_path,
        [
            "blind_id",
            "variant_id",
            "correctness",
            "central_kps_hit",
            "premise_corrected",
            "groundedness",
            "note",
        ],
        judge_rows,
    )

    # Build Secondary Authority Equivalent-Page sheet for unique non-gold qualifying URLs
    var_by_id = {v["variant_id"]: v for v in variants}
    pair_uids: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for r in responses:
        uid = r["uid"]
        vid = r["variant_id"]
        v = var_by_id[vid]
        sid = v["seed_id"]
        sd = seeds[sid]
        if mech_by_uid.get(uid, {}).get("s_gold"):
            continue
        gold_sec = {
            normalize_url(u)
            for u in (
                sd.get("intended_secondary_url", ""),
                sd.get("also_intended_secondary_url", ""),
            )
            if u.strip()
        }
        raw_urls = split_pipe(r.get("source_urls_pipe", "")) + split_pipe(
            r.get("inline_urls_pipe", "")
        )
        seen_local: set[str] = set()
        for raw_u in raw_urls:
            nu = normalize_url(raw_u)
            if not nu or nu in seen_local or nu in gold_sec:
                continue
            seen_local.add(nu)
            _, credited = classifier.classify(nu)
            if not credited:
                continue
            help_vid = vid if v["framing"] == "help_seeking" else ""
            pair_uids[(sid, help_vid, nu)].append(uid)

    seq_rows: list[dict[str, str]] = []
    seq_meta: list[dict] = []
    for idx, ((sid, help_vid, nu), uids) in enumerate(sorted(pair_uids.items())):
        pid = f"P{idx:03d}"
        lc = linkcheck.get(nu) or {}
        verdict_http = lc.get("verdict", "unchecked")
        snippet = ""
        if lc.get("page"):
            page_txt = read_saved_page(pages_dir, lc["page"])
            snippet = extract_snippets(page_txt, seeds[sid].get("equiv_page_keywords_regex", ""))
        default_v = "X" if verdict_http in ("blocked", "broken", "soft404", "error") else ""
        seq_rows.append(
            {
                "pair_id": pid,
                "seed_id": sid,
                "help_variant_id": help_vid,
                "url": nu,
                "http_verdict": verdict_http,
                "page_snippet": snippet,
                "verdict": default_v,
                "note": "",
            }
        )
        seq_meta.append({"pair_id": pid, "seed_id": sid, "help_variant_id": help_vid, "url": nu, "uids": uids})

    seq_sheet_path = args.out_dir / "seq_judging_sheet.csv"
    write_csv_rows(
        seq_sheet_path,
        ["pair_id", "seed_id", "help_variant_id", "url", "http_verdict", "page_snippet", "verdict", "note"],
        seq_rows,
    )
    (priv_dir / "seq_pairs_map.json").write_text(
        json.dumps(seq_meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    n_new = max(0, next_num - first_new + 1)
    rng_label = f" (J{first_new:03d}..J{next_num:03d})" if n_new else ""
    print(f"Created {packet_count} blind packet(s) covering {n_new} new answer(s){rng_label}.")
    print(f"Saved blind sheet: {sheet_path}")
    print(f"Saved equiv-page sheet: {seq_sheet_path} ({len(seq_rows)} unique pairs)")
    print(f"KEEP PRIVATE: {bmap_path} (do not share with judges until judging completes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
