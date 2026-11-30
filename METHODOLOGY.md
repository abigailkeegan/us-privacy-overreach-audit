# Methodology

This document covers the details behind the README: how companies are sampled, how "overreach" is measured, how features are extracted, and how the extraction is validated.

## 1. Sampling

The seed list (`src/01_build_companies.py`) combines two sources:

1. **A curated list of everyday consumer brands.** These are smart appliances, wearables, fast food, automotive, and popular apps chosen because they contrast simple products with potentially heavy data collection.
2. **Consumer-facing S&P 500 and S&P 400 companies** from Wikipedia's constituent tables, filtered to the GICS sectors Consumer Discretionary, Consumer Staples, Communication Services, Financials, and Health Care.

Each company is tagged with a **Product Utility Tier**:

| Tier | Meaning |
| :--- | :--- |
| Tier 1 | Physical goods and food: products that do not need internet surveillance to work |
| Tier 2 | Everyday retail and services |
| Tier 3 | Digital platforms where high data use is expected (control group) |

Future sources to reach ~500: NRF Top 100 Retailers, QSR Magazine Top 50, top free U.S. App Store / Google Play apps, and the Tranco top-sites list filtered to U.S. consumer brands.

## 2. URL Discovery

`src/02_discover_urls.py` runs two DuckDuckGo searches per company:

* `"{company} official privacy policy"`
* `"{company} California notice at collection privacy"`

Candidate URLs are scored with simple heuristics:

| Signal | Score |
| :--- | ---: |
| Company name token in domain | +30 |
| `privacy` in path | +25 |
| `policy` / `notice` / `legal` in path | +10 |
| `california` / `ccpa` / `cpra` / `state` in path (state notice search only) | +35 |
| `/news/`, `/blog/`, `/press/`, `/article/` in path | −25 |
| PDF | −10 |
| Blocked domain (Wikipedia, Reddit, news sites, policy generators) | −100 |

Rows with a main-policy score under 40 are flagged `needs_manual_review`. The script saves a checkpoint every 25 companies and resumes from it.

## 3. Scraping (planned)

* **Playwright**, run from a U.S. IP address, so the scraper sees the U.S. version of each policy.
* **Accordion expansion:** many policies (Keurig's included) hide sections in collapsed accordions, so a JavaScript snippet expands `[aria-expanded="false"]`, `<details>`, and `.accordion-collapse` elements before the text is extracted.
* **Clean text:** `trafilatura` / BeautifulSoup to strip navigation and footers, keeping `<h2>`/`<h3>` headers as Markdown so section context is preserved.
* **Fallback:** Wayback Machine CDX API for sites behind aggressive bot protection.
* **Provenance:** for every document, log the UTC timestamp, resolved URL, and SHA-256 of the raw HTML.

## 4. Feature Extraction (planned)

A two-stage funnel keeps LLM cost low:

**Stage 1 — local, no API cost**
* Word count, reading time (~200 wpm), Flesch-Kincaid grade (`textstat`).
* Regex flags: `session replay`, `keystroke`, `biometric`, `data broker`, `Global Privacy Control`, `arbitration`, `Do Not Sell or Share`.
* Retrieve only relevant paragraphs (collection, sharing/selling, tracking technologies, state rights) with a small embedding model such as `BAAI/bge-small-en-v1.5`.

**Stage 2 — structured LLM extraction**
* A Pydantic schema enforces one of four states (0 none, 1 collected, 2 shared, 3 sold) for each of ~15 data categories.
* Each value is returned with an `evidence_quote`, so every score can be traced to a sentence in the policy.
* Extra fields: rights granted to all U.S. residents vs. specific states only, GPC honoring, AI-training use, mandatory arbitration.

## 5. Privacy Overreach Index (POI)

1. **Functional baseline.** Each product category gets the data it actually needs to work. A coffee maker needs account, shipping, and brew settings, not biometrics or keystroke logs.
2. **Extraction score.** Weighted sum of the 0–3 states across data categories, with more sensitive categories (biometrics, precise location, protected demographics, session replay) weighted higher.
3. **Overreach.** The extraction score minus the category baseline, normalized. Low-utility products with high extraction scores rank highest.

Exact weights will be recorded here once fixed.

## 6. Validation (planned)

Hand-label 20–25 policies, stratified by tier, and report precision / recall / F1 for the pipeline per data category:

| Field | Precision | Recall | F1 |
| :--- | ---: | ---: | ---: |
| *tbd* | | | |

## 7. Analysis Plan

* **Absurdity quadrant:** product utility (x) vs. extraction score (y), with outliers labeled.
* **Visualizer heatmap:** brands × data types, colored by none / collected / shared / sold.
* **Readability vs. selling:** Mann-Whitney U test of reading grade between companies that sell data and those that don't.
* **Third-party network:** bipartite graph of brands → named ad-tech / data brokers (`networkx`), with centrality to find the dominant data aggregators.
