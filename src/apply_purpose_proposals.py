"""Apply reviewed proposals to the purpose map (METHODOLOGY.md §4, "How the map works").

data/purpose_map_proposals.csv holds candidate rows for data/purpose_map.csv, drafted from
purpose phrases the map didn't cover. The map only grows by explicit decisions, so each
proposal is applied only when its `accept` column is set by hand:

* accept = Y  -> appended to purpose_map.csv (bucket can be edited first) and removed here
* accept = N  -> removed here, not added
* blank       -> left for later

Then rebuild the extraction tables so the new rows take effect (no API calls; cached):
    python src/04_extract_llm.py --pilot
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MAP_CSV = ROOT / "data" / "purpose_map.csv"
PROPOSALS_CSV = ROOT / "data" / "purpose_map_proposals.csv"
BUCKETS = {"deliver", "improve", "monetize", "review"}


def apply(map_csv: Path = MAP_CSV, proposals_csv: Path = PROPOSALS_CSV) -> tuple[int, int]:
    proposals = pd.read_csv(proposals_csv, keep_default_na=False)
    decision = proposals["accept"].str.strip().str.upper()
    accepted = proposals[decision == "Y"]
    bad = set(accepted["bucket"]) - BUCKETS
    if bad:
        raise ValueError(f"Unknown buckets in accepted proposals: {bad}")
    if len(accepted):
        current = pd.read_csv(map_csv, keep_default_na=False)
        new = accepted[[c for c in current.columns if c in accepted.columns]]
        new = new[~new["pattern"].isin(current["pattern"])]
        pd.concat([current, new], ignore_index=True).to_csv(map_csv, index=False)
    proposals[~decision.isin(["Y", "N"])].to_csv(proposals_csv, index=False)
    return len(accepted), int((decision == "N").sum())


if __name__ == "__main__":
    added, rejected = apply()
    print(f"Added {added} rows to {MAP_CSV.relative_to(ROOT)}; rejected {rejected}. "
          f"Rebuild tables: python src/04_extract_llm.py --pilot")
