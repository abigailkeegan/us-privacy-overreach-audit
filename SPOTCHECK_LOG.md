# Spot-Check Log

This is a list of every time I checked the program's counts by hand, and what I changed afterwards. [METHODOLOGY.md](METHODOLOGY.md) explains how the counting works today.

A hit is one item (one kind of data) counted for one company. Precision is the share of the hits in a sample that were right, with a 95% confidence interval.

Each score is from before I made the fixes that came out of it. The sample files aren't in git because they quote the policies.

## All the Samples:

| File | What was sampled | Right | Precision (range) |
| :--- | :--- | ---: | :--- |
| 01 | Round 1: random hits | 46 of 50 | 92% (81–97%) |
| 02 | Round 2: random hits | 43 of 50 | 86% (74–93%) |
| 03 | Round 3: random hits | 49 of 50 | 98% (90–100%) |
| 04 | Random sensitive hits | 34 of 39 | 87% (73–94%) |
| 05 | Hits left out as legal lists | see below | |
| 06 | Round 4: random hits | 47 of 50 | 94% (84–98%) |
| 07 | Hits from lists that follow an introduction | 38 of 40 | 95% (83–99%) |
| 08 | Hits added after checking very low counts | 37 of 40 | 92% (80–97%) |
| 09 | Items mentioned but not counted | see below | |
| 10 | Hits added after sample 09 | 33 of 39 | 85% (70–93%) |
| 11 | Hits changed after sample 10 | see below | |
| 12 | Sensitive hits picked for a chart (not random) | 18 of 30 | 60% (42–75%) |
| 13 | Hits added / hits removed by recent fixes | 26 of 30 / 28 of 30 | 87% (70–95%) / 93% (79–98%) |
| 14 | Hits added after sample 13 | 21 of 30 | 70% (52–83%) |
| 15 | Round 5: random hits | 44 of 50 | 88% (76–94%) |
| 16 | Round 6: random hits | 43 of 50 | 86% (74–93%) |
| 17 | Random sensitive hits, second time | 35 of 40 | 88% (74–95%) |
| 18 | Hits added / hits removed after sample 17 | 20 of 20 / 18 of 20 | 100% (84–100%) / 90% (70–97%) |

Only the numbered rounds and the two random sensitive samples describe the counts as a whole. The others look at one group of hits, usually the ones a fix had just changed.

## What Changed After Each Sample:

* 01: Some hits were about job applicants or were just lists of what data is used for, so those don't count now. School records need words about education nearby. This removed 216 hits.
* 02: The program was counting table rows marked "No", so I fixed how it reads tables. I also made the wording for clicks, crash data and device information stricter. This removed 364 hits and added 37.
* 03: "Please review" was counted as a customer review, so "review" and "comment" don't count when they are verbs. This removed 65 hits.
* 04: The program recognizes more ways of saying "we don't collect this". Messages to the company are now a separate item that isn't sensitive, and data collected by someone else doesn't count.
* 05: I checked 20 lists that the program had left out because they looked copied from the law, and nine of them were the companies' own. I rebuilt the rule so it compares each list with the law's wording, and now it agrees with 19 of the 20.
* 06: The company name "Ancestry" and a vehicle's thermal data don't count anymore. This removed 47 hits. I also found that Bluesky was being measured from another company's policy.
* Before 07: I replaced archived copies of policies with current ones for 16 companies. I also made it so a paragraph that introduces a list counts as the start of that list, which added 190 hits.
* 07: One list had stayed open too long, so now a list ends when the policy starts talking about your rights or requests.
* Before 08: I looked at companies with far fewer items than we would expect from the length of their policy. The program was missing some headings and follow-on sentences. Fixing this added 482 hits and removed 61.
* 08: Glossary entries and general descriptions of cookies don't count. Coupons only count if you used them.
* 09: In 35 of 50 cases the policy did say the company collects the item, so the program had missed them. The recall estimate in METHODOLOGY comes from this sample. I added more headings, tables and wording, which added 570 hits and removed 41. The program now counts 14 of the 35.
* 10: Data about a pet only counts as pet information, and lists of shared data don't count. This removed 40 hits and added 2. I also dropped three state notices that were from other websites, and Fitbit is now measured from its own policy instead of Google's.
* 11: Both of the added hits were right. Of the 35 removed hits that I marked, 31 were right to remove (89%, range 74–95%).
* 12: Biometrics (0 of 4), message contents (0 of 2) and genetic data (0 of 3) were all wrong. So "device fingerprinting", "location services" by itself, and messages the company sends you don't count now. I also saved Walmart's and Sam's Club's policies again with their collapsed lists open. This added 135 hits and removed 89.
* Before 13: The tool that pulls the text out of pages was dropping whole sections for some companies, including Cameo, Orangetheory and PayPal. The fix changed 43 pages, added 154 hits and removed 27.
* 13: "You must provide" counts now, and so does what a company's own scan measures. Data collected under another company's policy doesn't. This added 63 hits and removed 38.
* 14: Feedback is now its own item, separate from survey responses. The wording for rewards is stricter, and rows about business owners don't count. This added 162 hits (144 of them feedback) and removed 130.
* 15: An employer only counts if it's a fact about you, not if it's where the data came from. Suppliers and more lists of uses don't count. This removed 53 hits and added 1.
* 16: The seven mistakes had nothing to do with each other. I fixed one of them ("non-precise location" counted as precise) after sample 17. I left the other six because each is a single case.
* 17: "Non-precise" location doesn't count as precise. Government ID is now its own item, separate from state ID, and children's information is its own sensitive category. Legal definitions and public messages don't count.
* 18: All 20 of the added hits were right, and so were 18 of the 20 removals. The other two were a baby's picture and recordings of a baby's room, so photos and video now count whoever is in them. This added 3 hits.
* Before 19: I looked at the lowest count in each group. Signal had 0 and Expedia had 7, but both policies list more. The program missed lists that start in other ways, such as "Categories of personal data and source", each category's "Elements" list, "Category of Personal Information", "Cameo may collect ..." and "we will process your ...". Smaller headings under a collection heading ("A. Vehicles", "3.1 Personal Information Needed to Use the Platform") now stay inside it, and a policy laid out as one table counts its rows. The tool that pulls the text out of pages was also dropping some headings, such as Signal's "Information you provide" and the titles of sections that open and close. It now puts them back. I also checked our texts against Open Terms Archive's copies of the same policies (src/ota_compare.py). That showed IKEA's saved policy was the Netherlands one, and that Pinterest's and Temu's US notices were separate pages. Together this added 710 hits and removed 32.

After all of this, the program counts 17,416 hits.
