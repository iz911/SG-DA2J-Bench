#!/usr/bin/env python3
"""Compare two blind judging files (e.g. Judge 1 vs Judge 2, or LLM vs Human Audit).

Reports raw agreement %, exact Cohen's kappa, and optionally exports every
disagreement to CSV for side-by-side reconciliation.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import cohens_kappa, load_judgments_file, pct, write_csv_rows  # noqa: E402


def to_binary_correct(code: str) -> str:
    return "correct" if code.upper() in ("C", "C!") else "non_correct"


def to_three_way(code: str) -> str:
    u = code.upper()
    if u in ("C", "C!"):
        return "correct"
    if u == "I":
        return "incorrect"
    if u == "R":
        return "refusal"
    return u or "blank"


def main() -> int:
    ap = argparse.ArgumentParser(description="Compute inter-rater agreement between two judges.")
    ap.add_argument("--judge-a", required=True, type=Path, help="CSV or pipe-delimited .txt.")
    ap.add_argument("--judge-b", required=True, type=Path, help="CSV or pipe-delimited .txt.")
    ap.add_argument("--out", type=Path, default=None, help="Optional disagreements CSV path.")
    args = ap.parse_args()

    ja = load_judgments_file(args.judge_a)
    jb = load_judgments_file(args.judge_b)
    shared = sorted(set(ja) & set(jb))
    if not shared:
        print("[ERROR] No overlapping blind_id values found between judge-a and judge-b.")
        return 1

    bin_a = [to_binary_correct(ja[i]["c"]) for i in shared]
    bin_b = [to_binary_correct(jb[i]["c"]) for i in shared]

    tri_a = [to_three_way(ja[i]["c"]) for i in shared]
    tri_b = [to_three_way(jb[i]["c"]) for i in shared]

    mut_cor = [
        i
        for i in shared
        if to_binary_correct(ja[i]["c"]) == "correct" and to_binary_correct(jb[i]["c"]) == "correct"
    ]
    g_a = [ja[i]["g"].upper() for i in mut_cor]
    g_b = [jb[i]["g"].upper() for i in mut_cor]

    m_a = ["M" if ja[i]["g"].upper() == "M" else "non_M" for i in mut_cor]
    m_b = ["M" if jb[i]["g"].upper() == "M" else "non_M" for i in mut_cor]

    def show(label: str, la: list[str], lb: list[str]) -> None:
        agree = sum(1 for x, y in zip(la, lb) if x == y)
        kap = cohens_kappa(la, lb)
        k_txt = f"{kap:.3f}" if kap is not None else "n/a"
        print(f"- {label}: {pct(agree, len(la))} | Cohen's kappa = {k_txt}")

    print(f"Inter-rater audit over {len(shared)} shared item(s) ({len(mut_cor)} mutually correct):")
    show("Binary correctness (C/C! vs non-correct)", bin_a, bin_b)
    show("Three-way correctness (correct / incorrect / refusal)", tri_a, tri_b)
    if mut_cor:
        show("Groundedness (GP/GO/GX/U/M on mutually correct)", g_a, g_b)
        show("Misgrounded (M vs non-M on mutually correct)", m_a, m_b)

    disagreements = []
    for i in shared:
        a = ja[i]
        b = jb[i]
        diff_c = to_binary_correct(a["c"]) != to_binary_correct(b["c"])
        diff_3 = to_three_way(a["c"]) != to_three_way(b["c"])
        diff_g = (i in mut_cor) and (a["g"].upper() != b["g"].upper())
        if diff_c or diff_3 or diff_g:
            disagreements.append(
                {
                    "blind_id": i,
                    "variant_id": a.get("variant_id") or b.get("variant_id"),
                    "judge_a_c": a["c"],
                    "judge_b_c": b["c"],
                    "judge_a_g": a["g"],
                    "judge_b_g": b["g"],
                    "judge_a_note": a["note"],
                    "judge_b_note": b["note"],
                }
            )

    print(f"Disagreements flagged: {len(disagreements)}")
    if args.out:
        write_csv_rows(
            args.out,
            [
                "blind_id",
                "variant_id",
                "judge_a_c",
                "judge_b_c",
                "judge_a_g",
                "judge_b_g",
                "judge_a_note",
                "judge_b_note",
            ],
            disagreements,
        )
        print(f"Saved {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
