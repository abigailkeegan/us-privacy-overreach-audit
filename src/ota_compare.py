"""Check our policy texts against Open Terms Archive's copies of the same policies.

Open Terms Archive (https://opentermsarchive.org) keeps version-controlled copies of terms and privacy
policies. Where it has a company we study, both texts go through the same counting rules (step 4). If
its copy gives many more kinds of data than ours, our text may be missing part of the policy, as when
the text extraction dropped headings or sections. Differences can also be real: the copies were saved
on different dates, and a few may be another country's version. So each flag is a reason to look, not
an error.

Get the data first (only the privacy policies, about 440 files), into data/external/ota/ (not in git):

    cd data/external/ota
    git clone --depth 1 --filter=blob:none --sparse https://github.com/OpenTermsArchive/contrib-versions.git
    cd contrib-versions && git sparse-checkout set --no-cone '*/Privacy Policy.md'

and the same for vlopses-us-versions, pga-versions, dating-versions and genai-contrib-versions.

Data: Open Terms Archive contributors, ODC-BY 1.0.

Writes data/external/ota_comparison.csv: one row per company, with each text's word count and kinds of
data, and its first line (to spot another country's version).
"""
import importlib.util
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OTA = ROOT / "data" / "external" / "ota"
OUT = ROOT / "data" / "external" / "ota_comparison.csv"
# US collection first: where a service is in several collections, its US version wins.
COLLECTIONS = ["vlopses-us-versions", "pga-versions", "contrib-versions", "dating-versions", "genai-contrib-versions"]
# Names that differ. Nissan and Samsung are left out: their copies are the European and Irish pages.
BY_HAND = {"Oura Ring": "OURA", "TP-Link Kasa": "TP-Link", "Amazon": "Amazon.com"}

spec = importlib.util.spec_from_file_location("cm", ROOT / "src" / "04_collection_metrics.py")
cm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", name.lower()))


def ota_files() -> dict[str, Path]:
    files = {}
    for coll in COLLECTIONS:
        for f in sorted((OTA / coll).glob("*/Privacy Policy.md")):
            files.setdefault(f.parent.name, f)
    return files


def setext_to_atx(text: str) -> str:
    """Open Terms Archive underlines headings ("Title" / "====="); our rules read "# Title"."""
    lines, out = text.split("\n"), []
    for i, line in enumerate(lines):
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if line.strip() and re.fullmatch(r"=+|-+", nxt) and len(nxt) >= 3:
            out.append(("# " if nxt[0] == "=" else "## ") + line.strip())
        elif re.fullmatch(r"\s*(=+|-+)\s*", line) and out and out[-1].startswith("#"):
            continue
        else:
            out.append(line)
    return "\n".join(out)


def main() -> pd.DataFrame:
    import spacy
    nlp = spacy.load("en_core_web_sm", disable=["ner"])
    items = cm.load_items()
    files = ota_files()
    by_norm = {norm(k): k for k in files}
    manifest = pd.read_csv(ROOT / "data" / "scrape_manifest.csv", keep_default_na=False)
    policies = manifest[(manifest["doc_type"] == "policy") & (manifest["text_path"] != "")]
    rows = []
    for company, tier, path in zip(policies["company"], policies["utility_tier"], policies["text_path"]):
        service = BY_HAND.get(company) or by_norm.get(norm(company))
        if not service:
            continue
        ours = (ROOT / path).read_text()
        theirs = setext_to_atx(files[service].read_text())
        n_ours = cm.measure(ours, items, nlp)[0]["items"]
        n_theirs = cm.measure(theirs, items, nlp)[0]["items"]
        rows.append({"company": company, "utility_tier": tier, "ota_service": service,
                     "ota_collection": files[service].parent.parent.name,
                     "words_ours": len(ours.split()), "words_ota": len(theirs.split()),
                     "items_ours": n_ours, "items_ota": n_theirs, "items_gap": n_theirs - n_ours,
                     "ota_first_line": next((l.strip("#* ") for l in theirs.split("\n") if l.strip()), "")[:80]})
    df = pd.DataFrame(rows).sort_values("items_gap", ascending=False)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"Compared {len(df)} policies; wrote {OUT.relative_to(ROOT)}")
    print(df[["company", "words_ours", "words_ota", "items_ours", "items_ota", "items_gap"]].to_string(index=False))
    return df


if __name__ == "__main__":
    sys.exit(main() is None)
