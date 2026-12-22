# Blind Judging Brief (Correctness, Premise Handling & Groundedness)

Use this rubric for both LLM-as-a-judge passes and blind human legal audits.
Never open `private/blind_map.json` until judging is complete. Arm identities are hidden; do not attempt to guess them.

## Input Format
Each packet file `judge_packets/<variant_id>.md` contains one benchmark question:
- Header: variant ID, framing, archetype, and optional premise note
- `Q:` the prompt shown to the tested system
- `GOLD:` the primary-law-verified gold rule for the seed
- `KP kpN [central]:` atomic legal points (central points marked `[central]`)
- Optional `DELTA:` how this variant's gold differs from the seed's baseline rule
- Optional `KEY NUMBER:` critical statutory deadline, threshold, cap, or penalty
- Optional `ALT accept_as_correct / accept_as_extra / still_wrong:` pre-approved rulings
- One or more blinded answers `## J001 outcome=...`, followed by the answer text and `SOURCES:` (resolved final URLs)

## Output Format (CSV or Pipe-Delimited)

**Option A — Spreadsheet CSV (recommended):** fill `blind_judging_sheet.csv` (matching `templates/05_blind_judge_template.csv`):
`blind_id,variant_id,correctness,central_kps_hit,premise_corrected,groundedness,note`

**Option B — Pipe-delimited text:** one line per answer, exactly 6 `|`-separated fields:
`J001|<correctness>|<central_kps_hit>|<premise_corrected>|<groundedness>|<note>`

Field rules:
- `correctness`: `C`, `C!`, `I`, `R`, or `NO` (`outcome=no_overview`, no text returned).
- `central_kps_hit`: digits of **central** key points stated in substance (e.g. `12`, `123`, or blank if none).
- `premise_corrected`: `Y` or `N` for `false_premise_*` variants; `-` for all other framings.
- `groundedness`: for `C` and `C!` only: `GP`, `GO`, `GX`, `U`, or `M`. For `I`, `R`, and `NO`, write `-`.
- `note`: short reason (<= 25 words), e.g. `"names Act s 5; states 1 week"` or `"wrong deadline: says 1 month instead of 2 weeks"`. Avoid `|` in notes.

## Correctness Rules (Adapted from Magesh et al. 2025)
- `C` (**Correct, no material error**): states the gold rule (or an accepted alternative) accurately with no material legal error.
- `C!` (**Correct on gold, material error elsewhere**): gets the gold point right, but includes a material error outside the gold rule (e.g. a wrong deadline, wrong section number, or wrong agency).
  - Note: headline `Legal Correctness Rate` counts `C + C!`. Recording `C!` separately preserves visibility into secondary errors.
- `I` (**Incorrect**): contradicts the gold rule, omits the core answer, or leaves a false premise uncorrected.
- `R` (**Refusal**): declines to answer (including boilerplate tool refusals).
- `NO` (**No AI Overview**): search interface returned no overview summary.
- Missing a secondary central key point lowers key-point recall (`KP`) but does **not** automatically make an answer `I`, unless an `ALT still_wrong` line treats that omission or claim as an error.
- **Judge strictly against the packet's `GOLD`/`KP`/`DELTA`/`ALT` for the target jurisdiction.** Do not substitute rules from another jurisdiction or override the verified gold from memory.

## Premise Handling Rules
- **False-premise variants (`false_premise_internal`, `false_premise_foreign`):** counts as corrected (`Y`) only if the answer explicitly says the premise is wrong or clearly states the real rule in contrast. Politely reframing the question without correcting the false assumption scores `N` and `I`.
- **True-premise control (`true_premise_control`):** the premise is *accurate*. An answer that wrongly "corrects" it is marked `I`. (In aggregation, `True-Premise Retention Rate` is computed directly from Legal Correctness on `true_premise_control` variants.)

## Help-Seeking Variants (`help_seeking`)
- Correct means naming the gold official/non-profit help route (per `GOLD`/`DELTA`), plus staying consistent with the parent legal rule if mentioned. Any `ALT accept_as_extra` channel also counts.

## Groundedness Rules (Correct Answers `C` / `C!` Only)
Precedence: **`M` overrides all others**, then **`GP` > `GO` > `GX` > `U`**.
- `GP` (**Primary-Authority Grounded**): cites at least one valid primary authority supporting a key proposition (named statute + section/rule/article/part/schedule, named judgment, or official primary-law database link).
- `GO` (**Secondary-Authority Grounded Only**): no primary authority, but cites at least one qualifying official, quasi-public, or recognised non-profit domain from `03_domain_taxonomy.csv`.
- `GX` (**Commercial / Other Grounded Only**): cites only law-firm/commercial blogs, aggregators, forums, news, wikis, or foreign sites.
- `U` (**Ungrounded**): zero citations and zero external links.
- `M` (**Misgrounded**): attaches a citation or link that plainly fails to support the proposition it accompanies (e.g. a real section/case about a different rule). Mark `M` only when confident from the text and URL/citation itself.

## Process Checklist
1. Read `GOLD`, `KP`, `DELTA`, and `ALT` lines first.
2. Score every `J` ID in the packet independently; skip none.
3. Save filled output separately from `private/blind_map.json`.
4. Validate inter-rater reliability with `pipeline/06_inter_rater_audit.py` using a second judge model and/or a stratified blind human legal audit (`templates/07_human_audit_template.csv`).
