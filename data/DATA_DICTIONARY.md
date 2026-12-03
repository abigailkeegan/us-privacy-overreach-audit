# Data Dictionary

## `curated_brands.csv` (input, hand-maintained)

| Column | Type | Description |
| :--- | :--- | :--- |
| `company` | `str` | Consumer brand name. |
| `sub_sector` | `str` | Category (e.g. `Smart Kitchen`, `Fast Food`, `Fintech`). |
| `utility_tier` | `str` | `Tier 1a` (offline products & food), `Tier 1b` (connected devices & cars), `Tier 2` (retail & in-person services), or `Tier 3` (online services). |
| `official_domain` | `str` | Optional. Registered domain (e.g. `aa.com`) that URL discovery must match. |
| `regulated_exemption` | `str` | `none`, or `partial` if federal law (GLBA / HIPAA) exempts part of the company's data from the CCPA. |

## `companies_seed_500.csv` (stage 1)

| Column | Type | Description |
| :--- | :--- | :--- |
| `company` | `str` | Consumer brand or parent company name. |
| `sub_sector` | `str` | Curated category, or GICS sub-industry for S&P constituents. |
| `utility_tier` | `str` | `Tier 1a`, `Tier 1b`, `Tier 2`, or `Tier 3` (see `curated_brands.csv` above). |
| `official_domain` | `str` | Carried over from `curated_brands.csv`; empty for S&P rows. |
| `regulated_exemption` | `str` | Carried over from `curated_brands.csv`; `partial` for S&P drug retailers. |
| `source` | `str` | `curated` or `S&P 500/400`. |

## `companies_urls_500.csv` (stage 2)

All stage 1 columns, plus:

| Column | Type | Description |
| :--- | :--- | :--- |
| `homepage_url` | `str` | Company homepage (after redirects). |
| `wikidata_id` | `str` | Wikidata item the homepage came from, if any. |
| `homepage_source` | `str` | `wikidata`, `wikidata_low_notability`, `wikidata_weak_match`, `official_domain`, or `guessed`. |
| `homepage_status` | `str` | HTTP status of the homepage, or `blocked` (bot-protection page) / `unreachable` / `robots_disallowed` / `no_homepage`. |
| `privacy_policy_url` | `str` | General privacy policy URL (empty if not found). |
| `state_notice_url` | `str` | California / U.S. state notice URL, possibly an in-page section (`#california`); empty if not found. |
| `discovery_method` | `str` | `website`, `website_common_path`, `website_rendered` (headless browser), `wayback` (archived copy), `search`, `manual` (corrected in `url_review.csv`), or empty if not found. |
| `retried` | `bool` | The retry pass has already tried this company. |
| `search_score` | `int` | Heuristic score, for rows found by search only. |
| `main_domain_match` | `str` | `strong` if the policy is on the homepage's domain, otherwise `strong` / `weak` / `none` against the company name. |
| `needs_manual_review` | `bool` | See METHODOLOGY.md §2, Manual review. |

## `url_review.csv` (input, hand-maintained)

Manual decisions on doubtful policy URLs, applied by stage 2 on every run.

| Column | Type | Description |
| :--- | :--- | :--- |
| `company` | `str` | Brand name (matches `companies_urls_500.csv`). |
| `privacy_policy_url` | `str` | URL found by discovery when the row was added (for reference). |
| `state_notice_url` | `str` | State notice URL found (for reference). |
| `discovery_method` | `str` | How it was found (for reference). |
| `concern` | `str` | Why the URL looks doubtful. |
| `corrected_privacy_policy_url` | `str` | Fill in to replace the URL; leave blank to confirm it. |
| `corrected_state_notice_url` | `str` | Fill in to replace the state notice URL, or `none` to remove a wrong one. |
| `reviewed` | `str` | `yes` once decided; anything else is ignored. |

## `scrape_manifest.csv` (stage 3)

