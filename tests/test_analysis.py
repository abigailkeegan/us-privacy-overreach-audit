"""Tests for src/05_analysis.py on synthetic data (no real policies)."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("analysis", SRC / "05_analysis.py")
an = importlib.util.module_from_spec(spec)
spec.loader.exec_module(an)


def synthetic(tier_effect: float = 0.0, n: int = 60, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for k, tier in enumerate(an.TIERS):
        words = rng.integers(2000, 20000, n)
        base = 10 * np.log(words) - 60 + (tier_effect if tier == "Tier 3" else 0)
        for w, b in zip(words, base):
            y = max(0, int(round(b + rng.normal(0, 3))))
            rows.append({"company": f"{tier}-{w}", "utility_tier": tier, "words": int(w), "has_state_notice": bool(w % 2),
                         "partly_exempt": int(w % 7 == 0), "sub_sector": "x",
                         **{m: y for m in an.MEASURES}, "cat_Identifiers": True, "cat_Genetic data": tier == "Tier 3"})
    d = pd.DataFrame(rows)
    d["log_words"] = np.log(d["words"])
    d["has_state_notice"] = d["has_state_notice"].astype(int)
    d["tier"] = pd.Categorical(d["utility_tier"], categories=an.TIERS)
    return d


def test_tier_models_find_a_real_difference_and_not_a_fake_one():
    none = an.tier_models(synthetic(0))
    assert none[none["measure"] == "items"]["joint_tier_p"].iloc[0] > 0.01
    big = an.tier_models(synthetic(8))
    t3 = big[(big["measure"] == "items") & (big["tier"] == "Tier 3")].iloc[0]
    assert 6 < t3["difference_vs_1a"] < 10 and t3["p"] < 0.001


def test_sensitivity_run_without_partly_exempt_companies():
    d = synthetic(0)
    out = an.tier_models(d[d["partly_exempt"] == 0], sample="excluding partly exempt")
    assert set(out["sample"]) == {"excluding partly exempt"} and len(out) == 3 * len(an.MEASURES)


def test_category_by_tier_flags_only_real_differences():
    cats = an.category_by_tier(synthetic(0)).set_index("category")
    assert cats.loc["Genetic data", "p_adjusted"] < 0.05
    assert cats.loc["Identifiers", "p_adjusted"] == 1.0


def test_median_ci_brackets_the_median():
    med, lo, hi = an.median_ci(pd.Series(range(101)))
    assert med == 50 and lo < 50 < hi


def test_legal_list_sensitivity_adds_only_left_out_items():
    d = synthetic(0, n=5)
    first, second = d["company"].iloc[0], d["company"].iloc[1]
    hits = pd.DataFrame({"company": [first, first, first, second],
                         "category": ["Protected classifications", "Genetic data", "Identifiers", "Genetic data"],
                         "kind": ["legal_list", "legal_list", "statement", "legal_list"]})
    out = an.with_legal_lists(d, hits).set_index("company")
    base = d.set_index("company")
    assert out.loc[first, "items"] == base.loc[first, "items"] + 2
    assert out.loc[first, "sensitive_items"] == base.loc[first, "sensitive_items"] + 1
    assert out.loc[second, "items"] == base.loc[second, "items"] + 1
    rest = base.index.difference([first, second])
    assert (out.loc[rest, "items"] == base.loc[rest, "items"]).all()
    models = an.tier_models(an.with_legal_lists(d, hits), sample="counting legal-list items", measures=an.LEGAL_MEASURES)
    assert set(models["measure"]) == set(an.LEGAL_MEASURES)


def test_app_loyalty_flags_wait_for_every_company(tmp_path):
    d = pd.DataFrame({"company": ["A", "B"], "items": [1, 2]})
    path = tmp_path / "app_loyalty.csv"
    assert an.with_app_loyalty(d, path) is None
    pd.DataFrame({"company": ["A"], "has_app": [True], "has_loyalty": [False]}).to_csv(path, index=False)
    assert an.with_app_loyalty(d, path) is None
    pd.DataFrame({"company": ["A", "B"], "has_app": [True, False], "has_loyalty": [False, True]}).to_csv(path, index=False)
    out = an.with_app_loyalty(d, path)
    assert out["has_app"].tolist() == [1, 0] and out["has_loyalty"].tolist() == [0, 1]
