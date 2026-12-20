# Methodology

This document covers the details behind the README: how companies are sampled, how "overreach" is measured, how features are extracted, and how the extraction is validated.

## 1. Sampling

The sample is built to answer one question: **what do Americans agree to just to use an ordinary product?** Because the measures come from companies' own disclosures under California's privacy law (§4), every company must be one whose disclosures are comparable under that law.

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

Some brands share one privacy policy (e.g. Venmo and PayPal, Hulu and Disney+, Oral-B and Procter & Gamble). Counting both would count one policy twice. After URL discovery, brands that resolve to the same policy are grouped, and statistics are computed **per distinct policy**, with the brands each policy covers listed alongside.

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

**Sections trafilatura leaves out (2026-12-19).** Trafilatura can skip whole sections or lists of a page while
keeping enough that the page body isn't 1.5 times longer: Cameo's "How We Share" (3,200 of 10,900 words),
Orangetheory's categories of information, PayPal's categories collected. Hand-saving the pages didn't help: the text
was in the saved page and lost on extraction. So the page body is also used when it has at least 150 words, and 5% of
its words, in sentences about the company's practices (ten words or more, "we … collect/share/use…" or "personal
information") that the extracted text lacks; contract text ("these terms", "arbitration") doesn't count, so a terms
page beside the policy doesn't trigger it. Sentences are matched on a stretch from their middle, since a bold label or
table cell can start them differently in the two versions. The body is converted with bold and italic kept, because
many policies use a bold or italic line as a heading ("*CCTV*") that stage 5 reads as a section start. This changed
43 pages and added 154 company–items (Glassdoor 25, Orangetheory 22, PayPal 15, Main Event 15, Mattel 13, Little
Caesars 12) and removed 27: 9 from Main Event's policy, rewritten since it was first saved, and the rest
are hits from sharing or minors sections the old text had run together. Every hit marked correct in a spot-check is
still counted (LinkedIn's calendar data needed "calendar meeting information" added to its pattern).

**Spot-check of changed hits (2026-12-20).** Together the sensitive-category fixes and the extraction fix changed 405
company–items. A sample of 30 added and 30 removed (`spotcheck_13_2026-12-19_changes.csv`, kind `changes`) was hand-marked: 26 of
the 30 added are correct (87%, 95% CI 70–95%), and 28 of the 30 removed were rightly removed (93%, 79–98%). The two
wrongly removed are LinkedIn's approximate location and password, lost when the page body's line breaks split its
registration sentence. The four wrong additions: an erasure-request sentence (BetterHelp), user-to-user chats
(Glassdoor), a payment processor's collection (Niantic) and California's legal list of customer records
(Orangetheory).

**Fixes after the changed-hits spot-check (2026-12-20).** (1) "You must / need to / will need to / are required to
provide …" is the reader giving the company data, like "you may provide" (LinkedIn's registration sentence, GasBuddy's
checking account). (2) What the company's own scan or device measures is collected ("This scan will measure your body's
muscle mass …"). (3) A table row whose second cell is a sentence saying "we collect …" counts even under a heading about
uses, and isn't taken for a header row (Best Western's "Use and processing of the information we collect" table); a
header cell that asks "Have we collected …?" stays a header. (4) A sentence about a third party collecting "in
accordance with its own privacy policy", or saying a third party "does not share" data, is left out (Niantic's payment
processor). (5) "Physical description" doesn't match California's customer-records wording "physical characteristics or
description" unless the company adds its own example ("(such as any size preferences …)", Poshmark). Patterns: bank
account adds "checking/savings account"; loyalty and rewards activity adds "redemption details/history/information" and
"point redemptions". Together these added 63 company–items and removed 38 (35 of them the statute's physical-description
wording); no spot-check hit marked correct was lost, and the two wrong additions they target (Niantic, Orangetheory)
are gone.

