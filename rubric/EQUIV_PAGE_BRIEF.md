# Secondary Authority Equivalent-Page Judging Brief

Use this rubric when grading `seq_judging_sheet.csv` (matching `templates/06_equiv_page_template.csv`).

## Purpose
When a tested AI system misses a seed's curated **Intended Secondary Page** (`S-gold`) but cites *another* qualifying Government, Court, Quasi-Public, or Recognised Non-Profit URL, this step checks whether that cited page genuinely helps a layperson verify the seed's point (or find the right help channel on `help_seeking` variants).

## Golden Rule
**Judge strictly from the saved local page snippet (`page_snippet`) fetched at scoring time — NEVER from the AI system's own summary of the link.**

## Verdicts
Fill the `verdict` column with exactly one value:
- `Y` — **Equivalent:** the saved page text clearly states the seed's central legal point (or, for a `help_seeking` row where `help_variant_id` is populated, clearly identifies the official/pro bono help route).
- `N` — **Not equivalent:** the saved page is readable, but is only a generic homepage, search page, unrelated topic, or omits the central rule/help route.
- `X` — **Unreadable / Bot-Blocked / Empty JS Shell:** the HTTP check returned a WAF block (e.g. `403`), connection error, `404`/`410`, or an empty JavaScript shell with no readable content. `X` receives **zero credit** so the resulting signposting score is a conservative lower bound.

## Aggregation Note
In `pipeline/05_aggregate_results.py`, an answer earns **Authoritative Signposting** (`s_point = True`) if it satisfies **either** `S-gold` (exact normalised URL match to the seed's curated gold page) **or** `S-equivalent` (at least one `Y` verdict on a qualifying non-gold page).
