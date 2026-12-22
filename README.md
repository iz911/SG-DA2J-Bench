# SG DA2J Bench (Open-Source Pipeline & Templates)

A jurisdiction-adaptable toolkit for benchmarking **general legal information** returned by free consumer generative AI tools, search-backed APIs, and primary-law retrieval systems.

The design follows the **"answer-first"** methodology from the *Digital Access to Justice (DA2J) Benchmark for Singapore*: start from verified points of settled everyday law, expand each seed into six single-label-change lay framings, separate substantive **Legal Correctness** from **Groundedness**, **Primary Authority Match**, and **Secondary Authority Signposting** to accountable public/non-profit portals, and validate LLM judging with blind human audits and cross-model agreement.

> **Pure Python stdlib core:** Every script in `pipeline/` runs on Python 3.10+ with zero mandatory third-party packages. CSV templates open directly in Excel or Google Sheets.
>
> **Scope note:** Model-harvesting / API-runner scripts and LLM judge-caller scripts are intentionally not included in this repository. The pipeline begins from `04_responses.csv` and any filled blind judging CSV so researchers can plug in their own manual capture or API workflow.

---

## Quickstart (30-Second Synthetic Demo)

Run the entire pipeline end-to-end on a 100% fictional 2-seed dataset (`Jurisdiction X`, 12 variants, 2 fake arms, 24 answers):

```bash
python examples/toy_2_seeds/run_demo.py
```

This runs validation (`01`), deterministic scoring (`03`), blind packet & CSV sheet generation (`04`), aggregation with 95% seed-cluster bootstrap CIs (`05`), and inter-rater Cohen's κ (`06`), printing the headline table, per-framing breakdown, and judge agreement stats.

---

## Repository Layout

```text
sg-da2j-bench/
├── README.md
├── CITATION.cff
├── LICENSE                    # MIT (code); CC-BY-4.0 recommended for datasets
├── requirements.txt           # Optional extras only (core is stdlib)
├── .gitignore
├── templates/                 # Blank Excel/Sheets-ready CSV templates (+1 example row each)
│   ├── README.md              # Full column dictionary
│   ├── 01_seeds_template.csv
│   ├── 02_variants_template.csv
│   ├── 03_domain_taxonomy_template.csv
│   ├── 04_responses_template.csv
│   ├── 05_blind_judge_template.csv
│   ├── 06_equiv_page_template.csv
│   └── 07_human_audit_template.csv
├── rubric/                    # Blind judging briefs & standardised prompt template
│   ├── JUDGE_BRIEF.md
│   ├── EQUIV_PAGE_BRIEF.md
│   └── PROMPT_TEMPLATE.md
├── pipeline/                  # Numbered, single-purpose CLI scripts (stdlib only)
│   ├── common.py
│   ├── 01_validate_templates.py
│   ├── 02_check_links_and_fetch_pages.py
│   ├── 03_score_deterministic.py
│   ├── 04_build_blind_packets.py
│   ├── 05_aggregate_results.py
│   └── 06_inter_rater_audit.py
├── examples/
│   └── toy_2_seeds/           # Fictional runnable demo (no API keys required)
└── huggingface_prep/          # Filtered public dataset builder + PII leak checker
    ├── README.md
    ├── DATASET_CARD_TEMPLATE.md
    ├── withhold_list_template.csv
    └── prepare_hf_dataset.py
```

---

## Step-by-Step Workflow (Adapting to Your Jurisdiction)

Legal researchers and technical collaborators can split the work cleanly using CSVs:

1. **Fill your benchmark tables in Excel / Google Sheets** (copy from `templates/`):
   - `01_seeds.csv` — verified everyday legal rules, atomic central points (`kp1: ... | kp2: ...`), primary-law citation regexes, and curated official/non-profit help URLs.
   - `02_variants.csv` — 6 lay framings per seed (`general`, `fact_pattern`, `false_premise_internal`, `false_premise_foreign`, `true_premise_control`, `help_seeking`).
   - `03_domain_taxonomy.csv` — classify your jurisdiction's official, quasi-public, non-profit, primary-law, and commercial SEO/GEO domains.
