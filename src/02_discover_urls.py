"""Stage 2: discover each company's privacy policy and U.S. state notice URLs.

For every company in data/companies_seed_500.csv, runs two DuckDuckGo searches
(general privacy policy, and California / state "Notice at Collection") and
picks the best result with simple domain and path heuristics.

Progress is checkpointed every 25 companies, so the script can be re-run to
resume after rate limiting.

Output: data/companies_urls_500.csv
"""

import random
import time
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import tldextract
from ddgs import DDGS
from tqdm import tqdm

ROOT = Path(__file__).resolve().parent.parent
INPUT_CSV = ROOT / "data" / "companies_seed_500.csv"
OUTPUT_CSV = ROOT / "data" / "companies_urls_500.csv"

MANUAL_REVIEW_THRESHOLD = 40
CHECKPOINT_EVERY = 25

BLOCKED_DOMAINS = {
    "wikipedia.org", "reddit.com", "youtube.com", "linkedin.com",
    "facebook.com", "twitter.com", "x.com", "bloomberg.com",
    "forbes.com", "nytimes.com", "bbb.org", "trustpilot.com",
    "tosdr.org", "privacypolicies.com", "termsfeed.com",
}

STATE_NOTICE_KEYWORDS = ["california", "ccpa", "cpra", "state", "us-privacy"]
BAD_PATH_KEYWORDS = ["/news/", "/blog/", "/press/", "/article/"]


def score_candidate(url: str, company_name: str, is_state_notice: bool = False) -> int:
    """Heuristic score for how likely a URL is the company's official policy."""
    parsed = urlparse(url.lower())
    ext = tldextract.extract(url)
    root_domain = f"{ext.domain}.{ext.suffix}"

    if root_domain in BLOCKED_DOMAINS or not parsed.scheme.startswith("http"):
        return -100

    score = 0
    path = parsed.path

    tokens = [t.lower() for t in company_name.split() if len(t) > 2]
    if any(tok in ext.domain.lower() for tok in tokens):
        score += 30

    if "privacy" in path:
        score += 25
    if any(k in path for k in ("policy", "notice", "legal")):
        score += 10
    if is_state_notice and any(k in path for k in STATE_NOTICE_KEYWORDS):
        score += 35

    if any(bad in path for bad in BAD_PATH_KEYWORDS):
        score -= 25
    if path.endswith(".pdf"):
        score -= 10

    return score


def find_best_url(ddgs: DDGS, query: str, company_name: str, is_state_notice: bool = False) -> tuple[str, int]:
    """Search and return (best_url, score); empty URL if nothing scores above 0."""
    try:
        results = list(ddgs.text(query, region="us-en", max_results=5))
    except Exception as e:  # rate limits, network errors
        tqdm.write(f"Search failed for {query!r}: {e}")
        return "", -100

    scored = [
        (score_candidate(r.get("href", ""), company_name, is_state_notice), r.get("href", ""))
        for r in results
    ]
    if not scored:
        return "", -100

    best_score, best_url = max(scored, key=lambda x: x[0])
    return (best_url, best_score) if best_score > 0 else ("", best_score)


def discover_all_urls(input_csv: Path = INPUT_CSV, output_csv: Path = OUTPUT_CSV) -> pd.DataFrame:
    df = pd.read_csv(input_csv)

    if output_csv.exists():
        df_done = pd.read_csv(output_csv)
        results = df_done.to_dict("records")
        done_set = set(df_done["company"])
        print(f"Resuming from checkpoint: {len(done_set)}/{len(df)} already processed.")
    else:
        results, done_set = [], set()

    with DDGS() as ddgs:
        for _, row in tqdm(df.iterrows(), total=len(df), desc="Discovering policy URLs"):
            company = row["company"]
            if company in done_set:
                continue

            main_url, main_conf = find_best_url(ddgs, f"{company} official privacy policy", company)
            time.sleep(random.uniform(1.0, 2.0))

            ca_url, ca_conf = find_best_url(
                ddgs, f"{company} California notice at collection privacy", company, is_state_notice=True
            )
            time.sleep(random.uniform(1.0, 2.0))

            if ca_url == main_url:
                ca_url = ""

            results.append({
                "company": company,
                "sub_sector": row["sub_sector"],
                "utility_tier": row["utility_tier"],
                "privacy_policy_url": main_url,
                "main_confidence": main_conf,
                "state_notice_url": ca_url,
                "state_confidence": ca_conf,
                "needs_manual_review": main_url == "" or main_conf < MANUAL_REVIEW_THRESHOLD,
            })

            if len(results) % CHECKPOINT_EVERY == 0:
                pd.DataFrame(results).to_csv(output_csv, index=False)

    df_final = pd.DataFrame(results)
    df_final.to_csv(output_csv, index=False)

    print(f"\nSaved {len(df_final)} rows to {output_csv.relative_to(ROOT)}.")
    print(f"Rows flagged for manual review: {int(df_final['needs_manual_review'].sum())}")
    return df_final


if __name__ == "__main__":
    discover_all_urls()
