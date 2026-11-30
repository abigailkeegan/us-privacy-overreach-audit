"""Stage 2: discover each company's privacy policy and U.S. state notice URLs.

For every company in data/companies_seed_500.csv, runs two DuckDuckGo searches
(general privacy policy, and California / state "Notice at Collection") and
picks the best result by scoring each candidate URL on:

* whether its domain belongs to the company (or matches `official_domain`
  when one is set in data/curated_brands.csv),
* whether its path looks like a privacy policy or state notice,
* penalties for non-U.S. versions (country TLDs, locale subdomains and paths),
  news/blog pages, PDFs, and third-party sites.

Progress is checkpointed every 25 companies, so the script can be re-run to
resume after rate limiting.

Output: data/companies_urls_500.csv
"""

import random
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import tldextract
from tqdm import tqdm

from common import name_variants

ROOT = Path(__file__).resolve().parent.parent
INPUT_CSV = ROOT / "data" / "companies_seed_500.csv"
OUTPUT_CSV = ROOT / "data" / "companies_urls_500.csv"

MANUAL_REVIEW_THRESHOLD = 40
CHECKPOINT_EVERY = 25
MAX_RESULTS = 10
SEARCH_BACKENDS = ["bing", "google", "auto"]
MAX_CONSECUTIVE_FAILURES = 3

# Third-party sites that often rank for "<company> privacy policy". Skipped unless
# the domain belongs to the company itself (e.g. Reddit's own policy on reddit.com).
THIRD_PARTY_DOMAINS = {
    "wikipedia.org", "reddit.com", "youtube.com", "linkedin.com",
    "facebook.com", "twitter.com", "x.com", "bloomberg.com",
    "forbes.com", "nytimes.com", "bbb.org", "trustpilot.com",
    "tosdr.org", "privacypolicies.com", "termsfeed.com", "glassdoor.com",
    "indeed.com", "crunchbase.com", "apps.apple.com", "play.google.com",
}

# Top-level suffixes that serve U.S. audiences; anything else (.com.au, .co.uk, .ca, .de) is penalized.
US_SUFFIXES = {"com", "org", "net", "us", "co", "io", "ai", "app", "tv", "gov", "edu", "health", "bank", "me"}

# Two-letter subdomains / path segments that are not country or language codes.
LOCALE_ALLOW = {"us", "en", "en-us", "en_us", "my", "go", "id"}
LOCALE_RE = re.compile(r"^[a-z]{2}([-_][a-z]{2})?$")

STATE_NOTICE_KEYWORDS = ["california", "ccpa", "cpra", "state", "us-privacy"]
BAD_PATH_KEYWORDS = ["/news/", "/blog/", "/press/", "/article/", "/articles/", "/stories/", "/forms/"]
# User-generated content on the company's own domain (forum threads, Q&A) is never the policy.
USER_CONTENT_KEYWORDS = ["/comments/", "/r/", "/forum", "/community/", "/discussions/", "/questions/", "/answers/"]
# Company pages that are privacy notices, but not the consumer one.
NON_CONSUMER_KEYWORDS = ["applicant", "employee", "candidate", "career", "recruit", "jobs", "vendor", "supplier", "investor"]
NON_CONSUMER_SUBDOMAINS = {"jobs", "careers", "press", "blog", "media", "news", "newsroom", "investors", "ir", "corporate"}


def domain_match(url: str, company: str, official_domain: str = "") -> str:
    """Classify how well a URL's domain matches the company: strong, weak, or none."""
    ext = tldextract.extract(url)
    registered = f"{ext.domain}.{ext.suffix}".lower()
    if official_domain:
        return "strong" if registered == official_domain.lower() else "none"

    domain = ext.domain.lower().replace("-", "")
    compact, distinctive, alternates = name_variants(company)
    if not domain:
        return "none"

    # Exact matches: dominos.com for "Domino's Pizza", keurigdrpepper.com, facebook.com for Meta.
    if domain in {compact, *alternates} or (distinctive and domain == distinctive[0]):
        return "strong"
    # Compact name is a short prefix of the domain or vice versa: kiausa.com, chickfila.com.
    if len(domain) >= 3 and (compact.startswith(domain) or domain.startswith(compact)) \
            and abs(len(domain) - len(compact)) <= 4:
        return "strong"
    # Domain contains the name but with extra words: dominospizzaenterprises.com.
    if any(tok in domain for tok in [compact, *alternates, *distinctive] if len(tok) >= 3):
        return "weak"
    return "none"


def locale_penalty(url: str) -> int:
    """Penalty for URLs that point at a non-U.S. version of a site."""
    ext = tldextract.extract(url)
    penalty = 0
    if ext.suffix.lower() not in US_SUFFIXES:
        penalty -= 40

    first_sub = ext.subdomain.lower().split(".")[0] if ext.subdomain else ""
    if LOCALE_RE.match(first_sub) and first_sub not in LOCALE_ALLOW:
        penalty -= 30

    segments = [s for s in urlparse(url.lower()).path.split("/") if s]
    if segments and LOCALE_RE.match(segments[0]):
        penalty += 5 if segments[0] in LOCALE_ALLOW else -30
    return penalty


