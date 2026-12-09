# Methodology

This document covers the details behind the README: how companies are sampled, how "overreach" is measured, how features are extracted, and how the extraction is validated.

## 1. Sampling

The sample is built to answer one question: **what do Americans agree to just to use an ordinary product?** Because overreach is measured from companies' own disclosures under California's privacy law (§4–5), every company must be one whose disclosures are comparable under that law.

### Inclusion criteria

A company is included if it:

1. **Sells directly to U.S. consumers** (not business-to-business), and
2. **Publishes a U.S. consumer privacy policy.** The U.S. version is the one analyzed, even for foreign-owned brands (e.g. Toyota USA), and
3. **Is a for-profit business subject to the CCPA.** The CCPA covers for-profits above a revenue threshold (about $25 million, adjusted for inflation) or that handle data on 100,000+ consumers. Nearly every brand here qualifies; any that turn out to have no California disclosures are flagged during scraping and reported separately.

### Exclusions

* **Banks, insurers, health plans, credit bureaus, and consumer lenders.** Federal laws (GLBA for financial institutions, HIPAA for health plans, FCRA for credit reporting) exempt most of their customer data from the CCPA, so their disclosures omit most of it. Comparing them with a coffee maker would make them look artificially clean.
* **Nonprofits and government entities** (e.g. USPS), which the CCPA doesn't cover.

### Partly exempt companies

Some included companies have *part* of their data exempt: fintech and payment apps, buy-now-pay-later, and tax preparers (GLBA), and telehealth and pharmacies (HIPAA). They stay in the sample because consumers use them like any other app, but they're marked `regulated_exemption = partial` and every result involving them carries a caveat. Headline numbers are also reported with them excluded.

### Product tiers

Tiers are assigned by an **observable rule about the product**, not a judgment about how much data it should need:

| Tier | Rule | Examples | Target | Current |
| :--- | :--- | :--- | ---: | ---: |
| **Tier 1a — Offline products & food** | The main product doesn't connect to the internet | Keurig, KitchenAid, LEGO, McDonald's, Chick-fil-A, Hershey | 90 | 90 |
| **Tier 1b — Connected devices & cars** | The main product connects to the internet as standard (built-in connectivity, or a companion app central to using it) | Ring, Nest, Peloton, Oura, Ember mug, HP printers, Ford, Tesla | 80 | 87 |
| **Tier 2 — Retail & in-person services** | You buy goods or an offline service; the website or app is a way to order | Walmart, Kroger, Delta, Marriott, Planet Fitness, Great Clips | 180 | 187 |
| **Tier 3 — Online services** | The product *is* the app or website | TikTok, Netflix, Venmo, Uber, Duolingo | 150 | 153 |

The split of Tier 1 sharpens the core comparison. A smart thermostat legitimately needs some data to work; a burger or a coffee maker with no internet connection needs almost none, so any data it monetizes stands out. Where a brand sells both kinds of product (e.g. Whirlpool sells some Wi-Fi models), it's tiered by its main product line; borderline calls are visible in `curated_brands.csv`.

### Sources

1. **Curated brands** ([`data/curated_brands.csv`](data/curated_brands.csv), 499 rows). Consumer brands across smart kitchen and home devices, wearables, restaurant chains, automakers, retailers, grocers, personal services, telecoms, airlines, hotels, and social, streaming, fintech, health and AI apps. Every curated brand is kept.
2. **S&P 500 and S&P 400 constituents** from Wikipedia, used only to bring a tier up to its target. Only GICS sub-industries that sell directly to consumers are kept, and banking, consumer finance, and managed health care are excluded for the reasons above. Currently this adds 18 consumer-goods makers to Tier 1a (e.g. Clorox, Hershey, PepsiCo).

**Total: 517 companies.** Tier targets are minimums: all curated brands are kept, so a tier can exceed its target.

**Deduplication.** Names are normalized (lowercased, punctuation and corporate suffixes like *Inc.* / *Corporation* removed). An explicit `ALREADY_COVERED` list removes S&P parents of curated brands (e.g. *Yum! Brands* for Taco Bell / KFC / Pizza Hut) and official names that differ from the consumer brand (e.g. *Chipotle Mexican Grill*).

### Unit of analysis: the policy, not the brand

Some brands share one privacy policy (e.g. Venmo and PayPal, Hulu and Disney+, Oral-B and Procter & Gamble). Counting both would count one policy twice. After URL discovery, brands that resolve to the same policy are grouped, and statistics are computed **per distinct policy**, with the brands each policy covers listed alongside. `policy_scope` (§4) records whether a policy covers one product, a brand, or a whole parent company.

In practice (stage 5): when two companies' policy URLs resolve, after redirects, to the same policy, the
policy's owner is kept and the brand is dropped, so each policy is measured once. The brand-to-parent pairs
are listed in `data/shared_policies.csv` for the write-up, and the dropped brands are in
`data/unavailable_documents.csv`. As of 2026-12-03 there were six: Frontier Communications → Verizon,
Oral-B → Procter & Gamble, Nest → Google, Lemon8 → TikTok, Credit Karma → Intuit (TurboTax), and Cox
Communications → Charter Spectrum. Stage 5 warns if a new pair appears. Note that Nest (a Tier 1b smart-home
brand) is measured only through Google's Tier 3 policy: a connected device covered by a whole tech company's
policy is itself a finding. Spirit Airlines was also dropped (ceased operations; only an archived copy of its
policy remained). After these drops, 507 companies are measured.

Possible further sources: NRF Top 100 Retailers, QSR Magazine Top 50, top free U.S. App Store / Google Play apps, the Tranco top-sites list.

## 2. URL Discovery

`src/02_discover_urls.py` finds two documents per company: the general privacy policy and the California / U.S. state notice. It works in two passes.

### Pass 1: the company's own website

Implemented in [`src/website_discovery.py`](src/website_discovery.py).

