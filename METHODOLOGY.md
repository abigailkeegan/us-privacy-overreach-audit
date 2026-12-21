# How This Project Works

This is about how each step of the project works and why I did it that way. The [README](README.md) explains the project and its main terms, and [SPOTCHECK_LOG.md](SPOTCHECK_LOG.md) lists every accuracy check.

Let's define two terms first. The CCPA is the California Consumer Privacy Act, which makes larger companies say what personal information they collect. It was later expanded by the CPRA, so when I say "California's law" I mean both together. A state notice is the page or section where a company makes the disclosures that California's law, or a similar state law, asks for.

## Choosing the Companies:

To be on the list, a company has to sell directly to U.S. consumers, publish a privacy policy for them, and be a for-profit business covered by the CCPA. If a company turns out to have no California disclosures, the program flags it.

I left out banks, insurers, health plans, credit bureaus and consumer lenders because federal laws (GLBA, HIPAA and the Fair Credit Reporting Act) exempt most of their customer data. I also left out nonprofits and government bodies because California's law doesn't cover them. Payment apps, buy-now-pay-later services, tax preparers, telehealth companies and pharmacies are only partly exempt, so I kept them and marked them `regulated_exemption = partial`.

The [README](README.md#the-companies) shows the four tiers. If a brand sells both connected and offline products, it goes by its main product line. I split Tier 1 in two because a smart thermostat needs some data to work, and a burger needs almost none.

I picked 500 brands by hand (`data/curated_brands.csv`). I wanted at least 90 companies in Tier 1a, 80 in Tier 1b, 180 in Tier 2 and 150 in Tier 3. Tier 1a was still short, so I added 17 consumer goods companies from the S&P 500 and S&P 400.

That gives us 517 companies, and 11 of them had to be dropped (`data/unavailable_documents.csv`):

* Seven use the same policy as a company already on the list: Frontier (Verizon), Oral-B (Procter & Gamble), Nest (Google), Lemon8 (TikTok), Credit Karma (Intuit), Cox (Charter Spectrum) and KitchenAid (Whirlpool).
* Spirit Airlines shut down.
* I couldn't get the policies for Discount Tire, Sun Country Airlines and Under Armour.

So now we have 506 companies: 88 in Tier 1a, 86 in Tier 1b, 181 in Tier 2 and 151 in Tier 3.

## Finding the Policies:

Now we need to find each company's privacy policy and state notice. `src/02_discover_urls.py` does this in order:

1. First it finds the company's website. It looks the company up on Wikidata, a free database that lists official websites. The site has to be a U.S. one, and its address has to match the company's name. If none fits, it tries `www.<name>.com`.
2. Then it reads the links on the homepage and gives each one points for how likely it is to be the right one. A state notice has to say what it is, like "California", "CCPA" or "Notice at Collection".
3. If the homepage doesn't link a state notice, it looks for one inside the policy.
4. If the homepage doesn't link a policy either, it tries the usual addresses, such as `/privacy`.
5. If that doesn't work, it tries again with a real browser that it controls, and then with the latest copy in the Wayback Machine, a public archive of web pages.
6. Finally, it searches the web for the company's name. Most of the score comes from whether the web address matches the company. Job applicant pages, news pages and other countries' sites lose points.

The program tells websites who it is (`PrivacyPolicyResearch/0.1`). It also obeys `robots.txt`, the file where a website says what automated visitors may open.

### Checking by Hand:

Some brands have names that could mean a lot of things, like "Max" or "Ember", so I set the web address by hand for 67 of them. The program also marks a row `needs_manual_review` if it found no policy, if it wasn't sure of the homepage, or if the policy's address matches neither the homepage nor the company's name. I checked those and put my corrections in `data/url_review.csv`, which the program applies on every run.

## Downloading the Text:

Next, `src/03_scrape_policies.py` downloads each page. It starts with a controlled browser and opens every collapsed section. If it gets fewer than 150 words, it tries a plain request, and then the Wayback Machine. Some sites block programs and have no archived copy, so I save those pages myself (`data/manual_pages/`). Where the archived copy was several months old, I tried again with PoliPy, a privacy policy scraper from UC Berkeley's BLUES lab. It got current copies of six of them, which are logged as `polipy`.

A web page has a lot on it besides the policy, so a tool called Trafilatura picks out the main text. Sometimes it leaves out part of the policy. If the whole page has at least 1.5 times as much text as Trafilatura kept, or if Trafilatura dropped a real amount of the text about data practices (at least 150 words, and at least 5% of that text), the program uses the whole page instead. Other times there is text we don't want, so the program removes cookie pop-ups, page code, terms of use, translations, old versions, and notices for employees or job applicants.

If a link points to one section of a page, the program keeps only that section. Then it labels each document `ok`, `short` (under 1,000 words) or `off_topic`, and only the `ok` ones are measured.

We also need to know that each policy belongs to the right company. I searched every policy for the company's name, and I read the opening of the 166 whose homepage was a guess or a weak match. Later checks still found a few wrong ones, like a planner shop's policy in place of Bluesky's, and I fixed those.

`data/scrape_manifest.csv` records where each document came from, when, and a fingerprint of the original file. The policies themselves aren't in this repository because they belong to the companies.

## Counting the Data:

Now that we have the text, `src/04_collection_metrics.py` reads each company's policy and state notice together and counts the data they list.

### Items and Categories:

An item is one specific kind of data, such as email address or heart rate. There are 136 of them, listed in `data/data_items.csv`. A category is a broader group of items. There are 22 categories: 21 come from California's law, and I added children's information. If an item doesn't fit any of them, it goes under "Other".

Eleven categories are sensitive. Ten come from California's law: government IDs; account log-ins; precise location; race, religion, union membership and citizenship; contents of messages; genetic data; biometrics used to identify you; health; sex life or sexual orientation; and neural data.

The eleventh is children's information. Since 2026, California's regulations also treat personal information as sensitive when a business knows it's about someone under 16 ([11 CCR §7001(bbb)(4)](https://cppa.ca.gov/regulations/pdf/ccpa_statute_eff_20260101.pdf)).

### When an Item Counts:

Seeing the words "email address" in a policy isn't enough. The policy has to say that the company collects it, so an item counts if it's in one of these:

* A sentence in which the company collects something ("we collect your email address") or you provide it ("you may provide your name"). A grammar tool called spaCy checks who is doing the collecting, and that the sentence isn't saying they don't collect it.
* A line under a heading like "Information we collect", or in a list that comes after an introduction like "We collect the following information:".
* A table row. Some policies use a table with one row per kind of data and a column saying whether the company collects it. The row counts unless that column says "No".
* A sentence about cookies or similar trackers, such as "We use cookies to improve our site". This counts as collecting cookies, but not any other data, because it doesn't say what the cookies record. If it does say, as in "We use cookies to remember your language settings", then that counts too.

A lot of lines mention data without saying the company collects it, so these don't count:

* a company saying it doesn't collect something ("we do not collect")
* explanations of your legal rights, such as "You can ask us to delete your email address and phone number"
* what data is used for ("to send you offers")
* what other companies collect, or what cookies can do in general
* information about job applicants, employees or business contacts

If the data is about a customer's pet, it only counts as "pet information". If it's about a customer's child, it only counts as "children's information", except that photos and video count whoever is in them.

### Statements, Examples and Copied Law:

| Kind | Example | What it counts toward |
|---|---|---|
| Statement: the company names the data directly | "We collect your email address" | The category, `items` and `items_strict` |
| Example: the company names it to explain a legal category | "Identifiers, such as name, email address…" | The category and `items` |
| Legal list: the law's own list, pasted in | "Age (40 years or older), race, color, ancestry, … genetic information" | The category only |

When a company gives an example, we can't tell whether it collects that exact thing. So the program keeps two counts, one with the examples (`items`) and one without them (`items_strict`).

Some companies paste in the law's own list. That tells us the company collects something in that category, but not which things, so only the category counts. If a company has shortened or reworded the list, the program treats it as the company's own and counts the items. This is a judgment call, so I also run the comparison with the copied lists counted. The exact test for a copied list is in `src/04_collection_metrics.py`, and [DATA_DICTIONARY.md](data/DATA_DICTIONARY.md) lists every count.

## Checking the Counts:

### Are the Counted Items Real?

To find out how often the program is right, I have it draw a random sample of the items it counted. I mark each one right or wrong, following [MARKING_GUIDE.md](data/MARKING_GUIDE.md). The share that's right is called precision. A sample is only an estimate, so each one has a range where the true figure probably falls (a 95% confidence interval, using Wilson's method).

