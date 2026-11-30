"""Stage 1: build a stratified seed list of U.S. consumer-facing companies.

Starts from a hand-curated list of everyday consumer brands
(data/curated_brands.csv), then tops up each Product Utility Tier with
consumer-facing S&P 500 / S&P 400 constituents scraped from Wikipedia:

    Tier 1a  offline products and food: the product doesn't connect to the internet
    Tier 1b  connected devices and cars: the product connects as standard
    Tier 2   everyday retail and in-person services
    Tier 3   online services: the product is the app or website

Only S&P companies in GICS sub-industries that sell directly to consumers are
kept (restaurants, retailers, automakers, airlines, telecom, streaming, ...).
Business-to-business sub-industries are excluded, and so are banks, insurers,
health plans, and consumer lenders, whose customer data is mostly exempt from
the CCPA (GLBA / HIPAA / FCRA), so their disclosures aren't comparable.

All curated brands are kept; S&P companies only top up a tier to its target.

Output: data/companies_seed_500.csv
"""

from io import StringIO
from pathlib import Path

import pandas as pd
import requests

from common import normalize

ROOT = Path(__file__).resolve().parent.parent
CURATED_CSV = ROOT / "data" / "curated_brands.csv"
OUTPUT_CSV = ROOT / "data" / "companies_seed_500.csv"

# Minimum size per tier: all curated brands are kept, S&P companies fill any shortfall.
TIER_TARGETS = {"Tier 1a": 90, "Tier 1b": 80, "Tier 2": 180, "Tier 3": 150}

HEADERS = {"User-Agent": "PrivacyResearchBot/1.0 (portfolio research project)"}

SP_URLS = [
    "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "https://en.wikipedia.org/wiki/List_of_S%26P_400_companies",
]

PARTIAL_EXEMPT_SUB_INDUSTRIES = {"Drug Retail"}

# Consumer-facing GICS sub-industries -> utility tier. Anything not listed is dropped.
CONSUMER_SUB_INDUSTRIES = {
    # Tier 1a: offline products and food
    "Restaurants": "Tier 1a",
    "Household Appliances": "Tier 1a",
    "Leisure Products": "Tier 1a",
    "Home Furnishings": "Tier 1a",
    "Packaged Foods & Meats": "Tier 1a",
    "Soft Drinks & Non-alcoholic Beverages": "Tier 1a",
    "Household Products": "Tier 1a",
    "Personal Care Products": "Tier 1a",
    # Tier 1b: connected devices and cars
    "Automobile Manufacturers": "Tier 1b",
    "Motorcycle Manufacturers": "Tier 1b",
    "Consumer Electronics": "Tier 1b",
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
    "Integrated Telecommunication Services": "Tier 2",
    "Wireless Telecommunication Services": "Tier 2",
    "Cable & Satellite": "Tier 2",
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
    # Pharmacy records are HIPAA-covered, so part of a drug retailer's data is exempt.
    df["regulated_exemption"] = df["sub_sector"].map(lambda s: "partial" if s in PARTIAL_EXEMPT_SUB_INDUSTRIES else "none")
    return df


def build_seed_list(targets: dict[str, int] = TIER_TARGETS) -> pd.DataFrame:
    df_curated = pd.read_csv(CURATED_CSV, keep_default_na=False)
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
        curated = df_tier[df_tier["source"] == "curated"]
        top_up = df_tier[df_tier["source"] != "curated"].head(max(0, n - len(curated)))
        parts.append(pd.concat([curated, top_up]))
    df_out = pd.concat(parts).drop(columns="key").reset_index(drop=True)

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df_out.to_csv(OUTPUT_CSV, index=False)

    print(f"Saved {len(df_out)} companies to {OUTPUT_CSV.relative_to(ROOT)}\n")
    summary = df_out.groupby(["utility_tier", "source"]).size().unstack(fill_value=0)
    summary["total"] = summary.sum(axis=1)
    summary["target"] = pd.Series(targets)
    print(summary.to_string())
    n_partial = int((df_out["regulated_exemption"] == "partial").sum())
    print(f"\nPartly exempt from the CCPA (regulated_exemption = partial): {n_partial}")
    return df_out


if __name__ == "__main__":
    build_seed_list()
