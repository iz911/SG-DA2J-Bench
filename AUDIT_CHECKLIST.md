# Pre-Upload Audit Checklist

Review each item before dragging this folder into a public GitHub repository or uploading data to Hugging Face.

## 1. Repository & Legal Hygiene
- [x] Replace `[YEAR]` and `[AUTHOR NAME]` in `LICENSE` (MIT) and confirm you want MIT for code and CC-BY-4.0 for any dataset release.
- [ ] Double-check `README.md` URLs/contact details and add your actual GitHub repo URL, paper citation, and Hugging Face dataset link once live.
- [x] Confirm **double-blind review hygiene** if submitting to an academic venue: omit author names/venue IDs/identifying URLs until after review if required.
- [ ] Verify `.gitignore` covers `blind_map.json`, `raw_private/`, `outputs/`, `pages/`, `.env`, and any local PII keyword lists.

## 2. Script Audit
- [x] Inspect `pipeline/01_validate_templates.py` through `pipeline/06_inter_rater_audit.py` and `pipeline/common.py`.
- [x] Confirm **no hardcoded local paths**, API keys, tokens, or personal emails exist anywhere in the folder.
- [x] Confirm `pipeline/02_check_links_and_fetch_pages.py`:
  - requires an explicit honest `--user-agent` string,
  - enforces per-host pacing (`--delay >= 1.5s` by default),
  - respects `--skip-hosts` for portals that block automated readers.
- [ ] Run `python examples/toy_2_seeds/run_demo.py` cleanly and confirm zero errors (and delete `examples/toy_2_seeds/_demo_out/` before uploading, or rely on `.gitignore`).

## 3. Domain Taxonomy Review
- [x] Audit `templates/03_domain_taxonomy_template.csv` line by line.
  - Check every domain marked `credited_for_signposting = yes` (`official`, `quasi_public`, `nonprofit`).
  - Confirm `primary` databases (`sso.agc.gov.sg`, `elitigation.sg`, `egazette.gov.sg`) have `credited_for_signposting = no`.
  - Confirm `lawfirm_commercial` and `aggregator` domains have `credited_for_signposting = no`.
  - Verify whether provisional community/news/foreign entries match your latest ruling.

## 4. Hugging Face Dataset Privacy & Contamination Check
- [ ] Populate a private local `withhold_list.csv` containing:
  - all **18 geolocation-pinpointing captures** (and their corresponding Q&As if withholding the full seed/variant so readers cannot re-trigger/reconstruct them),
  - any seeds/variants held out for future uncontaminated re-testing.
- [ ] Create a **private local** `pii_keywords.txt` (never commit/upload!) listing neighbourhood names, street names, postal codes, tester email/name, or any device-specific clues.
- [ ] Run `huggingface_prep/prepare_hf_dataset.py` with both `--withhold` and `--pii-keywords`. Confirm it exits `0` with zero PII hits.
- [ ] Spot-check **at least 20 random rows** from each generated `*_public.csv` file (seeds, variants, responses, judgments) against your expectations before uploading.
- [ ] Verify no `private/blind_map.json`, raw Ctrl+S HTML files, screenshots, or Pair Search permission PDFs are copied into the public upload folder.

## 5. Final Sanity Scan
Run a quick search inside `sg-da2j-bench/` before uploading:
- No `C:\Users\` or `/Users/` paths
- No `.env`, API keys (`sk-`, `AIza`, `hf_`), or personal emails
- No stray `*.bak` or `*_private*` files
- No real test-set questions/answers accidentally saved inside `templates/` or `examples/`
