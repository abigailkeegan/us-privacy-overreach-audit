# It's Just a Coffee Maker: Quantifying "Privacy Overreach" Across 500 U.S. Consumer Brands

An applied NLP audit comparing what everyday American products actually do for consumers against the personal data their privacy policies say they collect, share, and sell.

> **Status:** the pipeline has run on 506 companies, and the first findings below are measured. The purpose, sharing and state-rights questions (2–4) were set aside to keep this a one-person project; see [Roadmap](#6-roadmap).

![Tier differences after controlling for policy length](figures/tier_effects.png)

## Summary of findings

All numbers describe what privacy policies **say** a company collects or may collect, not what it actually collects.

* **A coffee maker's policy claims at least as much as an app's.** Companies selling offline products and food (tier 1a) name a median of 31.5 kinds of data, against 32 for online services (tier 3). Counting only direct statements ("we collect your email address"), no tier differs from tier 1a once policy length is controlled for (joint test p = 0.30). Counting company-chosen examples too, connected devices and online services name about 2 *fewer* items than tier 1a (−2.4 and −1.8; joint p = 0.06, 0.05 when tier 1a's borderline smart-kitchen and appliance brands are left out), because offline-product and food companies list more examples in their California tables. Either way, everyday products don't name less.
* **Policy length predicts more than product type.** Each doubling of a policy's length goes with about 7 more data items named, in every tier.
* **Online services and retailers may name slightly more *sensitive* data**, about 0.7–0.8 more sensitive items than tier 1a after controlling for length (p = 0.02 for retailers and services, 0.05 for online services; 0.01–0.02 counting direct statements only), but this is fragile: without tier 1a's borderline connected brands neither tier differs on its own (p = 0.10–0.23), and counting the law's lists that policies paste in (below) leaves only retailers and services ahead (p = 0.03). The clearest category differences are government IDs (28% of tier 1a vs. 52–59% of tiers 2–3) and message contents (37% of online services vs. ≤16% elsewhere).
* **Two in three offline-product and food brands say they may collect precise geolocation** (61 of 88), no fewer than online services (56%). Precise geolocation was 12/12 correct in the sensitive-data spot-check.
* **Length and reading level:** the median policy (with its state notice, counted once) runs 6,868 words at a grade 16 reading level, about 34 minutes to read.

The measures were hand-checked on 259 sampled hits; the precision to report is 94% (95% CI 84–98%). A marked sample of uncounted mentions puts recall at about 80% (95% CI 78–83%). See [METHODOLOGY.md](METHODOLOGY.md) §4.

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

### The two documents

**Privacy policy.** A privacy policy is a company's public statement about the personal information it handles: what it collects, where it gets it, what it uses it for, who it shares or sells it to, how long it keeps it, and what choices you have. No general federal law in the U.S. requires one, but California's Online Privacy Protection Act (CalOPPA, in force since 2004) requires any commercial website or online service that collects personally identifiable information from California residents to post one. Every company in this sample posts one (three of them couldn't be retrieved). The Federal Trade Commission treats a privacy policy that misstates a company's practices as deceptive under Section 5 of the FTC Act. A policy usually covers the whole company, often a whole parent company, not a single product.

**State notice.** Since 2020, the California Consumer Privacy Act, expanded by the California Privacy Rights Act from 2023, has required larger businesses to make more specific disclosures. A business is covered if its annual gross revenue is above $26.6 million (the 2025 figure; it was $25 million and is adjusted for inflation every two years), if it buys, sells or shares the personal information of 100,000 or more consumers or households, or if it earns at least half its annual revenue from selling or sharing personal information. Under the law and its regulations, it must give a "notice at collection" at or before the point it collects data, listing the categories of personal information collected, what each is used for, whether it is sold or shared, and how long it is kept. Its privacy policy must also list, for the past 12 months, the categories it collected, their sources, and the categories it sold, shared or disclosed. The law defines the categories (identifiers, commercial information, geolocation, inferences, sensitive personal information and so on), the regulations tell businesses to describe them using those terms, and many notices copy the definitions word for word. By late 2026 about 23 other states had passed comprehensive privacy laws (about 19 of them in force; trackers count slightly differently), so many companies now publish one combined "U.S. State Privacy Notice" or "Your State Privacy Rights" page.

**How they appear in this project.** Companies publish state notices in different ways: as a separate page (97 of the 506 companies measured here), as a section inside the privacy policy (120), or not as a distinct document at all (289), in which case the policy holds whatever disclosures the company makes. The project collects both documents where they exist, combines them per company, and counts a notice that repeats the policy only once. State notices are shorter than policies (a median of 2,600 words against 6,400) and more often set out as a table with one row per category. Both documents are what a company says about itself, and this project measures what they say, not what the company's products actually do (see [Limitations](#4-limitations--ethics)).

*Sources for this section:* California Business and Professions Code §22575 ([CalOPPA](https://law.justia.com/codes/california/code-bpc/division-8/chapter-22/section-22575/)); the California Privacy Protection Agency's [adjusted CCPA thresholds](https://www.cppa.ca.gov/regulations/cpi_adjustment.html) and [CCPA regulations](https://cppa.ca.gov/regulations/pdf/ccpa_statute_eff_20260101.pdf) (11 CCR §7011, privacy policy; §7012, notice at collection); the FTC's [privacy and security enforcement](https://www.ftc.gov/news-events/topics/protecting-consumer-privacy-security/privacy-security-enforcement) page; state counts from [Privacy Law Map](https://privacylawmap.com/blog/how-many-states-have-data-privacy-laws) and [Clym](https://www.clym.io/blog/us-privacy-law-comparison-map) (late 2026).

### Pipeline

| Stage | Script | Status |
| :--- | :--- | :--- |
| 1. Build stratified company list | [`src/01_build_companies.py`](src/01_build_companies.py) | ✅ Implemented |
| 2. Discover privacy policy + state notice URLs (company website via Wikidata, search fallback) | [`src/02_discover_urls.py`](src/02_discover_urls.py) | ✅ Implemented |
| 3. Scrape policies (Playwright, accordion expansion, Wayback fallback) | [`src/03_scrape_policies.py`](src/03_scrape_policies.py) | ✅ Implemented |
| 5. How much data each policy says is collected (breadth, items, sensitive data), with spot-check samples | [`src/05_collection_metrics.py`](src/05_collection_metrics.py) | ✅ Implemented |
| 6. Analysis & figures (tier models, outliers, category heatmap) | [`src/06_analysis.py`](src/06_analysis.py) | ✅ Implemented |

Stage numbers 4 and 4b belonged to earlier extraction approaches that were dropped; see [METHODOLOGY.md](METHODOLOGY.md#approaches-tried-and-dropped).

For each company the pipeline collects **two documents**, the privacy policy and the state notice, described in [The two documents](#the-two-documents) above.

### How the amount of data is measured

The project doesn't judge what a product "needs". It counts what each company's own documents **say** it collects:

* **Breadth:** how many of the 21 categories in California's privacy law (identifiers, precise geolocation, biometrics, browsing activity, inferences…) the policy names as collected, including the 10 the law defines as *sensitive*.
* **Items:** how many specific kinds of data it names (email address, GPS location, heart rate, voiceprint…), from a lexicon of about 140 items in `data/data_items.csv`. A second count, `items_strict`, leaves out items named only as examples of a legal category.
* **Collection contexts only:** an item counts when a sentence says the company collects it, when it's listed under a collection heading, or in a CCPA table row that doesn't say "No". Legal definitions copied from the law, refusals ("we do not collect"), rights descriptions and data that other companies collect don't count.

Every number is a count, not a weighted score, and every count links back to the sentence it came from. Spot-checks of random hits measure how often a counted item is real (94% in the latest general sample). See [METHODOLOGY.md](METHODOLOGY.md) §4 for the details.

---

## 3. Results

### Finding 1: Everyday products name about as much data as online services

![Items named vs. policy length, by tier](figures/items_vs_length.png)

Within every tier, longer policies name more data; across tiers, the lines barely differ. Regression of items named on
tier, log policy length, whether the company has a state notice, and partial GLBA/HIPAA exemption (OLS, robust
errors; `data/analysis/tier_models.csv`): counting direct statements only, no tier differs from tier 1a, with or
without partly exempt companies or tier 1a's borderline brands, and in a Poisson model. Counting examples too, tiers 1b
and 3 name about 2 fewer items than tier 1a (borderline significant). Neither measure shows everyday products naming less.
Counting the items left out as pasted legal lists (California's list of protected classes, its definition of sensitive
personal information) adds 210 items at 25 companies and doesn't change this: online services then name 2.4 fewer
items than tier 1a (p = 0.05), and the tier 3 lead on sensitive items disappears (p = 0.34), because those lists are
pasted mostly by retail and service companies (125 of the 210 items) and offline-product companies (48).

### Finding 2: Which kinds of data differ

![Share of companies naming each category, by tier](figures/category_heatmap.png)

Most categories are named by almost everyone (identifiers, browsing activity, location). Six differ across tiers
after correcting for 21 tests: government IDs, race/religion/citizenship, message contents and sex life or sexual
orientation are more common in retail and online services; customer records are less common for connected devices
(79%) and commercial information for online services (76%).

### Finding 3: Outliers

Companies naming far more than their policy length predicts include Equinox, Petco, Chime, Costco and Rivian;
among everyday products, Rivian, Church & Dwight, Epson, Monster Beverage and Nissan (`data/analysis/outliers.csv`).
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
* **Precision and recall:** Spot-checks find that 94% of counted items are real (precision) and that the measures catch about 80% of the items a policy says it collects (recall, 95% CI 78–83%, from a marked sample of 50 items named in a policy but not counted; METHODOLOGY.md §4). The recall interval reflects only that sample and holds precision fixed at 94%. Two of the 35 misses were judgment calls about implied collection (Arlo's emergency contacts, the Washington Post's preferences); without them recall is about 81%. The causes of the sampled misses were fixed afterwards (14 of the 35 are now counted, none of the 15 non-misses), so the current counts miss less than the estimate implies; the hits those fixes added haven't been spot-checked yet. Counts remain somewhat low across the board, and recall is relative to the lexicon's 133 items.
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
python -m spacy download en_core_web_sm  # English parser for collection sentences
cp .env.example .env                # optional: add a BRAVE_API_KEY for the search fallback

python src/01_build_companies.py   # -> data/companies_seed_500.csv
python src/02_discover_urls.py     # -> data/companies_urls_500.csv (resumable; --no-search skips the search fallback)

python src/03_scrape_policies.py   # -> data/scrape_manifest.csv + data/policies/*.md (~45 min, resumable)
python src/03_scrape_policies.py --list-manual   # pages sites refuse to serve: save them by hand (data/manual_pages/README.md)
python src/03_scrape_policies.py --reextract     # redo text extraction from saved pages, no refetch

python src/05_collection_metrics.py  # -> data/collection_metrics.csv (+ item hits and uncounted mentions, not in git)
python src/05_collection_metrics.py --sample 50 --kind all   # spot-check sample to mark by hand (see data/MARKING_GUIDE.md)
python src/06_analysis.py          # -> data/analysis/*.csv + figures/*.png

pytest tests                       # offline tests
```

After stage 2, filter `data/companies_urls_500.csv` for `needs_manual_review == True`. For each flagged brand, add its `official_domain` to `data/curated_brands.csv`, then rerun stages 1 and 2 for those rows.

---

## 6. Roadmap

- [x] Stratified company list (517 companies, four tiers)
- [x] Privacy policy and state notice URL discovery, with manual review
- [x] Scraper with accordion expansion, Wayback fallback and hand-saved pages
- [x] Collection measures (breadth, items, sensitive data) with spot-checked precision
- [x] Analysis: tier models under both item measures, outliers, category heatmap
- [x] Recall estimate from the uncounted-mentions sample
- [ ] Check for wrong-company matches (like Bluesky)
- [ ] Optional: interactive lookup table

## Repository Layout

```
.
├── README.md               # This report
├── METHODOLOGY.md          # Sampling, discovery, scraping, the collection measures and their validation
├── requirements.txt
├── data/
│   ├── DATA_DICTIONARY.md  # Column definitions
│   ├── MARKING_GUIDE.md    # How to mark spot-check samples
│   ├── curated_brands.csv  # Hand-curated consumer brands (input)
│   ├── url_review.csv      # Manual decisions on doubtful policy URLs
│   ├── shared_policies.csv # Brands measured through a parent's policy
│   ├── unavailable_documents.csv # Documents that couldn't be retrieved or were dropped
│   ├── data_items.csv      # The lexicon of data items and their CCPA categories
│   ├── collection_metrics.csv    # Stage 5 output: one row per company
│   └── analysis/           # Stage 6 tables
├── src/
│   ├── common.py           # Shared name and domain helpers
│   ├── website_discovery.py # Finds policies from company websites (Wikidata + footer links)
│   ├── policy_text.py      # Shared text helpers: CCPA categories, tables, sentences, grammar check
│   ├── 01_build_companies.py
│   ├── 02_discover_urls.py
│   ├── 03_scrape_policies.py
│   ├── 05_collection_metrics.py
│   └── 06_analysis.py
├── tests/                  # Offline tests (pytest)
└── figures/                # Charts embedded in this README
```