| Round | Right | Precision | Range |
| :--- | ---: | ---: | :--- |
| 1 | 46 of 50 | 92% | 81–97% |
| 2 | 43 of 50 | 86% | 74–93% |
| 3 | 49 of 50 | 98% | 90–100% |
| 4 | 47 of 50 | 94% | 84–98% |
| 5 | 44 of 50 | 88% | 76–94% |
| 6 | 43 of 50 | 86% | 74–93% |
| Sensitive items only | 35 of 40 | 88% | 74–95% |

After each round I fixed what I could and drew a new sample. The rules changed a lot after round 4, so the last two rows are the ones to use. I have fixed some of the errors from those two samples since then, but I haven't sampled the counts again. The sensitive sample is also too small to compare the tiers.

### Are the Texts Complete?

A saved page can be missing part of the policy, for example when a section didn't open or a notice is on a separate page. To check, I compared my texts with the copies of the same policies kept by [Open Terms Archive](https://opentermsarchive.org), which saves the terms and privacy policies of many online services. It has 56 of the companies here. The program counts both copies with the same rules (`src/ota_compare.py`), so a big difference points to a problem with one of the texts.

For most of them, the two counts were within three kinds of data of each other. The bigger differences showed that I had saved IKEA's policy for the Netherlands, and that Pinterest and Temu keep their U.S. state notices on separate pages. I fixed all three. Open Terms Archive's data is shared under the ODC-BY 1.0 license, so credit goes to Open Terms Archive contributors.

