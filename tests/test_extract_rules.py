"""Offline tests for src/04_extract_rules.py."""

import importlib.util
import sys
from pathlib import Path

import pandas as pd

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("rules", SRC / "04_extract_rules.py")
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)

TABLE = """
| Category of Personal Information | Disclosed for a Business Purpose to | Sold or Shared to |
|---|---|---|
| Identifiers, such as name and email address | Service providers | Advertising partners |
| Biometric information | Service providers | No |
| Precise geolocation | None | None |
"""


def test_disclosure_table_read_by_column():
    cats, _ = rules.extract_company(TABLE)
    assert cats["Identifiers"]["collected"][0] == "Y"
    # A combined "Sold or Shared" column proves one of the two, not which.
    assert cats["Identifiers"]["sold_or_shared"][0] == "Y"
    assert cats["Identifiers"]["sold"][0] == "unclear" and cats["Identifiers"]["shared"][0] == "unclear"
    assert cats["Biometric information"]["disclosed_business_purpose"][0] == "Y"
    assert cats["Biometric information"]["sold"][0] == "N"
    assert cats["Precise geolocation"]["collected"][0] == "Y"
    assert cats["Precise geolocation"]["disclosed_business_purpose"][0] == "N"


def test_negated_sale_is_not_a_sale():
    cats, _ = rules.extract_company("We collect your email address. We do not sell your email address to anyone.")
    assert cats["Identifiers"]["collected"][0] == "Y" and cats["Identifiers"]["sold"][0] == "N"


def test_blanket_sale_applies_to_collected_categories_only():
    text = ("We collect your email address and browsing history. "
            "We may sell your personal information to third parties.")
    cats, _ = rules.extract_company(text)
    assert cats["Identifiers"]["sold"][0] == "Y"
    assert cats["Identifiers"]["sold"][1].startswith("[blanket]")
    assert cats["Genetic data"]["sold"][0] == "N"


def test_sharing_for_targeted_advertising():
    cats, _ = rules.extract_company("We share identifiers and cookies data with partners for targeted advertising.")
    assert cats["Identifiers"]["shared"][0] == "Y"
    assert cats["Internet / network activity"]["shared"][0] == "Y"


def test_purposes_from_purpose_map():
    cats, _ = rules.extract_company("We collect your precise location to provide our services and to show you advertising.")
    assert cats["Precise geolocation"]["purposes"] >= {"deliver", "monetize"}


def test_flags_and_negation():
    _, flags = rules.extract_company("We honor Global Privacy Control signals. We use session replay tools that record mouse movements.")
    assert flags["honors_gpc"][0] == "Y" and flags["session_replay"][0] == "Y"
    _, flags = rules.extract_company("We do not use session replay.")
    assert flags["session_replay"][0] == "N"


def test_merger_boilerplate_is_not_a_sale():
    text = ("We collect your email address. We may sell, transfer or otherwise share some or all of our assets, "
            "including your personal information, in connection with a merger, acquisition or sale of assets.")
    cats, _ = rules.extract_company(text)
    assert cats["Identifiers"]["sold"][0] == "N"


def test_list_item_not_sold():
    cats, _ = rules.extract_company("- Unique Identifiers Not Sold\n- Commercial Information Not Sold")
    assert cats["Identifiers"]["sold"][0] == "N" and cats["Commercial information"]["sold"][0] == "N"


def test_header_note_about_sales_does_not_make_a_sale_column():
    table = ("| Category | When and to Whom We Disclose the Data \\\\*If the disclosure is considered a “sale” it appears in bold |\n"
             "|---|---|\n| Identifiers | Service providers |")
    cats, _ = rules.extract_company(table)
    assert cats["Identifiers"]["disclosed_business_purpose"][0] == "Y" and cats["Identifiers"]["sold"][0] == "N"


def test_sold_implies_collected():
    cats, _ = rules.extract_company("We sell your browsing history to data partners.")
    assert cats["Internet / network activity"]["sold"][0] == "Y"
    assert cats["Internet / network activity"]["collected"][0] == "Y"


