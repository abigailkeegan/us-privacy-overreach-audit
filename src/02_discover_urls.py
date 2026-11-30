"""Stage 2: discover each company's privacy policy and U.S. state notice URLs.

Pass 1 — company websites (src/website_discovery.py):
    look up each company's official website on Wikidata, open the homepage,
    and follow its "Privacy Policy" / "California Privacy Notice" links.

Retry pass — for companies pass 1 couldn't resolve: render the homepage in
    headless Chromium (JavaScript-built footers), or read the Wayback Machine's
    archived copy (sites that block automated requests). Done once per company.

Pass 2 — web search fallback, only for companies still unresolved:
    two searches per company ("<company> official privacy policy" and
    "<company> California notice at collection privacy"), scored on whether the
    domain belongs to the company, whether the path looks like a policy, and
    penalties for non-U.S. versions, news/blog pages, PDFs, and third-party sites.
    Uses the Brave Search API when BRAVE_API_KEY is set (in .env); otherwise
    scrapes free search engines via ddgs, which often block automated queries.
    Pass 2 stops after 3 failures in a row and can be rerun later (or skipped
    with --no-search).

Results are saved as they come in; rerunning resumes where the last run stopped.

Output: data/companies_urls_500.csv
"""

import argparse
import contextlib
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import tldextract
from tqdm import tqdm

from common import domain_match, load_dotenv, locale_penalty, name_variants  # noqa: F401  (re-exported for tests)
from website_discovery import (Renderer, choose_homepage, discover_from_website, registered_domain, retry_missing,
                               wikidata_websites)

ROOT = Path(__file__).resolve().parent.parent
INPUT_CSV = ROOT / "data" / "companies_seed_500.csv"
OUTPUT_CSV = ROOT / "data" / "companies_urls_500.csv"

MANUAL_REVIEW_THRESHOLD = 40
CHECKPOINT_EVERY = 25
WEBSITE_WORKERS = 6
REVIEW_HOMEPAGE_SOURCES = {"guessed", "wikidata_weak_match", "wikidata_low_notability"}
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

STATE_NOTICE_KEYWORDS = ["california", "ccpa", "cpra", "state", "us-privacy"]
BAD_PATH_KEYWORDS = ["/news/", "/blog/", "/press/", "/article/", "/articles/", "/stories/", "/forms/"]
# User-generated content on the company's own domain (forum threads, Q&A) is never the policy.
USER_CONTENT_KEYWORDS = ["/comments/", "/r/", "/forum", "/community/", "/discussions/", "/questions/", "/answers/"]
# Company pages that are privacy notices, but not the consumer one.
NON_CONSUMER_KEYWORDS = ["applicant", "employee", "candidate", "career", "recruit", "jobs", "vendor", "supplier", "investor"]
NON_CONSUMER_SUBDOMAINS = {"jobs", "careers", "press", "blog", "media", "news", "newsroom", "investors", "ir", "corporate"}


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


class SearchConfigError(Exception):
    """The search API rejected the key; no point trying more companies."""


class BraveSearch:
    """Brave Search API client (https://brave.com/search/api/), used when BRAVE_API_KEY is set.

    An official API, so it isn't blocked like scraped search pages. Paced to one
    request per second, which the free plan allows.
    """
    URL = "https://api.search.brave.com/res/v1/web/search"
    MIN_INTERVAL = 1.1

    def __init__(self, api_key: str):
        self.api_key = api_key
        self._last = 0.0

    def search(self, query: str) -> list[dict]:
        """Return results as [{"href": url}], the same shape as ddgs."""
        import requests

        for attempt in range(3):
            wait = self.MIN_INTERVAL - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                resp = requests.get(self.URL, params={"q": query, "count": MAX_RESULTS, "country": "us",
                                                      "search_lang": "en"},
                                    headers={"Accept": "application/json", "X-Subscription-Token": self.api_key},
                                    timeout=30)
            except requests.RequestException:
                time.sleep(5 * (attempt + 1))
                continue
            if resp.status_code in (401, 403, 422):
                raise SearchConfigError(f"Brave Search API rejected the request ({resp.status_code}): "
                                        f"check BRAVE_API_KEY. {resp.text[:200]}")
            if resp.status_code == 429:  # over the rate or monthly limit
                time.sleep(5 * (attempt + 1))
                continue
            if resp.ok:
                return [{"href": r["url"]} for r in resp.json().get("web", {}).get("results", []) if r.get("url")]
        raise SearchFailed(query)