### What Does the Program Miss?

We also want to know how many real items the program doesn't find. The share that it does find is called recall.

When I checked this, there were 5,400 items mentioned somewhere in a company's documents but not counted, and 16,060 that were counted. I checked 50 of the 5,400 at random, and in 35 of them the policy did say the company collects the item. If we use that share and a precision of 86%, the program finds about 79% of the items that policies say are collected. The range is 76–82%, but that only covers the uncertainty in those 50 rows.

This estimate doesn't include any data that isn't one of the 136 items. I have also made fixes since then that count 14 of the 35 missed items, so the program probably misses a little less now.

## Comparing the Tiers:

Now we can compare the tiers, which is what `src/05_analysis.py` does. Longer policies name more items, so it wouldn't be fair to just compare the counts. Instead I use linear regression, a standard method for comparing groups while holding other things equal. The model accounts for how long the policy is (on a log scale), whether the company has a state notice, and whether it's partly exempt. Tier 1a is the group that the others are compared with.

Each difference comes with a p-value, which is how often a difference at least that large would show up by chance if the tiers were really the same. The models use ordinary least squares with HC3 robust errors, a joint test of all the tier differences, and a Poisson model as a second opinion.

I made some choices along the way that could affect the answer, so the program repeats the comparison:

* with `items` and with `items_strict`
* without the partly exempt companies
* without Tier 1a brands that are close to being connected devices
* counting the items in copied legal lists
* accounting for whether the company has its own app and its own rewards program, which I marked by hand (`data/app_loyalty.csv`)

The program also compares the share of companies in each tier that list each category (chi-square tests, with Benjamini–Hochberg adjusted p-values). And it finds the companies that list far more or fewer items than we would expect from the length of their policy.

## What These Numbers Can and Can't Show:

A policy shows what a company says it collects or may collect. The company could collect more or less than that, and this project has no way to check. So every result here is about what policies say.

A few companies are measured lower than they should be. Polestar's and Dyson's policies point to separate notices for each product, and Audi's California notice is a table inside a PDF.
