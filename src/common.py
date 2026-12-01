"""Name-handling helpers shared by the pipeline stages."""

import os
import re
from pathlib import Path
from urllib.parse import urlparse

import tldextract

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
    # Short names ("max", "kia") must match exactly, or "maxnd.com" would count.
    if len(compact) >= 4 and len(domain) >= 4 and (compact.startswith(domain) or domain.startswith(compact)) \
            and abs(len(domain) - len(compact)) <= 4:
        return "strong"
    # Domain contains the name but with extra words: dominospizzaenterprises.com.
    # Short names ("max" in "cinemax.com") are too common to count as a partial match.
    if any(tok in domain for tok in [compact, *alternates, *distinctive] if len(tok) >= 4):
        return "weak"
    return "none"


# Two-letter country endings that are used as generic domains; any other country ending
# (.com.au, .co.uk, .ca, .de) marks a non-U.S. site. Generic endings (.com, .life, .health) are fine.
GENERIC_CCTLDS = {"us", "co", "io", "ai", "tv", "me", "fm", "so"}

# Two-letter subdomains / path segments that are not country or language codes.
LOCALE_ALLOW = {"us", "en", "en-us", "en_us", "my", "go", "id"}
LOCALE_RE = re.compile(r"^[a-z]{2}([-_][a-z]{2})?$")


def locale_penalty(url: str) -> int:
    """Penalty for URLs that point at a non-U.S. version of a site."""
    ext = tldextract.extract(url)
    penalty = 0
    labels = ext.suffix.lower().split(".")
    # ".co" alone is used generically, but ".gov.co" / ".com.co" are Colombian.
    if len(labels[-1]) == 2 and (labels[-1] not in GENERIC_CCTLDS or len(labels) > 1):
        penalty -= 40

    first_sub = ext.subdomain.lower().split(".")[0] if ext.subdomain else ""
    if LOCALE_RE.match(first_sub) and first_sub not in LOCALE_ALLOW:
        penalty -= 30

    segments = [s for s in urlparse(url.lower()).path.split("/") if s]
    if segments and LOCALE_RE.match(segments[0]):
        penalty += 5 if segments[0] in LOCALE_ALLOW else -30
    return penalty


def is_us_site(url: str) -> bool:
    """True unless the URL points at a non-U.S. version of a site (country TLD, locale subdomain or path)."""
    return locale_penalty(url) >= 0


def load_dotenv(path: Path) -> None:
    """Load KEY=value lines from a .env file into os.environ (without overriding
    variables already set to a non-empty value; an empty one counts as unset).
    Keeps API keys out of the code and out of git."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not os.environ.get(key):          # unset or set-but-empty: use the .env value
            os.environ[key] = value.strip().strip("'\"")
