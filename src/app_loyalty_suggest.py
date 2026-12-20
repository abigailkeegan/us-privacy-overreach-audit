"""Draft data/spotcheck_app_loyalty.csv: one row per company, for marking whether the company runs
a US consumer app and a rewards or loyalty program of its own.

The policy text can't settle this alone (boilerplate like "our websites, mobile applications" appears
in policies of companies with no app), so this only suggests a value with the sentence behind it:
  Y  the policy names its own app or program ("the Chipotle app", "download our app", "Panda Rewards")
  ?  it mentions apps or loyalty programs only in general terms
  N  it doesn't mention them
The person marking fills has_app and has_loyalty (Y/N) from the policy and the company's own site or
app-store listing; see data/MARKING_GUIDE.md. The file is gitignored (its evidence is policy text);
the marked flags are written to data/app_loyalty.csv by --export.
"""

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import policy_text  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "scrape_manifest.csv"
URLS = ROOT / "data" / "companies_urls_500.csv"
MARKING = ROOT / "data" / "spotcheck_app_loyalty.csv"
FLAGS = ROOT / "data" / "app_loyalty.csv"

APPWORD = r"(app|apps|application|applications)\b(?!\s+store)"
APP_STRONG = re.compile(
    rf"\b(download|install)\w* (and use )?(our|the) [^.]{{0,40}}?\b{APPWORD}"
    rf"|\bour (own )?(mobile |smartphone |iOS |Android )?{APPWORD}(?!,? (if any|where available))"
    rf"|\bthe {{brand}}(’s|'s)? (mobile )?{APPWORD}"
    rf"|\bmobile (ordering|order)\b", re.I)
APP_WEAK = re.compile(rf"\bmobile {APPWORD}|\bapps?\b", re.I)
LOYALTY_STRONG = re.compile(
    r"\b{brand}\w*(’s|'s)? (Rewards|Rewards Program|Loyalty|Club|Perks|Points)\b"
    r"|\b[Mm]y\w*(’s|'s)? Rewards\b"
    r"|\b(our|the) (\w+ )?(rewards?|loyalty|membership rewards|points) (program|programme|club|membership)\b(?!s)"
    r"|\b(Loyalty|Rewards) Program\b(?!s)")
LOYALTY_WEAK = re.compile(r"\b(loyalty|rewards?) (programs?|account|membership)\b", re.I)


def brand_words(company: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'’&.-]+", re.sub(r"\(.*?\)", "", company))
             if w.lower() not in {"the", "company", "inc", "usa", "us", "of", "america", "and"}]
    alts = [re.escape(w.replace("’", "'")).replace("'", "['’]") for w in words[:2]]
    return "(" + "|".join(alts) + ")" if alts else "(?!x)x"


def sentence_at(text: str, i: int) -> str:
    start = max(text.rfind(". ", 0, i), text.rfind("\n", 0, i)) + 1
    end = min([j for j in (text.find(". ", i), text.find("\n", i)) if j != -1] or [len(text)])
    return " ".join(text[start:end + 1].split())[:300]


def suggest(text: str, strong: re.Pattern, weak: re.Pattern) -> tuple[str, str]:
    m = strong.search(text)
    if m:
        return "Y", sentence_at(text, m.start())
    m = weak.search(text)
    if m:
        return "?", sentence_at(text, m.start())
    return "N", ""


def draft() -> pd.DataFrame:
    manifest = pd.read_csv(MANIFEST, keep_default_na=False)
    tiers = pd.read_csv(URLS, keep_default_na=False)[["company", "utility_tier"]].drop_duplicates("company")
    measured = set(pd.read_csv(ROOT / "data" / "collection_metrics.csv", usecols=["company"])["company"])
    tiers = tiers[tiers["company"].isin(measured)]
    texts = policy_text.company_texts(manifest)
    rows = []
    for company, tier in zip(tiers["company"], tiers["utility_tier"]):
        text = texts.get(company, "")
        brand = brand_words(company)
        app_strong = re.compile(APP_STRONG.pattern.replace("{brand}", brand), re.I)
        loyalty_strong = re.compile(LOYALTY_STRONG.pattern.replace("{brand}", brand))
        app, app_why = suggest(text, app_strong, APP_WEAK)
        loyalty, loyalty_why = suggest(text, loyalty_strong, LOYALTY_WEAK)
        rows.append({"company": company, "utility_tier": tier,
                     "suggested_app": app, "app_evidence": app_why,
                     "suggested_loyalty": loyalty, "loyalty_evidence": loyalty_why,
                     "has_app": "", "has_loyalty": "", "note": ""})
    return pd.DataFrame(rows)


def export() -> pd.DataFrame:
    m = pd.read_csv(MARKING, keep_default_na=False)
    flags = m[["company", "has_app", "has_loyalty"]].copy()
    for c in ("has_app", "has_loyalty"):
        flags[c] = flags[c].str.strip().str.upper().map({"Y": True, "N": False})
    missing = flags[flags[["has_app", "has_loyalty"]].isna().any(axis=1)]
    if len(missing):
        print(f"{len(missing)} companies not marked yet, e.g. {', '.join(missing['company'].head(5))}")
    flags.to_csv(FLAGS, index=False)
    return flags


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--export", action="store_true", help="write the marked flags to data/app_loyalty.csv")
    parser.add_argument("--force", action="store_true", help="overwrite an existing marking file")
    args = parser.parse_args()
    if args.export:
        export()
    elif MARKING.exists() and not args.force:
        sys.exit(f"{MARKING.relative_to(ROOT)} exists (it may hold marks); use --force to overwrite")
    else:
        d = draft()
        d.to_csv(MARKING, index=False)
        print(f"Wrote {len(d)} rows to {MARKING.relative_to(ROOT)}")
        print(pd.crosstab(d["utility_tier"], d["suggested_app"]), "\n", pd.crosstab(d["utility_tier"], d["suggested_loyalty"]))
