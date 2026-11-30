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
| `privacy_policy_url` | `str` | Best-scoring general privacy policy URL (empty if none scored above 0). |
| `main_confidence` | `int` | Heuristic score for `privacy_policy_url`. |
| `main_domain_match` | `str` | `strong`, `weak`, or `none`: how well the URL's domain matches the company. |
| `state_notice_url` | `str` | Best-scoring California / U.S. state notice URL (empty if same as main policy). |
| `state_confidence` | `int` | Heuristic score for `state_notice_url`. |
| `state_domain_match` | `str` | `strong`, `weak`, or `none`. |
| `needs_manual_review` | `bool` | `True` if the main URL is missing, scored under 40, or isn't a `strong` domain match. |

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