def score_candidate(url: str, company: str, is_state_notice: bool = False, official_domain: str = "") -> tuple[int, str]:
    """Score how likely a URL is the company's official U.S. policy. Returns (score, domain_match)."""
    parsed = urlparse(url.lower())
    if not parsed.scheme.startswith("http"):
        return -100, "none"

    match = domain_match(url, company, official_domain)
    ext = tldextract.extract(url)
    registered = f"{ext.domain}.{ext.suffix}".lower()
    host = parsed.netloc.removeprefix("www.")
    if (registered in THIRD_PARTY_DOMAINS or host in THIRD_PARTY_DOMAINS) and match != "strong":
        return -100, match

    score = {"strong": 40, "weak": 10, "none": -20}[match]
    if official_domain and match == "none":
        score = -100

    path = parsed.path
    if any(k in path for k in USER_CONTENT_KEYWORDS):
        return -100, match
    if is_state_notice and not any(k in path for k in STATE_NOTICE_KEYWORDS):
        return -100, match  # a state notice must say so in its URL; otherwise it's just the main policy

    if "privacy" in path:
        score += 25
    if any(k in path for k in ("policy", "notice", "legal")):
        score += 10
    if is_state_notice:
        score += 35
    if ext.subdomain.lower() in ("", "www"):
        score += 5

    if any(bad in path for bad in BAD_PATH_KEYWORDS):
        score -= 25
    if path.endswith(".pdf"):
        score -= 10

    subdomains = set(ext.subdomain.lower().split("."))
    if any(k in path for k in NON_CONSUMER_KEYWORDS) or subdomains & NON_CONSUMER_SUBDOMAINS:
        score -= 40

    score += locale_penalty(url)
    return score, match


class SearchFailed(Exception):
    """Every search backend refused or errored, so we learned nothing about this company."""


def search(ddgs, query: str) -> list[dict]:
    """Query each backend in turn; individual engines often refuse automated queries for a while."""
    for attempt in range(2):
        for backend in SEARCH_BACKENDS:
            try:
                results = list(ddgs.text(query, region="us-en", max_results=MAX_RESULTS, backend=backend))
            except Exception:  # "No results found", rate limits, network errors
                continue
            if results:
                return results
        time.sleep(5 * (attempt + 1))
    raise SearchFailed(query)


def find_best_url(ddgs, query: str, company: str, is_state_notice: bool = False,
                  official_domain: str = "") -> tuple[str, int, str]:
    """Search and return (best_url, score, domain_match); empty URL if nothing scores above 0."""
    results = search(ddgs, query)

    scored = []
    for r in results:
        href = r.get("href", "")
        score, match = score_candidate(href, company, is_state_notice, official_domain)
        scored.append((score, href, match))
    if not scored:
        return "", -100, "none"

    best_score, best_url, best_match = max(scored, key=lambda x: x[0])
    if best_score <= 0:
        return "", best_score, best_match
    return best_url, best_score, best_match


def discover_one(ddgs, company: str, official_domain: str = "") -> dict:
    """Run both searches for one company and return the result columns."""
    main_url, main_score, main_match = find_best_url(
        ddgs, f"{company} official privacy policy", company, official_domain=official_domain
    )
    time.sleep(random.uniform(1.0, 2.0))

    state_url, state_score, state_match = find_best_url(
        ddgs, f"{company} California notice at collection privacy", company,
        is_state_notice=True, official_domain=official_domain,
    )
    time.sleep(random.uniform(1.0, 2.0))

    if state_url == main_url:
        state_url = ""

    return {
        "privacy_policy_url": main_url,
        "main_confidence": main_score,
        "main_domain_match": main_match,
        "state_notice_url": state_url,
        "state_confidence": state_score,
        "state_domain_match": state_match,
        "needs_manual_review": (
            main_url == "" or main_score < MANUAL_REVIEW_THRESHOLD or main_match != "strong"
        ),
    }


def discover_all_urls(input_csv: Path = INPUT_CSV, output_csv: Path = OUTPUT_CSV) -> pd.DataFrame:
    from ddgs import DDGS

    df = pd.read_csv(input_csv)
    if "official_domain" not in df.columns:
        df["official_domain"] = ""
    df["official_domain"] = df["official_domain"].fillna("")

    if output_csv.exists():
        df_done = pd.read_csv(output_csv)
        results = df_done.to_dict("records")
        done_set = set(df_done["company"])
        print(f"Resuming from checkpoint: {len(done_set)}/{len(df)} already processed.")
    else:
        results, done_set = [], set()

    consecutive_failures = 0
    skipped = 0
    with DDGS() as ddgs:
        for _, row in tqdm(df.iterrows(), total=len(df), desc="Discovering policy URLs"):
            company = row["company"]
            if company in done_set:
                continue

            # A failed search is not recorded, so the company is retried on the next run.
            try:
                found = discover_one(ddgs, company, row["official_domain"])
            except SearchFailed as e:
                skipped += 1
                consecutive_failures += 1
                tqdm.write(f"Search failed on all backends, will retry next run: {e}")
                if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                    tqdm.write(f"\n{consecutive_failures} companies in a row failed: search engines are "
                               "likely rate-limiting. Stopping; wait a while and rerun to resume.")
                    break
                continue
            consecutive_failures = 0

            results.append({
                "company": company,
                "sub_sector": row["sub_sector"],
                "utility_tier": row["utility_tier"],
                "official_domain": row["official_domain"],
                "source": row.get("source", ""),
                "regulated_exemption": row.get("regulated_exemption", "none"),
                **found,
            })

            if len(results) % CHECKPOINT_EVERY == 0:
                pd.DataFrame(results).to_csv(output_csv, index=False)

    df_final = pd.DataFrame(results)
    if df_final.empty:
        print("\nNo companies completed; nothing saved.")
        return df_final
    df_final.to_csv(output_csv, index=False)

    remaining = len(df) - len(df_final)
    print(f"\nSaved {len(df_final)} rows to {output_csv.relative_to(ROOT)}.")
    if remaining:
        print(f"{remaining} companies still to do ({skipped} failed this run). Rerun to resume.")
    print(f"Rows flagged for manual review: {int(df_final['needs_manual_review'].sum())}")
    return df_final


if __name__ == "__main__":
    discover_all_urls()
