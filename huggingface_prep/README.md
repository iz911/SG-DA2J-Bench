# Hugging Face Public Dataset Prep Kit

This folder prepares a **filtered, privacy-checked** public subset of your DA2J benchmark data for upload to Hugging Face Datasets.

## Why Filtering Is Mandatory
Before publishing any benchmark data:
1. **Location-pinpointing privacy:** consumer web tools sometimes infer the tester's physical location via IP and name nearby police posts, clinics, or maps. Withhold those captures (and consider withholding their matching Q&As/seeds so others do not hit the same issue or reconstruct location).
2. **Future contamination control:** withholding a subset of seeds lets you re-evaluate models later on unseen questions.

## Files in This Folder
- `withhold_list_template.csv` — copy to a **private local** `withhold_list.csv` (gitignored!) listing every `seed_id`, `variant_id`, or `uid` to exclude.
- `prepare_hf_dataset.py` — cascades exclusions (`seed_id` → variants → responses → judgments), scans every remaining cell against an optional private `--pii-keywords` file (hard-fails if anything matches!), and writes clean public CSV + JSONL splits plus a SHA-256 `release_manifest.json`.
- `DATASET_CARD_TEMPLATE.md` — Hugging Face Dataset Card (`README.md` in your HF dataset repo).

## Usage

```bash
python huggingface_prep/prepare_hf_dataset.py \
  --seeds my_private_data/01_seeds.csv \
  --variants my_private_data/02_variants.csv \
  --responses my_private_data/04_responses.csv \
  --judgments my_private_data/judged_rows.csv \
  --withhold my_private_data/withhold_list.csv \
  --pii-keywords my_private_data/pii_keywords.txt \
  --out-dir hf_upload_bundle
```

Optional: convert CSV/JSONL files to Parquet using `datasets` / `pyarrow` before uploading, and copy `DATASET_CARD_TEMPLATE.md` to `hf_upload_bundle/README.md` after filling in the bracketed placeholders.

> **Never upload `withhold_list.csv`, `pii_keywords.txt`, or `private/blind_map.json` to Hugging Face or GitHub.**