def search(client, query: str) -> list[dict]:
    """Search with the Brave API if configured, otherwise try each ddgs backend in turn
    (individual engines often refuse automated queries for a while)."""
    if isinstance(client, BraveSearch):
        return client.search(query)
    ddgs = client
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


def policy_domain_match(row: dict) -> str:
    """How well the privacy policy URL belongs to the company: same site as the homepage
    counts as strong; otherwise judge the URL's own domain against the company name."""
    url = row.get("privacy_policy_url", "")
    if not url:
        return "none"
    if row.get("homepage_url") and registered_domain(url) == registered_domain(row["homepage_url"]):
        return "strong"
    return domain_match(url, row["company"], row.get("official_domain", ""))


def review_flag(row: dict) -> bool:
    """Flag rows a person should check: no policy, an uncertain homepage, or a policy off the company's site."""
    return (
        not row.get("privacy_policy_url")
        or row.get("homepage_source") in REVIEW_HOMEPAGE_SOURCES
        or row.get("main_domain_match") != "strong"
    )


def finalize(row: dict) -> dict:
    row["main_domain_match"] = policy_domain_match(row)
    row["needs_manual_review"] = review_flag(row)
    return row


def base_row(seed_row) -> dict:
    return {
        "company": seed_row["company"],
        "sub_sector": seed_row["sub_sector"],
        "utility_tier": seed_row["utility_tier"],
        "official_domain": seed_row["official_domain"],
        "source": seed_row.get("source", ""),
        "regulated_exemption": seed_row.get("regulated_exemption", "none"),
    }


def save(results: dict, order: list[str], output_csv: Path) -> pd.DataFrame:
    df = pd.DataFrame([results[c] for c in order if c in results])
    df.to_csv(output_csv, index=False)
    return df


def website_pass(df: pd.DataFrame, results: dict, output_csv: Path) -> None:
    todo = df[~df["company"].isin(results)]
    if todo.empty:
        return
    print(f"Pass 1: looking up {len(todo)} companies on Wikidata...")
    candidates = wikidata_websites(list(todo["company"]))
    order = list(df["company"])

    def work(seed_row):
        home = choose_homepage(seed_row["company"], candidates[seed_row["company"]], seed_row["official_domain"])
        return {**base_row(seed_row), **discover_from_website(seed_row["company"], home)}

    with ThreadPoolExecutor(WEBSITE_WORKERS) as ex:
        futures = [ex.submit(work, r) for _, r in todo.iterrows()]
        for i, fut in enumerate(tqdm(as_completed(futures), total=len(futures), desc="Pass 1: company websites"), 1):
            row = finalize(fut.result())
            results[row["company"]] = row
            if i % CHECKPOINT_EVERY == 0:
                save(results, order, output_csv)
    save(results, order, output_csv)


def retry_pass(df: pd.DataFrame, results: dict, output_csv: Path) -> None:
    """Render JavaScript footers and check archived copies for companies pass 1 missed (once per company)."""
    order = list(df["company"])
    todo = [c for c in order if c in results and not results[c].get("privacy_policy_url")
            and str(results[c].get("retried", "")) != "True"]
    if not todo:
        return
    print(f"Retry pass: rendering pages / checking archived copies for {len(todo)} companies...")
    with Renderer() as render:
        for i, company in enumerate(tqdm(todo, desc="Retry: rendered + archived"), 1):
            row = results[company]
            row.update(retry_missing(company, row, render))
            row["retried"] = True
            results[company] = finalize(row)
            if i % CHECKPOINT_EVERY == 0:
                save(results, order, output_csv)
    save(results, order, output_csv)


