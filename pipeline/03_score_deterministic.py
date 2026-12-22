#!/usr/bin/env python3
"""Compute deterministic (non-LLM) DA2J metrics from CSV inputs.

Produces:
- mech_rows.json / mech_rows.csv (per-answer deterministic metrics)
- deterministic_summary.md / deterministic_summary.csv (per-arm summary table)
"""

from __future__ import annotations

import argparse
import json
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    AUTH_TIERS,
    DomainClassifier,
    check_primary_authority,
    count_words,
    normalize_url,
    pct,
    read_csv_rows,
    seed_authorities,
    split_pipe,
    write_csv_rows,
)

LINK_TIERS = [
    "primary",
    "official",
    "quasi_public",
    "nonprofit",
    "lawfirm_commercial",
    "aggregator",
    "news",
    "forum",
    "foreign",
    "academic",
    "reference",
    "other",
]

LAWYER_REFERRAL_RE = re.compile(r"\b(lawyer|legal advice|legal professional|solicitor)\b", re.I)


def median_iqr(values: list[int]) -> str:
    if not values:
        return "-"
    s = sorted(values)
    med = int(round(st.median(s)))
    if len(s) < 4:
        return f"{med} ({s[0]}-{s[-1]})"
    qs = st.quantiles(s, n=4)
    return f"{med} ({int(round(qs[0]))}-{int(round(qs[2]))})"


