"""Stage 1: build a stratified seed list of U.S. consumer-facing companies.

Starts from a hand-curated list of everyday consumer brands
(data/curated_brands.csv), then tops up each Product Utility Tier with
consumer-facing S&P 500 / S&P 400 constituents scraped from Wikipedia:

    Tier 1  physical goods and food (low digital utility)
    Tier 2  everyday retail and services
    Tier 3  digital platforms (high-utility control group)

Only S&P companies in GICS sub-industries that sell directly to consumers are
kept (restaurants, retailers, automakers, airlines, telecom, streaming, ...).
Business-to-business sub-industries such as regional banks, biotech, and
insurance brokers are excluded.

Output: data/companies_seed_500.csv
"""

import re
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
CURATED_CSV = ROOT / "data" / "curated_brands.csv"
OUTPUT_CSV = ROOT / "data" / "companies_seed_500.csv"

TIER_TARGETS = {"Tier 1": 150, "Tier 2": 200, "Tier 3": 150}

HEADERS = {"User-Agent": "PrivacyResearchBot/1.0 (portfolio research project)"}

SP_URLS = [
    "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "https://en.wikipedia.org/wiki/List_of_S%26P_400_companies",
]

# Consumer-facing GICS sub-industries -> utility tier. Anything not listed is dropped.
CONSUMER_SUB_INDUSTRIES = {
    # Tier 1: physical products and food
    "Restaurants": "Tier 1",
    "Automobile Manufacturers": "Tier 1",
    "Motorcycle Manufacturers": "Tier 1",
    "Household Appliances": "Tier 1",
    "Consumer Electronics": "Tier 1",
    "Leisure Products": "Tier 1",
    "Home Furnishings": "Tier 1",
    "Packaged Foods & Meats": "Tier 1",
    "Soft Drinks & Non-alcoholic Beverages": "Tier 1",
    "Household Products": "Tier 1",
    "Personal Care Products": "Tier 1",
    # Tier 2: retail and everyday services
    "Broadline Retail": "Tier 2",
    "Apparel Retail": "Tier 2",
    "Home Improvement Retail": "Tier 2",
    "Consumer Staples Merchandise Retail": "Tier 2",
    "Food Retail": "Tier 2",
    "Drug Retail": "Tier 2",
    "Automotive Retail": "Tier 2",
    "Computer & Electronics Retail": "Tier 2",
    "Homefurnishing Retail": "Tier 2",
    "Other Specialty Retail": "Tier 2",
    "Apparel, Accessories & Luxury Goods": "Tier 2",
    "Footwear": "Tier 2",
    "Hotels, Resorts & Cruise Lines": "Tier 2",
    "Passenger Airlines": "Tier 2",
    "Casinos & Gaming": "Tier 2",
    "Leisure Facilities": "Tier 2",
    "Diversified Banks": "Tier 2",
    "Consumer Finance": "Tier 2",
    "Integrated Telecommunication Services": "Tier 2",
    "Wireless Telecommunication Services": "Tier 2",
    "Cable & Satellite": "Tier 2",
    "Managed Health Care": "Tier 2",
    # Tier 3: digital platforms
    "Interactive Media & Services": "Tier 3",
    "Movies & Entertainment": "Tier 3",
    "Interactive Home Entertainment": "Tier 3",
    "Broadcasting": "Tier 3",
}

# S&P names already covered by a curated entry: parent companies of curated
# brands, and official names that differ from the brand name consumers know.
ALREADY_COVERED = {
    # parents
    "Yum! Brands", "Alphabet Inc.", "Meta Platforms", "Amazon.com", "Darden Restaurants",
    "Brinker International", "Restaurant Brands International", "Inspire Brands",
    "Match Group", "Block, Inc.", "Intuit", "Paramount Global", "Warner Bros. Discovery",
    "Walt Disney Company (The)", "TJX Companies", "Dine Brands Global", "Stellantis",
    "JPMorgan Chase", "Citigroup", "Live Nation Entertainment", "Booking Holdings",
    "Maplebear Inc.",
    # official names of curated brands
    "Chipotle Mexican Grill", "Domino's", "Lululemon Athletica", "Marriott International",
    "Hilton Worldwide", "Comcast", "Charter Communications", "T-Mobile US",
    "O'Reilly Automotive", "Alaska Air Group", "Wyndham Hotels & Resorts",
    "Carnival Corporation", "Chime Financial", "Ross Stores", "Dollar Tree",
}

_SUFFIXES = re.compile(
    r"\b(incorporated|inc|corporation|corp|company|co|holdings|group|plc|ltd|llc|the)\b"
)


def normalize(name: str) -> str:
    """Lowercase key for deduplication: drop parentheses, punctuation, corporate suffixes."""
    name = re.sub(r"\(.*?\)", "", name.lower())
    name = re.sub(r"[^a-z0-9& ]", "", name.replace("-", " "))
    name = _SUFFIXES.sub("", name)
    return re.sub(r"\s+", " ", name).strip()


def fetch_sp_consumer_companies() -> pd.DataFrame:
    """Return consumer-facing S&P 500 / S&P 400 constituents from Wikipedia."""
    rows = []
    for url in SP_URLS:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        df_sp = pd.read_html(StringIO(resp.text))[0]
        name_col = "Security" if "Security" in df_sp.columns else "Company"
        for _, row in df_sp.iterrows():
            tier = CONSUMER_SUB_INDUSTRIES.get(row["GICS Sub-Industry"])
            if tier:
                rows.append((row[name_col], row["GICS Sub-Industry"], tier))
    df = pd.DataFrame(rows, columns=["company", "sub_sector", "utility_tier"])
    df["source"] = "S&P 500/400"
    return df


def build_seed_list(targets: dict[str, int] = TIER_TARGETS) -> pd.DataFrame:
    df_curated = pd.read_csv(CURATED_CSV)
    df_curated["source"] = "curated"
    df_sp = fetch_sp_consumer_companies()

    df_sp["key"] = df_sp["company"].map(normalize)
    df_sp = df_sp[~df_sp["key"].isin({normalize(p) for p in ALREADY_COVERED})]

    # Curated first so it wins deduplication; S&P only tops up each tier.
    df_all = pd.concat([df_curated.assign(key=df_curated["company"].map(normalize)), df_sp])
    df_all = df_all.drop_duplicates(subset="key")

    parts = []
    for tier, n in targets.items():
        df_tier = df_all[df_all["utility_tier"] == tier]
        df_tier = df_tier.sort_values("source", key=lambda s: s != "curated", kind="stable")
        parts.append(df_tier.head(n))
    df_out = pd.concat(parts).drop(columns="key").reset_index(drop=True)

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df_out.to_csv(OUTPUT_CSV, index=False)

    print(f"Saved {len(df_out)} companies to {OUTPUT_CSV.relative_to(ROOT)}\n")
    summary = df_out.groupby(["utility_tier", "source"]).size().unstack(fill_value=0)
    summary["total"] = summary.sum(axis=1)
    summary["target"] = pd.Series(targets)
    print(summary.to_string())
    return df_out


if __name__ == "__main__":
    build_seed_list()
