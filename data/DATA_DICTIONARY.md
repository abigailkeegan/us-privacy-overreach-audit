# Data Dictionary

## `curated_brands.csv` (input, hand-maintained)

| Column | Type | Description |
| :--- | :--- | :--- |
| `company` | `str` | Consumer brand name. |
| `sub_sector` | `str` | Category (e.g. `Smart Kitchen`, `Fast Food`, `Fintech`). |
| `utility_tier` | `str` | `Tier 1`, `Tier 2`, or `Tier 3`. |

## `companies_seed_500.csv` (stage 1)

| Column | Type | Description |
| :--- | :--- | :--- |
| `company` | `str` | Consumer brand or parent company name. |
| `sub_sector` | `str` | Curated category, or GICS sub-industry for S&P constituents. |
| `utility_tier` | `str` | `Tier 1` (physical goods / food), `Tier 2` (retail / services), `Tier 3` (digital). |
| `source` | `str` | `curated` or `S&P 500/400`. |

## `companies_urls_500.csv` (stage 2)

All stage 1 columns, plus:

| Column | Type | Description |
| :--- | :--- | :--- |
| `privacy_policy_url` | `str` | Best-scoring general privacy policy URL (empty if none scored above 0). |
| `main_confidence` | `int` | Heuristic score for `privacy_policy_url`. |
| `state_notice_url` | `str` | Best-scoring California / U.S. state notice URL (empty if same as main policy). |
| `state_confidence` | `int` | Heuristic score for `state_notice_url`. |
| `needs_manual_review` | `bool` | `True` if the main URL is missing or scored under 40. |

## `us_privacy_index_500.csv` (final, planned)

| Column | Type | Description |
| :--- | :--- | :--- |
| `company` | `str` | Brand name. |
| `sub_sector` | `str` | Category. |
| `utility_tier` | `str` | Product Utility Tier. |
| `word_count` | `int` | Combined words of general policy and state notice. |
| `fk_grade` | `float` | Flesch-Kincaid grade level. |
| `geo_precise` | `int` | `0` none, `1` collected, `2` shared, `3` sold. |
| `biometrics` | `int` | `0` none, `1` collected, `2` shared, `3` sold. |
| `protected_demographics` | `int` | `0` none, `1` collected, `2` shared, `3` sold. |
| `browsing_history` | `int` | `0` none, `1` collected, `2` shared, `3` sold. |
| `session_replay` | `bool` | Policy discloses keystroke / mouse-movement recording. |
| `data_brokers` | `bool` | Company buys supplemental consumer data from third parties. |
| `rights_all_us` | `bool` | Deletion / opt-out rights offered to all U.S. residents, not only specific states. |
| `overreach_score` | `float` | Normalized gap between extraction score and the category's functional baseline. |
