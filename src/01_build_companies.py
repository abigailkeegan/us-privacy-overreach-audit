"""Stage 1: build a stratified seed list of U.S. consumer-facing companies.

Combines a curated list of everyday consumer brands (smart appliances, fast food,
automotive, popular apps) with consumer-facing S&P 500 and S&P 400 constituents
scraped from Wikipedia. Each company is tagged with a Product Utility Tier:

    Tier 1  physical goods and food (low digital utility)
    Tier 2  everyday retail and services
    Tier 3  digital platforms (high-utility control group)

Output: data/companies_seed_500.csv
"""

from io import StringIO
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_CSV = ROOT / "data" / "companies_seed_500.csv"

HEADERS = {"User-Agent": "PrivacyResearchBot/1.0 (portfolio research project)"}

SP_URLS = [
    "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "https://en.wikipedia.org/wiki/List_of_S%26P_400_companies",
]

# GICS sector -> utility tier
CONSUMER_SECTORS = {
    "Consumer Discretionary": "Tier 2",
    "Consumer Staples": "Tier 2",
    "Communication Services": "Tier 3",
    "Financials": "Tier 2",
    "Health Care": "Tier 2",
}

CURATED_BRANDS = [
    # Tier 1: physical goods and fast food (low digital utility -> high absurdity potential)
    ("Keurig Dr Pepper", "Smart Appliances & Beverage", "Tier 1"),
    ("iRobot (Roomba)", "Smart Appliances", "Tier 1"),
    ("Dyson", "Smart Appliances", "Tier 1"),
    ("Ninja / SharkNinja", "Smart Appliances", "Tier 1"),
    ("Instant Brands", "Smart Appliances", "Tier 1"),
    ("Traeger Grills", "Smart Appliances", "Tier 1"),
    ("Weber", "Smart Appliances", "Tier 1"),
    ("Philips Hue", "Smart Home", "Tier 1"),
    ("Ring", "Smart Home", "Tier 1"),
    ("Nest (Google)", "Smart Home", "Tier 1"),
    ("Ecobee", "Smart Home", "Tier 1"),
    ("Chamberlain MyQ", "Smart Home", "Tier 1"),
    ("Sonos", "Smart Audio", "Tier 1"),
    ("Bose", "Smart Audio", "Tier 1"),
    ("Oral-B", "Personal Care IoT", "Tier 1"),
    ("Peloton", "Connected Fitness", "Tier 1"),
    ("Whoop", "Wearables", "Tier 1"),
    ("Fitbit", "Wearables", "Tier 1"),
    ("Oura Ring", "Wearables", "Tier 1"),
    ("Garmin", "Wearables & GPS", "Tier 1"),
    ("McDonald's", "Fast Food", "Tier 1"),
    ("Starbucks", "Fast Food & Coffee", "Tier 1"),
    ("Domino's Pizza", "Fast Food", "Tier 1"),
    ("Taco Bell", "Fast Food", "Tier 1"),
    ("Chick-fil-A", "Fast Food", "Tier 1"),
    ("Wendy's", "Fast Food", "Tier 1"),
    ("Burger King", "Fast Food", "Tier 1"),
    ("Chipotle", "Fast Casual", "Tier 1"),
    ("Dunkin'", "Fast Food & Coffee", "Tier 1"),
    ("Subway", "Fast Food", "Tier 1"),
    ("Panera Bread", "Fast Casual", "Tier 1"),
    ("Pizza Hut", "Fast Food", "Tier 1"),
    ("Papa Johns", "Fast Food", "Tier 1"),
    ("Ford Motor Company", "Automotive", "Tier 1"),
    ("General Motors", "Automotive", "Tier 1"),
    ("Toyota USA", "Automotive", "Tier 1"),
    ("Honda USA", "Automotive", "Tier 1"),
    ("Subaru of America", "Automotive", "Tier 1"),
    ("Hyundai USA", "Automotive", "Tier 1"),
    ("Tesla", "Automotive", "Tier 1"),
    # Tier 3: high-utility digital control group
    ("TikTok", "Social Media", "Tier 3"),
    ("Instagram", "Social Media", "Tier 3"),
    ("Snapchat", "Social Media", "Tier 3"),
    ("Reddit", "Social Media", "Tier 3"),
    ("Discord", "Messaging", "Tier 3"),
    ("Spotify", "Streaming", "Tier 3"),
    ("Netflix", "Streaming", "Tier 3"),
    ("Hulu", "Streaming", "Tier 3"),
    ("Roku", "Smart TV & Streaming", "Tier 3"),
    ("Venmo", "Fintech", "Tier 3"),
    ("Cash App", "Fintech", "Tier 3"),
    ("Robinhood", "Fintech", "Tier 3"),
    ("Coinbase", "Crypto & Fintech", "Tier 3"),
    ("Uber", "Mobility", "Tier 3"),
    ("Lyft", "Mobility", "Tier 3"),
    ("DoorDash", "Delivery", "Tier 3"),
    ("Instacart", "Delivery", "Tier 3"),
    ("The Weather Channel", "Utility App", "Tier 3"),
    ("MyFitnessPal", "Health App", "Tier 3"),
    ("Strava", "Fitness App", "Tier 3"),
]


def fetch_sp_consumer_companies() -> pd.DataFrame:
    """Return consumer-facing S&P 500 / S&P 400 constituents from Wikipedia."""
    rows = []
    for url in SP_URLS:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        df_sp = pd.read_html(StringIO(resp.text))[0]
        name_col = "Security" if "Security" in df_sp.columns else "Company"
        for _, row in df_sp.iterrows():
            sector = row["GICS Sector"]
            if sector in CONSUMER_SECTORS:
                rows.append((row[name_col], row["GICS Sub-Industry"], CONSUMER_SECTORS[sector]))
    return pd.DataFrame(rows, columns=["company", "sub_sector", "utility_tier"])


def get_consumer_seed_list(target_n: int = 500) -> pd.DataFrame:
    df_curated = pd.DataFrame(CURATED_BRANDS, columns=["company", "sub_sector", "utility_tier"])
    df_sp = fetch_sp_consumer_companies()

    # Curated brands come first so they survive deduplication and the cap.
    df_all = pd.concat([df_curated, df_sp], ignore_index=True)
    df_all["company_clean"] = df_all["company"].str.replace(r"\s*\(.*?\)", "", regex=True).str.strip()
    df_all = df_all.drop_duplicates(subset=["company_clean"]).head(target_n).copy()
    df_all = df_all.drop(columns=["company_clean"])

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df_all.to_csv(OUTPUT_CSV, index=False)
    print(f"Saved {len(df_all)} companies to {OUTPUT_CSV.relative_to(ROOT)}")
    print(df_all["utility_tier"].value_counts().to_string())
    if len(df_all) < target_n:
        print(f"Note: {target_n - len(df_all)} short of target; extend CURATED_BRANDS or add sources.")
    return df_all


if __name__ == "__main__":
    get_consumer_seed_list(500)
