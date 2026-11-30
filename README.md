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

**N = 493 U.S. consumer-facing brands**, stratified into three **Product Utility Tiers**:

| Tier | Description | Examples | N |
| :--- | :--- | :--- | ---: |
| **Tier 1** — Low digital utility | Smart appliances, wearables, fast food, automotive | Keurig, iRobot, McDonald's, Ford | 150 |
| **Tier 2** — Everyday retail & services | Grocery, pharmacy, big-box retail, telecom, airlines, hotels, banks | Walmart, CVS, Kroger, Verizon | 193 |
| **Tier 3** — Digital, high-utility baseline | Social media, streaming, fintech, mobility, health apps | TikTok, Spotify, Venmo, Uber | 150 |

Most companies come from a hand-curated list ([`data/curated_brands.csv`](data/curated_brands.csv)); consumer-facing S&P 500/400 companies top up any tier that falls short.

Tier 3 is the control group: high data collection is expected there. The interesting cases are Tier 1 products that collect like Tier 3 platforms.

### Pipeline

| Stage | Script | Status |
| :--- | :--- | :--- |
| 1. Build stratified company list | [`src/01_build_companies.py`](src/01_build_companies.py) | ✅ Implemented |
| 2. Discover privacy policy + state notice URLs | [`src/02_discover_urls.py`](src/02_discover_urls.py) | ✅ Implemented |
| 3. Scrape policies (Playwright, accordion expansion, Wayback fallback) | `src/03_scrape_policies.py` | 🔜 Planned |
| 4. Extract features (readability, regex flags, LLM extraction) | `src/04_extract_features.py` | 🔜 Planned |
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

python src/01_build_companies.py   # -> data/companies_seed_500.csv
python src/02_discover_urls.py     # -> data/companies_urls_500.csv (~40 min, resumable)

pytest tests                       # offline tests for URL scoring
```

After stage 2, filter `data/companies_urls_500.csv` for `needs_manual_review == True`. For each flagged brand, add its `official_domain` to `data/curated_brands.csv`, then rerun stages 1 and 2 for those rows.

---

## 6. Roadmap

- [x] Stratified company seed list
- [x] Automated privacy policy / state notice URL discovery
- [x] Rebalanced company list: 150 / 193 / 150 across tiers
- [ ] Async Playwright scraper with accordion expansion and Wayback Machine fallback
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
│   └── companies_seed_500.csv  # Stage 1 output
├── src/
│   ├── common.py           # Shared name-normalization helpers
│   ├── purpose_map.py      # Applies purpose_map.csv to purpose phrases
│   ├── 01_build_companies.py
│   └── 02_discover_urls.py
├── tests/
│   ├── test_scoring.py     # Offline tests for URL scoring
│   └── test_purpose_map.py # Tests for purpose classification
├── notebooks/              # Analysis (planned)
└── figures/                # Charts embedded in this README (planned)
```
