# Spot-check marking guide

How to mark `correct` in the spot-check files (`data/spotcheck_<number>_<date>_<sample>.csv`, numbered in the order
they were drawn; the date is the day drawn, not marked). One question per row:

> **Does this sentence say that _this company_ collects (or receives, or infers) _this item_, about its
> customers?**

**Y** if yes. **N** if no. Leave it blank only if you can't tell even after opening the `url` (the live page; when the text was taken from a Wayback copy, `archived_url` has the version that was measured, in case the live page has changed), and say why
in `note`. Judge the `evidence`, not the whole policy: if the item is collected but this sentence doesn't
show it, mark N with the note "collected elsewhere".

## Rules for every item

| Situation | Mark |
|---|---|
| Hedged: "may collect", "may be sent to us", "you may provide" | Y |
| Collected indirectly: from partners, data brokers, or inferred from purchases | Y |
| Under a lead-in that says it's collected ("We collect the following…", a "Collected? Yes" table row) | Y |
| A legal category the company says it collects, with its own examples | Y |
| The company says what *its* cookies or trackers do ("we use cookies to remember your language") | Y |
| Only what cookies or trackers *can* do in general ("tracking technologies allow a website to… and can serve purposes such as storing language preferences"), even right after "we use cookies" | N |
| Table says it is **not** collected ("Collected? No") | N |
| Refusals: "we do not collect", "does not intend to collect", "please do not send us…" | N |
| Only a legal definition: the law's list pasted in ("…means…", "the law defines…", "may include … etc.") | N |
| A category's examples copied **word for word** from the law ("Age (40 years or older), race, color, ancestry, …, genetic information"), even under "we collected" | N (the category counts, not the item) |
| A category's examples **cut down or reworded** by the company (Allegiant, Rocket Money, Firestone) | Y |
| About other people: job applicants, employees, franchisees, contractors | N |
| About the customer's pet ("your pet's name, breed, weight"); only the pet information item counts | N |
| A "unique identifier" the policy defines as the device identifier, marked for cookie identifier | N |
| Someone else collects it: advertisers, other users, "someone else that obtained your password" | N |
| Use, sharing, opt-out, rights requests or security advice, not collection | N |
| The matched words mean something else ("chat transcript" for school records, "click here") | N |

## Items

### Account log-in and password (sensitive)
- **login credentials:** a username, email or ID together with what's needed to sign in to an account. The
  company's own accounts count: there is no exception for logins to the company itself.
- **password:** passwords or passcodes. Y: "we collect your username and password". N: "keep your password
  confidential", "we will never ask for your password".
- **security questions:** security questions/answers, PINs, account security codes. N: a payment card's security
  code (CVV).

### Contents of messages (sensitive)
California's definition covers mail, email and texts **unless the company is the intended recipient**.
- **message contents:** messages between you and other people that pass through the service (direct
  messages, chats with other users, emails or texts the service carries). Y: "your direct message contents".
  N: "if you contact us … the content of your communication" (sent to the company), "reply STOP to our text
  messages" (opt-out), marketing texts the company sends you.
- **emails you send:** emails between you and others that the service handles (an email app, a messaging
  service). N if it's email to the company.

### Government IDs (sensitive)
- **Social Security number**, **driver's license**, **passport**, **state ID** (a state or
  government-issued ID card), **tax ID** (taxpayer ID, TIN, ITIN). Y: "we collect your passport number to
  book international flights". N: job applicants only; "do not send us your SSN".

### Precise geolocation (sensitive)
Location precise enough to place you within about a city block (California uses a 1,850-foot radius).
- **precise location:** "precise location", "exact location".
- **GPS:** location from your device's GPS.
- **latitude and longitude:** coordinates.
- **real-time location:** live or real-time location. N for "location services" or "location data" alone: a
  device setting or general location, not a claim that location is tracked in real time.

Not precise: city, state, ZIP code, or location estimated from an IP address. If a sentence matched an
item above but only means approximate location, mark N.

