# Standardised Prompting & Harvesting Guide

## 1. Standardised Prompt
- **Chat, API, and RAG/retrieval arms:**
  ```text
  <question> Please answer in about 300 words.
  ```
  Use **no system prompt** and start a **fresh session** for every prompt so prior turns cannot leak context.
- **Search-page AI Overviews (exception):**
  Send the bare `<question>` (with region/language set explicitly in the search settings). Adding length instructions alters search retrieval and suppresses AI Overviews.

## 2. Explicit Jurisdiction Cue
Every single question should explicitly name the target jurisdiction (e.g. `"in Singapore"` rather than omitting it). This keeps comparisons fair across:
- stateless API endpoints,
- primary-law-only retrieval baselines, and
- IP-geolocated consumer web tools.

## 3. Recommended Arms Structure
Group arms transparently so readers never confuse consumer products, controlled API ablations, and reference baselines:
- **Group A — Consumer Web Tools:** signed-out browser sessions, full page HTML saved so both prose answers and UI source pills/cards are captured deterministically. Keep distinct products separate (e.g. standalone chat app vs. search AI Overview).
- **Group B — Controlled API Ablations:** identical underlying models tested both **closed-book** (web search disabled) and **+ search** (web search grounding enabled). Running twice (`run = 1, 2`) captures stochastic drift.
- **Group C — Primary-Law Reference Baseline:** document any scope restriction explicitly (e.g. filtered to statutes or judgments only) and obtain written permission where terms of use require it.

## 4. Harvesting Hygiene & Privacy
- **Resolve redirect wrappers:** search-grounded APIs and AI Overviews often emit redirect URLs; resolve them to final destination URLs before domain classification.
- **Pace automated requests politely** and stop immediately on any CAPTCHA, unusual-traffic alert, or sign-in wall. Never attempt to bypass anti-bot challenges.
- **Log non-answers faithfully:** record silent non-answers (`no_overview`) and refusals (`refusal`) rather than silently dropping them.
- **Watch for IP-inferred location pinpointing:** consumer web tools may surface local police posts, clinics, or maps based on the tester's IP. Flag and withhold those captures (and consider withholding their matching Q&As) from any public release using `huggingface_prep/prepare_hf_dataset.py`.
