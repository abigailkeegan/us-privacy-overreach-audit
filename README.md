# It's Just a Coffee Maker: Quantifying "Privacy Overreach" Across 500 U.S. Consumer Brands

An applied NLP audit comparing what everyday American products actually do for consumers against the personal data their privacy policies say they collect, share, and sell.

> **Status: work in progress.** The company list and URL discovery stages are implemented. Scraping, feature extraction, and analysis are planned (see [Roadmap](#6-roadmap)). Findings below are placeholders until the pipeline has run.

<!-- ![Absurdity Quadrant Scatter Plot](figures/overreach_quadrant.png) -->

## TL;DR (Key Findings)

*To be filled in once the analysis is complete.*

* **Low-utility products and surveillance:** X% of physical appliances and fast-food apps collect precise geolocation, biometric identifiers, or keystroke-level session replay data.
* **The state-by-state rights gap:** Y% of companies disclose data sales in their California Notice at Collection; Z% restrict deletion and opt-out rights to residents of states with comprehensive privacy laws.
* **Readability as a barrier:** The median policy runs X,XXX words at a grade XX reading level (about XX minutes to read).

---

## 1. Motivation & Research Questions

Americans agree to privacy policies not just for social media, but to brew coffee, order fast food, or start their cars. The U.S. has no single federal privacy law; consumers face a patchwork of state laws (California's CCPA/CPRA, Virginia's VCDPA, Texas's TDPSA, and others).

This project was inspired by the Reject Convenience video [*"It's a coffee maker. How bad could it be?"*](https://www.youtube.com/watch?v=LekFVRfbmgQ), which manually audits Keurig's privacy policy. The goal here is to scale that manual audit to hundreds of brands, measuring overreach from what each company's own policy says it does with your data.

Questions:

1. **The overreach gap:** How much data do everyday products say they use for something other than delivering the product (advertising, marketing, sale), and how does that compare across simple products and digital platforms?
2. **Collection vs. monetization:** What share of everyday brands merely *collect* data versus *share* or *sell* it to ad-tech networks and data brokers?
3. **Hidden surveillance mechanics:** How common are session replay (keystroke and mouse logging), biometric collection, and third-party data broker enrichment in ordinary retail and IoT policies?
4. **Rights by state:** Do companies extend deletion and opt-out rights to all Americans, or only to residents of states that require it?

---

## 2. Data & Pipeline

### Sample

**N = 517 U.S. consumer-facing brands**, in four tiers set by an observable rule about the product:

| Tier | Rule | Examples | N |
| :--- | :--- | :--- | ---: |
| **Tier 1a** — Offline products & food | The product doesn't connect to the internet | Keurig, KitchenAid, LEGO, McDonald's | 90 |
| **Tier 1b** — Connected devices & cars | The product connects to the internet as standard | Ring, Peloton, Oura, Ember mug, Tesla | 87 |
| **Tier 2** — Retail & in-person services | You buy goods or an offline service | Walmart, Kroger, Delta, Great Clips | 187 |
| **Tier 3** — Online services | The product is the app or website | TikTok, Netflix, Venmo, Uber | 153 |

Banks, insurers, health plans, and credit bureaus are excluded: federal law exempts most of their data from the California disclosures this project relies on. Partly exempt companies (fintech, telehealth, pharmacies) are kept but flagged.

Tier 3 is the comparison group: data use is expected there. The question is how close a coffee maker or a burger chain, products that don't even connect to the internet, come to it.

### Pipeline

| Stage | Script | Status |
| :--- | :--- | :--- |
| 1. Build stratified company list | [`src/01_build_companies.py`](src/01_build_companies.py) | ✅ Implemented |
| 2. Discover privacy policy + state notice URLs (company website via Wikidata, search fallback) | [`src/02_discover_urls.py`](src/02_discover_urls.py) | ✅ Implemented |
| 3. Scrape policies (Playwright, accordion expansion, Wayback fallback) | [`src/03_scrape_policies.py`](src/03_scrape_policies.py) | ✅ Implemented |
| 4. Extract features: rule-based baseline (readability, CCPA tables, flags) | [`src/04_extract_rules.py`](src/04_extract_rules.py) | 🧪 Pilot |
| 4. Extract features: classic NLP + small local models (no LLM) | [`src/04_extract_nlp.py`](src/04_extract_nlp.py) | 🧪 Pilot |
| 4. Extract features: LLM structured extraction (Claude) | [`src/04_extract_llm.py`](src/04_extract_llm.py) | 🧪 Pilot |
| 5. How much data is collected (breadth, items, sensitive data) | [`src/05_collection_metrics.py`](src/05_collection_metrics.py) | ✅ Implemented |
| 4b. Validate extraction against hand labels | [`src/evaluate_extraction.py`](src/evaluate_extraction.py) | 🧪 Labeling |
| 5. Analysis & figures | `notebooks/` | 🔜 Planned |

For each company the pipeline collects **two documents**: the general privacy policy and the California / U.S. state "Notice at Collection". State notices are often structured tables that state plainly what is *sold* versus *shared*, which makes extraction more precise.

### How overreach is measured

The project doesn't decide what a product "needs". It extracts what each company **says** it does:

* **Which data it collects**, using the legal categories in California's privacy law (identifiers, precise geolocation, biometrics, browsing activity, inferences, ...), including the categories the law defines as *sensitive*.
* **Why it collects each one**, using the purposes the policy itself lists, grouped into **Deliver** (provide the product, process orders, support, security), **Improve** (analytics, research), and **Monetize** (advertising, marketing, sale, sharing with data brokers).
* **Whether it sells or shares it**, using the legal definitions companies must disclose against.
* **Specific practices**: session replay (keystroke recording), buying data from data brokers, AI training, sensors on the device.

**Overreach = data the company itself says it uses for something other than delivering the product.** Every number is a count, not a weighted score, and every claim links to the sentence in the policy it came from.

See [METHODOLOGY.md](METHODOLOGY.md) for the full extraction design, the purpose mapping, and the validation plan.

---

## 3. Key Findings

*Placeholders: one subsection per research question, each led by a chart.*

### Finding 1: Smart appliances and fast food vs. social media
*(`figures/sector_heatmap.png`: brands × data categories, sorted from simplest product to most digital, colored by none / collected / disclosed / shared / sold.)*

### Finding 2: Session replay and data broker enrichment in retail
*(`figures/surveillance_mechanics_bar.png`)*

### Finding 3: Policy length vs. data monetization
*(`figures/readability_vs_selling.png`, with test result, e.g. Mann-Whitney U.)*

### Finding 4: State-by-state rights
*(Stacked bar: share of companies granting rights to all U.S. residents vs. only specific states.)*

---

## 4. Limitations & Ethics

* **Policy text vs. technical reality:** This audits what companies *claim the right to do* in their policies, not what their apps actually transmit.
* **Point-in-time snapshot:** Policies are scraped from U.S. IP addresses at a single point in time; companies update disclosures often.
* **Parent vs. brand policies:** Some brands share a parent company's policy (e.g. Taco Bell under Yum! Brands), so one policy may cover many products.
* **Polite scraping:** Requests are rate-limited, and archived snapshots are used where sites block automated access.

---

## 5. Reproducing This Project

```bash
git clone https://github.com/abigailkeegan/us-privacy-overreach-audit.git
cd us-privacy-overreach-audit
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium         # headless browser for JavaScript-built pages
python -m spacy download en_core_web_sm  # English parser for the non-LLM extractor
cp .env.example .env                # optional: add a BRAVE_API_KEY for the search fallback

python src/01_build_companies.py   # -> data/companies_seed_500.csv
python src/02_discover_urls.py     # -> data/companies_urls_500.csv (resumable; --no-search skips the search fallback)

python src/03_scrape_policies.py   # -> data/scrape_manifest.csv + data/policies/*.md (~45 min, resumable)
python src/03_scrape_policies.py --list-manual   # pages sites refuse to serve: save them by hand (data/manual_pages/README.md)
python src/03_scrape_policies.py --reextract     # redo text extraction from saved pages, no refetch

pytest tests                       # offline tests
```

After stage 2, filter `data/companies_urls_500.csv` for `needs_manual_review == True`. For each flagged brand, add its `official_domain` to `data/curated_brands.csv`, then rerun stages 1 and 2 for those rows.

---

## 6. Roadmap

- [x] Stratified company seed list
- [x] Automated privacy policy / state notice URL discovery
- [x] Rebalanced company list: 150 / 193 / 150 across tiers
- [x] Refined sample for the purpose-based measure: exempt sectors removed, Tier 1 split into offline (1a) and connected (1b), 517 companies
- [x] Privacy policy URL for all 517 companies (website, browser, archive, Brave Search)
- [ ] Manually review 15 doubtful URLs in `data/url_review.csv`
- [ ] Group brands that share one privacy policy after URL discovery
- [x] Async Playwright scraper with accordion expansion and Wayback Machine fallback
- [ ] Readability metrics and regex keyword flags
- [ ] Pydantic schema + LLM extraction with evidence quotes
- [ ] Hand-labeled validation set (20–25 policies) with precision / recall
- [x] Overreach measure based on companies' stated purposes (see METHODOLOGY.md §5)
- [x] Draft purpose map (`data/purpose_map.csv`), 46 patterns with tests
- [ ] Verify CCPA citations in the purpose map
- [ ] Figures: heatmap, "what you get vs. what they get" cards
- [ ] Optional: consumer expectation survey
- [ ] Interactive lookup table (Streamlit or GitHub Pages)

## Repository Layout

```
.
├── README.md               # This report
├── METHODOLOGY.md          # Index definition, extraction design, validation
├── requirements.txt
├── data/
│   ├── DATA_DICTIONARY.md  # Column definitions
│   ├── curated_brands.csv  # Hand-curated consumer brands (input)
│   ├── purpose_map.csv     # Purpose phrase -> Deliver / Improve / Monetize
│   ├── url_review.csv      # Manual decisions on doubtful policy URLs
│   └── companies_seed_500.csv  # Stage 1 output
├── src/
│   ├── common.py           # Shared name and domain helpers
│   ├── website_discovery.py # Finds policies from company websites (Wikidata + footer links)
│   ├── purpose_map.py      # Applies purpose_map.csv to purpose phrases
│   ├── 01_build_companies.py
│   ├── 02_discover_urls.py
│   └── 03_scrape_policies.py
├── tests/
│   ├── test_scoring.py     # Offline tests for search-result scoring
│   ├── test_website_discovery.py # Offline tests for website discovery
│   ├── test_purpose_map.py # Tests for purpose classification
│   └── test_scraper.py     # Tests for text and section extraction
├── notebooks/              # Analysis (planned)
└── figures/                # Charts embedded in this README (planned)
```
