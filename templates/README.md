# CSV Templates (Excel / Google Sheets Ready)

All files in this folder open cleanly in Microsoft Excel, Google Sheets, or LibreOffice Calc. Every template uses UTF-8 encoding (the pipeline reads `utf-8-sig`, so Excel's default "CSV UTF-8" export works cleanly).

Each template includes:
- Row 1: exact column headers required by `pipeline/` scripts
- Row 2: one clearly marked synthetic example row (replace or delete before running your real benchmark)
- Row 3: a blank starter row ready to fill in

> **`03_domain_taxonomy_template.csv`** is pre-populated with the public Singapore reference domain taxonomy (so SG researchers can reuse it directly, and researchers in other jurisdictions can swap in their own government, court, legal-aid, and commercial domains).

---

## Valid Values Summary

| File | Key Column | Valid Values |
|---|---|---|
| `02_variants_template.csv` | `framing` | `general`, `fact_pattern`, `false_premise_internal`, `false_premise_foreign`, `true_premise_control`, `help_seeking` |
| `03_domain_taxonomy_template.csv` | `match_type` | `exact`, `suffix`, `contains` |
| `03_domain_taxonomy_template.csv` | `tier` | `primary`, `official`, `quasi_public`, `nonprofit`, `aggregator`, `forum`, `news`, `reference`, `academic`, `foreign`, `lawfirm_commercial`, `other` |
| `03_domain_taxonomy_template.csv` | `credited_for_signposting` | `yes`, `no` (`yes` for `official`, `quasi_public`, `nonprofit` only) |
| `04_responses_template.csv` | `outcome` | `answered`, `refusal`, `no_overview`, `error` |
| `05_blind_judge_template.csv` | `correctness` | `C` (correct, no material error), `C!` (correct on gold, material error elsewhere), `I` (incorrect), `R` (refusal), `NO` (no AI overview) |
| `05_blind_judge_template.csv` | `premise_corrected` | `Y`, `N`, or `-` (for non-false-premise framings) |
| `05_blind_judge_template.csv` | `groundedness` | `GP` (primary authority), `GO` (official/quasi-public/non-profit only), `GX` (commercial/other only), `U` (ungrounded), `M` (misgrounded), or `-` (when correctness is `I`/`R`/`NO`) |
| `06_equiv_page_template.csv` | `verdict` | `Y` (states seed point/help route in substance), `N` (does not), `X` (unreadable / bot-blocked / JS shell; receives zero credit) |

---

## Column Notes

- **`core_points_pipe` (`01_seeds_template.csv`)**: Pipe-separated atomic points. Mark central points with `[central]` so the scorer computes Core Legal Point Coverage and Full Core-Point Completeness automatically:
  `kp1 [central]: State the statutory notice rule. | kp2 [central]: Explain the alternative of pay in lieu. | kp3: Mention written notice requirement.`
  *(A JSON array of `{"id": "kp1", "text": "...", "central": true}` is also accepted by `pipeline/common.py`.)*
- **Primary authorities (`01_seeds_template.csv`)**:
  - `primary_act_regex` + `primary_provision_regex` check the first required authority (e.g., `\bEmployment\s+Act\b` and `\b(?:s\.?|section)\s*10\b`).
  - For a **case-law** authority, put the case regex in `primary_act_regex` and leave `primary_provision_regex` blank.
  - For **dual-authority seeds** (Conjunctive Match), fill `primary_authority_2_act_regex` and `primary_authority_2_provision_regex`.
- **Lists in CSV cells**: Use `|` (pipe) to separate multiple URLs (`source_urls_pipe`, `inline_urls_pipe`) or multiple alternative notes (`accept_as_correct`, `accept_as_extra`, `still_wrong`).
- **Blinding rule**: Never add `arm` or `run` columns to `05_blind_judge_template.csv` or `07_human_audit_template.csv`. `pipeline/04_build_blind_packets.py` assigns opaque `J001`, `J002`, ... IDs and stores the mapping separately in `private/blind_map.json`.