def search_client():
    """Brave Search API if BRAVE_API_KEY is set (in the environment or .env), else free ddgs scraping."""
    key = os.environ.get("BRAVE_API_KEY", "").strip()
    if key:
        return BraveSearch(key), "Brave Search API"
    from ddgs import DDGS
    return DDGS(), "ddgs (free search engines; often blocked)"


def search_pass(df: pd.DataFrame, results: dict, output_csv: Path) -> None:
    order = list(df["company"])
    todo = [c for c in order if c in results and not results[c].get("privacy_policy_url")]
    if not todo:
        return
    client, name = search_client()
    print(f"Pass 2: searching for {len(todo)} companies the websites didn't resolve, using {name}...")
    consecutive_failures = 0
    with contextlib.nullcontext(client) if isinstance(client, BraveSearch) else client as client:
        for company in tqdm(todo, desc="Pass 2: web search"):
            row = results[company]
            try:
                found = discover_one(client, company, row["official_domain"])
            except SearchConfigError as e:
                tqdm.write(f"\n{e}\nStopping pass 2.")
                break
            except SearchFailed as e:
                consecutive_failures += 1
                tqdm.write(f"Search failed on all backends, will retry next run: {e}")
                if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                    tqdm.write(f"\n{consecutive_failures} searches in a row failed: search engines are likely "
                               "rate-limiting. Stopping pass 2; rerun later to continue.")
                    break
                continue
            consecutive_failures = 0
            if found["privacy_policy_url"]:
                row["privacy_policy_url"] = found["privacy_policy_url"]
                row["state_notice_url"] = row.get("state_notice_url") or found["state_notice_url"]
                row["discovery_method"] = "search"
                row["search_score"] = found["main_confidence"]
            results[company] = finalize(row)
            save(results, order, output_csv)


def discover_all_urls(input_csv: Path = INPUT_CSV, output_csv: Path = OUTPUT_CSV, use_search: bool = True) -> pd.DataFrame:
    df = pd.read_csv(input_csv, keep_default_na=False)
    for col, default in (("official_domain", ""), ("source", ""), ("regulated_exemption", "none")):
        if col not in df.columns:
            df[col] = default

    results: dict[str, dict] = {}
    if output_csv.exists():
        done = pd.read_csv(output_csv, keep_default_na=False)
        results = {r["company"]: finalize(r) for r in done.to_dict("records")}  # recompute flags read back as text
        print(f"Resuming: {len(results)}/{len(df)} companies already have a website-pass result.")

    website_pass(df, results, output_csv)
    retry_pass(df, results, output_csv)
    if use_search:
        search_pass(df, results, output_csv)

    df_out = save(results, list(df["company"]), output_csv)
    found = (df_out["privacy_policy_url"] != "").sum()
    print(f"\nSaved {len(df_out)} rows to {output_csv.relative_to(ROOT)}.")
    print(f"Privacy policy found: {found}/{len(df_out)}  "
          f"(website: {(df_out['discovery_method'].isin(['website', 'website_common_path'])).sum()}, "
          f"rendered: {(df_out['discovery_method'] == 'website_rendered').sum()}, "
          f"archived: {(df_out['discovery_method'] == 'wayback').sum()}, "
          f"search: {(df_out['discovery_method'] == 'search').sum()})")
    print(f"State notice found:   {(df_out['state_notice_url'] != '').sum()}/{len(df_out)}")
    print(f"Flagged for manual review: {int(df_out['needs_manual_review'].sum())}")
    return df_out


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-search", action="store_true", help="skip the web search fallback (pass 2)")
    args = parser.parse_args()
    discover_all_urls(use_search=not args.no_search)
