# What's in the Data Files

The files are grouped by the step that makes them. The [README](../README.md) describes the steps and explains tiers, items, categories and state notices.

## `curated_brands.csv` (Input, Hand-Maintained):

500 rows, one per brand.

| Column | Description |
| :--- | :--- |
| `company` | Brand name. |
| `sub_sector` | Type of business, such as `Smart Kitchen` or `Fast Food`. |
| `utility_tier` | `Tier 1a`, `Tier 1b`, `Tier 2` or `Tier 3`. |
| `official_domain` | Optional. The web address step 2 must match, such as `aa.com`. |
| `regulated_exemption` | `partial` if a federal law exempts part of the company's data from California's law, otherwise `none`. |

## `companies_seed_500.csv` (Step 1):

517 rows, one per company. The columns above, plus `source` (`curated` or `S&P 500/400`). Companies from the S&P lists have the lists' industry label as `sub_sector`.

## `companies_urls_500.csv` (Step 2):

517 rows, one per company. The columns from step 1, plus:

| Column | Description |
| :--- | :--- |
| `homepage_url` | Homepage, after redirects. |
| `wikidata_id` | The Wikidata entry the homepage came from, if any. |
| `homepage_source` | `wikidata`, `wikidata_low_notability`, `wikidata_weak_match`, `official_domain` or `guessed`. |
| `homepage_status` | HTTP status, or `blocked`, `unreachable`, `robots_disallowed` or `no_homepage`. |
| `privacy_policy_url`, `state_notice_url` | The links found, or empty. A state notice can be a section of a page (`#california`). |
| `discovery_method` | `website`, `website_common_path`, `website_rendered` (controlled browser), `wayback` (archived copy), `search`, `manual` (from `url_review.csv`), or empty. |
| `retried` | Whether the company has had its second try. |
| `search_score` | How well the page matched, for web search results only. |
| `main_domain_match` | `strong` if the policy is on the homepage's domain, otherwise `strong`, `weak` or `none` against the company's name. |
| `manual_state_checked` | Whether step 2 has looked for a state notice inside a policy I corrected by hand. |
| `needs_manual_review` | Whether the row needs checking by hand. |

## `url_review.csv` (Input, Hand-Maintained):

176 rows, one per company. These are my decisions on doubtful links, and step 2 applies them on every run.

| Column | Description |
| :--- | :--- |
| `company` | Brand name. |
| `privacy_policy_url`, `state_notice_url`, `discovery_method` | What step 2 had found, for reference. |
| `concern` | Why the link looks doubtful. |
| `corrected_privacy_policy_url` | The right link, or blank to confirm the one found. |
| `corrected_state_notice_url` | The same, or `none` to remove a wrong one. |
| `reviewed` | `yes` once decided. Other rows are ignored. |

## `scrape_manifest.csv` (Step 3):

738 rows, one per document.

| Column | Description |
| :--- | :--- |
| `company`, `utility_tier` | The company and its tier. |
| `doc_type` | `policy` or `state_notice`. |
| `url`, `final_url` | The link opened, and where it ended up. |
| `page_key` | Short code for the page, shared by documents on the same page. |
| `method` | `rendered` (controlled browser), `direct` (plain request), `pdf`, `wayback`, `manual` (saved by hand), `polipy` (fetched with PoliPy, saved in `data/manual_pages/polipy/`), `unavailable` (skipped, see `unavailable_documents.csv`) or `failed`. |
| `quality` | `ok`, `short` (under 1,000 words) or `off_topic`. Only `ok` rows are measured. |
| `http_status`, `error` | Status of the successful download, or what each method returned if all failed. |
| `fetched_at_utc` | When the page was downloaded or saved. |
| `wayback_snapshot` | Link to the archived copy, if one was used. |
| `sha256_raw` | Fingerprint of the original file, which changes if the file does. |
| `raw_path`, `text_path` | The original file and its extracted text (not in git). |
| `section_found` | For a link to a section, whether that section was found. If not, the whole page is used. |
| `words` | Words in the extracted text. |

## `shared_policies.csv` (Hand-Maintained):

Seven rows, one for each brand dropped because it uses another company's policy. Columns: `brand`, `brand_tier`, `brand_sub_sector`, `policy_owner`, `owner_tier`, `policy_url`, `how_found`, `checked_on`.

## `unavailable_documents.csv` (Input, Hand-Maintained):

20 rows, one for each document that couldn't be retrieved or was dropped. Step 3 skips them.

| Column | Description |
| :--- | :--- |
| `company` | Brand name. |
| `doc_type` | `policy` or `state_notice`. |
| `reason` | Why it was left out, such as a shared policy or a page that wouldn't load. |
| `checked_on` | When I checked. |

## `app_loyalty.csv` (Input, Hand-Marked):

506 rows, one per measured company. Step 5 uses these to see whether having an app or a rewards program explains some of the difference between tiers.