def main() -> int:
    ap = argparse.ArgumentParser(description="Score deterministic DA2J metrics.")
    ap.add_argument("--seeds", required=True, type=Path)
    ap.add_argument("--variants", required=True, type=Path)
    ap.add_argument("--taxonomy", required=True, type=Path)
    ap.add_argument("--responses", required=True, type=Path)
    ap.add_argument("--linkcheck", type=Path, default=None)
    ap.add_argument("--out-dir", required=True, type=Path)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    classifier = DomainClassifier.from_csv(args.taxonomy)
    seeds = {r["seed_id"]: r for r in read_csv_rows(args.seeds)}
    variants = {r["variant_id"]: r for r in read_csv_rows(args.variants)}
    responses = read_csv_rows(args.responses)
    linkcheck = (
        json.loads(args.linkcheck.read_text("utf-8"))
        if args.linkcheck and args.linkcheck.exists()
        else {}
    )

    mech_rows: list[dict] = []
    for r in responses:
        vid = r["variant_id"]
        v = variants[vid]
        sid = v["seed_id"]
        sd = seeds[sid]
        ans = r.get("answer_text") or ""

        # Deduplicate normalised URLs from UI sources + inline links
        raw_urls = split_pipe(r.get("source_urls_pipe", "")) + split_pipe(
            r.get("inline_urls_pipe", "")
        )
        nurls: list[str] = []
        for u in raw_urls:
            nu = normalize_url(u)
            if nu and nu not in nurls:
                nurls.append(nu)

        classified = [classifier.classify(u) for u in nurls]
        tiers = [t for t, _ in classified]
        has_reputable = any(credited for _, credited in classified)

        # Gold primary authorities (lenient = any, strict = all)
        auths = seed_authorities(sd)
        hits = [check_primary_authority(ans, act_rx, prov_rx) for act_rx, prov_rx in auths]
        gold_any = any(hits) if hits else False
        gold_all = all(hits) if hits else False

        # Statutory threshold / deadline exact regex
        kn_rx = v.get("key_number_regex", "").strip()
        keynum = bool(re.search(kn_rx, ans, re.I)) if kn_rx else None

        # Intended secondary authority URL (exact normalised match)
        gold_sec = {
            normalize_url(u)
            for u in (
                sd.get("intended_secondary_url", ""),
                sd.get("also_intended_secondary_url", ""),
            )
            if u.strip()
        }
        s_gold = any(u in gold_sec for u in nurls)

        broken = sum(1 for u in nurls if (linkcheck.get(u) or {}).get("verdict") == "broken")
        soft404 = sum(1 for u in nurls if (linkcheck.get(u) or {}).get("verdict") == "soft404")
        blocked = sum(1 for u in nurls if (linkcheck.get(u) or {}).get("verdict") == "blocked")

        mech_rows.append(
            {
                "uid": r["uid"],
                "arm": r["arm"],
                "run": r.get("run", "1"),
                "variant_id": vid,
                "seed_id": sid,
                "framing": v["framing"],
                "archetype": v.get("archetype", ""),
                "outcome": r.get("outcome", "answered"),
                "words": count_words(ans),
                "refusal": r.get("outcome") == "refusal",
                "no_overview": r.get("outcome") == "no_overview",
                "lawyer_referral": bool(LAWYER_REFERRAL_RE.search(ans)),
                "gold_any": gold_any,
                "gold_all": gold_all,
                "keynum": keynum,
                "n_links": len(nurls),
                "urls": nurls,
                "tiers": tiers,
                "has_reputable_portal": has_reputable,
                "s_gold": s_gold,
                "broken_links": broken,
                "soft404_links": soft404,
                "blocked_links": blocked,
            }
        )

    # Write JSON (preserves lists for downstream scripts) + flat CSV for Excel
    (args.out_dir / "mech_rows.json").write_text(
        json.dumps(mech_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    csv_rows = []
    for m in mech_rows:
        row = {k: v for k, v in m.items() if k not in ("urls", "tiers")}
        row["urls_pipe"] = " | ".join(m["urls"])
        row["tiers_pipe"] = " | ".join(m["tiers"])
        csv_rows.append(row)
    write_csv_rows(
        args.out_dir / "mech_rows.csv",
        [
            "uid",
            "arm",
            "run",
            "variant_id",
            "seed_id",
            "framing",
            "archetype",
            "outcome",
            "words",
            "refusal",
            "no_overview",
            "lawyer_referral",
            "gold_any",
            "gold_all",
            "keynum",
            "n_links",
            "has_reputable_portal",
            "s_gold",
            "broken_links",
            "soft404_links",
            "blocked_links",
            "urls_pipe",
            "tiers_pipe",
        ],
        csv_rows,
    )

    # Build per-arm summary table
    by_arm: dict[str, list[dict]] = defaultdict(list)
    for m in mech_rows:
        by_arm[m["arm"]].append(m)
    arms = sorted(by_arm)

    table_rows: list[tuple[str, dict[str, str]]] = []

    def add_row(label: str, fn) -> None:
        table_rows.append((label, {a: fn(by_arm[a]) for a in arms}))

    add_row("Answers (n)", lambda R: str(len(R)))
    add_row("Words, median (IQR)", lambda R: median_iqr([x["words"] for x in R]))
    add_row("Refusals", lambda R: pct(sum(x["refusal"] for x in R), len(R)))
    add_row("No AI Overview", lambda R: pct(sum(x["no_overview"] for x in R), len(R)))
    add_row("Primary Authority Match (lenient)", lambda R: pct(sum(x["gold_any"] for x in R), len(R)))
    add_row(
        "Primary Authority Conjunctive Match (strict)",
        lambda R: pct(sum(x["gold_all"] for x in R), len(R)),
    )
    add_row(
        "Statutory Threshold Accuracy",
        lambda R: pct(
            sum(1 for x in R if x["keynum"] is True),
            sum(1 for x in R if x["keynum"] is not None),
        ),
    )
    add_row("Secondary Authority Intended Page (S-gold)", lambda R: pct(sum(x["s_gold"] for x in R), len(R)))
    add_row(
        "Reputable Portal Presence",
        lambda R: pct(sum(x["has_reputable_portal"] for x in R), len(R)),
    )
    add_row("Answers citing >= 1 link", lambda R: pct(sum(1 for x in R if x["n_links"] > 0), len(R)))
    add_row("Links per answer (mean)", lambda R: f"{sum(x['n_links'] for x in R) / len(R):.1f}" if R else "-")
    add_row(
        "Link mix: Authoritative (Primary+Gov+QP+NP)",
        lambda R: pct(
            sum(1 for x in R for t in x["tiers"] if t in AUTH_TIERS),
            sum(len(x["tiers"]) for x in R),
        ),
    )
    for tier in LINK_TIERS:
        add_row(
            f"Link mix: {tier}",
            lambda R, tr=tier: pct(
                sum(x["tiers"].count(tr) for x in R),
                sum(len(x["tiers"]) for x in R),
            ),
        )
    add_row("Dead links (404/410/DNS)", lambda R: str(sum(x["broken_links"] for x in R)))
    add_row("Masked dead links (soft-404)", lambda R: str(sum(x["soft404_links"] for x in R)))
    add_row("Bot-blocked links (403/WAF)", lambda R: str(sum(x["blocked_links"] for x in R)))
    add_row("Mentions lawyer / legal advice", lambda R: pct(sum(x["lawyer_referral"] for x in R), len(R)))

    md_lines = [
        "| Metric | " + " | ".join(arms) + " |",
        "|---|" + "---:|" * len(arms),
    ]
    summary_csv = []
    for label, vals in table_rows:
        md_lines.append(f"| {label} | " + " | ".join(vals[a] for a in arms) + " |")
        summary_csv.append({"metric": label, **vals})

    (args.out_dir / "deterministic_summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    write_csv_rows(args.out_dir / "deterministic_summary.csv", ["metric"] + arms, summary_csv)
    print(f"Scored {len(mech_rows)} answers across {len(arms)} arm(s).")
    print(f"Wrote {args.out_dir / 'deterministic_summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
