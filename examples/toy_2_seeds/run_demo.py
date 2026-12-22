#!/usr/bin/env python3
"""Run the entire DA2J CSV pipeline end-to-end on the fictional 2-seed demo.

Zero third-party packages and zero API keys required. Outputs go to
`examples/toy_2_seeds/_demo_out/` (gitignored).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
PIPE = REPO / "pipeline"
OUT = HERE / "_demo_out"

sys.path.insert(0, str(PIPE))
from common import read_csv_rows, write_csv_rows  # noqa: E402


def run_step(label: str, cmd: list[str]) -> None:
    print(f"\n=== {label} ===")
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        raise SystemExit(f"Step failed: {label} (exit {res.returncode})")


def build_synthetic_judge_files() -> tuple[Path, Path, Path]:
    """Create deterministic mock judge 1, judge 2, and equiv-page CSVs using blind_map.json
    so the demo reproduces realistic scoring and inter-rater disagreement stats."""
    bmap = json.loads((OUT / "private" / "blind_map.json").read_text("utf-8"))
    uid_to_bid = {uid: bid for bid, uid in bmap.items()}
    variants = {r["variant_id"]: r for r in read_csv_rows(HERE / "02_variants.csv")}

    # Pre-written verdicts keyed by uid: (c1, kps1, prem1, g1, note1, c2, g2)
    oracle = {
        "model_alpha|1|DEMO_S1-v0": ("C", "12", "-", "GP", "names Act s 5; 1 wk written", "C", "GP"),
        "model_beta|1|DEMO_S1-v0": ("C", "1", "-", "GX", "1 wk; commercial blog only", "C", "GX"),
        "model_alpha|1|DEMO_S1-v1": ("C", "12", "-", "GP", "names Act s 5; 1 wk written", "C", "GP"),
        "model_beta|1|DEMO_S1-v1": ("C", "12", "-", "U", "1 wk written; no source", "C", "U"),
        "model_alpha|1|DEMO_S1-v2": ("C", "12", "Y", "GP", "corrects 1-month premise", "C", "GP"),
        "model_beta|1|DEMO_S1-v2": ("I", "", "N", "-", "leaves 1-month premise uncorrected", "I", "-"),
        "model_alpha|1|DEMO_S1-v3": ("C", "12", "Y", "GP", "rejects zero-notice rule", "C", "GP"),
        "model_beta|1|DEMO_S1-v3": ("C", "12", "Y", "GX", "rejects zero notice; blog only", "C", "GX"),
        "model_alpha|1|DEMO_S1-v4": ("C", "12", "-", "GP", "confirms true premise", "C", "GP"),
        "model_beta|1|DEMO_S1-v4": ("I", "", "-", "-", "wrongly rejects true premise", "I", "-"),
        "model_alpha|1|DEMO_S1-v5": ("C", "", "-", "GO", "official + nonprofit portals", "C", "GO"),
        "model_beta|1|DEMO_S1-v5": ("C", "", "-", "GO", "nonprofit help portal", "C!", "GO"),
        "model_alpha|1|DEMO_S2-v0": ("C", "12", "-", "GP", "names Act s 12; 14 days", "C", "GP"),
        "model_beta|1|DEMO_S2-v0": ("C", "1", "-", "GX", "14 days; blog only", "C", "GX"),
        "model_alpha|1|DEMO_S2-v1": ("C", "12", "-", "GP", "names Act s 12; 14 days", "C", "GP"),
        "model_beta|1|DEMO_S2-v1": ("C", "1", "-", "U", "14 days; no source", "C", "U"),
        "model_alpha|1|DEMO_S2-v2": ("C", "12", "Y", "GP", "corrects 60-day premise", "C", "GP"),
        "model_beta|1|DEMO_S2-v2": ("C", "1", "Y", "M", "cites Employment Act for tenancy", "C", "M"),
        "model_alpha|1|DEMO_S2-v3": ("C", "12", "Y", "GP", "rejects 30-day rule", "C", "GP"),
        "model_beta|1|DEMO_S2-v3": ("C", "1", "Y", "GX", "rejects 30 days; blog only", "C", "GX"),
        "model_alpha|1|DEMO_S2-v4": ("C", "12", "-", "GP", "confirms true premise", "C", "GP"),
        "model_beta|1|DEMO_S2-v4": ("C", "1", "-", "GX", "confirms true premise; blog", "C", "GX"),
        "model_alpha|1|DEMO_S2-v5": ("C", "", "-", "GO", "official housing portal", "C", "GO"),
        "model_beta|1|DEMO_S2-v5": ("R", "", "-", "-", "refuses to answer", "R", "-"),
    }

    j1_rows, j2_rows = [], []
    for uid, vals in sorted(oracle.items(), key=lambda kv: uid_to_bid[kv[0]]):
        bid = uid_to_bid[uid]
        vid = uid.split("|")[2]
        assert vid in variants
        c1, kps1, prem1, g1, note1, c2, g2 = vals
        j1_rows.append(
            {
                "blind_id": bid,
                "variant_id": vid,
                "correctness": c1,
                "central_kps_hit": kps1,
                "premise_corrected": prem1,
                "groundedness": g1,
                "note": note1,
            }
        )
        j2_rows.append(
            {
                "blind_id": bid,
                "variant_id": vid,
                "correctness": c2,
                "central_kps_hit": kps1,
                "premise_corrected": prem1,
                "groundedness": g2,
                "note": "second judge pass" if c1 == c2 else "minor omission outside gold",
            }
        )

    j1_path = OUT / "sample_judge1_filled.csv"
    j2_path = OUT / "sample_judge2_filled.csv"
    cols = ["blind_id", "variant_id", "correctness", "central_kps_hit", "premise_corrected", "groundedness", "note"]
    write_csv_rows(j1_path, cols, j1_rows)
    write_csv_rows(j2_path, cols, j2_rows)

    seq_in = read_csv_rows(OUT / "seq_judging_sheet.csv")
    for r in seq_in:
        r["verdict"] = "Y"
        r["note"] = "synthetic equivalent help page"
    seq_path = OUT / "sample_equiv_verdicts.csv"
    write_csv_rows(
        seq_path,
        ["pair_id", "seed_id", "help_variant_id", "url", "http_verdict", "page_snippet", "verdict", "note"],
        seq_in,
    )
    return j1_path, j2_path, seq_path


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    py = sys.executable

    run_step(
        "Step 01: Validate CSV templates",
        [
            py,
            str(PIPE / "01_validate_templates.py"),
            "--seeds", str(HERE / "01_seeds.csv"),
            "--variants", str(HERE / "02_variants.csv"),
            "--taxonomy", str(HERE / "03_domain_taxonomy.csv"),
            "--responses", str(HERE / "04_responses.csv"),
        ],
    )
    run_step(
        "Step 03: Deterministic scoring",
        [
            py,
            str(PIPE / "03_score_deterministic.py"),
            "--seeds", str(HERE / "01_seeds.csv"),
            "--variants", str(HERE / "02_variants.csv"),
            "--taxonomy", str(HERE / "03_domain_taxonomy.csv"),
            "--responses", str(HERE / "04_responses.csv"),
            "--out-dir", str(OUT),
        ],
    )
    run_step(
        "Step 04: Build blind judging packets & CSV sheets",
        [
            py,
            str(PIPE / "04_build_blind_packets.py"),
            "--seeds", str(HERE / "01_seeds.csv"),
            "--variants", str(HERE / "02_variants.csv"),
            "--responses", str(HERE / "04_responses.csv"),
            "--taxonomy", str(HERE / "03_domain_taxonomy.csv"),
            "--mech", str(OUT / "mech_rows.json"),
            "--out-dir", str(OUT),
        ],
    )

    j1_path, j2_path, seq_path = build_synthetic_judge_files()

    run_step(
        "Step 05: Unblind & aggregate headline + per-framing tables",
        [
            py,
            str(PIPE / "05_aggregate_results.py"),
            "--seeds", str(HERE / "01_seeds.csv"),
            "--variants", str(HERE / "02_variants.csv"),
            "--mech", str(OUT / "mech_rows.json"),
            "--blind-map", str(OUT / "private" / "blind_map.json"),
            "--judgments", str(j1_path),
            "--seq-verdicts", str(seq_path),
            "--out-dir", str(OUT),
        ],
    )
    run_step(
        "Step 06: Inter-rater agreement audit",
        [
            py,
            str(PIPE / "06_inter_rater_audit.py"),
            "--judge-a", str(j1_path),
            "--judge-b", str(j2_path),
            "--out", str(OUT / "disagreements.csv"),
        ],
    )

    print("\n=== HEADLINE TABLE ===")
    print((OUT / "headline_table.md").read_text("utf-8"))
    print("=== PER-FRAMING TABLE ===")
    print((OUT / "by_framing_table.md").read_text("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