| Column | Description |
| :--- | :--- |
| `company` | Brand name. |
| `has_app` | Whether the company has its own app for customers. |
| `has_loyalty` | Whether the company has its own rewards program. |

## `data_items.csv` (Input):

The 136 items. Columns: `item`, `category`, and `pattern`, the wording that identifies the item, written as a regular expression.

## `collection_metrics.csv` (Step 4, Not in Git):

506 rows, one per measured company.

| Column | Description |
| :--- | :--- |
| `company`, `utility_tier` | The company and its tier. |
| `has_state_notice` | Whether a state notice was found. |
| `items`, `sensitive_items` | How many items, and how many in sensitive categories. |
| `items_strict`, `sensitive_items_strict` | The same, leaving out items named only as examples of a category. |
| `breadth`, `sensitive_breadth` | How many categories, and how many sensitive ones. |
| `other_items` | Items that don't fit any category. |
| `source_direct`, `source_automatic`, `source_third_party`, `source_data_broker` | Whether data comes from you, automatically, from other companies, or from companies that sell personal data. |
| `words`, `reading_minutes` | Length of the text, and reading time at 200 words a minute. |
| `fk_grade` | Reading level as a U.S. school grade (Flesch–Kincaid). |
| `cat_<category>` | One column per category: whether the policy says it's collected. |

## `collection_items.csv` (Step 4, Not in Git):

About 17,000 rows, one for each item found for each company.

| Column | Description |
| :--- | :--- |
| `company`, `item`, `category` | What was found, and for whom. |
| `context` | Where it was found: `sentence`, `section` (under a heading), `table`, `lead_in` (a list after an introduction), `tracking` (a "we use cookies" sentence) or `legal_list` (copied from the law). |
| `evidence` | The text it came from. |
| `kind` | `statement`, `example` (of a category) or `legal_list`. |
| `counted` | False for items that appear only in text copied from the law. |

## `collection_missed.csv` (Step 4, Not in Git):

About 5,000 rows, one for each item mentioned in a company's documents but not counted, with the same columns as `collection_items.csv` plus `mentions`, the number of times the wording appears. Samples from this file show how much the program misses.

## `analysis/` (Step 5, Not in Git):

A p-value is the chance of seeing a difference at least this big if there were really no difference. A 95% range is where the true figure probably falls.

### `tier_summary.csv`:

Four rows, one per tier.

| Column | Description |
| :--- | :--- |
| `tier`, `n` | The tier, and how many companies are in it. |
| `median_words` | Median policy length in words. |
| `<count>_median` | The median of each count, such as `items_median`. |
| `<count>_ci_low`, `<count>_ci_high` | The 95% range for that median. |

### `tier_models.csv`:

78 rows. Each one compares a tier with Tier 1a on one count, after accounting for policy length, having a state notice and being partly exempt.

| Column | Description |
| :--- | :--- |
| `sample` | The version of the comparison: `all`, `excluding partly exempt`, `tier 1a without borderline connected brands`, `counting legal-list items` or `with app and rewards flags`. |
| `measure` | The count being compared, such as `items`. |
| `tier` | The tier being compared with Tier 1a. |
| `difference_vs_1a` | How many more the tier lists than Tier 1a. Negative means fewer. |
| `ci_low`, `ci_high` | The 95% range for that difference. |
| `p` | The p-value for that difference. |
| `poisson_ratio`, `poisson_p` | A second check using a model made for counts. A ratio of 1.2 means 20% more than Tier 1a. |
| `joint_tier_p` | One p-value for all the tiers together: is there any difference between them? |
| `log_words_coef` | How much the count goes up with length, for each step of 1 in the natural log of the word count. |
| `r2` | How much of the variation between companies the comparison explains, from 0 to 1. |
| `n` | How many companies were compared. |
| `has_app_coef`, `has_loyalty_coef` | How many more are listed by companies with an app or a rewards program. Only filled in for `with app and rewards flags`. |

### `category_by_tier.csv`:

22 rows, one per category.

| Column | Description |
| :--- | :--- |
| `category` | The category. |
| `Tier 1a`, `Tier 1b`, `Tier 2`, `Tier 3`, `overall` | The share of companies that list it, from 0 to 1. |
| `p` | The p-value for a difference between the tiers. |
| `p_adjusted` | The same, adjusted because testing 22 categories makes a chance result more likely. |

### `outliers.csv`:

60 rows. These are the companies that list far more or fewer items than we would expect from their policy's length and whether they have a state notice.

| Column | Description |
| :--- | :--- |
| `measure` | `items` or `items_strict`. |
| `group` | `above, all tiers`, `above, everyday products (1a/1b)` or `below, all tiers`. |
| `company`, `tier`, `sub_sector` | The company, its tier and its type of business. |
| `items` | The company's count for that `measure`. |
| `words` | Policy length in words. |
| `predicted` | The count we would expect. |
| `residual` | The actual count minus the expected one. |