def test_rights_questions_and_pointers_are_not_sales():
    text = ("We collect your email address. "
            "You have the right to opt out of the sale of your personal information. "
            "Do we sell your personal data for monetary compensation? "
            "To understand how personal information is sold and shared, please view Appendix A. "
            "From sale through ownership, we use personal data to service your vehicle.")
    cats, _ = rules.extract_company(text)
    assert cats["Identifiers"]["sold"][0] == "N"


def test_affirmative_sale_still_counts():
    cats, _ = rules.extract_company("We collect your email address. Personal information is sold to data partners.")
    assert cats["Identifiers"]["sold"][0] == "Y"


def test_headings_and_assets_sold_are_not_sales():
    text = ("We collect your email address.\n**Sale of Personal Information**\n"
            "If a brand or some or all of its business assets are sold to another company, your personal data will transfer.")
    cats, _ = rules.extract_company(text)
    assert cats["Identifiers"]["sold"][0] == "N"


def test_separate_sold_and_shared_columns_stay_specific():
    table = ("| Category | Sold to | Shared for targeted advertising with |\n|---|---|---|\n"
             "| Identifiers | Data brokers | None |\n| Geolocation | No | Ad networks |")
    cats, _ = rules.extract_company(table)
    assert cats["Identifiers"]["sold"][0] == "Y" and cats["Identifiers"]["shared"][0] == "N"
    assert cats["Geolocation"]["shared"][0] == "Y" and cats["Geolocation"]["sold"][0] == "N"
    assert cats["Identifiers"]["sold_or_shared"][0] == "Y" and cats["Geolocation"]["sold_or_shared"][0] == "Y"


def test_combined_column_resolved_by_explicit_sentence():
    text = ("| Category | Sold or Shared |\n|---|---|\n| Identifiers | Advertising partners |\n"
            "We sell identifiers such as your email address to data brokers.")
    cats, _ = rules.extract_company(text)
    assert cats["Identifiers"]["sold"][0] == "Y" and cats["Identifiers"]["shared"][0] == "unclear"


def test_right_to_know_lists_and_conditionals_are_not_sales():
    text = ("We collect your email address and browsing history.\n"
            "- the business or commercial purposes for which we collected or sold the personal information;\n"
            "If we have sold or shared your Personal Information, we will explain the categories of recipients.\n"
            "- The categories of your Personal Information that we have sold or shared\n"
            "- the categories of third parties to whom we sold or shared the personal information\n")
    cats, _ = rules.extract_company(text)
    assert cats["Identifiers"]["sold"][0] == "N" and cats["Identifiers"]["shared"][0] == "N"


def test_may_be_considered_a_sale_still_counts():
    cats, _ = rules.extract_company("We collect your email address. "
                                    "As such, some data shared with dealers may be considered a Sale of Personal Data under some state laws.")
    assert cats["Identifiers"]["sold"][0] == "Y"


def test_company_texts_counts_a_duplicate_state_notice_once(tmp_path, monkeypatch):
    monkeypatch.setattr(rules, "ROOT", tmp_path)
    (tmp_path / "p.md").write_text("Privacy policy. We collect your email address.\n\n## California\nWe collect identifiers. "
                                   "California residents have rights described in this section of our policy today.")
    (tmp_path / "s.md").write_text("**California**\n\nWe   collect identifiers. California residents have rights described in "
                                   "this section of our policy today.")
    (tmp_path / "t.md").write_text("A separate notice with different text.")
    m = pd.DataFrame([
        {"company": "A", "doc_type": "policy", "quality": "ok", "text_path": "p.md"},
        {"company": "A", "doc_type": "state_notice", "quality": "ok", "text_path": "s.md"},
        {"company": "B", "doc_type": "policy", "quality": "ok", "text_path": "p.md"},
        {"company": "B", "doc_type": "state_notice", "quality": "ok", "text_path": "t.md"}])
    texts = rules.company_texts(m)
    assert texts["A"].count("We collect identifiers") == 1
    assert "different text" in texts["B"]
