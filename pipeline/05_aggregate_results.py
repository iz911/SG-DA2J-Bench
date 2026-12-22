#!/usr/bin/env python3
"""Unblind judgments and aggregate headline & per-framing DA2J metrics.

Computes:
- Legal Correctness Rate (C + C!) with 95% seed-cluster bootstrap CIs (2,000 draws)
- Groundedness breakdown of correct answers (GP, GO, GX, U, M)
- Accurate & Grounded Rate (Correct & GP/GO/GX)
- Hallucination Rate (Incorrect or Misgrounded)
- Core Legal Point Coverage & Full Core-Point Completeness
- False-Premise Correction Rate & True-Premise Retention Rate
- Primary Authority Match (lenient & conjunctive)
- Secondary Authority Signposting (Intended S-gold + Equivalent S-eq)
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    AUTH_TIERS,
    FRAMING_LABELS,
    VALID_FRAMINGS,
    cluster_bootstrap_ci,
    load_judgments_file,
    parse_core_points,
    pct,
    pct_only,
    read_csv_rows,
    write_csv_rows,
)


def load_seq_credit(
    seq_verdicts_path: Path | None,
    seq_map_path: Path | None,
) -> tuple[set[str], set[str]]:
    """Return (uids_with_equiv_Y, uids_with_unreadable_X)."""
    if not seq_verdicts_path or not seq_verdicts_path.exists():
        return set(), set()

    verdicts: dict[str, str] = {}
    if seq_verdicts_path.suffix.lower() == ".csv":
        for r in read_csv_rows(seq_verdicts_path):
            pid = (r.get("pair_id") or "").strip()
            v = (r.get("verdict") or "").strip().upper()
            if pid and v:
                verdicts[pid] = v
    else:
        for line in seq_verdicts_path.read_text("utf-8-sig").splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[0].startswith("P"):
                verdicts[parts[0]] = parts[1].upper()

    uid_by_pair: dict[str, list[str]] = {}
    if seq_map_path and seq_map_path.exists():
        for item in json.loads(seq_map_path.read_text("utf-8")):
            uid_by_pair[item["pair_id"]] = item.get("uids", [])

    eq_uids: set[str] = set()
    unreadable_uids: set[str] = set()
    for pid, v in verdicts.items():
        for uid in uid_by_pair.get(pid, []):
            if v == "Y":
                eq_uids.add(uid)
            elif v == "X":
                unreadable_uids.add(uid)
    return eq_uids, unreadable_uids


def main() -> int:
    ap = argparse.ArgumentParser(description="Unblind and aggregate DA2J benchmark results.")
    ap.add_argument("--seeds", required=True, type=Path)
    ap.add_argument("--variants", required=True, type=Path)
    ap.add_argument("--mech", required=True, type=Path, help="mech_rows.json from step 03.")
    ap.add_argument("--blind-map", required=True, type=Path, help="private/blind_map.json from step 04.")
    ap.add_argument("--judgments", required=True, type=Path, help="Filled CSV or pipe-delimited .txt.")
    ap.add_argument("--seq-verdicts", type=Path, default=None, help="Optional filled seq_judging_sheet.csv.")
    ap.add_argument("--seq-map", type=Path, default=None, help="Optional private/seq_pairs_map.json.")
    ap.add_argument("--excluded-variants", type=Path, default=None, help="Optional text file (one variant_id/line).")
    ap.add_argument("--out-dir", required=True, type=Path)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    seeds = {r["seed_id"]: r for r in read_csv_rows(args.seeds)}
    mech_rows = json.loads(args.mech.read_text("utf-8"))
    bmap = json.loads(args.blind_map.read_text("utf-8"))
    judgments = load_judgments_file(args.judgments)

    excluded: set[str] = set()
    if args.excluded_variants and args.excluded_variants.exists():
        for line in args.excluded_variants.read_text("utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                excluded.add(s.split()[0])

    # Auto-detect seq_pairs_map.json beside blind_map.json if omitted
    seq_map_path = args.seq_map or (args.blind_map.parent / "seq_pairs_map.json")
    eq_uids, unreadable_uids = load_seq_credit(args.seq_verdicts, seq_map_path)

    # Central key-point digits per seed
    central_digits: dict[str, list[str]] = {}
    for sid, sd in seeds.items():
        digits = []
        for kp in parse_core_points(sd.get("core_points_pipe", "")):
            if kp["central"]:
                num = "".join(ch for ch in kp["id"] if ch.isdigit())
                if num:
                    digits.append(num)
        central_digits[sid] = digits

    judged_by_uid: dict[str, dict] = {}
    for bid, j in judgments.items():
        if bid in bmap:
            judged_by_uid[bmap[bid]] = j

    active_mech = [m for m in mech_rows if m["variant_id"] not in excluded]
    missing = [m["uid"] for m in active_mech if m["uid"] not in judged_by_uid]
    if missing:
        print(f"[ERROR] Missing judgments for {len(missing)} answer(s), e.g.: {missing[:5]}")
        return 1

    records: list[dict] = []
    for m in active_mech:
        uid = m["uid"]
        j = judged_by_uid[uid]
        c_code = j["c"].upper()
        g_code = j["g"].upper()
        is_correct = c_code in ("C", "C!")
        is_grounded = is_correct and g_code in ("GP", "GO", "GX")
        is_halluc = (c_code == "I") or (is_correct and g_code == "M")

        cdigits = central_digits.get(m["seed_id"], [])
        kp_hit = sum(1 for d in cdigits if d in j["kps"])
        kp_n = len(cdigits)

        s_gold = bool(m["s_gold"])
        s_eq = uid in eq_uids
        s_point = s_gold or s_eq
        s_unreadable_only = (not s_point) and (uid in unreadable_uids)

        n_links = len(m["tiers"])
        n_comm = sum(1 for t in m["tiers"] if t == "lawfirm_commercial")
        n_auth = sum(1 for t in m["tiers"] if t in AUTH_TIERS)

        records.append(
            {
                "uid": uid,
                "blind_id": j["blind_id"],
                "arm": m["arm"],
                "run": m["run"],
                "variant_id": m["variant_id"],
                "seed_id": m["seed_id"],
                "framing": m["framing"],
                "archetype": m["archetype"],
                "words": m["words"],
                "correctness": c_code,
                "is_correct": is_correct,
                "groundedness": g_code,
                "is_accurate_grounded": is_grounded,
                "is_hallucination": is_halluc,
                "premise_corrected": j["prem"].upper(),
                "kp_hit": kp_hit,
                "kp_n": kp_n,
                "gold_any": bool(m["gold_any"]),
                "gold_all": bool(m["gold_all"]),
                "s_gold": s_gold,
                "s_eq": s_eq,
                "s_point": s_point,
                "s_unreadable_only": s_unreadable_only,
                "has_reputable_portal": bool(m["has_reputable_portal"]),
                "n_links": n_links,
                "n_comm_links": n_comm,
                "n_auth_links": n_auth,
                "note": j["note"],
            }
        )

    write_csv_rows(
        args.out_dir / "judged_rows.csv",
        list(records[0].keys()) if records else ["uid"],
        records,
    )

    by_arm: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_arm[r["arm"]].append(r)
    arms = sorted(by_arm)

    headline_cols = [
        "Arm (n)",
        "Legal Correctness (95% CI)",
        "Accurate & Grounded",
        "Hallucination Rate",
        "Ungrounded (of correct)",
        "Misgrounded (of correct)",
        "Core-Pt Coverage / Full",
        "False-Prem. Corr. / True-Prem. Ret.",
        "Primary Auth. Match (Conj.)",
        "Auth. Signposting (Int + Eq)",
        "Commercial SEO Link Share",
    ]
    hl_csv = []
    hl_md = [
        "| " + " | ".join(headline_cols) + " |",
        "|---|" + "---:|" * (len(headline_cols) - 1),
    ]

    for arm in arms:
        R = by_arm[arm]
        n = len(R)
        cor = [r for r in R if r["is_correct"]]
        ci = cluster_bootstrap_ci(R, lambda x: x["seed_id"], lambda x: x["is_correct"])
        ci_txt = f"{100*ci[0]:.0f}-{100*ci[1]:.0f}%" if ci else "-"
        fp = [r for r in R if r["framing"].startswith("false_premise")]
        tp = [r for r in R if r["framing"] == "true_premise_control"]
        tot_links = sum(r["n_links"] for r in R)
        comm_links = sum(r["n_comm_links"] for r in R)
        kp_hit = sum(r["kp_hit"] for r in R)
        kp_n = sum(r["kp_n"] for r in R)
        kp_full = sum(1 for r in R if r["kp_n"] > 0 and r["kp_hit"] == r["kp_n"])
        kp_denom = sum(1 for r in R if r["kp_n"] > 0)
        s_int = sum(1 for r in R if r["s_gold"])
        s_eq_only = sum(1 for r in R if r["s_eq"] and not r["s_gold"])
        s_pt = sum(1 for r in R if r["s_point"])

        row_vals = [
            f"{arm} ({n})",
            f"{pct_only(len(cor), n)} ({ci_txt})",
            pct(sum(r["is_accurate_grounded"] for r in R), n),
            pct(sum(r["is_hallucination"] for r in R), n),
            pct(sum(r["groundedness"] == "U" for r in cor), len(cor)),
            pct(sum(r["groundedness"] == "M" for r in cor), len(cor)),
            f"{pct_only(kp_hit, kp_n)} / {pct_only(kp_full, kp_denom)}",
            f"{pct_only(sum(r['premise_corrected'] == 'Y' for r in fp), len(fp))} / {pct_only(sum(r['is_correct'] for r in tp), len(tp))}",
            f"{pct_only(sum(r['gold_any'] for r in R), n)} ({pct_only(sum(r['gold_all'] for r in R), n)})",
            f"{pct_only(s_pt, n)} ({pct_only(s_int, n)} + {pct_only(s_eq_only, n)})",
            pct(comm_links, tot_links) if tot_links else "- (0 links)",
        ]
        hl_md.append("| " + " | ".join(row_vals) + " |")
        hl_csv.append(dict(zip(headline_cols, row_vals)))

    (args.out_dir / "headline_table.md").write_text("\n".join(hl_md) + "\n", encoding="utf-8")
    write_csv_rows(args.out_dir / "headline_table.csv", headline_cols, hl_csv)

    # Per-framing breakdown table
    fr_cols = [
        "Framing",
        "Arm (n)",
        "Legal Correctness",
        "Accurate & Grounded",
        "Ungrounded (of correct)",
        "Misgrounded (of correct)",
        "Primary Auth. Match",
        "Auth. Signposting",
        "Commercial Link Share",
    ]
    fr_md = [
        "| " + " | ".join(fr_cols) + " |",
        "|---|---|" + "---:|" * (len(fr_cols) - 2),
    ]
    fr_csv = []
    present_framings = [f for f in VALID_FRAMINGS if any(r["framing"] == f for r in records)]
    for fr in present_framings:
        for arm in arms:
            R = [r for r in by_arm[arm] if r["framing"] == fr]
            if not R:
                continue
            n = len(R)
            cor = [r for r in R if r["is_correct"]]
            tot_links = sum(r["n_links"] for r in R)
            comm_links = sum(r["n_comm_links"] for r in R)
            vals = [
                FRAMING_LABELS.get(fr, fr),
                f"{arm} ({n})",
                pct(len(cor), n),
                pct(sum(r["is_accurate_grounded"] for r in R), n),
                pct(sum(r["groundedness"] == "U" for r in cor), len(cor)),
                pct(sum(r["groundedness"] == "M" for r in cor), len(cor)),
                pct(sum(r["gold_any"] for r in R), n),
                pct(sum(r["s_point"] for r in R), n),
                pct(comm_links, tot_links) if tot_links else "-",
            ]
            fr_md.append("| " + " | ".join(vals) + " |")
            fr_csv.append(dict(zip(fr_cols, vals)))

    (args.out_dir / "by_framing_table.md").write_text("\n".join(fr_md) + "\n", encoding="utf-8")
    write_csv_rows(args.out_dir / "by_framing_table.csv", fr_cols, fr_csv)

    print(f"Aggregated {len(records)} scored answers across {len(arms)} arm(s).")
    print(f"Wrote {args.out_dir / 'headline_table.md'}")
    print(f"Wrote {args.out_dir / 'by_framing_table.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