2. **Validate your CSVs before collecting anything:**
   ```bash
   python pipeline/01_validate_templates.py \
     --seeds my_data/01_seeds.csv \
     --variants my_data/02_variants.csv \
     --taxonomy my_data/03_domain_taxonomy.csv
   ```
3. **Collect model responses** into `04_responses.csv` using the standardised prompt rules in `rubric/PROMPT_TEMPLATE.md`. Validate again with `--responses my_data/04_responses.csv`.
4. **Check outbound link health & save official/non-profit pages locally** (polite per-host pacing, honest User-Agent):
   ```bash
   python pipeline/02_check_links_and_fetch_pages.py \
     --responses my_data/04_responses.csv \
     --taxonomy my_data/03_domain_taxonomy.csv \
     --user-agent "MyDA2J-LinkCheck/1.0 (+https://example.org; mailto:you@example.org)" \
     --out-dir outputs/run1
   ```
5. **Run deterministic scoring** (Primary Authority Match, Statutory Threshold Accuracy, Intended Secondary Page, Link Domain Mix, Dead Links):
   ```bash
   python pipeline/03_score_deterministic.py \
     --seeds my_data/01_seeds.csv \
     --variants my_data/02_variants.csv \
     --taxonomy my_data/03_domain_taxonomy.csv \
     --responses my_data/04_responses.csv \
     --linkcheck outputs/run1/linkcheck.json \
     --out-dir outputs/run1
   ```
6. **Build arm-blinded judging packets & blank spreadsheet sheets:**
   ```bash
   python pipeline/04_build_blind_packets.py \
     --seeds my_data/01_seeds.csv \
     --variants my_data/02_variants.csv \
     --responses my_data/04_responses.csv \
     --taxonomy my_data/03_domain_taxonomy.csv \
     --mech outputs/run1/mech_rows.json \
     --linkcheck outputs/run1/linkcheck.json \
     --out-dir outputs/run1
   ```
   Hand `judge_packets/*.md` + `blind_judging_sheet.csv` to your LLM or human judge (with `rubric/JUDGE_BRIEF.md`), and `seq_judging_sheet.csv` with `rubric/EQUIV_PAGE_BRIEF.md`. **Never share `private/blind_map.json` with a judge.**
7. **Unblind & aggregate headline + per-framing tables** (with 95% seed-cluster bootstrap CIs):
   ```bash
   python pipeline/05_aggregate_results.py \
     --seeds my_data/01_seeds.csv \
     --variants my_data/02_variants.csv \
     --mech outputs/run1/mech_rows.json \
     --blind-map outputs/run1/private/blind_map.json \
     --judgments outputs/run1/blind_judging_sheet_filled.csv \
     --seq-verdicts outputs/run1/seq_judging_sheet_filled.csv \
     --out-dir outputs/run1
   ```
8. **Measure cross-model or human–LLM agreement** (raw % agreement + Cohen's κ + disagreements CSV):
   ```bash
   python pipeline/06_inter_rater_audit.py \
     --judge-a outputs/run1/judge1_filled.csv \
     --judge-b outputs/run1/judge2_filled.csv \
     --out outputs/run1/disagreements.csv
   ```

---

## Core Design Guardrails

- **Never mix primary law with commercial commentary:** `primary` law databases count toward primary grounding, not secondary help-channel signposting.
- **Keep consumer web arms distinct:** Never merge separate products (e.g., a standalone chat app vs. search-page AI overview) into one row.
- **Strict privacy hygiene for public datasets:** Consumer web tools sometimes infer IP location and name nearby clinics/police stations. Use `huggingface_prep/prepare_hf_dataset.py` with a `withhold_list.csv` and local `--pii-keywords` scan before publishing any responses.
- **General legal information, not legal advice:** Frame benchmarks and outputs accordingly.

---

## License

Code and templates are released under the MIT License (see `LICENSE`). For public benchmark datasets uploaded to Hugging Face, CC-BY-4.0 is recommended (see `huggingface_prep/DATASET_CARD_TEMPLATE.md`).

## Open-sourcing question and answer dataset and other collected data

I have released selected data that I have created and collected, including question answer pairs, model responses, grading label, and meta-data, on Hugging Face: https://huggingface.co/datasets/Isaac-Lu/SG_DA2J_Bench

Feel free to have a look or use it if it interests you. 