**Spot-check of the hits those fixes added, and its fixes (2026-12-20).** A random 30 of the 63 added hits
(`spotcheck_14_2026-12-20_rule_fixes.csv`, kind `rule_fixes`) scored **21/30 = 70% (95% CI 52–83%)**, below the 94% for
all counted hits. The nine wrong: purposes read as data (Macy's coupons and sweepstakes, Best Western's coupons), patterns
that were too broad (Valve's card "security code", Amazon's "redemption information", Meijer's comments to customer care,
Dillard's and Cinemark's feedback counted as survey responses) and a business owner's address (Yelp). The fixes: (1) in a
"we collect" table row only the cells that say so count, and "information we collect" used for a purpose doesn't make a
row a collection row; (2) rows that begin "If you represent a business" are left out; (3) a sentence about requests or
rights in such a row drops itself, not the row (Yelp's account row lists gender, birth date and ZIP code); (4)
"redeem rewards" and "redemption information" need to be about rewards used, not a purpose or an unnamed redemption;
(5) a payment card's security code isn't a security question or code for an account; (6) comments to customer care are
messages to the company; (7) **feedback is now its own item**, and survey responses need a survey, questionnaire or poll
in the same sentence. Earlier rounds marked feedback correct under "survey responses" (Stop & Shop, OpenAI, Shipt); those
marks and scores stand as scored then. Counted company–items went from 16,736 to 16,768: 162 added (144 of them feedback)
and 130 removed (98 survey responses, 23 security questions). All 217 companies counted for the old item are counted for
feedback, survey responses or both (46). One hit marked correct is lost: Foot Locker's "redemption information", whose
sentence doesn't name rewards. Fix 3 alone added 18 hits at six companies; two at Build-A-Bear look like purposes and
remain. The new hits have not been spot-checked.

**Fixes after round 5 (2026-12-20).** (1) An employer counts only as a fact about the reader (a name, "information about
your employer", beside a job title), not as a source or another party ("from your employer", "your doctor, coach,
trainer, employer"): 74 hits to 42, so this was a repeated error, not a single one. (2) Bullets under "We use your
information to …:" inside a collection section are uses, unless a bullet says what is collected or provided. (3)
Sentences that begin "If you are a company/vendor/supplier …" or "We also collect information from suppliers …" are left
out, like the business-owner rows. (4) "Social insurance" isn't insurance, "its age" and "the age of your home" aren't a
person's age, and "derived from device information" isn't device information. Together: 1 hit added and 53 removed
(16,768 to 16,716 company–items). All six errors are gone and no hit marked correct is lost. Two real ones may be: the
KinderCare and Jiffy Lube use lists named payment details, usernames and browsing history they don't list in the same
words elsewhere. The 88% describes the measures before these fixes.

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

## 4. How Much Data Is Collected

[`src/05_collection_metrics.py`](src/05_collection_metrics.py) measures, for every company, how much data its policy says it collects, using a published lexicon ([`data/data_items.csv`](data/data_items.csv): 133 specific data items such as email address, GPS, heart rate or voiceprint, each mapped to one of the 21 CCPA categories or "Other"). Nothing is weighted or combined; each measure is a count:

| Measure | Counts |
| :--- | :--- |
| `breadth` | CCPA categories collected (0–21) |
| `sensitive_breadth` | of the 10 sensitive (CPRA) categories |
| `items` | distinct specific data items the policy lists as collected, i.e. says the company collects or may collect (granularity) |
| `items_strict` | of those, items listed in a direct statement, not only as an example of a CCPA category |
| `sensitive_items` | items in sensitive categories |
| `sensitive_items_strict` | sensitive items listed in a direct statement |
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
| 5 (2026-12-20) | 50 random hits, 49 companies, after the sensitive-category, extraction and rule fixes | 44/50 = 88% (76–94%); statements 37/42, examples 7/8 | table 10/11, section 26/30, sentence 4/5, lead-in 4/4 | 6 errors, 6 causes: location "derived from device information" (Max); an employer named as a source (Washington Post); a list of uses (KinderCare); "social insurance number" counted as insurance (Coinbase); the age of a home (PODS); a supplier's government identifier (Shake Shack) |
| Recall (2026-12-13) | 50 uncounted company–item pairs (`--kind missed`), marked "does the policy say anywhere that the company collects this?" | recall 80% (78–83%); 35/50 = 70% (56–81%) of uncounted pairs were real misses | — | see **Recall** below; about 81% without two implied-holding calls (Arlo, Washington Post) |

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
longer counted; "device model and type" became "device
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

**Round 5 is the precision to report for the current measures: 88% (95% CI 76–94%) for `items`, and 37/42 = 88%
(75–95%) for the statements that make up `items_strict`.** It replaces round 4 (94%, 84–98%), drawn before many rule
changes; the three-row difference is within chance (Fisher p = 0.49). Round 5 was drawn before the fixes to its own
errors, below. After round 4: "national origin" matches "ancestry" only in
lower case and not in a web address (the company Ancestry, usprivacyrequests@ancestry.com); "thermal or olfactory data"
needs thermal imaging, a thermal camera or body temperature, not California's sensory-data wording ("audio, electronic,
visual, thermal, olfactory") or vehicle temperatures. This removed 47 hits (43 of them that legal wording). A narrower
"app usage" was tried and dropped: it removed about 150 real hits ("Usage information: we collect information about your
interactions…") to fix one error, so Hertz's rental "usage information" stays a known false match. Bluesky was being
measured from bluesky.com, an unrelated planner company (a wrong Wikidata match); it is now measured from
bsky.social's policy (`url_review.csv`).

**Wrong-company check (2026-12-19).** Every measured company's text was searched for the company's name, and the
entity each policy calls "we" was compared with it. 14 policies never name the company and 10 name a different entity
as "we"; all 24 are the company's own policy under a parent or operating company's name (Conair for Cuisinart, Tractive
for Whistle, Apption Labs for Meater, Fitness International for LA Fitness, NBCUniversal for Peacock, Sony Pictures for
Crunchyroll, Feit Electric for LIFX, Wakefern for ShopRite, FCA US for Stellantis, and similar), or a name the search
missed (HP, LG, AMC, X). The brand's own site links or redirects to the parent's policy in the doubtful cases
(crunchyroll.com/privacy, whistle.com, rachio.com's policy at Rain Bird). The 166 companies whose homepage came from a
guessed, low-notability or weak Wikidata match were also read by their policy's opening sentence against their
sub-sector, which is how Bluesky had been found; none was another company with the same name.

**Stale and duplicate documents (2026-12-03).** Twenty documents had come from archived copies older than 2026
(Lululemon's from 2015, Hy-Vee's from 2017), because the stored policy URLs had moved. The project owner saved the
current pages by hand; they replaced the archived copies for 16 companies, plus Vimeo's long-missing policy. Adidas's
2021 copy was dropped (its current U.S. policy was already in the dataset; the new save was the Oman site). Whoop's,
Frigidaire's and Vimeo's old state-notice URLs now redirect to their policies or to unrelated terms, so each is counted
once. Dyson's new save was complete, but its whole page sits inside one ASP.NET `<form>`, and the extractor removed forms (meant
for search boxes and sign-up popups); it now keeps a form that holds at least half the page's text, which changed no other
document. Weber's main privacy page says nothing about collection, so Weber is measured from its California notice. That notice
was counted as listing 0 items because its list follows a long paragraph that ends "Weber has collected the following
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

**Low-outlier check (2026-12-04).** The companies listing far fewer items than their policy length predicts were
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
have not been spot-checked as a group. They change one result: counting examples, tiers 1b and 3 now list about 2 fewer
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

**Recall (2026-12-13).** Precision says nothing about items the measures miss. To estimate those, stage 5 also lists
every lexicon item whose words appear somewhere in a company's documents but which wasn't counted for that company
(`data/collection_missed.csv`, 5,400 company–item pairs, against 16,060 counted hits). A random 50 of them
(`--sample 50 --kind missed`) were marked Y if the policy says *anywhere* that the company collects the item (a real
miss), N if it doesn't (the words appear only in a heading, a definition, the law's own list, a setting the reader
changes, or a page that isn't the company's). **35/50 were real misses (70%, 95% CI 56–81%), so recall is about 80%
(95% CI 78–83%)**: roughly 3,800 real items missed against about 15,100 counted correctly (precision 94%, round 4; with
round 5's 88% the same sample gives 79%, 76–82%). Two of the
35 are implied rather than stated (Arlo lets you designate emergency contacts; the Washington Post sends newsletters
based on your preferences); without them, 33/50 = 66% and recall is 81% (78–84%). The interval reflects only the
sample of misses (precision is held at 94%), and recall is relative to the lexicon: data a policy mentions in words no
lexicon item matches is outside the pool. The misses had many small causes rather than one — wording a pattern lacked
("pages you visit", "images" you contribute, "geodemographic"), collection stated with a verb that isn't a collection
verb ("we use cookies"), sentences skipped whole because another sentence in the paragraph mentioned opting out or
"your choices", headings with a section number ("**1. Personal Information
Collection**"), company-style tables without CCPA category names, sub-headings that name an item, PDF "o " bullets,
and "Examples include:" lists — and each was fixed separately (below). Two more were implied, not stated, and are
left as misses. The N's were mostly first mentions in headings
or definitions where the item is collected nowhere, and three state notices taken from third-party sites (below).

**Fixes after the recall sample (2026-12-13).** One at a time, each compared with the marked samples and the run
before it: (1) notices for employees, contractors or job applicants inside a consumer page are cut from the company's
text, from their title heading to the next document title at the same level (or the end): KinderCare's legal page ends
with its "Employee and Contractor Privacy Policy" (the sample's KinderCare row came from it), and Whisker, Victoria's
Secret, Stater Bros, Massage Envy's state notice and Driven Brands' privacy center (Take 5 Oil Change, whose second half
is a notice for applicants and employees) hold similar notices; a scan of every saved document found no others. Their
word counts fall by 120–3,500. (2) Collection headings may carry a section number ("**1. Personal Information
Collection**"); PDF bullets ("o ", "") and curly apostrophes ("driver’s license") read like their plain forms.
(3) A line that only introduces a list ("Examples include:") continues the collection section, or the collection
sentence, before it; a short sub-heading naming a kind of data ("**Device Information**", "**Information Shared in
Communication With Us**") keeps a collection section open and counts like the lines under it, unless it is about use,
sharing, keeping, rights, sources or another topic; and a company's own table under a collection heading counts when
its first cell names a kind of data ("| Preference data | … your allergies … |"), without a CCPA category name.
(4) "We use cookies / pixel tags / web beacons …" counts, for the tracking items only. (5) In a paragraph, a sentence
about rights, requests or refusals skips only itself; the paragraph's other sentences still count when they say the
company collects or uses tracking technologies ("We use technologies like cookies and pixel tags … You can opt out …"),
and "subject to your choices, we collect …" isn't rights talk. (6) Item wording: "pages you visit" and "URLs of any
pages", images and videos you contribute or upload, "photos, videos", "commenting on" and online forums, how an
appliance operates, "geodemographic". (7) Children's-privacy boilerplate ("If we learn that we have collected personal
information from a child under 13, we will delete it", "we do not knowingly solicit or collect …") no longer counts; it
had counted "age or date of birth" for 11 companies. A first version of (3) kept sections open through headings about
use ("How do we use personal information?", "We use your personal information to:") and was narrowed; a first version
of (5) counted any remaining sentence of a rights paragraph ("You can download the AppChoices app …") and now needs a
collection statement. Ticketmaster's disclosure table (categories marked only as disclosed to recipients) still doesn't
count as collection. Together these added 570 hits and removed 41 (30 from staff notices, 11 boilerplate), changing
300 companies' item counts (mean +1.0) and 56 companies' breadth; every hit marked correct in the nine samples is still
counted, 14 of the 35 sampled misses are now counted, and none of the 15 non-misses. Recall hasn't been
re-estimated: the 80% above describes the measures before these fixes. A random 40 of the 570 added hits (38
companies) were drawn once from the before/after comparison and marked (`data/spotcheck_10_2026-12-13_missed_fixes.csv`; score
with `--score-sample --kind missed_fixes`): 33 of 39 correct, 85% (95% CI 70–93%), below the 94% for all counted
hits. One row was left unmarked: it came from Google's general policy, then measured for Fitbit (see the URL fixes below). By context:
section 21/24, sentence 3/7, table 4/4, tracking 4/4. The six wrong: a pet's weight (Chewy); a sentence on how parents
can reach the company about a child's data (Levi's); "content to us" in a Terms of Use sentence (The Weather Channel);
a "unique identifier" that the policy defines as the device identifier, also counted as a cookie identifier (FanDuel);
"handle" used as a verb (Dropbox); and a list of what a consenting user shares with an enterprise data recipient,
counted because the section stayed open (Oura). The added hits are 3% of all counted hits, so at 85% they lower
overall precision by about 0.3 points.

**Fixes after the added-hits sample (2026-12-13).** Each of the six errors was fixed by a rule, checked against every
marked sample: (1) an item matched in words about the customer's pet ("information about your pet(s), including name,
breed, … weight", "pet's name, weight, age", "Pet Information, such as … pet medical information") counts only as pet
information; (2) "handle" counts as a username only as a noun ("social media handle", "game handle"), not "how we
handle your data"; (3) the children's-data boilerplate also covers "if a user or their parent … believes we have
collected … a minor"; (4) after a lead-in to what is shared with someone else ("the Data Recipient may get access to
the following personal data:", "we may have disclosed … the following categories … to the following categories of
third parties:"), the lists and labels below don't count, and an open collection section closes; (5) a "unique
identifier" that the policy defines as the device identifier isn't also a cookie identifier; (6) "content to us" in a
sentence about the Terms of Use isn't user content. The sleep-data item now also matches "sleep stages", "sleep
phases", "duration of sleep" and "logs for … sleep". Together these removed 40 hits at 29 companies (mean −0.08
items) and added 2 (sleep data at Fitbit and iFIT); every hit marked correct in the ten samples is still counted. Rule
(4) also stopped counting some text that a section had wrongly kept open past a disclosure list: Sam's Club's list of
categories sold or shared, Ring's categories disclosed for a business purpose, and rights or verification text at
Kimberly-Clark, The Children's Place and Vitamix. Three cookie descriptions at Shein were lost the same way. When
spot-check samples are drawn, a short bullet is now traced to the document where it is a whole line, so a state-notice
bullet isn't credited to a policy sentence with the same words (TurboTax's sample row linked the policy). All 42 changed hits (40 removed, 2 added) were put in
one spot-check file (`data/spotcheck_11_2026-12-13_sample_fixes.csv`, column `change`; score with `--score-sample --kind
sample_fixes`): Y on an added hit means it's correct, Y on a removed hit means the fixes dropped a real statement.

**Sensitive-category checks and fixes (2026-12-19).** The 42 changed hits above were marked: both added hits are
correct, and 31 of the 35 marked removals were right (89%, 95% CI 74–95%); five Sam's Club rows were left for the
rerun below. The four real statements removed were company-specific cookie descriptions (Shein's analytics cookies,
"items in your shopping cart", Mint Mobile's persistent cookies) and Ring's crash reports, in a disclosure list but
stated as "a service provider to help us gather crash reports". A second check took 30 counted hits in eight sensitive
categories at offline-product and food companies, picked as candidate examples for a chart
(`data/spotcheck_12_2026-12-17_chart_examples.csv`): 18 of 30 correct (60%, 95% CI 42–75%), well below the 87% of the random
sensitive sample. Health (5/5) and race, religion, union and citizenship (4/4) held up; biometric information (0/4),
message contents (0/2) and genetic data (0/3) did not. The errors and the fixes, each checked against every marked
sample: (1) partial denials — "we do not have access to the fingerprint or facial data", "we do not generate
voiceprints", "the biometric template … never leaves your device" — drop their sentence, or only the clause from
"although"/"but" on ("… your transaction history, although WHOOP does not have access to payment card …"), and a table
row that holds one; (2) "fingerprint" doesn't count in "device fingerprinting", a quoted "fingerprint", or "fingerprint
or face unlock", and "no biometric data" isn't biometric data; (3) "location services" alone isn't real-time location
(45 hits; "real-time geo-location" and "real-time information about the location of your device" are); (4) "in-app
messages" and messages sent "via direct message" by the company aren't message contents; (5) a sentence on the right
to consent to collection ("You have a right to consent prior to our collection of … genetic or biometric data …") is
rights talk, and a definition introduced by "Definition of" or "refers to" with five or more protected terms (Colgate's
Taiwan definition of personal data) is legal text; (6) a lead-in with "processes the following … data" opens a
collection list (Oura's seven categories, 13 items, had been skipped); (7) "These cookies collect …" and "our pixels
…" are the company's own tools, and "we use cookies to keep track of / remember / store …" counts for every item, not
only the tracking items; (8) a bullet in a disclosure list that says the company gathers the data ("help us gather")
counts; (9) "we may collect … the categories of personal information listed below" opens a list even without a colon;
(10) a data row with Yes/No answers is never taken for a table header (Wingstop's "Did we collect?" column had been
hidden, so its "No" rows for genetic data and sex life counted). Walmart's and Sam's Club's policies were re-saved by
hand with their collapsed "What Personal Information Do We Collect?" lists open (33 and 32 more items). Together:
135 hits added and 89 removed (16,538 to 16,584 counted); no hit marked correct in an earlier sample was lost by
these fixes (Chipotle's real-time location briefly was, and is why (3) keeps its wording). The Mint Mobile and Shein
shopping-cart sentences, generic descriptions of what cookies do, are still not counted. Precision and recall above were not
re-estimated.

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

**Data quality.** Companies with almost no items flagged documents that weren't privacy policies but had passed the text-quality check (a parked domain's policy for Sony PlayStation, Vimeo's Seller Addendum, a Rivian blog post, Booking.com's terms). Those are corrected before analysis. The recall sample (2026-12-09) found three "state notices" that were third-party
pages, picked up by the web-search fallback: In-N-Out's was a hellowarrant.com summary of the CCPA regulations,
Chamberlain MyQ's the regulation text on law.cornell.edu, and Mercari's the California Attorney General's CCPA page.
They are dropped in `url_review.csv` (state notice `none`); each company's California section is in its own policy.
Only their word counts changed. The recall-fixes spot-check (2026-12-13) found Fitbit measured from Google's general
privacy policy, the same document as Google's own row (tier 3), with Google's CCPA report as its state notice; that
policy doesn't describe Fitbit's devices (the sampled hit was a YouTube Studio ID check). Fitbit's privacy link leads to
its own Fitbit Privacy Policy on Google's help site, which has a California section, so Fitbit is now measured from
that page alone (45 → 32 items, 10,898 → 5,013 words). Users who sign in with a Google Account are covered by Google's
policy instead; the Fitbit policy is the one written about the product.

## 5. Analysis

[`src/06_analysis.py`](src/06_analysis.py) compares tiers on every measure. Each measure is regressed on tier (tier 1a as
reference), log policy length, whether the company has a state notice, and partial GLBA/HIPAA exemption, by ordinary least
squares with robust (HC3) errors, with a joint test of all tier differences and a Poisson model as a check. The same models
are rerun without partly exempt companies and without tier 1a's borderline brands (smart kitchen, appliances, audio,
personal care and fitness devices), and `items` and `sensitive_items` are rerun counting the items left out as legal
lists (the law's own lists pasted into a policy, §4), so the legal-list rule's effect on the tier comparison is visible;
both item measures (`items`, `items_strict`) are analysed side by side. Category
prevalence by tier is tested with chi-square tests, adjusted for 21 comparisons (Benjamini–Hochberg). The models are also rerun with two
hand-marked flags, whether the company runs its own US consumer app and its own rewards or loyalty program
(`data/app_loyalty.csv`), because tier is about what the product needs while an app is how it's sold: McDonald's food
needs no data, but its app collects plenty. The flags are marked company by company in
`data/spotcheck_app_loyalty.csv` (instructions in `data/MARKING_GUIDE.md`); `src/app_loyalty_suggest.py` pre-fills a
suggestion and the policy sentence behind it, since policy text alone can't settle it (Hormel's policy mentions "our
websites, mobile applications" in a list of IT services; Burger King's names its app once). Companies furthest
above or below what their policy length predicts are listed as outliers. Outputs are in `data/analysis/` and `figures/`.

## 6. Approaches tried and dropped

The project started with a broader aim: to extract, for every data category, whether it was collected, sold, shared or
disclosed, and the purposes the policy gave for it, and to define "overreach" as data used for anything other than
delivering the product. Three extractors were built for that and piloted on 10 companies:

* **Rules:** regular expressions over CCPA disclosure tables and sentences, with flags such as session replay and data
  brokers.
* **Classic NLP and small local models (no LLM):** spaCy for grammar, a sentence-embedding model to find relevant
  sentences, and a natural-language-inference model to judge them.
* **An LLM extractor (Claude):** structured extraction with a quote for every answer.

Purposes were sorted into Deliver / Improve / Monetize by a hand-written purpose map, and accuracy was to be measured
against hand labels for 25 companies. The project was then narrowed to one question that one person can answer without
paid models: how much data each policy says is collected. Sold/shared status and purposes proved hard to read reliably,
since companies' tables are inconsistent and even trained annotators disagree on them, and the label workbook needed more
hand time than the project had. The extractors, purpose map and label pilot were removed from the repository on
2026-12-09; they remain in its git history. Some of their text helpers (the CCPA category patterns, table and sentence
splitting, and the grammar check) were moved unchanged to `src/policy_text.py`, which the collection measures use.
