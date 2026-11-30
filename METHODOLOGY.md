# Methodology

This document covers the details behind the README: how companies are sampled, how "overreach" is measured, how features are extracted, and how the extraction is validated.

## 1. Sampling

The seed list (`src/01_build_companies.py`) is built tier by tier toward fixed targets:

| Tier | Meaning | Target | Current |
| :--- | :--- | ---: | ---: |
| Tier 1 | Physical goods and food: products that do not need internet surveillance to work | 150 | 150 |
| Tier 2 | Everyday retail and services | 200 | 193 |
| Tier 3 | Digital platforms where high data use is expected (control group) | 150 | 150 |

Two sources fill each tier:

1. **Curated brands** ([`data/curated_brands.csv`](data/curated_brands.csv), ~430 rows). These are the brands people actually use: smart kitchen and home devices, wearables, fast food chains, automakers, retailers, grocers, telecoms, airlines, social, streaming, fintech, health and AI apps. Curated brands always take priority.
2. **S&P 500 and S&P 400 constituents** from Wikipedia, used only to top up a tier that is short. Only GICS sub-industries that sell directly to consumers are kept (restaurants, retailers, airlines, telecom, packaged food, ...). Business-to-business sub-industries (regional banks, biotech, life sciences tools, insurance brokers, REITs) are excluded.

**Deduplication.** Names are normalized (lowercased, punctuation and corporate suffixes like *Inc.* / *Corporation* removed). An explicit `ALREADY_COVERED` list removes S&P parents of curated brands (e.g. *Yum! Brands* for Taco Bell / KFC / Pizza Hut) and official names that differ from the consumer brand (e.g. *Chipotle Mexican Grill*).

**One row per privacy policy (known gap).** Some curated brands share a parent policy (e.g. Venmo / PayPal, Hulu / Disney+). After URL discovery, rows that resolve to the same policy URL should be merged or flagged so a single policy isn't counted twice.

Possible further sources: NRF Top 100 Retailers, QSR Magazine Top 50, top free U.S. App Store / Google Play apps, the Tranco top-sites list.

## 2. URL Discovery

`src/02_discover_urls.py` runs two web searches per company (via the `ddgs` metasearch library, trying Bing, then Google, then its automatic backend, since individual engines often refuse automated queries for a while):

* `"{company} official privacy policy"`
* `"{company} California notice at collection privacy"`

The top 10 results for each are scored, and the highest-scoring URL is kept if its score is above 0.

**Domain match.** Each URL's domain is classified against the company name:

| Match | Rule | Example | Score |
| :--- | :--- | :--- | ---: |
| `strong` | Domain equals the compact name, its first distinctive word, a parenthetical alias, or a close prefix | `dominos.com` for *Domino's Pizza*; `facebook.com` for *Meta (Facebook/Instagram)* | +40 |
| `weak` | Domain contains the name plus other words | `dominospizzaenterprises.com` (the Australian company) | +10 |
| `none` | No overlap | | −20 |

If `official_domain` is filled in for a brand in `data/curated_brands.csv`, only URLs on that registered domain are accepted. This is the fix for brands whose domain doesn't resemble their name (e.g. `aa.com` for American Airlines).

**Other signals:**

| Signal | Score |
| :--- | ---: |
| `privacy` in path | +25 |
| `policy` / `notice` / `legal` in path | +10 |
| State notice search: `california` / `ccpa` / `cpra` / `state` in path | +35 (required) |
| Main site (`www.` or no subdomain) | +5 |
| `/en-us/` or `/us/` locale path | +5 |
| News, blog, press, article, or form paths | −25 |
| PDF | −10 |
| Non-U.S. country TLD (`.com.au`, `.co.uk`, `.ca`, ...) | −40 |
| Locale subdomain or path (`es.ford.com`, `/gb/en/`) | −30 |
| Not the consumer notice: job applicant, employee, vendor, investor pages; `jobs.`, `press.`, `blog.` subdomains | −40 |
| Third-party site (Wikipedia, news, review sites, app stores, policy generators), unless it is the company's own domain | reject |
| User-generated content on the company's domain (forum threads, Q&A) | reject |

A row is flagged `needs_manual_review` if no main policy was found, its score is under 40, or its domain match isn't `strong`. The fix for a flagged row is to fill in `official_domain` and rerun that company. The script saves a checkpoint every 25 companies and resumes from it. A company whose searches fail on every backend is not recorded, so a later run retries it. After 3 failures in a row the run stops, since that usually means the engines are rate-limiting.

The scoring rules are covered by offline tests in [`tests/test_scoring.py`](tests/test_scoring.py), including the wrong matches from early test runs (Domino's matching the Australian company, Ford matching a Spanish subdomain, a job-applicant notice, a Reddit thread).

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
