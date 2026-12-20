# How to Mark a Sample

To find out how often the program is right, I take a random sample of its counts and check them by hand. This guide is about how to mark each one. The samples are named `data/spotcheck_<number>_<date>_<sample>.xlsx` (samples 01 to 18 are `.csv`), and the number is the order I drew them in. The words that made the item count are in bold.

Each row is one kind of data (`item`) that the program counted for one company, with the policy text that made it count (`evidence`).

> ***Does this text say that this company collects this item about its customers?***

Put Y or N in `correct`.

* Receiving the data from someone else, or working it out from other data, counts as collecting it.
* Judge only the `evidence`. If the company collects the item but this text doesn't show it, mark N and note "collected elsewhere".
* You can open the page (`url`, or `archived_url` for an archived copy) to see which heading the text sits under.
* If you still can't tell, leave `correct` blank and say why in `note`.
* `suggested` and `suggested_why`, if present, are only suggestions.

## Rules That Apply to Every Item:

**Mark Y when:**

| Situation | Example |
|---|---|
| It says "may" | "we may collect", "you may provide" |
| The data comes indirectly | from partners or data brokers (companies that sell personal data) |
| The heading or introduction says it's collected | a line under "We collect the following…", or a table row marked "Collected? Yes" |
| The company gives its own examples of a category | "Identifiers, such as your name and email address" |
| It says what the company's own cookies do | "we use cookies to remember your language" |
| It's about the customer or their child | "information about yourself or your baby" |

**Mark N when:**

| Situation | Example |
|---|---|
| The company says it doesn't collect it | "we do not collect", "please do not send us…" |
| It explains what cookies can do in general | "tracking technologies allow a website to…" |
| It's about uses, sharing, your rights or security advice | "to send you offers", "you can ask us to delete…" |
| It's about someone who isn't a customer | job applicants, employees, franchisees, contractors |
| It's about a pet or child, unless the item is "pet information" or "children's information", or the child is in a photo or video | "your pet's weight", "your child's height" |
| Another party collects it for their own use, not on behalf of the company | advertisers, other users |
| The matched words mean something else | "chat transcript" counted as a school record |
| The item is "cookie identifier", but the text is about an ID for your phone or computer itself, not an ID saved in a cookie | "a unique identifier for your device" |

### Wording Copied from the Law:

Many companies paste in the law's own lists of data. A copied list doesn't tell us what this company collects, so check for these two things:

* N for a definition ("…means…", "the law defines…") or a word-for-word copy, even under "we collected": "Age (40 years or older), race, color, ancestry, …, genetic information".
* Y if the company shortened or reworded the list and says it collects it.

## Rules for Particular Items:

Most items mean exactly what they say, but these need more explanation.

### Sensitive Items:

* login credentials: a username or email together with whatever is needed to sign in.
* password: N for advice such as "keep your password confidential".
* security questions: includes PINs and account security codes. N for a payment card's security code.
* message contents, emails you send: messages between you and other people that pass through the service. N for messages to the company, marketing it sends you, and anything posted publicly.
* Social Security number, driver's license, passport, state ID, tax ID: as named. A tax ID may be written as TIN or ITIN.
* government ID: a government-issued ID or identifier that doesn't say which kind.
* children's information: any detail about the customer's child, or a statement that the company collects children's data. N for "we don't knowingly collect information from children".
* precise location, GPS, latitude and longitude: within about a city block (California's law says 1,850 feet). N for "non-precise" location, a city, a ZIP code or a location estimated from your IP address.
* real-time location: where you are right now. N for "location services" or "location data" alone.
* health information: medical conditions, records or history. Mental health, heart rate, sleep, prescriptions, allergies and similar items are as named.
* reproductive health: pregnancy, fertility, periods and ovulation, including anything worked out from purchases.
* fitness and activity data: workouts, steps and calories. N for "activity on our website".
* weight and height: includes body measurements. N for the weight of a package.
* race or ethnicity, religion, union membership, philosophical or political beliefs, citizenship or immigration status, genetic data: often only in a copied legal list, so check for that first.
* sexual orientation, sex life: also check for a copied legal list. The program matches "sexual health" too, which isn't necessarily about someone's sex life.
* facial recognition, voice identification: your face or voice used to work out who you are. N for an ordinary photo or recording.
* neural data: brain activity, such as from an EEG headband.

### Other Items:

* disability, marital status, veteran or military status: often only in a copied legal list. Y if the company says it collects them, for example for a military discount.
* username: includes a handle, or an account name or number.
* mouse movements and keystrokes: Y if the company uses "session replay", a tool that records these, on its own site.
* employer: Y as a fact about the person. N as the source of the data, or as someone it's shared with.
* survey responses: the text has to mention a survey, questionnaire or poll.
* feedback: feedback given any other way. N for "to ask for your feedback". In samples 01 to 14, this and survey responses were one item.

## Samples with Special Rules:

* Added and removed counts (`changes`): the `change` column says whether a fix added or removed the row. Mark as usual. Y on a removed row means the fix dropped something real.
* Counts added by the rule fixes (`rule_fixes`): in a table row, judge only the cells about what's collected.
* Counts the program left out (`left_out`): Y means the text was a real claim, not a copied legal list.
* Items the program may have missed (`missed`): does the policy say anywhere that the company collects this item? Read beyond the evidence, and put your mark in `policy_says_collected`.

## Saving and Scoring:

Save the file in the format it came in. To get the score, name the round, or the kind of sample (and the round, if there's more than one of that kind):

```bash
.venv/bin/python src/04_collection_metrics.py --score-sample --round 6
```

```bash
.venv/bin/python src/04_collection_metrics.py --score-sample --kind sensitive --round 2
```

The result is the share you marked Y. For `left_out`, lower is better.

## The App and Rewards File:

`spotcheck_app_loyalty.csv` has one row per company. Put Y or N in both columns.

* `has_app`: does the company have its own U.S. app that customers sign in to or order through? Y for an app that goes with a device, even if the policy doesn't mention it. N for someone else's app, such as a delivery service.
* `has_loyalty`: does the company run its own U.S. rewards, points or paid membership program? Y for ongoing member prices through an account. N for a bank's credit card, a one-time or student discount, text-message promotions, repeat-delivery discounts, rebates, programs only for employees or partners, or a paid subscription to the app itself.

If one policy covers several brands, an app or program from any of them counts. But if a brand has its own policy, it doesn't count for its parent company.

`suggested_app` and `suggested_loyalty` are guesses from the policy's text: Y means it names the company's own app or program, ? means it mentions them only in general, and N means it doesn't mention them. If the text doesn't settle it, check the company's website or the app stores.

When you've finished, this writes the answers to the file the analysis uses:

```bash
.venv/bin/python src/app_loyalty_suggest.py --export
```