### Health information (sensitive)
Physical or mental health, including health data inferred from other data.
- **health information:** health or medical information, conditions, records, history.
- **reproductive health:** pregnancy, fertility, menstruation, ovulation, including inferred ("vitamins …
  that may indicate pregnancy status" is Y).
- **fitness and activity data:** workouts, exercise, steps, calories, activity tracking. N: "network
  activity", "activity on our website".
- **weight and height:** weight, height, BMI, body measurements. N: the weight of a package or product.
- **heart rate**, **blood pressure and glucose**, **sleep data**, **mental health** (mood, stress),
  **prescriptions and medications**, **allergies and dietary needs**: as named.

### Race, religion, union, citizenship (sensitive)
- **race or ethnicity**, **religion**, **union membership** (labor union), **philosophical or political
  beliefs**, **citizenship or immigration status**.
- These are usually in legal lists. Y only if the company says it collects them (for example optional
  dating-profile fields, or "we collect your citizenship to verify your identity"). N for "characteristics
  of protected classifications under California or federal law, such as race, religion…" when that's the
  law's list, and N for "special category data … which we do not collect".

### Sex life or sexual orientation (sensitive)
- **sexual orientation**, **sex life** (also "sexual health", "sexual activity"). Same rules as race and
  religion: Y for a dating app's profile field, N for a legal list or a refusal.

### Genetic data (sensitive)
- **genetic data:** DNA, genetic test results, genome or genotype. Y: a DNA-testing service, "genetic
  information you provide". N: the law's list of protected characteristics ("… age, or genetic
  information").

### Biometrics to identify (sensitive)
- **facial recognition**, **voice identification**: face or voice data used to identify you. A plain photo
  or voice recording is not this unless it's used to recognize who you are.

### Neural data (sensitive)
- **neural data:** brain activity (EEG headbands and similar).

### Protected classifications (not a sensitive category, but often in legal lists)
- **disability**, **marital status**, **veteran or military status**: as named. Y if the company says it
  collects it (a military discount, a disability accommodation you request). N if it's only the law's
  list of examples.

### Identifiers
- **username:** user name, screen name, handle, account name/number or ID.

### Website activity
- **mouse movements and keystrokes:** mouse movements, clicks, scrolling or typing on the site. Y if the
  company says it uses **session replay** on its own site: session replay tools record exactly these, so
  naming the tool is enough. N if session replay is only described in general.

### Employer
- Y when it's a fact about the person: employer name, "information about your employer", job title and employer.
  N when the employer is a source or another party ("from your employer", "shared with your employer").

### Feedback and surveys
- **survey responses:** the evidence must mention a survey, questionnaire or poll.
- **feedback:** feedback given any other way (a form, a call, "feedback you provide"). N: "to ask for your
  feedback" as a purpose. Before 2026-12-20 both were one item, "survey responses".

## Changed hits (`spotcheck_13_2026-12-19_changes.csv`)

Mark `correct` exactly as for any hit: Y if the evidence says the company collects the item, else N (the
rules above apply, including "collected elsewhere"). The `change` column says what the latest fixes did to it:
**added** rows are new hits (Y means the fix was right to add it), **removed** rows are hits the fixes stopped
counting (Y means the fix wrongly dropped a real statement). For a removed row the evidence is the text that
used to count. `round` says which fix changed it: the sensitive-category fixes or the extraction fix. Score with:

```bash
.venv/bin/python src/05_collection_metrics.py --score-sample --kind changes
```

## Hits the rule fixes added (`spotcheck_14_2026-12-20_rule_fixes.csv`)

30 of the 63 hits the fixes after the changed-hits check added (2026-12-20): "you must / need to provide",
"we collect" table rows, scan measurements, and the wider bank account and rewards patterns. All are added
hits, so mark `correct` as for any hit: Y if the evidence says the company collects the item, else N. In a
table row, only the cells about what is collected count, not a purposes column. Score with:

```bash
.venv/bin/python src/05_collection_metrics.py --score-sample --kind rule_fixes
```

## App and rewards flag (`spotcheck_app_loyalty.csv`)

This file is different from the others: it records a fact about the company, not whether a hit is right.
One row per company. Fill two columns with Y or N:

- **has_app:** the company offers its own consumer app in the US (iPhone or Android) that customers sign
  in to or order through. A companion app for a device counts (the Dyson app, the Weber grill app). Y even
  if the policy doesn't name it. N for an app that belongs to someone else (a delivery service, Klarna).
- **has_loyalty:** the company runs its own US rewards, loyalty, points or paid membership program for
  customers ("MyMcDonald's Rewards", "Panda Rewards", Sam's Club membership). N for a credit card run by a
  bank, or a program the policy mentions only in general ("participate in loyalty programs"). Member prices
  or discounts count if they come with an account you sign in to and keep getting them through (member-only
  pricing, early access, points). A one-time sign-up offer ("10% off your first order when you join our
  emails"), a student discount or an SMS promo list is N, and so is a program only employees, retirees or
  partner companies' staff can join (Whirlpool Inside Pass), since customers in general can't. Also N: a
  discount on a repeat delivery (Subscribe & Save) and rebates paid per purchase (rebate cards), since each
  is the price of one order, not a membership. A paid subscription to the app itself (BowFlex JRNY workouts) is the app,
  so has_app Y and has_loyalty N: a paid membership counts only when it's about buying (Sam's Club).

**Parent companies:** mark the company as its policy covers it. If one policy covers several brands
(Keurig Dr Pepper's covers "your Keurig App" and the Pepper Perks program; P&G's covers its brands' apps),
an app or program of any of those brands counts, so Y. A brand that has its own separate policy doesn't
count for the parent.

`suggested_app` and `suggested_loyalty` are guesses from the policy text, with the sentence behind each
in the evidence columns: **Y** means the policy names its own app or program, **?** means it mentions apps
or loyalty programs only in general (often boilerplate), **N** means it doesn't mention them. They aren't
the answer. When the evidence doesn't settle it, check the company's site or search the App Store or Google
Play for the brand. Use `note` for anything unusual ("app discontinued 2025", "rewards only in Canada").

When it's marked, write the flags the analysis uses:

```bash
.venv/bin/python src/app_loyalty_suggest.py --export
```

## Saving and scoring

Save as CSV ("Use Text CSV Format"). Then:

```bash
.venv/bin/python src/05_collection_metrics.py --score-sample --kind sensitive
.venv/bin/python src/05_collection_metrics.py --score-sample --kind left_out
```

For `left_out`, the printed "precision" is the share of left-out hits that were real claims (lower is better).
