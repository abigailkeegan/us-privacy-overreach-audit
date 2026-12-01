"""Offline tests for src/evaluate_extraction.py with a tiny synthetic label set."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import evaluate_extraction as ev  # noqa: E402


def _labels():
    companies = pd.DataFrame([{"company": "Acme", "purpose_linkage": "blanket", "blanket_deliver": "Y", "blanket_improve": "N",
                               "blanket_monetize": "Y", "done": "Y", **{f: "N" for f in ev.FLAGS}, "honors_gpc": "Y"}])
    cats = pd.DataFrame([
        {"company": "Acme", "category": "Identifiers", "collected": "Y", "disclosed_business_purpose": "Y", "shared": "Y", "sold": "N",
         "purpose_deliver": "", "purpose_improve": "", "purpose_monetize": "", "evidence_quote": "we collect email"},
        {"company": "Acme", "category": "Genetic data", "collected": "N", "disclosed_business_purpose": "N", "shared": "N", "sold": "unclear",
         "purpose_deliver": "", "purpose_improve": "", "purpose_monetize": "", "evidence_quote": ""},
    ])
    return companies, cats


def test_scores_and_blanket_purposes(tmp_path):
    companies, cats = _labels()
    path = tmp_path / "labels.xlsx"
    with pd.ExcelWriter(path) as w:
        companies.to_excel(w, sheet_name="Companies", index=False)
        cats.to_excel(w, sheet_name="Categories", index=False)
    lc, lcat = ev.load_labels(path)
    assert lcat.set_index("category").loc["Identifiers", "purpose_monetize"] == "Y"     # blanket applied
    assert lcat.set_index("category").loc["Genetic data", "purpose_monetize"] == ""     # not collected: no purpose
    assert lcat.set_index("category").loc["Genetic data", "sold"] == ""                 # "unclear" left out

    pred_cats = pd.DataFrame([
        {"company": "Acme", "category": "Identifiers", "collected": "Y", "disclosed_business_purpose": "N", "shared": "Y", "sold": "Y",
         "purpose_deliver": "Y", "purpose_improve": "N", "purpose_monetize": "Y"},
        {"company": "Acme", "category": "Genetic data", "collected": "Y", "disclosed_business_purpose": "N", "shared": "N", "sold": "N",
         "purpose_deliver": "N", "purpose_improve": "N", "purpose_monetize": "N"},
    ])
    pred_comps = pd.DataFrame([{"company": "Acme", **{f: "N" for f in ev.FLAGS}, "honors_gpc": "Y"}])
    scores, dis = ev.evaluate(lc, lcat, pred_comps, pred_cats)
    s = scores.set_index("field")
    assert s.loc["collected", "precision"] == 0.5 and s.loc["collected", "recall"] == 1.0
    assert s.loc["disclosed_business_purpose", "recall"] == 0.0
    assert s.loc["honors_gpc", "f1"] == 1.0
    assert set(dis["field"]) == {"collected", "disclosed_business_purpose", "sold"}


def test_no_done_companies(tmp_path, monkeypatch, capsys):
    companies, cats = _labels()
    companies["done"] = ""
    path = tmp_path / "labels.xlsx"
    with pd.ExcelWriter(path) as w:
        companies.to_excel(w, sheet_name="Companies", index=False)
        cats.to_excel(w, sheet_name="Categories", index=False)
    monkeypatch.setattr(ev, "LABELS_XLSX", path)
    monkeypatch.setattr(ev, "ROOT", tmp_path)        # would fail loudly if it tried to read predictions
    ev.main()
    assert "No companies are marked done" in capsys.readouterr().out


def test_unclear_prediction_counts_as_missed_and_sold_or_shared_scored(tmp_path):
    companies, cats = _labels()
    path = tmp_path / "labels.xlsx"
    with pd.ExcelWriter(path) as w:
        companies.to_excel(w, sheet_name="Companies", index=False)
        cats.to_excel(w, sheet_name="Categories", index=False)
    lc, lcat = ev.load_labels(path)
    assert lcat.set_index("category").loc["Identifiers", "sold_or_shared"] == "Y"     # shared = Y
    pred_cats = pd.DataFrame([
        {"company": "Acme", "category": "Identifiers", "collected": "Y", "disclosed_business_purpose": "Y", "shared": "unclear",
         "sold": "unclear", "sold_or_shared": "Y", "purpose_deliver": "Y", "purpose_improve": "N", "purpose_monetize": "Y"},
        {"company": "Acme", "category": "Genetic data", "collected": "N", "disclosed_business_purpose": "N", "shared": "N",
         "sold": "N", "sold_or_shared": "N", "purpose_deliver": "N", "purpose_improve": "N", "purpose_monetize": "N"},
    ])
    pred_comps = pd.DataFrame([{"company": "Acme", **{f: "N" for f in ev.FLAGS}, "honors_gpc": "Y"}])
    scores, _ = ev.evaluate(lc, lcat, pred_comps, pred_cats)
    s = scores.set_index("field")
    assert s.loc["shared", "recall"] == 0.0 and s.loc["shared", "extracted_unclear"] == 1   # unclear = missed
    assert s.loc["sold_or_shared", "recall"] == 1.0


def test_labeler_sold_or_shared_answer_is_used(tmp_path):
    companies, cats = _labels()
    cats.loc[0, ["sold", "shared", "sold_or_shared"]] = ["unclear", "unclear", "Y"]   # combined column
    path = tmp_path / "labels.xlsx"
    with pd.ExcelWriter(path) as w:
        companies.to_excel(w, sheet_name="Companies", index=False)
        cats.to_excel(w, sheet_name="Categories", index=False)
    _, lcat = ev.load_labels(path)
    assert lcat.set_index("category").loc["Identifiers", "sold_or_shared"] == "Y"
