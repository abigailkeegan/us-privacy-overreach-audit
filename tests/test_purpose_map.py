"""Tests for the purpose map: realistic phrases from privacy policies and their expected buckets."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from purpose_map import classify, load_map  # noqa: E402


def test_map_loads_and_patterns_compile():
    assert len(load_map()) > 30


@pytest.mark.parametrize("phrase, expected", [
    # Deliver
    ("To provide our products and services to you", {"deliver"}),
    ("To process your orders, payments, and returns", {"deliver"}),
    ("To create and manage your account", {"deliver"}),
    ("To respond to your inquiries and provide customer support", {"deliver"}),
    ("To detect, prevent, and investigate fraud and other illegal activity", {"deliver"}),
    ("To comply with applicable laws and legal process", {"deliver"}),
    ("To send you transactional messages about your order", {"deliver"}),
    ("To provide warranty service and send product recall notices", {"deliver"}),
    ("To debug and identify and repair errors", {"deliver"}),
    # Improve
    ("To improve our website and products", {"improve"}),
    ("To analyze how you use our services", {"improve"}),
    ("To personalize your experience on our app", {"improve"}),
    ("To develop new products and features", {"improve"}),
    ("To train our machine learning models", {"improve"}),
    # Monetize
    ("For interest-based advertising", {"monetize"}),
    ("To send you promotional emails and special offers", {"monetize"}),
    ("We may sell personal information to third parties", {"monetize"}),
    ("We share information with advertising partners", {"monetize"}),
    ("To create custom audiences on social media platforms", {"monetize"}),
    ("To measure the effectiveness of our advertising campaigns", {"monetize"}),
    ("To build a profile reflecting your preferences", {"monetize"}),
    ("For our commercial purposes", {"monetize"}),
    ("For marketing purposes", {"monetize"}),
    # Review
    ("In connection with a merger or acquisition", {"review"}),
    ("For any other purpose with your consent", {"review"}),
    ("To communicate with you", {"review"}),
    # Unmapped goes to manual review
    ("For the purposes set forth herein", {"unmapped"}),
])
def test_single_bucket(phrase, expected):
    assert classify(phrase) == expected


@pytest.mark.parametrize("phrase, must_include", [
    ("To provide our services and send you marketing communications", {"deliver", "monetize"}),
    ("To personalize the ads you see", {"monetize"}),
    ("To administer our loyalty program and send you personalized offers", {"deliver", "monetize"}),
    ("We share information with our affiliates for marketing", {"review", "monetize"}),
])
def test_compound_phrases(phrase, must_include):
    assert must_include <= classify(phrase)


@pytest.mark.parametrize("phrase, expected", [
    # Regressions from probing the first draft
    ("To provide you with relevant advertising on our services", {"monetize"}),
    ("To keep you informed about new products and events", {"monetize"}),
    ("To operate our business", {"review"}),
    ("To provide location-based services", {"deliver"}),
])
def test_probe_regressions(phrase, expected):
    assert classify(phrase) == expected


def test_verb_forms_providing_and_operating():
    # Regression: "provide\w*" didn't match "providing"; "operate\w*" didn't match "operating".
    from purpose_map import classify, load_map
    load_map.cache_clear()
    assert classify("providing our services") == {"deliver"}
    assert classify("operating our website") == {"deliver"}
    assert "deliver" not in classify("providing you with relevant advertising on our services")


def test_apply_proposals(tmp_path):
    import pandas as pd
    from apply_purpose_proposals import apply
    m = tmp_path / "map.csv"
    pd.DataFrame([{"pattern": r"\bship", "bucket": "deliver", "example": "x", "basis": "b", "note": ""}]).to_csv(m, index=False)
    p = tmp_path / "prop.csv"
    pd.DataFrame([
        {"pattern": r"\bR&D\b", "bucket": "improve", "example": "R&D", "basis": "b", "note": "", "phrases_matched": 3, "accept": "Y"},
        {"pattern": r"\bfoo\b", "bucket": "monetize", "example": "foo", "basis": "b", "note": "", "phrases_matched": 1, "accept": "n"},
        {"pattern": r"\bbar\b", "bucket": "review", "example": "bar", "basis": "b", "note": "", "phrases_matched": 1, "accept": ""},
    ]).to_csv(p, index=False)
    assert apply(m, p) == (1, 1)
    assert list(pd.read_csv(m)["pattern"]) == [r"\bship", r"\bR&D\b"]
    assert list(pd.read_csv(p)["pattern"]) == [r"\bbar\b"]
