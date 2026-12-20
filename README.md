# Why Does My Coffee Maker Need My Location? Quantifying Privacy Overreach Across 500 U.S. Consumer Brands

What exactly are you agreeing to when you buy a coffee maker, order a burger or start your car? This project uses programming to read the privacy policies of 506 U.S. consumer brands and count the kinds of personal data each one says it collects.

Status: in progress. I'm refining the way the program counts the kinds of data in a privacy policy.

## The Idea:

The U.S. has no single federal privacy law. The information that a company can collect about you depends on a patchwork of state laws, and most of us accept privacy policies without reading them. Who has the time? If I just bought a coffee maker, I'd like to be using it as soon as possible instead of combing through the pop-up legal document on the Keurig app.

The Reject Convenience video ["It's a coffee maker. How bad could it be?"](https://www.youtube.com/watch?v=LekFVRfbmgQ) went through Keurig's privacy policy by hand. I was inspired to create a program that can do something similar for hundreds of brands in order to answer two questions:

1. How much?
   * How many kinds of personal data do the privacy policies of everyday products say they collect, and how does that compare with online services?
2. Which kinds?
   * Which kinds of data, especially sensitive ones like health or precise location, show up more or less often in everyday products' policies than in other companies'?

## The Companies:

I started by making a list of 517 brands that sell to U.S. consumers. I picked 500 of them by hand to cover everyday life: kitchen and home devices, restaurants, carmakers, stores, airlines, phone companies and apps. The other 17, such as Clorox and Hershey, come from the S&P 500 and S&P 400, two lists of large and mid-sized U.S. companies. I added those because I didn't have enough brands that make offline products and food.

To be on the list, a brand has to sell directly to people in the U.S., have a privacy policy for them, and be a for-profit business covered by California's privacy law (more on that below).

Each brand goes into a group, called a tier, based on its product/service:

| Tier | Rule | Examples | # of Companies |
| :--- | :--- | :--- | ---: |
| Tier 1a: Offline products and food | The product doesn't connect to the internet | Keurig, KitchenAid, LEGO, McDonald's | 90 |
| Tier 1b: Connected devices and cars | The product normally connects to the internet | Ring, Peloton, Oura, Ember mug, Tesla | 87 |
| Tier 2: Stores and in-person services | You buy goods or an offline service | Walmart, Kroger, Delta, Great Clips | 187 |
| Tier 3: Online services | The product is the app or website | TikTok, Netflix, Venmo, Uber | 153 |

You'd expect an online service to gather a lot of data about you. Apps and websites can learn your IP address, what type of device you're using, and, if you allow it, even get access to your microphone and camera. But you might be surprised how much the companies behind offline products say they collect, too.

Of the 517 selected, 506 are measured. Seven of the others share a policy with a company already on the list, one has shut down, and three policies couldn't be retrieved.

Banks, insurers, health plans and credit bureaus are not on the list. Federal laws exempt most of their data from the state rules this project relies on, so their policies would look shorter on data than they are. Companies that are only partly exempt, such as payment apps, telehealth services, and pharmacies, are included and marked.

## What the Program Reads:

**The Privacy Policy:**

This is a company's public statement about the personal information it handles: what it collects, where it gets it, what it's for, who it's shared with or sold to, how long it's kept, and what choices you have.

No general federal law requires one, but a California law in force since 2004 (the California Online Privacy Protection Act) requires it of any commercial website or online service that collects personal information from Californians ([Cal. Bus. & Prof. Code §22575](https://codes.findlaw.com/ca/business-and-professions-code/bpc-sect-22575/) and [§22579](https://codes.findlaw.com/ca/business-and-professions-code/bpc-sect-22579/)).

If a policy misstates what the company does, the Federal Trade Commission can treat that as deceptive ([FTC, Privacy and Security Enforcement](https://www.ftc.gov/news-events/topics/protecting-consumer-privacy-security/privacy-security-enforcement); [FTC, Enforcement Authority](https://www.ftc.gov/about-ftc/mission/enforcement-authority)).

One policy usually covers a whole company, and often all of its parent company's brands.

**The State Notice:**

The California Consumer Privacy Act (CCPA) took effect in 2020 ([Cal. Civ. Code §1798.198](https://codes.findlaw.com/ca/civil-code/civ-sect-1798-198/)), and the California Privacy Rights Act (CPRA) expanded it from 2023 ([CPPA, FAQ](https://cppa.ca.gov/faq.html)). Together they make larger businesses say more. A business is covered if any of these is true ([Cal. Civ. Code §1798.140(d)](https://codes.findlaw.com/ca/civil-code/civ-sect-1798-140/)):

* it takes in more than about $28.5 million a year (the limit starting January 1, 2027, adjusted for inflation every two years; [CPPA, CPI Adjustment](https://www.cppa.ca.gov/regulations/cpi_adjustment.html))
* it buys, sells or shares the personal information of 100,000 or more people or households
* it earns at least half its revenue from selling or sharing personal information

A covered business has to list the categories of personal information it collects, what each is for, whether it's sold or shared, and how long it's kept ([Cal. Civ. Code §1798.100](https://codes.findlaw.com/ca/civil-code/civ-sect-1798-100/); [11 CCR §7012](https://cppa.ca.gov/regulations/pdf/ccpa_statute_eff_20260101.pdf)). The law names those categories, for example "identifiers", "geolocation" and "inferences" (guesses about you based on other data) ([Cal. Civ. Code §1798.140(v)](https://codes.findlaw.com/ca/civil-code/civ-sect-1798-140/)). Many companies copy its definitions word for word, which matters for the counting below. By late 2026 about 23 other states had broad privacy laws too (counting Florida's, which is narrower), about 19 of them in force ([Privacy Law Map, 2026](https://privacylawmap.com/blog/how-many-states-have-data-privacy-laws); [Clym, 2026](https://www.clym.io/blog/us-privacy-law-comparison-map)), so many companies now publish one page covering all the states. This project calls any such page or section a state notice.

Of the 506 companies, 97 have a state notice on its own page, 120 put it inside the privacy policy, and 289 have no separate notice. The program reads both documents where they exist and combines them.

Sources:

* California Business and Professions Code (the 2004 law): [§22575](https://codes.findlaw.com/ca/business-and-professions-code/bpc-sect-22575/) and [§22579](https://codes.findlaw.com/ca/business-and-professions-code/bpc-sect-22579/), on FindLaw
* California Civil Code (the CCPA, as expanded by the CPRA): [§1798.100](https://codes.findlaw.com/ca/civil-code/civ-sect-1798-100/), [§1798.140](https://codes.findlaw.com/ca/civil-code/civ-sect-1798-140/) and [§1798.198](https://codes.findlaw.com/ca/civil-code/civ-sect-1798-198/), on FindLaw
* California Code of Regulations, title 11 (11 CCR), the rules for following the CCPA: [§7011 on privacy policies and §7012 on notices at collection](https://cppa.ca.gov/regulations/pdf/ccpa_statute_eff_20260101.pdf)
* California Privacy Protection Agency (CPPA): [FAQ](https://cppa.ca.gov/faq.html) and [CPI Adjustment](https://www.cppa.ca.gov/regulations/cpi_adjustment.html), the inflation update to the revenue limit
* Federal Trade Commission (FTC): [Privacy and Security Enforcement](https://www.ftc.gov/news-events/topics/protecting-consumer-privacy-security/privacy-security-enforcement) and [Enforcement Authority](https://www.ftc.gov/about-ftc/mission/enforcement-authority)
* State counts: [Privacy Law Map](https://privacylawmap.com/blog/how-many-states-have-data-privacy-laws) (October 2026) and [Clym](https://www.clym.io/blog/us-privacy-law-comparison-map) (November 2026)

## How the Counting Works:

The program counts what the company's own documents say it collects or may collect.

It looks for 136 specific kinds of data, such as email address, GPS location, heart rate and voiceprint (a digital record of your voice that can be used to identify you). Each one is called an item, and the full list is in [`data/data_items.csv`](data/data_items.csv). I added and adjusted items as I checked the program's results by hand. There are 22 categories: California's privacy law names 21, and I added one specifically for children's information. Some categories count as sensitive, such as health, precise location and government IDs. California's law gives people extra control over this kind of data, including the right to limit how companies use it.

Each company gets a few simple counts:

* Items: how many specific kinds of data its policy says it collects.
* Breadth: how many of the 22 categories those fall into, or that the policy names directly.
* Sensitive items and sensitive breadth: the same two counts, specifically for sensitive items.

There's one gray area. A policy might say "We collect identifiers, such as your name and email address." Does the company collect your email address, or is that only an example of an identifier? You can't tell from the text, so items are counted twice: once with examples like these, and once without (`items_strict` in the data).

## How Accurate the Counts Are:

To check the program, I read random samples of its counts and mark each one right or wrong. I don't have any legal background, so these marks are my own reading of the policies, not a legal opinion. In the latest sample, 43 of 50 were right, or 86%. Because that's a sample, the true figure is probably somewhere between 74% and 93%. For sensitive items it was 35 of 40, or 88% (probably 74% to 95%). I fixed some of the errors I found afterwards and haven't sampled the counts again since.

The program also misses things. I estimate it finds about 79% of the listed items that policies say they collect (probably 76% to 82%), so the counts run a little low. That estimate is from before some later fixes that catch more.

[METHODOLOGY.md](METHODOLOGY.md) explains how both figures are worked out, and [SPOTCHECK_LOG.md](SPOTCHECK_LOG.md) lists every check and what changed after it.

## What This Can't Tell You:

* What companies really do. A company could collect more or less than its policy lists, and this project has no way to check that.
* What a policy says today. Each policy is a copy from one point in time, and companies update them often.
* What one brand does under a shared policy. Some brands use their parent company's policy, which may cover many products.

## The Steps:

| Step | What it does | Script |
| :--- | :--- | :--- |
| 1 | Builds the list of companies | [`src/01_build_companies.py`](src/01_build_companies.py) |
| 2 | Finds each company's privacy policy and state notice | [`src/02_discover_urls.py`](src/02_discover_urls.py) |
| 3 | Downloads the pages and pulls out their text | [`src/03_scrape_policies.py`](src/03_scrape_policies.py) |
| 4 | Counts the data each policy says is collected, and draws samples to check | [`src/04_collection_metrics.py`](src/04_collection_metrics.py) |
| 5 | Compares the tiers and makes the charts | [`src/05_analysis.py`](src/05_analysis.py) |

## Run It Yourself:

```bash
git clone https://github.com/abigailkeegan/us-privacy-overreach-audit.git
cd us-privacy-overreach-audit
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# a browser the program can control,
# for pages built with JavaScript
playwright install chromium

# the model that analyzes grammar
python -m spacy download en_core_web_sm

# optional: add a BRAVE_API_KEY to search
# the web for hard-to-find policies
cp .env.example .env

# Step 1: makes data/companies_seed_500.csv
python src/01_build_companies.py

# Step 2: makes data/companies_urls_500.csv
# (--no-search skips the web search)
python src/02_discover_urls.py

# Step 3: makes data/scrape_manifest.csv and
# data/policies/*.md (about 45 minutes)
python src/03_scrape_policies.py

# lists pages to save by hand
# (see data/manual_pages/README.md)
python src/03_scrape_policies.py --list-manual

# pulls the text out again without downloading
python src/03_scrape_policies.py --reextract

# Step 4: makes data/collection_metrics.csv,
# plus larger files that aren't in git
python src/04_collection_metrics.py

# draws a sample to check by hand
# (see data/MARKING_GUIDE.md)
python src/04_collection_metrics.py --sample 50 --kind all

# Step 5: makes data/analysis/*.csv
# and figures/*.png
python src/05_analysis.py

# runs the tests
pytest tests
```

Steps 2 and 3 pick up where they left off if you stop them.

After step 2, look in `data/companies_urls_500.csv` for rows where `needs_manual_review` is `True`. If the program found the wrong company, add the right web address to `official_domain` in `data/curated_brands.csv` and run steps 1 and 2 again.

## Progress:

- [x] List of 517 companies in four tiers
- [x] Find privacy policies and state notices, and check the doubtful ones by hand
- [x] Download the pages, including collapsed sections, archived copies and pages saved by hand
- [x] Count items, categories and sensitive data, and check how many counts are right
- [x] Estimate how many items the program misses
- [x] Check that each policy belongs to the right company (one was wrong: Bluesky, now fixed)
- [x] Write the code that compares the tiers
- [ ] Refine the rules for sensitive categories and check the changes
- [ ] Report results
- [ ] Optional: a table where you can look up a company

## What's in This Repository:

| File or folder | What it is |
| :--- | :--- |
| `README.md` | You are here |
| [`METHODOLOGY.md`](METHODOLOGY.md) | How each step works, and why |
| [`SPOTCHECK_LOG.md`](SPOTCHECK_LOG.md) | Every accuracy check, and what changed after it |
| [`requirements.txt`](requirements.txt) | The Python packages the program needs |
| [`data/DATA_DICTIONARY.md`](data/DATA_DICTIONARY.md) | What each column means |
| [`data/MARKING_GUIDE.md`](data/MARKING_GUIDE.md) | How to mark a sample right or wrong |
| [`data/curated_brands.csv`](data/curated_brands.csv) | The brands I picked by hand |
| [`data/url_review.csv`](data/url_review.csv) | My decisions on doubtful policy links |
| [`data/shared_policies.csv`](data/shared_policies.csv) | Brands covered by another company's policy |
| [`data/unavailable_documents.csv`](data/unavailable_documents.csv) | Documents that couldn't be retrieved or were dropped |
| [`data/app_loyalty.csv`](data/app_loyalty.csv) | Which companies have their own app or rewards program |
| [`data/data_items.csv`](data/data_items.csv) | The 136 items and their categories |
| `data/collection_metrics.csv` | The counts, one row per company (not in git) |
| `data/analysis/` | Tables from step 5 (not in git) |
| [`src/common.py`](src/common.py) | Helpers for names and web addresses |
| [`src/website_discovery.py`](src/website_discovery.py) | Finds policies on company websites |
| [`src/policy_text.py`](src/policy_text.py) | Helpers for reading policy text |
| `src/01_build_companies.py` to `src/05_analysis.py` | The scripts for steps 1 to 5 |
| [`tests/`](tests/) | Tests that check the code works |
| `figures/` | Charts from step 5 (not in git) |
