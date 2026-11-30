"""Classify privacy-policy purpose phrases into Deliver / Improve / Monetize buckets.

Patterns live in data/purpose_map.csv so the mapping is fixed, published, and
the same for every company. A phrase can match several buckets (e.g. "to provide
our services and send you marketing" is both Deliver and Monetize), so the
result is a set. Phrases that match nothing are returned as {"unmapped"} and
should be reviewed and added to the map.

The map applies to purposes the policy affirmatively states. Negations such as
"we do not sell" must be removed during extraction, before classification.
"""

import re
from functools import lru_cache
from pathlib import Path

import pandas as pd

MAP_CSV = Path(__file__).resolve().parent.parent / "data" / "purpose_map.csv"
BUCKETS = ("deliver", "improve", "monetize", "review")


@lru_cache(maxsize=1)
def load_map(path: Path = MAP_CSV) -> list[tuple[re.Pattern, str]]:
    df = pd.read_csv(path)
    unknown = set(df["bucket"]) - set(BUCKETS)
    if unknown:
        raise ValueError(f"Unknown buckets in {path.name}: {unknown}")
    return [(re.compile(p, re.IGNORECASE), b) for p, b in zip(df["pattern"], df["bucket"])]


def classify(phrase: str) -> set[str]:
    """Return every bucket whose patterns match the phrase, or {"unmapped"}."""
    buckets = {bucket for pattern, bucket in load_map() if pattern.search(phrase)}
    return buckets or {"unmapped"}


def matches(phrase: str) -> list[tuple[str, str]]:
    """Return (bucket, pattern) for every matching row; useful when reviewing the map."""
    return [(bucket, pattern.pattern) for pattern, bucket in load_map() if pattern.search(phrase)]
