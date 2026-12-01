"""Offline tests for src/04_extract_nlp.py: real spaCy, fake embedding and inference models."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("nlpx", SRC / "04_extract_nlp.py")
nlpx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nlpx)

spacy = pytest.importorskip("spacy")
try:
    NLP = spacy.load("en_core_web_sm", disable=["ner"])
except OSError:
    pytest.skip("en_core_web_sm not installed", allow_module_level=True)

KEYS = {"sold": r"\bsell|\bsold\b", "shared": r"advertis", "disclosed_business_purpose": r"service provider"}


def fake_embed(texts):
    import re
    v = np.array([[1.0 if re.search(p, t, re.I) else 0.0 for p in KEYS.values()] + [0.1] for t in texts])
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def fake_nli(premises, claim):
    import re
    key = {"sells": "sold", "targeted": "shared", "service providers": "disclosed_business_purpose"}
    pat = next((KEYS[v] for k, v in key.items() if k in claim), r"global privacy control|keystroke|mouse")
    return [0.95 if re.search(pat, p, re.I) else 0.05 for p in premises]


MODELS = nlpx.Models(nlp=NLP, embed=fake_embed, nli=fake_nli)


def run(text):
    return nlpx.extract_company(text, MODELS)


def test_collected_needs_a_collection_verb_by_the_company():
    cats, _ = run("We collect your email address and precise location when you register. "
                  "You may provide your date of birth to other users.")
    assert cats["Identifiers"]["collected"][0] == "Y"
    assert cats["Precise geolocation"]["collected"][0] == "Y"
    assert cats["Protected classifications"]["collected"][0] == "N"     # "you provide", not "we collect"


def test_negated_collection():
    cats, _ = run("We do not collect biometric information from our customers.")
    assert cats["Biometric information"]["collected"][0] == "N"


def test_sale_negation_and_rights_talk():
    cats, _ = run("We collect your email address from you. We do not sell your email address to anyone. "
                  "You have the right to opt out of the sale of your personal information.")
    assert cats["Identifiers"]["sold"][0] == "N"


def test_affirmative_sale_named_category():
    cats, _ = run("We collect your email address. We sell email addresses to data brokers for marketing.")
    assert cats["Identifiers"]["sold"][0] == "Y"


def test_blanket_sharing_applies_to_collected_only():
    cats, _ = run("We collect your email address and browsing history. "
                  "We share your personal information with advertising partners for targeted advertising.")
    assert cats["Identifiers"]["shared"][0] == "Y" and cats["Identifiers"]["shared"][1].startswith("[blanket]")
    assert cats["Genetic data"]["shared"][0] == "N"


def test_third_party_subject_is_not_the_company():
    cats, _ = run("We collect your email address. Advertisers may share data they collect for targeted advertising.")
    assert cats["Identifiers"]["shared"][0] == "N"


def test_tables_and_purposes_and_flags():
    text = ("| Category | Sold or Shared |\n|---|---|\n| Identifiers | Advertising partners |\n"
            "We collect your precise location to provide our services and to show you advertising. "
            "We honor Global Privacy Control signals from your browser.")
    cats, flags = run(text)
    assert cats["Identifiers"]["sold_or_shared"][0] == "Y" and cats["Identifiers"]["sold"][0] == "unclear"
    assert cats["Precise geolocation"]["purposes"] >= {"deliver", "monetize"}
    assert flags["honors_gpc"][0] == "Y" and flags["session_replay"][0] == "N"


def test_purpose_phrases():
    doc = NLP("We use your location to provide our services and for advertising purposes.")
    phrases = nlpx.purpose_phrases(doc)
    assert any(p.startswith("to provide") for p in phrases) and any(p.startswith("for advertising") for p in phrases)


def test_coordinated_purposes_are_split():
    doc = NLP("We use your location to provide our services and for advertising purposes.")
    phrases = nlpx.purpose_phrases(doc)
    assert "to provide our services" in phrases and "for advertising purposes" in phrases


def test_blanket_purposes_from_use_section_and_sentence():
    text = ("We collect your email address and browsing history.\n"
            "## How We Use Your Information\n"
            "- To process your orders and payments.\n"
            "- To send you marketing and advertising.\n"
            "## Your Rights\n"
            "- To research new products.\n")       # not under a 'how we use' heading
    found, evidence = nlpx.blanket_purposes(text, NLP)
    assert found == {"deliver", "monetize"} and "process your orders" in evidence
    cats, _ = run(text)
    assert cats["Identifiers"]["purposes"] >= {"deliver", "monetize"}
    found, _ = nlpx.blanket_purposes("We use your personal information to analyze trends and improve our services.", NLP)
    assert "improve" in found


def test_combined_column_is_unclear_until_a_sentence_says():
    text = ("| Category | Sold or Shared |\n|---|---|\n| Identifiers | Advertising partners |\n"
            "| Geolocation | Advertising partners |\n"
            "We sell email addresses to data brokers for marketing.")
    cats, _ = run(text)
    assert cats["Identifiers"]["sold"][0] == "Y"                        # the sentence resolves it
    assert cats["Geolocation"]["sold"][0] == "unclear" and cats["Geolocation"]["shared"][0] == "unclear"
    assert cats["Geolocation"]["sold_or_shared"][0] == "Y"