1. **Find the homepage on Wikidata.** Official websites (property P856) for all companies are fetched in a handful of batched SPARQL queries, matching each company's name and a few variants ("Hershey Company (The)" → "The Hershey Company"; "TJ Maxx (TJX)" → "TJX"). A website is accepted only if:
   * it's a U.S. site (no `.co.uk`, `walmart.ca`, or `/gb/en/` paths), and
   * its domain matches the company (rules below), or equals `official_domain` when one is set.

   Ties go to the most specific name variant, then the most notable Wikidata item (most Wikipedia links), then the shortest URL, so `tacobell.com` beats Taco Bell's individual store-location pages. If nothing matches, `https://www.<name>.com` is tried.
2. **Read the footer.** The homepage is fetched and every link is scored. A link reading "Privacy Policy" scores high; cookie policies, opt-out forms ("Your Privacy Choices", "Do Not Sell or Share"), sub-policies ("Financial Products Privacy Policy"), and job-applicant notices score low. State notices must say so ("California", "CCPA", "U.S. State Privacy", "Notice at Collection") and must be on the company's own domain, which rules out links to the statute itself. A state name alone isn't enough: the link must also be about privacy or rights, so "Texas Rangers" merchandise, "Colorado Springs" listings, a "California King" bed, or a Washington, D.C. hotel page never count (an early run accepted about 30 such pages). Washington consumer health data notices, cookie settings, request-statistics reports and opt-out forms are excluded too: they aren't the notice that lists what's collected and sold.
3. **Follow the policy one hop.** If the homepage has no state notice link, the privacy policy page is fetched and searched for one, including in-page sections such as `#california-residents`.
4. **Try common paths.** If the homepage links no policy (often because its footer is built with JavaScript), `/privacy`, `/privacy-policy`, and similar are tried; a page counts only if its title mentions privacy.

**Links that are never the company's policy** are skipped: privacy policies of Google (reCAPTCHA notices), Akamai and Cloudflare (bot-protection pages), search engines, website builders, and social networks, unless that is the company itself (Meta's policy on `facebook.com`). Links back to a homepage don't count, and a policy on the company's own site beats one on a partner's (H&R Block's own notice over a banking partner's). Parent-company policies linked from the brand's own footer are kept (Brinker for Chili's, Walmart for Sam's Club), since that is the policy the brand points customers to.

**Bot-protection pages.** Some sites answer automated requests with an "Access Denied" or "Just a moment..." page instead of the homepage. These are detected and never mined for links; in the first full run, four of them had produced Akamai's own privacy policy as the "result".

Requests identify themselves honestly (`PrivacyPolicyResearch/0.1`) and respect `robots.txt`.

### Retry pass: rendered pages and archived copies

For companies pass 1 couldn't resolve, each is retried once:

* **Rendered in a browser.** If the homepage loaded but had no policy link, it's usually because the footer is built with JavaScript. The page is rendered in headless Chromium (Playwright), with the same honest user agent and `robots.txt` check, and its links are scored the same way.
* **Archived copy.** If the site blocked the request, disallows it in `robots.txt`, was unreachable, or rendering found nothing, the homepage's latest copy in the Internet Archive's Wayback Machine is used instead. Links in the archived page are mapped back to the live URLs. This reads the site without getting around its block.

`discovery_method` records which route found each policy.

**Generic brand names.** Names like "Express", "Max", "Ember", or "King" match many unrelated things (the UK *Daily Express*, Cinemax, a bus company, a town in North Carolina). For 56 such brands, `official_domain` is set by hand in `curated_brands.csv`, which overrides everything else.

### Pass 2: web search fallback

Only companies still unresolved after the retry pass are searched. Two search routes:

* **Brave Search API** (used when `BRAVE_API_KEY` is set in `.env`). An official API, so it isn't blocked, paced to one request per second. A rejected key stops the pass with a clear message.
* **Free search engines** via the `ddgs` library (Bing, then Google, then its automatic backend). These often refuse automated queries; in this project they blocked nearly every attempt.

Either way the pass stops after 3 failures in a row and picks up where it left off on the next run; `--no-search` skips it. Two searches per company:

* `"{company} official privacy policy"`
* `"{company} California notice at collection privacy"`

The top 10 results for each are scored, and the highest-scoring URL is kept if its score is above 0.

**Domain match** (used by both passes). Each URL's domain is classified against the company name:

| Match | Rule | Example | Score |
| :--- | :--- | :--- | ---: |
| `strong` | Domain equals the compact name, its first distinctive word, a parenthetical alias, or a close prefix (names of 4+ letters only) | `dominos.com` for *Domino's Pizza*; `facebook.com` for *Meta (Facebook/Instagram)* | +40 |
| `weak` | Domain contains the name (4+ letters) plus other words | `dominospizzaenterprises.com` (the Australian company) | +10 |
| `none` | No overlap | | −20 |

If `official_domain` is filled in for a brand in `data/curated_brands.csv`, only URLs on that registered domain are accepted. This is the fix for brands whose domain doesn't resemble their name (e.g. `aa.com` for American Airlines).

**Other search-result signals:**

| Signal | Score |
| :--- | ---: |
| `privacy` in path | +25 |
| `policy` / `notice` / `legal` in path | +10 |
| State notice search: `california` / `ccpa` / `cpra` / `state` in path | +35 (required) |
| Main site (`www.` or no subdomain) | +5 |
| `/en-us/` or `/us/` locale path | +5 |
| News, blog, press, article, or form paths | −25 |
| PDF | −10 |
| Non-U.S. country ending (`.com.au`, `.co.uk`, `.ca`, ...; generic endings like `.co`, `.io`, `.tv` are fine) | −40 |
| Locale subdomain or path (`es.ford.com`, `/gb/en/`) | −30 |
| Not the consumer notice: job applicant, employee, vendor, investor pages; `jobs.`, `press.`, `blog.` subdomains | −40 |
| Third-party site (Wikipedia, news, review sites, app stores, policy generators), unless it is the company's own domain | reject |
| User-generated content on the company's domain (forum threads, Q&A) | reject |

### Manual review

A row is flagged `needs_manual_review` if:

* no privacy policy was found,
* the homepage was guessed, or came from a Wikidata item that is obscure (fewer than 3 Wikipedia links) or only partly matches the name (`onepeloton.com` for Peloton), or
* the policy is on a domain that's neither the homepage's nor a strong match for the company name.

