# It's Just a Coffee Maker: Quantifying "Privacy Overreach" Across 500 U.S. Consumer Brands

An applied NLP audit comparing what everyday American products actually do for consumers against the personal data their privacy policies say they collect, share, and sell.

> **Status:** the pipeline has run on 506 companies, and the first findings below are measured. The purpose, sharing and state-rights questions (2–4) were set aside to keep this a one-person project; see [Roadmap](#6-roadmap).

![Tier differences after controlling for policy length](figures/tier_effects.png)

## Summary of findings

All numbers describe what privacy policies **say** a company collects or may collect, not what it actually collects.

* **A coffee maker's policy claims at least as much as an app's.** Companies selling offline products and food (tier 1a) name a median of 31 kinds of data, against 32 for online services (tier 3). Counting only direct statements ("we collect your email address"), no tier differs from tier 1a once policy length is controlled for (joint test p = 0.47). Counting company-chosen examples too, online services and connected devices name about 2 *fewer* items than tier 1a (p = 0.06; 0.05 for online services when tier 1a's borderline smart-kitchen and appliance brands are left out), because offline-product and food companies list more examples in their California tables. Either way, everyday products don't name less.
* **Policy length predicts more than product type.** Each doubling of a policy's length goes with about 7 more data items named, in every tier.
* **Online services and retailers may name slightly more *sensitive* data**, about 0.7 more sensitive items than tier 1a after controlling for length (p ≈ 0.03–0.05 for tiers 2 and 3), but this is fragile: without tier 1a's borderline connected brands it holds only for direct statements (p = 0.04), not for all items named (p = 0.09). The clearest category differences are government IDs (27% of tier 1a vs. 52–55% of tiers 2–3) and message contents (34% of online services vs. ≤14% elsewhere).
* **Two in three offline-product and food brands say they may collect precise geolocation** (61 of 88), no fewer than online services (54%). Precise geolocation was 12/12 correct in the sensitive-data spot-check.
* **Length and reading level:** the median policy (with its state notice, counted once) runs 6,906 words at a grade 16 reading level, about 35 minutes to read.

The measures were hand-checked on 259 sampled hits; the precision to report is 94% (95% CI 84–98%). See [METHODOLOGY.md](METHODOLOGY.md) §5a.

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
| 6. Analysis & figures (tier models, outliers, category heatmap) | [`src/06_analysis.py`](src/06_analysis.py) | ✅ Implemented |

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

## 3. Results

### Finding 1: Everyday products name about as much data as online services

![Items named vs. policy length, by tier](figures/items_vs_length.png)

Within every tier, longer policies name more data; across tiers, the lines barely differ. Regression of items named on
tier, log policy length, whether the company has a state notice, and partial GLBA/HIPAA exemption (OLS, robust
errors; `data/analysis/tier_models.csv`): counting direct statements only, no tier differs from tier 1a, with or
without partly exempt companies or tier 1a's borderline brands, and in a Poisson model. Counting examples too, tiers 1b
and 3 name about 2 fewer items than tier 1a (borderline significant). Neither measure shows everyday products naming less.

### Finding 2: Which kinds of data differ

![Share of companies naming each category, by tier](figures/category_heatmap.png)

Most categories are named by almost everyone (identifiers, browsing activity, location). Six differ across tiers
after correcting for 21 tests: government IDs, race/religion/citizenship, message contents and sex life or sexual
orientation are more common in retail and online services; customer records are less common for connected devices
(77%) and commercial information for online services (74%).

### Finding 3: Outliers

Companies naming far more than their policy length predicts include Petco, Equinox, Costco, Chime and Rivian;
among everyday products, Rivian, Epson, Church & Dwight, Eufy and Nissan (`data/analysis/outliers.csv`).
Companies far *below* prediction were checked by hand (2026-12-04). Several were measurement problems, now fixed:
78 companies had their state notice counted twice in the length control, follow-on sentences ("This includes your
hardware model, operating system…") weren't counted, and purpose lists were read as data. The rest are real: Polestar's
and Dyson's policies point to separate product notices; Audi's California notice is a PDF table the reader handles
poorly; Expedia, Apple, Hilton, Menards and Container Store have their collection sections found but name few
specific items, which hasn't been checked further.

---

## 4. Limitations & Ethics

* **Policy text vs. technical reality:** This audits what companies *claim the right to do* in their policies, not what their apps actually transmit. Companies over-list to be safe as well as under-list.
* **Examples vs. statements:** Many policies name data only as examples of a legal category. Results are reported both with and without such examples (`items` / `items_strict`); legal text pasted from the statute is never counted as an item.
* **Precision, not recall:** Spot-checks measure whether counted items are real (94%), not how many collected items the measures miss.
* **Length as a control:** Controlling for policy length may remove part of a real difference (companies that collect more may write longer policies); raw medians are reported alongside, and they also barely differ by tier.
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
├── notebooks/              # (unused; analysis is src/06_analysis.py)
└── figures/                # Charts embedded in this README
```
