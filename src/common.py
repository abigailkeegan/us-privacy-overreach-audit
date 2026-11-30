"""Name-handling helpers shared by the pipeline stages."""

import re

_SUFFIXES = re.compile(
    r"\b(incorporated|inc|corporation|corp|company|co|holdings|group|plc|ltd|llc|the)\b"
)

# Words that say nothing about which company a domain belongs to.
GENERIC_TOKENS = {
    "of", "and", "the", "usa", "us", "america", "american", "north", "international",
    "brands", "global", "motor", "motors", "pizza", "home", "bank", "fitness",
    "airlines", "air", "lines", "hotels", "foods", "stores", "store", "app", "inc",
}


def normalize(name: str) -> str:
    """Lowercase key for deduplication: drop parentheses, punctuation, corporate suffixes."""
    name = re.sub(r"\(.*?\)", "", name.lower())
    name = re.sub(r"[^a-z0-9& ]", "", name.replace("-", " "))
    name = _SUFFIXES.sub("", name)
    return re.sub(r"\s+", " ", name).strip()


def name_variants(company: str) -> tuple[str, list[str], list[str]]:
    """Return (compact_name, distinctive_tokens, alternate_names) for domain matching.

    "Domino's Pizza"            -> ("dominospizza", ["dominos"], [])
    "Meta (Facebook/Instagram)" -> ("meta", ["meta"], ["facebook", "instagram"])
    """
    tokens = [t for t in normalize(company).replace("&", " ").split() if t]
    compact = "".join(tokens)
    distinctive = [t for t in tokens if t not in GENERIC_TOKENS and len(t) >= 2]

    alternates = []
    for inner in re.findall(r"\((.*?)\)", company):
        for part in inner.split("/"):
            alt = "".join(normalize(part).replace("&", " ").split())
            if alt:
                alternates.append(alt)
    return compact, distinctive, alternates