Two ways to fix a flagged row:

* **Wrong company or site:** set `official_domain` in `curated_brands.csv` and rerun stages 1 and 2.
* **Right site, wrong page:** record the decision in [`data/url_review.csv`](data/url_review.csv). Each row lists the URL found, why it's doubtful, and blank `corrected_privacy_policy_url` / `corrected_state_notice_url` columns. Set `reviewed` to `yes` and either fill in the correct URL or leave it blank to confirm the current one. Stage 2 applies these decisions at the end of every run (`discovery_method = manual` for corrections), so manual work survives reruns. Results are saved as they come in, and reruns resume where the last run stopped.

Both passes are covered by offline tests built from wrong matches seen in live runs: [`tests/test_website_discovery.py`](tests/test_website_discovery.py) (Walmart's Canadian site, the UK *Express*, store-location pages, a link to the statute) and [`tests/test_scoring.py`](tests/test_scoring.py) (Domino's matching the Australian company, Ford's Spanish subdomain, a job-applicant notice, a Reddit thread).

## 3. Scraping

[`src/03_scrape_policies.py`](src/03_scrape_policies.py) turns every privacy policy and state notice URL into clean text. Each unique page is fetched once, even when several brands share it (Oral-B and Procter & Gamble).

**Fetching**, by the first method that returns real text (at least 150 words, not a bot-protection page):

1. **Rendered in headless Chromium** (Playwright), for every HTML page. Before the page is read, collapsed sections are opened: `<details>` elements, accordion toggles (`aria-expanded="false"`), and hidden panels. California notices are often tucked into accordions that a plain request would miss or that only load when clicked. Links that would navigate away are never clicked.
2. **Plain request**, if rendering fails.
3. **Wayback Machine**, the latest archived copy, fetched as the original bytes (so archived PDFs work).

PDFs are downloaded and converted to text (`pypdf`). Scanned, image-only PDFs yield almost no text and are left for manual handling. Requests use the same honest user agent and `robots.txt` check as discovery.

**Extracting text.** Main content is extracted as Markdown with headings and tables kept (`trafilatura`), dropping navigation, footers and cookie banners. On accordion-style pages the extractor sometimes keeps only one section (Keurig: about 1,400 of 6,400 words), so when the page body holds far more text than the extractor kept, the body is used instead.

**What isn't the policy is removed before extraction.** An audit of every document found that about 15% of "successfully scraped" pages weren't the privacy text they claimed to be, so the extractor now strips:

- cookie-consent pop-ups (Cookiebot, OneTrust and others), which can hold thousands of words of cookie tables (8,681 on Ninja's page; OkCupid's entire "policy" was its cookie banner);
- escaped-HTML data blobs printed as text (Dollar Tree's policy appeared twice);
- sibling tab or language panels that aren't about privacy: the Terms of Use or an EULA next to the policy (Wayfair, Ecobee), a cruise ticket contract (Carnival), the same policy in French, Spanish, German and Dutch (Chamberlain). A panel is dropped only when its rate of privacy terms is under a third of the best panel's, so pages whose panels are all privacy text (P&G's country sections) are kept whole.

**Quality flag.** Each document's text is labeled `ok`, `short` (a policy under 1,000 words, usually a privacy hub or landing page rather than the policy) or `off_topic` (no privacy language: an error or maintenance page). Text is kept either way; the analysis uses `quality = ok`, and `--list-manual` lists the rest for saving by hand.

**State-notice sections must be real.** A `#section` is used only if it's at least 200 words and mentions state privacy rights; otherwise the whole policy is used. This catches sections cut short at their first subheading (Pinterest's was 46 words) and anchors that land on the wrong section (an EEA addendum, a teen-users section).

**Superseded versions.** Some legal-page platforms keep every past version of a policy in the page, hidden (Angi's page held about 640,000 words, mostly old versions of its contracts). Hidden containers marked as versions are dropped before extraction, so only the current version is analyzed.

**Policies on a shared legal page** (AutoZone's terms page, Angi's single page of every contract) are cut to their `#privacy-policy` section, as state-notice sections are (below), but only when that section is a full policy (150+ words); otherwise the whole page is kept, so a stray fragment like `#top` can't shrink a policy to a stub.

**State notices that are a section of a page** (`.../privacy-policy#california-residents`) are cut down to that section: from the element with that id to the next heading of the same level. Accordions are handled too: when the id is on a toggle button, the section is the panel the button controls. When a page repeats the same id (P&G puts `id="statePrivacyNotice"` on every country's button), the match whose label best fits the id's words is used, so the U.S. section is chosen over Brazil's or Malaysia's.

**Pages sites refuse to serve.** Some sites answer automated browsers with a CAPTCHA, an "Access Denied" page or a dropped connection, or disallow crawlers in robots.txt. The scraper respects that and doesn't try to evade it. When the Wayback Machine has no usable copy either, the page is opened in an ordinary browser by a person, saved into `data/manual_pages/`, and loaded from there (`method = manual`, with the save time as the fetch time). The same text-length check applies, so a CAPTCHA page saved by mistake is rejected.

**Provenance.** [`data/scrape_manifest.csv`](data/scrape_manifest.csv) has one row per document: source URL, final URL after redirects, method, HTTP status, UTC fetch time, Wayback snapshot (if used), SHA-256 of the raw bytes, word count, and whether a `#section` was found. Anyone can re-scrape and compare hashes.

**What stays out of git.** Raw pages (`data/raw/`) and extracted text (`data/policies/`) are the companies' own copyrighted text, so they're rebuilt by running the script rather than committed. Only the manifest is committed.

**Known gaps.** A few sites refuse headless browsers outright (Subway: an HTTP/2 protocol error) and serve only an empty JavaScript shell to plain requests. These, and image-only PDFs, are listed as `failed` in the manifest for manual handling.

## 4. Feature Extraction (in progress)

### What gets extracted

The guiding rule: **extract what the company wrote; don't judge what it needs.** Every field below is something the policy states, and every value carries an `evidence_quote` pointing to the sentence it came from.

**Data categories.** Use the categories defined in the California Consumer Privacy Act (Cal. Civ. Code § 1798.140), because California notices are legally required to disclose against them:

| Personal information categories | Sensitive personal information (CPRA) |
| :--- | :--- |
| Identifiers | Government IDs (SSN, driver's license, passport) |
| Customer records | Account log-in and password |
| Protected classifications | Precise geolocation (within 1,850 ft) |
| Commercial information (purchases) | Racial or ethnic origin, religion, union membership, citizenship |
| Biometric information | Contents of messages and email |
| Internet / network activity | Genetic data |
| Geolocation | Biometrics used to identify you |
| Sensory data (audio, video, thermal) | Health information |
| Professional / employment information | Sex life or sexual orientation |
| Education information | Neural data |
| Inferences / profiles | |

**For each category, five booleans:**

| Field | Meaning |
| :--- | :--- |
| `collected` | The policy says this category is collected. |
| `disclosed_business_purpose` | Disclosed to service providers or contractors. |
| `shared` | "Shared" in the CCPA sense: for cross-context behavioral advertising. |
| `sold` | "Sold" in the CCPA sense: for money or other valuable consideration. |
| `sold_or_shared` | Either of the two. Many California tables use one combined "Sold or Shared" column, which proves one of the two but not which: there `sold` and `shared` are each recorded as `unclear` and `sold_or_shared` as Y, unless another column or an explicit sentence settles it. Headlines about "sold or shared" use this field. |
| `purposes` | The list of purposes the policy gives for this category, as written, then classified (below). |

These replace the earlier 0–3 scale. The states are kept separate instead of being added together, so "sold your email" never cancels out "collected your biometrics".

**Practice flags** (not CCPA categories, but central to the story):

| Flag | Example language |
| :--- | :--- |
| `session_replay` | "record your keystrokes, mouse movements, and form entries" |
| `data_broker_enrichment` | "we obtain information about you from data brokers" |
| `ai_training` | "use your information to train artificial intelligence models" |
| `device_sensors` | cameras, microphones, Bluetooth or Wi-Fi scanning on the product itself |
| `rights_all_us` | deletion / opt-out offered to all U.S. residents, not only some states |
| `honors_gpc` | honors Global Privacy Control signals |
| `arbitration` | mandatory arbitration or class-action waiver |

**Policy context:**

| Field | Values |
| :--- | :--- |
| `policy_scope` | `product` (written for this product), `brand` (covers the brand's products and services), or `parent` (one policy for a whole parent company, e.g. Keurig Dr Pepper's covers soda marketing too) |
| `purpose_linkage` | `per_category` (purposes listed per data category) or `blanket` (one list of purposes for all data) |

### Purpose classification

Every purpose phrase the policy gives is mapped to buckets. This mapping is the one place a judgment is made, so it is published as a fixed table, [`data/purpose_map.csv`](data/purpose_map.csv), and applied the same way to every company by [`src/purpose_map.py`](src/purpose_map.py):

| Bucket | Meaning | Example phrases |
| :--- | :--- | :--- |
| **Deliver** | Needed to provide what the customer asked for | provide the product or service; process orders, payments, shipping; account management; customer support; warranty and recalls; security and fraud prevention; legal compliance |
| **Improve** | Benefits the company's product, not the customer's transaction | analytics; research and development; product improvement; personalization; machine learning |
| **Monetize** | Turns the customer's data into revenue | advertising and marketing; targeted / cross-context behavioral advertising; sale; sharing with partners, affiliates' marketing, or data brokers; "commercial purposes" |

*Improve* is a deliberate middle bucket. Analytics and product research are arguable either way, so headline numbers are reported using **Deliver vs. Monetize only**, and a robustness check shows how results change if *Improve* is counted as overreach.

**How the map works.** Each row of `purpose_map.csv` is a case-insensitive regular expression with its bucket, an example phrase, its legal basis (the CCPA definition it follows, where one exists), and a note on edge cases:

| Column | Meaning |
| :--- | :--- |
| `pattern` | Regular expression matched against the purpose phrase |
| `bucket` | `deliver`, `improve`, `monetize`, or `review` |
| `example` | A phrase the pattern is meant to catch |
| `basis` | CCPA section the classification follows, or "Project definition" |
| `note` | Edge cases and where the line is drawn |

* **A phrase can land in several buckets.** "To provide our services and send you marketing" is both Deliver and Monetize, so a data category used for it counts as monetized.
* **`review`** marks phrases too vague to classify without reading the surrounding text: "to operate our business", "with your consent", "share with our affiliates", mergers and acquisitions. These are counted separately and checked by hand.
* **`unmapped`** phrases (no pattern matches) are collected in `data/extracted_llm_unmapped_purposes.csv`. Candidate rows are drafted into [`data/purpose_map_proposals.csv`](data/purpose_map_proposals.csv) with a suggested bucket and a note; a person marks each `accept` Y or N, and [`src/apply_purpose_proposals.py`](src/apply_purpose_proposals.py) appends the accepted rows. So the map only grows by explicit, published decisions. (In the 10-company pilot, 178 purpose phrases were unmapped, most of them eight short table labels from one policy; 22 proposed rows cover 148.)
* **Negations are removed first.** "We do not sell your information" is filtered out at extraction; the map only sees purposes the policy affirmatively claims.

**Where the map is stricter than the law.** The CCPA counts some advertising as a legitimate "business purpose" (non-targeted ads, and measuring ad impressions, § 1798.140(e)(1) and (6)). This project classifies all advertising and ad measurement as **Monetize**, because none of it is needed to deliver the product. This is the project's one deliberate departure from the statutory definitions, and the robustness check reports results both ways.

**Tests.** [`tests/test_purpose_map.py`](tests/test_purpose_map.py) checks the map against realistic policy phrases, including compound phrases and wrong matches found while drafting (e.g. "provide you with relevant advertising on our services" must not count as Deliver).

*Before publishing: verify the CCPA subsection citations in the `basis` column against the current statute text. Subsection letters shift when the law is amended.*

When `purpose_linkage` is `blanket`, every listed purpose is treated as applying to every collected category, because that is the right the company reserved. The share of companies that only give blanket purposes is itself a finding about transparency.

### Pipeline

**Stage 1 — local, no API cost** ([`src/04_extract_rules.py`](src/04_extract_rules.py), implemented as the baseline). Reads CCPA disclosure tables column by column (using only a header's main phrase, so a note like "sales appear in bold" doesn't turn a disclosure column into a sale column) and prose line by line. In prose, a sale must be stated ("we sell", "is sold"); rights and opt-out language, questions, headings, and merger-and-acquisition boilerplate are not read as sales or sharing, and anything sold, shared or disclosed counts as collected. Its outputs quote policy text as evidence, so they stay out of git and are regenerated on demand.

* Word count, reading time (~200 wpm), Flesch-Kincaid grade (`textstat`).
* Regex pre-flags for practice keywords: `session replay`, `keystroke`, `biometric`, `data broker`, `Global Privacy Control`, `arbitration`, `Do Not Sell or Share`.
* Retrieve only the relevant paragraphs (collection, purposes, sharing/selling, tracking technologies, state rights) with a small embedding model such as `BAAI/bge-small-en-v1.5`.

**Stage 1b — classic NLP and small local models, no LLM** ([`src/04_extract_nlp.py`](src/04_extract_nlp.py), implemented; pilot pending). Free and deterministic, on a CPU: disclosure tables as in Stage 1; prose sentences ranked by similarity to example statements of each practice with a small embedding model (`BAAI/bge-small-en-v1.5`); the top candidates judged against a plain claim ("The company sells personal information") by a zero-shot natural-language-inference model (`MoritzLaurer/deberta-v3-base-zeroshot-v2.0`, entailment ≥ 0.80); spaCy dependency parses reject negated practice verbs and sentences whose subject is the reader or a third party; collection uses category keywords plus a non-negated collection verb; purpose phrases ("to …", "for …") are cut from the parse and bucketed by `purpose_map.csv`. Both models are MIT-licensed and pinned to exact revisions.

**Stage 2 — structured LLM extraction** ([`src/04_extract_llm.py`](src/04_extract_llm.py), implemented; pilot pending). Claude (`claude-opus-5-5`, effort `high`) reads each company's policy and state notice whole, with no retrieval step, and returns a strict JSON schema: every one of the 21 categories × four states (Y / N / unclear), purposes as written, a verbatim evidence quote per Y, the practice flags, scope and purpose linkage. It gets the same rules and definitions as the human labelers. Purpose phrases are bucketed by `purpose_map.csv`, not by the model. Every quote is checked against the text, and quotes not found are flagged and counted. Raw responses are cached with model, effort, prompt hash and token usage. Sampling parameters such as temperature can't be set on this model, so reproducibility rests on the pinned model, the prompt hash and the cached responses.
* A Pydantic schema enforces the fields above. The model extracts categories, the five booleans, purpose phrases as written, practice flags, and policy context, each with an `evidence_quote`.
* Purpose phrases are mapped to buckets by `purpose_map.csv` first. Only `unmapped` phrases go to the LLM, and its suggestions are reviewed before being added to the map, so the mapping stays fixed and inspectable.
* California notices at collection are processed first where they exist, because they are legally required to list purposes and sale/sharing per category (Cal. Civ. Code § 1798.100).

## 5a. How Much Data Is Collected (current focus)

[`src/05_collection_metrics.py`](src/05_collection_metrics.py) measures, for every company, how much data its policy says it collects, using a published lexicon ([`data/data_items.csv`](data/data_items.csv): 133 specific data items such as email address, GPS, heart rate or voiceprint, each mapped to one of the 21 CCPA categories or "Other"). Nothing is weighted or combined; each measure is a count:

| Measure | Counts |
| :--- | :--- |
| `breadth` | CCPA categories collected (0–21) |
| `sensitive_breadth` | of the 10 sensitive (CPRA) categories |
| `items` | distinct specific data items the policy names as collected (granularity) |
| `items_strict` | of those, items named in a direct statement, not only as an example of a CCPA category |
| `sensitive_items` | items in sensitive categories |
| `sensitive_items_strict` | sensitive items named in a direct statement |
| `other_items` | items outside the CCPA categories (vehicle telemetry, appliance usage…) |
| `source_*` | whether data comes from you, automatically, from third parties, from data brokers |

An item counts only in a **collection context**: a sentence where the company collects it (spaCy confirms a non-negated collection verb with the company as subject) or the reader provides it ("you may provide your name…"), a line under a collection heading ("Information we collect", "What personal data we process"), or a CCPA table row whose "collected?" column isn't No. Rights descriptions ("you may ask which categories we collected"), negations ("we do not collect"), and data that third parties or advertisers collect don't count. PDF line breaks are rejoined first.

The lexicon was tuned against the CCPA's own category names, which appear in almost every California table and caused false matches early on ("network activity information" isn't fitness activity; "device characteristics" isn't a psychographic profile; "Interest-Based Advertising" isn't a list of your interests).

**Controls.** Longer policies mention more items (Spearman ρ ≈ 0.45 with word count), so comparisons across tiers control for length; parent-company policies are a second control.

**Measurement error** is estimated by a spot-check: a random sample of item hits, each marked right or wrong from its quoted sentence (`--sample 50`, then `--score-sample` for precision with a 95% Wilson interval).

Spot-check results:

| Round | Sample | Precision (95% CI) | By context | Notes |
|---|---|---|---|---|
| 1 (2026-12-02) | 50 hits, 48 companies | 46/50 = 92% (81–97%) | table 17/17, section 22/25, sentence 7/8 | 4 errors, 4 causes: a chat "transcript" counted as school records; job-applicant data; "connected products" mentioned as a source, not a kind of data; a "we may use … for the purposes below" list read as a collection list |
| 2 (2026-12-02) | 50 new hits, 46 companies, after the round-1 fixes | 43/50 = 86% (74–93%) | table 7/12, section 25/26, sentence 8/12 | 7 errors: job-applicant sentences the round-1 filter missed (2); "device information" counted as device model; a "Collected? NO" row counted (bold table header not recognised); bare "click" ("click here"); web server "log files" counted as crash data; "if you wish to receive notifications" read as collection |
| 3 (2026-12-02) | 50 new hits, 47 companies, after the round-2 fixes | 49/50 = 98% (90–100%) | table 15/15, section 21/22, sentence 13/13 | 1 error: "please review" (a verb) counted as user content |
| 4 (2026-12-03) | 50 new hits, 47 companies, after the rebuild (statement / example / legal list) | 47/50 = 94% (84–98%); statements 40/42, examples 6/7 | table 10/11, section 30/32, sentence 7/7 | 3 errors: Hertz "preferences and usage information" (rental usage) counted as app usage; "Ancestry" (the company's name) counted as national origin; Rivian's vehicle "thermal information" counted as thermal sensory data. One more row was the wrong company: bluesky.com is a planner shop, not the Bluesky social network |

Fixes after round 1: the school-records pattern needs an education context for "transcript"; the
"smart home device data" item became "connected device data" and needs data from connected devices,
not a mention of them; lines about job applicants, employees, franchisees or contractors are left out
(a line that starts with the group, is about applying for a job with this company, or names the group
and never the customer; headings like "Job Applicants" skip their section); headings and lead-ins where
a use/purpose phrase comes before the collection phrase are not collection sections, and "To ..." bullets
in a collection section count only when they also state collection. Together these removed 216 of
15,962 item hits (1.4%) and changed the item count of 141 companies (mean −0.4); no hits were added.
Precision measures whether counted items are real, not how many collected items are missed (recall).

Fixes after round 2: bold table headers (`**Collected?**`) are recognised, so rows marked No are no
longer counted (this also fixes the rules extractor); "device model and type" became "device
information", matching general device wording on purpose; clickstream no longer matches a bare
"click" (it still matches "clicks", "links you click", "clickstream"); crash data no longer matches
"log files"; applicant sentences inside a paragraph, starting "Our job applicant ..." or "If you are a
… job applicant" are left out; a verb whose implied subject is the reader ("if you wish to receive")
no longer counts, without vetoing another verb in the sentence; prose under "Your Choices" / "Your
Rights" / opt-out headings is skipped; evidence is a window around the matched words. Together these
removed 364 and added 37 of 15,746 item hits and changed 208 companies' item counts (mean −0.6) and 41
companies' breadth; tier medians barely moved. Of the round-2 sample, all 43 correct hits remain and
6 of the 7 errors are gone; the seventh (Brunswick's "device information") is correct under the renamed
item.

Fix after round 3: "user content" no longer matches "review" or "comment" used as verbs or in contact lines
("please review this policy", "questions or comments"); written reviews and comments still count ("post a
review", "review or comment on our products", "comment cards"). This removed 65 user-content hits (65
companies lose one "Other" item; breadth is unchanged); all 49 correct round-3 hits remain.

Each round measures the version before its own fixes. Round 3, drawn after the round-1 and round-2 fixes,
was the estimate for the measures at that point: **precision 98% (95% CI 90–100%)**. Its one error is now
fixed, so it slightly understates the final version. Across the three rounds (150 hits) precision rose
from 92% to 86% to 98%; the round-2 dip came from new patterns of error (bold table headers, catch-all
lexicon phrases) that the round-1 sample happened not to contain, which is why fixes were checked against a
fresh sample each time rather than the sample that found them.

**Round 4 is the precision to report for the current measures: 94% (95% CI 84–98%) for `items`, and 40/42 = 95%
(84–99%) for the statements that make up `items_strict`.** After round 4: "national origin" matches "ancestry" only in
lower case and not in a web address (the company Ancestry, usprivacyrequests@ancestry.com); "thermal or olfactory data"
needs thermal imaging, a thermal camera or body temperature, not California's sensory-data wording ("audio, electronic,
visual, thermal, olfactory") or vehicle temperatures. This removed 47 hits (43 of them that legal wording). A narrower
"app usage" was tried and dropped: it removed about 150 real hits ("Usage information: we collect information about your
interactions…") to fix one error, so Hertz's rental "usage information" stays a known false match. Bluesky was being
measured from bluesky.com, an unrelated planner company (a wrong Wikidata match); it is now measured from
bsky.social's policy (`url_review.csv`).

**Stale and duplicate documents (2026-12-03).** Twenty documents had come from archived copies older than 2026
(Lululemon's from 2015, Hy-Vee's from 2017), because the stored policy URLs had moved. The project owner saved the
current pages by hand; they replaced the archived copies for 16 companies, plus Vimeo's long-missing policy. Adidas's
2021 copy was dropped (its current U.S. policy was already in the dataset; the new save was the Oman site). Whoop's,
Frigidaire's and Vimeo's old state-notice URLs now redirect to their policies or to unrelated terms, so each is counted
once. Dyson's new save was complete, but its whole page sits inside one ASP.NET `<form>`, and the extractor removed forms (meant
for search boxes and sign-up popups); it now keeps a form that holds at least half the page's text, which changed no other
document. Weber's main privacy page says nothing about collection, so Weber is measured from its California notice. That notice
was counted as naming 0 items because its list follows a long paragraph that ends "Weber has collected the following
categories of personal information …:". A paragraph whose last sentence is such a lead-in now opens the list below it
(unless the lead-in is about job applicants, employees or the application process, or introduces purposes). This added
190 hits at 30 companies (Verizon, Monster Beverage, Best Buy, Texas Roadhouse, Trader Joe's, …). Hits from these
lists carry their own context, `lead_in`, so they can be sampled (`--kind lead_in`). A spot-check of 40 of them
(2026-12-04) scored **38/40 = 95% (95% CI 83–99%)**. Its two errors and the fixes: "username" counted as a name (the name
pattern no longer accepts "user" before it); and a list opened by a lead-in stayed open into Shein's deletion-rights
section ("This will include any SHEIN Wallet Credits, coupon codes, points, VIP status, address book entries…"), so a
lead-in list now ends where the policy turns to rights or requests ("you may have the right to…", "Right to Delete", a
request procedure). "Address book" no longer counts when it is a shopping account's saved addresses ("address book
entries"), but still does for a phone's address book ("your device address book", "sync your contacts"); "app usage" is
renamed "app or website usage" (label only). A first attempt to end lead-in lists at the first line that isn't a list
item was dropped: it cut off lists whose items are followed by explanations (Anova, Cracker Barrel), and widening what
counts as a list item stopped lines like "A. Information We Collect" from opening sections. Grocery Outlet's loyalty sign-up popups, which carry a categories table, stay excluded. KitchenAid now links to Whirlpool's policy and was dropped as a duplicate
(`shared_policies.csv`). The tier comparison was rerun with and without these companies and without tier 1a's borderline
brands (`data/analysis/tier_models.csv`); the item results don't change.

**Low-outlier check (2026-12-04).** The companies naming far fewer items than their policy length predicts were
checked by hand. Fixes: (1) 78 companies had their state notice counted twice in the length control, because the notice
was the policy itself or a section of it (a "#california" link); a document whose 8-word sequences are at least 80%
inside one already counted is now skipped. Item counts were unaffected; word counts fell (median 7,260 → 6,906).
(2) A sentence that spells out the collection sentence before it ("We collect device and connection-specific
information … This includes your hardware model, operating system…") now counts; "For example…" sentences don't, since
they usually illustrate a purpose. (3) "We may collect …" headings count as collection headings, and a CCPA category used
as a sub-heading inside a collection section ("Commercial information, including:") keeps the section open. (4) Lead-ins
and headings that introduce purposes ("We collect and use personal data for the following purposes:") no longer open a
collection list (Expedia, eBay and Adobe had purpose bullets counted as data). Together these added 482 hits at 116
companies and removed 61; every hit marked correct in the seven spot-check samples is still counted. These additions
have not been spot-checked as a group. They change one result: counting examples, tiers 1b and 3 now name about 2 fewer
items than tier 1a (borderline significant), while counting direct statements only there is still no difference.
Remaining low outliers are mostly real (Polestar's and Dyson's policies point to separate product notices) or a known
limit (Audi's California notice is a PDF table).

A spot-check of 40 of the hits these fixes added (2026-12-09, `--kind recall_fixes`, drawn once from the before/after
comparison) scored **37/40 = 92% (95% CI 80–97%)**. Its three errors and the fixes: a glossary entry ("**Profiling** means
analysis of an individual's personality…") counted as collection, so lines of the form "X means …" no longer count; a
sentence about what tracking technologies can do in general ("allow a website to … can serve several purposes, such as
storing language preferences") counted for Bluesky, so such sentences count only when they say what *the company's*
technology does; and "coupons" matched coupons a company offers (Petco's financial-incentive notice), so the item now
needs wording about using, redeeming, clipping or saving them ("whether you used a particular coupon", "coupons
associated with your account"). A first, narrower coupon pattern dropped about 60 hits, a third of them real records of
coupon use; it was widened before rerunning. All hits marked correct in the eight samples are still counted.

### What a policy says vs. what a company collects

A policy can show only what a company **says** it collects or may collect, never what it actually collects
(that needs testing the product itself, as in studies that compare apps' network traffic with their
disclosures). Policies make three kinds of statement about data, and the measures treat them differently:

| Kind | Example | Counts toward |
|---|---|---|
| **statement**: the company names the data directly | "We collect your email address"; a bullet under "Information we collect"; a table row about that data | category and items (both measures) |
| **example**: data named as an example of a CCPA category, in the company's own words | "Identifiers, such as name, email address…"; a table's *Examples* column; Allegiant's "Age, race, color, national origin, citizenship, marital status, gender, disability, veteran or military status" | category and `items`, not `items_strict` |
| **legal list**: the law's own list pasted in | California's full list of protected classes ("Age (40 years or older), race, color, ancestry, … genetic information"), its definition of sensitive personal information ("Sensitive personal information means…"), the GDPR's special categories, or a "may include … etc." checklist | category only, never items |

Whether a company-chosen example means the company actually collects that item can't be told from the text:
companies over-list to be safe as well as under-list. So both item measures are kept, and results are compared
under each before deciding how to report them (a robustness check). Every result is described as what policies
say, not what companies do.

A list is treated as **legal text** when it names at least 75% of one of the reference lists in
`LEGAL_LISTS` (California protected classes, California sensitive personal information, GDPR special
categories), or uses explicit definition wording ("means", "the law defines … to include", "as defined by",
"may include … etc.") with at least five protected or sensitive terms, unless it's introduced as the
company's own list ("we collect the following …"). A list the company cut down or reworded is its own. Table
rows are tested cell by cell (Bumble's own profile list sits next to the GDPR definition in its legal-basis
column).

Two hand-marked samples checked this (2026-12-03, `--kind sensitive` and `--kind left_out`):

| Sample | Result |
|---|---|
| 40 counted hits in sensitive categories | 34/39 marked = 87% precision (95% CI 73–94%); precise geolocation 12/12 |
| 20 hits the first version of the rule left out as legal lists | 9/20 were real claims (the company's own edited lists: Allegiant, Rocket Money, Firestone, Sony/Crunchyroll, CarMax, Rover, Hinge…); genetic data and sex life were correctly left out 7/7 |

The first version (any line with five protected terms plus a phrase like "protected classification") left out
too much. It was rebuilt as the coverage test above, which agrees with 19 of the 20 marked rows (the twentieth,
Build-A-Bear's verbatim list, was marked as a real claim; under the rule it is legal text, like United Parks'
identical list). Other fixes from these samples: refusals ("does not intend to collect", "we do not
intentionally collect", "please do not send us"); messages *to* the company are a separate, non-sensitive item
("messages to the company"), because California's "contents of messages" category excludes messages the
company receives; "someone else that obtained your password", "these entities", "third-party pixels" and other
outside parties as subjects; rights-request instructions and rights tables ("verify your request", "toll-free
number"); table rows whose source is "prospective employees"; a B2B notice for business contacts embedded in a
consumer policy (Harley-Davidson); bare "workout(s)" ("follow workout commands") no longer counts as fitness
data; a refusal followed by "however" keeps the part after it (Peloton: "We do not collect health … however …
heart rate"); collection lead-ins longer than 12 words that end in ":" open a section; very long lines (a whole
policy on one line) are split into sentences before any line is skipped. On the five marked samples (209 marked
rows) the rebuilt measures keep 173 of 181 hits marked correct. The eight they drop: four verbatim legal lists
(Willow ×2 and Kia, marked before the legal-list rule existed; Build-A-Bear), a message to the company (Culver's),
an advertising network collecting (Mister Car Wash), and two dropped duplicate brands (Spirit Airlines, Lemon8).
Three hits marked wrong are now counted from correct evidence or a renamed item (Peloton, General Mills,
Brunswick). Because these changes
added about 1,200 hits that no sample has checked, a fresh spot-check of the rebuilt measures is the precision to
report (round 4, above).

**Data quality.** Companies with almost no items flagged documents that weren't privacy policies but had passed the text-quality check (a parked domain's policy for Sony PlayStation, Vimeo's Seller Addendum, a Rivian blog post, Booking.com's terms). Those are corrected before analysis.

## 5. Measuring Overreach

### Principle

The earlier design assigned each product category a "functional baseline" of the data it needs. That required deciding what a coffee maker needs, and the whole ranking depended on that judgment.

This design removes it. **Overreach is measured from the company's own stated purposes:** data the company itself says it uses for something other than delivering the product. The law supplies the rest. The CCPA requires collection to be "reasonably necessary and proportionate" to the disclosed purpose (§ 1798.100(c)), it defines which data is sensitive, and it defines "sold" and "shared". The project applies those definitions; it does not invent new ones.

### Metrics

No weights and no composite index. Each metric is a count a reader can check against the policy:

| Metric | Definition | Headline format (illustrative, no real data yet) |
| :--- | :--- | :--- |
| **Monetized categories** | Categories the policy says are used for a *Monetize* purpose | "[Brand]'s policy says N kinds of your data are used for advertising or sale" |
| **Sold or shared** | Categories the company discloses as sold or shared (legal disclosures) | "N in M fast food apps share your precise location for targeted ads" |
| **Sensitive data collected** | Sensitive categories collected, and how many go to a *Monetize* purpose | "N of 150 everyday products claim the right to collect biometrics" |
| **Practice flags** | Session replay, data broker enrichment, AI training, device sensors | "X% of appliance makers record keystrokes on their websites" |

Results are reported as counts per company and as percentages per utility tier. When a single ranking is needed (e.g. a "hall of shame"), companies are ranked by **monetized categories**, with ties broken by **sensitive categories monetized**. That rule fits in one sentence and has no tunable weights.

### Remaining judgment calls

These are the only subjective choices:

1. **Utility tier assignment**, by the observable connectivity rule in [§1](#product-tiers); each company's tier is in `curated_brands.csv` for anyone to dispute.
2. **Purpose bucket mapping**, fixed and published in `purpose_map.csv`, with the *Improve* robustness check.
3. **Policy scope**, reported as a column, and every headline is also computed on `product` and `brand` scope policies only, so results aren't driven by parent-company policies.

### Optional: measuring surprise

To turn "would people expect this?" into data instead of opinion, run a short survey (friends, or a paid panel such as Prolific) asking, for a sample of product–data pairs: *"Would you expect a coffee maker company to collect your precise location?"* Pairing the expectation rate with what the policy permits gives the project's strongest kind of finding: *"X% of people didn't expect this; the policy allows it."*

## 6. Validation (in progress)

**Sample.** [`src/validation_sample.py`](src/validation_sample.py) draws 25 companies with a fixed seed, stratified by tier (6 / 6 / 7 / 6), from policies that passed the quality check, into [`data/validation_sample.csv`](data/validation_sample.csv). Rows are ordered round-robin across tiers; the first 10 are the pilot used to choose the extraction method.

**Labels.** [`src/make_label_sheet.py`](src/make_label_sheet.py) builds [`data/validation_labels.xlsx`](data/validation_labels.xlsx): a Guide sheet with a decision rule for every field, a Companies sheet (scope, purpose linkage, practice flags, blanket purposes), and a Categories sheet (21 CCPA categories per company). Labels are made from the policy text alone, before looking at any extractor output.

**Scoring.** [`src/evaluate_extraction.py`](src/evaluate_extraction.py) compares an extractor's output with the labels and writes every disagreement, with evidence, for review.

Hand-label 25 policies, stratified by tier, and report precision / recall / F1 per field. The most important fields to validate are the ones headlines depend on:

| Field | Precision | Recall | F1 |
| :--- | ---: | ---: | ---: |
| `collected` (per category) | | | |
| `sold` / `shared` | | | |
| purpose bucket | | | |
| practice flags | | | |
| `policy_scope` | | | |

Also check that `purpose_map.csv` classifies phrases consistently: label 100 purpose phrases by hand without looking at the map and report agreement.

## 7. Analysis Plan

Every chart leads with a plain sentence containing a number, and every claim links to its `evidence_quote`.

* **The heatmap (centerpiece).** Rows are products, sorted from offline products (Tier 1a) through connected devices (1b) and retail (2) to online services (3); columns are data categories; color shows the strongest disclosed state (none / collected / disclosed / shared / sold). The point to make visible: rows for coffee makers and toothbrushes that look as red as rows for social media.
* **What you get vs. what they get.** One card per standout product: on the left, what the product does ("makes coffee"); on the right, what its policy says it collects and monetizes, with quotes.
* **Overreach by tier.** Distribution of monetized categories per tier, to test whether low-utility products collect less than digital platforms (or don't).
* **A morning's worth of policies.** Total reading time for the policies behind an ordinary morning: coffee maker, car, coffee shop app, grocery run.
* **Readability vs. selling.** Mann-Whitney U test of reading grade between companies that sell data and those that don't.
* **Third-party network.** Bipartite graph of brands → named ad-tech and data brokers (`networkx`), with centrality to find where the data ends up.
