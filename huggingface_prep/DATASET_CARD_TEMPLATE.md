---
license: cc-by-4.0
language:
  - en
tags:
  - legal
  - access-to-justice
  - benchmark
  - evaluation
  - singapore
task_categories:
  - question-answering
  - text-generation
---

# SG DA2J Bench (Public Release Split)

A public subset of **SG DA2J Bench**, a jurisdiction-specific digital access-to-justice (DA2J) benchmark evaluating **general legal information** for laypersons and self-represented litigants in Singapore across six lay prompt framings.

> **Scope note:** This dataset evaluates **general legal information** only, not tailored legal advice. Statutory rules reflect Singapore law verified as of `[LAW FREEZE DATE]`.

## Dataset Splits / Files
- `seeds_public.csv` / `.jsonl` — public subset of verified legal-rule seeds, atomic central points, primary authority regexes, and intended official/non-profit help URLs.
- `variants_public.csv` / `.jsonl` — public subset of single-label-change prompt variants across six framings (`general`, `fact_pattern`, `false_premise_internal`, `false_premise_foreign`, `true_premise_control`, `help_seeking`).
- `responses_public.csv` / `.jsonl` — harvested model answers and resolved source URLs across public arms.
- `judgments_public.csv` / `.jsonl` — unblinded scoring verdicts (`Legal Correctness`, `Groundedness`, `Accurate & Grounded`, `Primary Authority Match`, `Secondary Authority Signposting`).
- `release_manifest.json` — counts and SHA-256 checksums for every exported file.

## Withheld Material
To protect tester privacy and reduce future benchmark contamination, a subset of seeds, questions, and captures is **intentionally withheld** from this public release:
1. **IP-inferred location pinpointing captures** (where live consumer tools surfaced nearby police posts, clinics, or maps without being asked for a location) and their corresponding Q&As.
2. **Held-out evaluation seeds** reserved for future uncontaminated benchmarking.

## How to Reproduce or Adapt
Code, blank CSV templates, and blind judging rubrics are available in the companion GitHub repository: `[GITHUB REPO URL]`.

## Citation
```bibtex
@misc{sg_da2j_bench_2026,
  title  = {SG DA2J Bench: A Digital Access-to-Justice Benchmark for General Legal Information in Singapore},
  author = {[AUTHOR NAME]},
  year   = {2026},
  url    = {[GITHUB REPO URL]}
}
```
