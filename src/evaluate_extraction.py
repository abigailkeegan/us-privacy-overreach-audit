"""Score an extractor against the hand labels (METHODOLOGY.md §6).

Reads data/validation_labels.xlsx (only companies marked done = Y) and an extractor's
outputs (default: the rule-based extractor, data/extracted_rules_*.csv), then reports
precision / recall / F1 for:

* per category: collected, disclosed_business_purpose, shared, sold, and each purpose bucket
  (blanket purposes on the Companies sheet apply to every category labeled collected)
* practice flags
* headline counts per company: categories collected, sold or shared, monetized

Labels of "unclear" and blank cells are left out of the scores. Every disagreement is written
to data/validation_disagreements.csv with the extractor's evidence, so each one can be
checked: sometimes the rule is wrong, sometimes the label is.
"""

import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
LABELS_XLSX = ROOT / "data" / "validation_labels.xlsx"
DISAGREEMENTS_CSV = ROOT / "data" / "validation_disagreements.csv"

STATES = ["collected", "disclosed_business_purpose", "shared", "sold", "sold_or_shared"]
BUCKETS = ["purpose_deliver", "purpose_improve", "purpose_monetize"]
# The label sheet's evidence column for each field.
LABEL_EVIDENCE = {"collected": "evidence_collected", "disclosed_business_purpose": "evidence_disclosed",
                  "shared": "evidence_shared", "sold": "evidence_sold", "sold_or_shared": "evidence_sold_or_shared"}
FLAGS = ["session_replay", "data_broker_enrichment", "ai_training", "device_sensors", "rights_all_us", "honors_gpc", "arbitration"]


def yn(value) -> str:
    v = str(value).strip().upper() if value is not None and str(value) != "nan" else ""
    return {"Y": "Y", "YES": "Y", "N": "N", "NO": "N"}.get(v, "")


