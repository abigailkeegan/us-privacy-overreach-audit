"""Draw the hand-labeling sample for extraction validation (METHODOLOGY.md §6).

25 companies, stratified by utility tier (6 / 6 / 7 / 6), drawn at random with a fixed
seed from companies whose privacy policy passed the quality check. Companies that share
one policy page with another sampled company (Oral-B and Procter & Gamble) are drawn
once. The rows are ordered round-robin across tiers, so the first 10 (the pilot) cover
every tier; the full 25 are the validation set.

Output: data/validation_sample.csv
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_CSV = ROOT / "data" / "scrape_manifest.csv"
OUTPUT_CSV = ROOT / "data" / "validation_sample.csv"

SEED = 20261201
PER_TIER = {"Tier 1a": 6, "Tier 1b": 6, "Tier 2": 7, "Tier 3": 6}
PILOT_SIZE = 10


def draw(manifest: pd.DataFrame, per_tier: dict[str, int] = PER_TIER, seed: int = SEED) -> pd.DataFrame:
    policies = manifest[(manifest["doc_type"] == "policy") & (manifest["quality"] == "ok")]
    policies = policies.drop_duplicates("page_key")             # one row per distinct policy text
    states = manifest[(manifest["doc_type"] == "state_notice") & (manifest["quality"] == "ok")]
    state_path = dict(zip(states["company"], states["text_path"]))

    picks = []
    for tier, n in per_tier.items():
        pool = policies[policies["utility_tier"] == tier].sort_values("company")
        picks.append(pool.sample(n=n, random_state=seed).assign(tier_rank=range(n)))
    sample = pd.concat(picks)
    # Round-robin across tiers so any prefix (the pilot) is spread over all of them.
    order = {t: i for i, t in enumerate(per_tier)}
    sample = sample.sort_values(["tier_rank", "utility_tier"], key=lambda c: c.map(order) if c.name == "utility_tier" else c)
    sample = sample.reset_index(drop=True)
    sample.insert(0, "label_order", range(1, len(sample) + 1))
    sample["pilot"] = sample["label_order"] <= PILOT_SIZE
    sample["policy_text"] = sample["text_path"]
    sample["state_notice_text"] = sample["company"].map(state_path).fillna("")
    return sample[["label_order", "pilot", "company", "utility_tier", "url", "words", "policy_text", "state_notice_text"]]


def main() -> pd.DataFrame:
    sample = draw(pd.read_csv(MANIFEST_CSV, keep_default_na=False))
    sample.to_csv(OUTPUT_CSV, index=False)
    print(f"Saved {len(sample)} companies to {OUTPUT_CSV.relative_to(ROOT)} "
          f"({int(sample['pilot'].sum())} in the pilot).")
    print(sample[["label_order", "company", "utility_tier", "words"]].to_string(index=False))
    return sample


if __name__ == "__main__":
    main()
