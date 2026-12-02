"""Tests for src/05_collection_metrics.py on synthetic policy text (real spaCy, no network)."""

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("cm", SRC / "05_collection_metrics.py")
cm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)

spacy = pytest.importorskip("spacy")
try:
    NLP = spacy.load("en_core_web_sm", disable=["ner"])
except OSError:
    pytest.skip("en_core_web_sm not installed", allow_module_level=True)
ITEMS = cm.load_items()

POLICY = """
# Privacy Policy
## Information We Collect
- Your name, email address and phone number.
- Heart rate and calories burned from your equipment.
## How We Use Information
We use your email address to send you marketing.
We collect your precise location using GPS when you use the app.
We do not collect your Social Security number.
You may ask us which categories of biometric information we collected about you.
Advertisers may collect your browsing history on their own sites.
| Category | Collected? | Sold or Shared |
|---|---|---|
| Identifiers | Yes | Ad partners |
| Biometric information | No | No |
"""


def measure(text=POLICY):
    return cm.measure(text, ITEMS, NLP)


def test_items_counted_only_in_collection_contexts():
    row, hits = measure()
    found = {h["item"] for h in hits}
    assert {"name", "email address", "phone number", "heart rate", "precise location", "GPS"} <= found
    assert "Social Security number" not in found          # negated
    assert "biometric information" not in found           # rights description + table says No
    assert "browsing history" not in found                 # a third party collects it, not the company
    assert row["items"] == len(found)


def test_breadth_and_sensitive_counts():
    row, _ = measure()
    assert row["cat_Identifiers"] and row["cat_Health information"] and row["cat_Precise geolocation"]
    assert not row["cat_Biometric information"] and not row["cat_Government IDs"]
    assert row["sensitive_breadth"] >= 2 and row["breadth"] >= row["sensitive_breadth"]


def test_contexts_recorded():
    _, hits = measure()
    ctx = {h["item"]: h["context"] for h in hits}
    assert ctx["email address"] == "section" and ctx["GPS"] == "sentence"


def test_lexicon_is_valid():
    df = pd.read_csv(cm.ITEMS_CSV)
    assert df["item"].is_unique and len(df) >= 100
    assert set(df["category"]) <= set(cm.CATEGORIES) | {"Other"}


def test_wilson_interval_and_scoring():
    lo, hi = cm.wilson(45, 50)
    assert 0.78 < lo < 0.80 and 0.95 < hi < 0.97
    sample = pd.DataFrame({"context": ["table", "sentence", "sentence"], "correct": ["Y", "n", ""]})
    r = cm.score_sample(sample)
    assert r["marked"] == 2 and r["correct"] == 1


def test_you_provide_inline_headings_and_pdf_layout():
    duolingo_style = ("2. ### Information We Collect When you use the Service, we may collect the following. "
                      "To register an account, you may provide your name, email address and age.")
    _, hits = measure(duolingo_style)
    assert {"name", "email address", "age or date of birth"} <= {h["item"] for h in hits}
    pdf_style = ("What type of personal data we process\n"
                 "• Contact details (name, email address, delivery\n"
                 "address) and payment card number\n")
    _, hits = measure(pdf_style)
    assert {"email address", "payment card number"} <= {h["item"] for h in hits}
    _, hits = measure("You may share your browsing history with advertising partners.")
    assert hits == []                                          # sharing with others isn't giving it to the company


def test_ccpa_category_names_do_not_trigger_items():
    table = ("| Category | Collected? |\n|---|---|\n"
             "| Internet or other electronic network activity information, such as device characteristics | Yes |\n"
             "## Interest-Based Advertising\nWe show ads.")
    _, hits = measure(table)
    found = {h["item"] for h in hits}
    assert not found & {"fitness and activity data", "psychographics and characteristics", "interests"}
