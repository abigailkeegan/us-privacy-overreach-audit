# Spot-check marking guide

How to mark `correct` in the spot-check files (`data/spotcheck_*.csv`). One question per row:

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
- **security questions:** security questions/answers, PINs, security codes.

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

## Saving and scoring

Save as CSV ("Use Text CSV Format"). Then:

```bash
.venv/bin/python src/05_collection_metrics.py --score-sample --kind sensitive
.venv/bin/python src/05_collection_metrics.py --score-sample --kind left_out
```

For `left_out`, the printed "precision" is the share of left-out hits that were real claims (lower is better).