One row per document (a company's policy or state notice).

| Column | Type | Description |
| :--- | :--- | :--- |
| `company` | `str` | Brand name. |
| `utility_tier` | `str` | Product tier. |
| `doc_type` | `str` | `policy` or `state_notice`. |
| `url` | `str` | URL scraped (from `companies_urls_500.csv`), possibly with a `#section`. |
| `page_key` | `str` | Short hash of the URL without its `#section`; documents on the same page share it. |
| `method` | `str` | `rendered` (headless browser), `direct` (plain request), `pdf`, `wayback`, `manual` (saved by hand in a browser into `data/manual_pages/`; `fetched_at_utc` is the file's save time), or `failed`. |
| `quality` | `str` | `ok`, `short` (policy under 1,000 words: usually a hub page), or `off_topic` (no privacy language). Analyze `ok` rows; `--list-manual` lists the rest. |
| `http_status` | `str` | HTTP status of the successful fetch. |
| `final_url` | `str` | URL after redirects (or the Wayback snapshot). |
| `fetched_at_utc` | `str` | When the page was fetched. |
| `wayback_snapshot` | `str` | Archive snapshot URL, if the text came from the Wayback Machine. |
| `sha256_raw` | `str` | SHA-256 of the raw page or PDF bytes. |
| `raw_path` | `str` | Local raw file (`data/raw/`, not committed). |
| `text_path` | `str` | Local extracted Markdown (`data/policies/`, not committed). |
| `section_found` | `bool` | For a `#section` state notice, whether the section was isolated (otherwise the whole page is used). |
| `words` | `int` | Words in the extracted text. |
| `error` | `str` | For failed documents, what each method returned. |

## Final dataset (planned)

Two tables: one row per company, and one row per company × data category. Every boolean is backed by an `evidence_quote` in the extraction output.

### `us_privacy_companies.csv`

| Column | Type | Description |
| :--- | :--- | :--- |
| `company` | `str` | Brand name. |
| `sub_sector` | `str` | Category. |
| `utility_tier` | `str` | Product Utility Tier. |
| `policy_scope` | `str` | `product`, `brand`, or `parent`: what the policy covers. |
| `purpose_linkage` | `str` | `per_category` or `blanket`: whether purposes are given per data category. |
| `word_count` | `int` | Combined words of general policy and state notice. |
| `reading_minutes` | `float` | `word_count` / 200. |
| `fk_grade` | `float` | Flesch-Kincaid grade level. |
| `n_collected` | `int` | Data categories collected. |
| `n_monetized` | `int` | Categories used for a *Monetize* purpose. |
| `n_monetized_incl_improve` | `int` | Same, counting *Improve* purposes too (robustness check). |
| `n_sold_or_shared` | `int` | Categories disclosed as sold or shared. |
| `n_sensitive_collected` | `int` | Sensitive categories collected. |
| `n_sensitive_monetized` | `int` | Sensitive categories used for a *Monetize* purpose. |
| `session_replay` | `bool` | Discloses keystroke / mouse-movement recording. |
| `data_broker_enrichment` | `bool` | Obtains data about consumers from data brokers. |
| `ai_training` | `bool` | Uses consumer data to train AI models. |
| `device_sensors` | `bool` | Collects from cameras, microphones, or wireless scanning on the product. |
| `rights_all_us` | `bool` | Deletion / opt-out offered to all U.S. residents, not only some states. |
| `honors_gpc` | `bool` | Honors Global Privacy Control signals. |
| `arbitration` | `bool` | Mandatory arbitration or class-action waiver. |

### `us_privacy_categories.csv`

| Column | Type | Description |
| :--- | :--- | :--- |
| `company` | `str` | Brand name. |
| `category` | `str` | CCPA personal information category (e.g. `precise_geolocation`, `biometric`). |
| `sensitive` | `bool` | Category is *sensitive personal information* under the CPRA. |
| `collected` | `bool` | Policy says this category is collected. |
| `disclosed_business_purpose` | `bool` | Disclosed to service providers or contractors. |
| `shared` | `bool` | Shared for cross-context behavioral advertising. |
| `sold` | `bool` | Sold for money or other valuable consideration. |
| `purpose_deliver` | `bool` | At least one stated purpose is *Deliver*. |
| `purpose_improve` | `bool` | At least one stated purpose is *Improve*. |
| `purpose_monetize` | `bool` | At least one stated purpose is *Monetize*. |
| `evidence_quote` | `str` | Sentence(s) from the policy supporting the row. |

## `validation_sample.csv`

The 25 companies drawn for hand labeling (`src/validation_sample.py`, fixed seed).

| Column | Type | Description |
| :--- | :--- | :--- |
| `label_order` | `int` | Order to label in; round-robin across tiers. |
| `pilot` | `bool` | True for the first 10 (the pilot). |
| `company`, `utility_tier`, `url`, `words` | | From the scrape manifest. |
| `policy_text`, `state_notice_text` | `str` | Paths to the extracted text to read. |

## `validation_labels.xlsx`

Hand labels (built by `src/make_label_sheet.py`, filled in by hand). Sheets: **Guide** (rules for every field), **Companies** (`policy_scope`, `purpose_linkage`, seven practice flags, `blanket_deliver/improve/monetize`, `notes`, `done`), **Categories** (one row per company × CCPA category: `collected`, `disclosed_business_purpose`, `shared`, `sold` as Y / N / unclear; `purpose_deliver/improve/monetize` as Y / N; `evidence_quote`; `notes`). Only companies with `done = Y` are scored.

## `extracted_rules_categories.csv` / `extracted_rules_companies.csv` (not in git)

Output of `src/04_extract_rules.py`. Categories: one row per company × category with the four states and three purpose buckets as Y / N, each with an `*_evidence` line from the policy. Companies: `words`, `reading_minutes`, `fk_grade`, the seven practice flags and their evidence. Regenerate with `python src/04_extract_rules.py`.

## `extracted_llm_*.csv` and `llm_raw/` (not in git)

Output of `src/04_extract_llm.py`, same columns as the rule-based extractor's (so `src/evaluate_extraction.py --prefix extracted_llm` scores it), plus on the companies table: `policy_scope`, `purpose_linkage`, `quotes_checked`, `quotes_not_found`, `model`, `effort`, `prompt_hash`, `input_tokens`, `output_tokens`. Evidence quotes that weren't found in the policy text start with `[QUOTE NOT FOUND IN TEXT]`. `extracted_llm_unmapped_purposes.csv` lists purpose phrases `purpose_map.csv` doesn't cover, for review. `llm_raw/<company>.json` holds each raw response with its provenance.

## `purpose_map_proposals.csv`

Candidate rows for `purpose_map.csv`, awaiting a decision. Same columns as the map (`pattern`, `bucket`, `example`, `basis`, `note`) plus `phrases_matched` (how many unmapped pilot phrases the pattern covers) and `accept` (fill Y or N by hand; `python src/apply_purpose_proposals.py` applies them).

## `extracted_nlp_*.csv` (not in git)

Output of `src/04_extract_nlp.py` (no LLM): same columns as the rule-based extractor's, plus `embed_model` and `nli_model` (name@revision) on the companies table. Score with `python src/evaluate_extraction.py --prefix extracted_nlp`.

**`sold_or_shared`** (all extractors' category tables): Y when `sold` or `shared` is Y, or when a combined "Sold or Shared" table column lists the category; in that last case `sold` and `shared` are `unclear`. The scorer counts an extractor's `unclear` as not found and reports how many it gave (`extracted_unclear`).

## `shared_policies.csv` (hand-maintained)

Brands measured through another company's privacy policy (the brand's privacy link leads to its parent's
policy). The brand is dropped from the measures so the policy counts once; this list keeps the pairs for the
write-up. Columns: `brand`, `brand_tier`, `brand_sub_sector`, `policy_owner`, `owner_tier`, `policy_url`,
`how_found`, `checked_on`.

## `data_items.csv`

The lexicon of specific data items: `item`, `category` (one of the 21 CCPA categories, or `Other`), `pattern` (case-insensitive regular expression).

## `collection_metrics.csv`

One row per company (`src/05_collection_metrics.py`): `company`, `utility_tier`, `has_state_notice`, `breadth`, `sensitive_breadth`, `items`, `items_strict`, `sensitive_items`, `sensitive_items_strict`, `other_items`, `source_direct`, `source_automatic`, `source_third_party`, `source_data_broker`, `words`, `reading_minutes`, `fk_grade`, and `cat_<category>` (True if that CCPA category is collected). `collection_items.csv` (not in git) lists each company × item with its context (`sentence` / `section` / `table`, or `legal_list`), the sentence it came from, `kind` (`statement`, `example`, or `legal_list`) and `counted` (False for items named only in pasted legal text). `shared_policies.csv` lists brands measured through a parent's policy.
