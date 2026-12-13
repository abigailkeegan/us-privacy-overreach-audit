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

## `shared_policies.csv` (hand-maintained)

Brands measured through another company's privacy policy (the brand's privacy link leads to its parent's
policy). The brand is dropped from the measures so the policy counts once; this list keeps the pairs for the
write-up. Columns: `brand`, `brand_tier`, `brand_sub_sector`, `policy_owner`, `owner_tier`, `policy_url`,
`how_found`, `checked_on`.

## `data_items.csv`

The lexicon of specific data items: `item`, `category` (one of the 21 CCPA categories, or `Other`), `pattern` (case-insensitive regular expression).

## `collection_metrics.csv`

One row per company (`src/05_collection_metrics.py`): `company`, `utility_tier`, `has_state_notice`, `breadth`, `sensitive_breadth`, `items`, `items_strict`, `sensitive_items`, `sensitive_items_strict`, `other_items`, `source_direct`, `source_automatic`, `source_third_party`, `source_data_broker`, `words`, `reading_minutes`, `fk_grade`, and `cat_<category>` (True if that CCPA category is collected). `collection_items.csv` (not in git) lists each company × item with its context (`sentence` / `section` / `table` / `lead_in`; `tracking` for a "we use cookies…" sentence, which counts for the tracking items only; or `legal_list`), the sentence it came from, `kind` (`statement`, `example`, or `legal_list`) and `counted` (False for items named only in pasted legal text). `shared_policies.csv` lists brands measured through a parent's policy. `collection_missed.csv` (not in git) lists items whose words appear in a policy but weren't counted, the pool for the recall estimate (`--kind missed`).

## `analysis/` (stage 6)

Written by `src/06_analysis.py`: `tier_summary.csv` (medians with bootstrap 95% intervals per tier), `tier_models.csv`
(tier differences from the regression models, per measure and sample), `category_by_tier.csv` (share of companies naming
each CCPA category, per tier, with adjusted p-values) and `outliers.csv` (companies furthest above or below what their
policy length predicts).