def load_labels(path: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    path = path or LABELS_XLSX
    companies = pd.read_excel(path, sheet_name="Companies")
    categories = pd.read_excel(path, sheet_name="Categories")
    done = companies[companies["done"].map(yn) == "Y"]
    categories = categories[categories["company"].isin(done["company"])].copy()
    for col in [c for c in STATES + BUCKETS if c in categories]:
        categories[col] = categories[col].map(yn)
    # sold_or_shared: the labeler's own answer when given (combined "Sold or Shared" columns),
    # otherwise it follows from sold and shared.
    given = categories["sold_or_shared"].map(yn) if "sold_or_shared" in categories else [""] * len(categories)
    categories["sold_or_shared"] = [
        g or ("Y" if "Y" in (a, b) else "N" if (a, b) == ("N", "N") else "")
        for g, a, b in zip(given, categories["sold"], categories["shared"])]
    # Blanket purposes apply to every category the labeler marked collected.
    blanket = done[done["purpose_linkage"].astype(str).str.strip() == "blanket"].set_index("company")
    for bucket in BUCKETS:
        col = "blanket_" + bucket.split("_")[1]
        for company, row in blanket.iterrows():
            mask = (categories["company"] == company) & (categories["collected"] == "Y")
            categories.loc[mask, bucket] = yn(row[col]) or "N"
    for col in FLAGS:
        done[col] = done[col].map(yn)
    return done, categories


def prf(pairs: pd.DataFrame, truth: str, pred: str) -> dict:
    """Precision/recall/F1 on labeled cells. An extractor's "unclear" counts as not found (so a
    labeled Y it marked unclear is a miss) and is reported separately in `extracted_unclear`."""
    if pred not in pairs:
        return {"n": 0, "labeled_yes": 0, "extracted_unclear": 0, "precision": float("nan"), "recall": float("nan"), "f1": float("nan")}
    p = pairs[(pairs[truth] != "") & (pairs[pred] != "")]
    tp = ((p[truth] == "Y") & (p[pred] == "Y")).sum()
    fp = ((p[truth] == "N") & (p[pred] == "Y")).sum()
    fn = ((p[truth] == "Y") & (p[pred] != "Y")).sum()
    precision = tp / (tp + fp) if tp + fp else float("nan")
    recall = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else float("nan")
    return {"n": len(p), "labeled_yes": int((p[truth] == "Y").sum()), "extracted_unclear": int((p[pred] == "unclear").sum()),
            "precision": precision, "recall": recall, "f1": f1}


def evaluate(label_companies: pd.DataFrame, label_categories: pd.DataFrame,
             pred_companies: pd.DataFrame, pred_categories: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    cats = label_categories.merge(pred_categories, on=["company", "category"], suffixes=("_true", "_pred"))
    rows, disagreements = [], []
    for field in STATES + BUCKETS:
        if f"{field}_true" not in cats or f"{field}_pred" not in cats:
            continue                     # an older extractor output without this field
        rows.append({"field": field, **prf(cats, f"{field}_true", f"{field}_pred")})
        if f"{field}_pred" not in cats:
            continue
        evidence = f"{field}_evidence" if f"{field}_evidence" in cats else "purpose_evidence"
        bad = cats[(cats[f"{field}_true"] != "") & (cats[f"{field}_true"] != cats[f"{field}_pred"])]
        for r in bad.to_dict("records"):
            disagreements.append({"company": r["company"], "item": r["category"], "field": field, "label": r[f"{field}_true"],
                                  "extracted": r[f"{field}_pred"], "extractor_evidence": r.get(evidence, ""),
                                  "label_evidence": r.get(LABEL_EVIDENCE.get(field, ""), "") or r.get("evidence_quote", "")})
    comps = label_companies.merge(pred_companies, on="company", suffixes=("_true", "_pred"))
    for flag in FLAGS:
        rows.append({"field": flag, **prf(comps, f"{flag}_true", f"{flag}_pred")})
        bad = comps[(comps[f"{flag}_true"] != "") & (comps[f"{flag}_true"] != comps[f"{flag}_pred"])]
        for r in bad.to_dict("records"):
            disagreements.append({"company": r["company"], "item": "(flag)", "field": flag, "label": r[f"{flag}_true"],
                                  "extracted": r[f"{flag}_pred"], "extractor_evidence": r.get(f"{flag}_evidence_pred", r.get(f"{flag}_evidence", "")),
                                  "label_evidence": r.get(f"{flag}_evidence_true", "")})
    return pd.DataFrame(rows), pd.DataFrame(disagreements)


def headline_counts(label_categories: pd.DataFrame, pred_categories: pd.DataFrame) -> pd.DataFrame:
    """Per company: labeled vs extracted counts of the numbers headlines are built from."""
    def counts(df):
        g = df.groupby("company")
        return pd.DataFrame({
            "collected": g["collected"].apply(lambda x: (x == "Y").sum()),
            "sold_or_shared": g.apply(lambda d: ((d["sold_or_shared"] == "Y") if "sold_or_shared" in d
                                                  else (d["sold"] == "Y") | (d["shared"] == "Y")).sum(), include_groups=False),
            "monetized": g["purpose_monetize"].apply(lambda x: (x == "Y").sum()),
        })
    t = counts(label_categories)
    p = counts(pred_categories[pred_categories["company"].isin(t.index)])
    return t.join(p, lsuffix="_labeled", rsuffix="_extracted")


def main(prefix: str = "extracted_rules") -> None:
    label_companies, label_categories = load_labels()
    if label_companies.empty:
        print("No companies are marked done = Y in data/validation_labels.xlsx yet.")
        return
    pred_categories = pd.read_csv(ROOT / "data" / f"{prefix}_categories.csv", keep_default_na=False)
    pred_companies = pd.read_csv(ROOT / "data" / f"{prefix}_companies.csv", keep_default_na=False)
    missing = set(label_companies["company"]) - set(pred_companies["company"])
    if missing:
        print(f"Not extracted yet (run the extractor on them first): {sorted(missing)}")
    scores, disagreements = evaluate(label_companies, label_categories, pred_companies, pred_categories)
    disagreements.to_csv(DISAGREEMENTS_CSV, index=False)
    pd.set_option("display.width", 200)
    print(f"Scored {len(label_companies)} labeled companies against {prefix}.\n")
    print(scores.round(2).to_string(index=False))
    print("\nHeadline counts per company (labeled vs extracted):")
    print(headline_counts(label_categories, pred_categories).to_string())
    print(f"\n{len(disagreements)} disagreements written to {DISAGREEMENTS_CSV.relative_to(ROOT)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prefix", default="extracted_rules", help="extractor output prefix in data/ (default: extracted_rules)")
    main(parser.parse_args().prefix)
