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


def test_draw_sample_shows_matched_words():
    hits = pd.DataFrame([{"company": "A", "item": "email address", "category": "Identifiers", "context": "sentence",
                          "evidence": "We collect your E-mail address when you sign up."}])
    s = cm.draw_sample(hits, 5)
    assert len(s) == 1 and s.loc[0, "matched"] == "E-mail address" and s.loc[0, "correct"] == ""


def test_draw_sample_links_the_document_the_evidence_came_from(tmp_path, monkeypatch):
    monkeypatch.setattr(cm, "ROOT", tmp_path)
    (tmp_path / "p.md").write_text("Intro. We collect your **e-mail address** when you sign up for an account with us today.")
    (tmp_path / "s.md").write_text("California residents: we collect your precise geolocation from your device when you allow it.")
    manifest = pd.DataFrame([
        {"company": "A", "doc_type": "policy", "quality": "ok", "text_path": "p.md", "url": "https://a.com/p", "final_url": ""},
        {"company": "A", "doc_type": "state_notice", "quality": "ok", "text_path": "s.md", "url": "https://a.com/s",
         "final_url": "https://web.archive.org/web/2026/https://a.com/s"}])
    hits = pd.DataFrame([
        {"company": "A", "item": "email address", "category": "Identifiers", "context": "sentence",
         "evidence": "We collect your e-mail address when you sign up for an account with us today."},
        {"company": "A", "item": "precise geolocation", "category": "Sensitive", "context": "sentence",
         "evidence": "California residents: we collect your precise geolocation from your device when you allow it."}])
    s = cm.draw_sample(hits, 2, manifest=manifest).set_index("item")
    assert s.loc["email address", "doc"] == "policy" and s.loc["email address", "url"] == "https://a.com/p"
    assert s.loc["precise geolocation", "doc"] == "state_notice"
    assert s.loc["precise geolocation", "url"].startswith("https://web.archive.org/")


def test_chat_transcripts_are_not_school_records():
    _, hits = measure("We collect information when you chat with us. The contents of the chat may be captured and kept as a transcript.")
    assert "school records" not in {h["item"] for h in hits}
    _, hits = measure("## Information We Collect\n- Education information, such as grades and transcripts.")
    assert "school records" in {h["item"] for h in hits}


def test_connected_device_item_needs_device_data_not_a_mention():
    _, hits = measure("## Information We Collect\n- Usage data. We log your activity on our websites, apps, and connected products.")
    assert "connected device data" not in {h["item"] for h in hits}
    _, hits = measure("## Information We Collect\n- Data from our connected products, such as on/off state and temperature.")
    assert "connected device data" in {h["item"] for h in hits}


def test_job_applicant_and_employee_data_is_left_out():
    text = ("## Information We Collect\n"
            "- Employment information. We collect education and work history from job applicants and potential franchisees.\n"
            "- Contact information, such as your email address.\n"
            "## Job Applicants\n"
            "We collect your resume and your phone number when you apply.\n")
    found = {h["item"] for h in measure(text)[1]}
    assert "email address" in found
    assert not found & {"work history", "phone number"}
    _, hits = measure("If you apply for a job with us, we collect your work history.")
    assert hits == []


def test_purpose_lists_are_not_collection_lists():
    text = ("We may use the Personal Information we collect about you for the purposes listed below:\n"
            "- To communicate with you and request feedback from you.\n"
            "- To send you offers based on your location.\n")
    assert measure(text)[1] == []
    text = ("## Information we collect and how we use it\n- Your email address and survey responses.\n"
            "## What we collect\n- To register, you give us your phone number.\n")
    found = {h["item"] for h in measure(text)[1]}
    assert {"email address", "survey responses", "phone number"} <= found


def test_customer_lines_that_mention_applying_are_kept():
    keep = ["- Information you provide when you apply for credit, such as your name and email address.",
            "- If you apply for a job on our platform, we collect your resume and work history.",
            "| Professional information | From you (for instance if you apply for a position at or provide services to "
            "our company, or if you say who your employer is in your profile) |",
            "- Your name, email address, and any job applications you submit to employers."]
    for line in keep:
        assert not cm.about_non_customers(line), line
    drop = ["| Job Applicants | If you apply for a job we collect your social security number. |",
            "From job applicants, we may also collect race and marital status.",
            "This data is collected directly from you when you apply for a job with us; from references."]
    for line in drop:
        assert cm.about_non_customers(line), line


def test_mixed_rows_stray_headings_and_process_headings_are_kept():
    row = ("| Signature, bank account number | From you (for instance if you create an account or apply for a position "
           "at our company) |")
    assert not cm.about_non_customers(row)
    assert cm.about_non_customers("| Job Applicants | Resume, work history |")
    assert not cm.about_non_customers("Affiliates / franchisees - No", heading=True)
    assert cm.about_non_customers("## Information from job applicants", heading=True)
    found = {h["item"] for h in measure("How do we process your personal data and why?\n• Purchase history\n")[1]}
    assert "purchase history" in found


# --- round-2 spot-check errors -----------------------------------------------------------------

def test_more_applicant_phrasings_are_left_out():
    assert cm.about_non_customers("Our job applicant tools also collect your educational background and resume from you.")
    assert cm.about_non_customers("If you are a Corporate Team Member or job applicant, we may collect your signature.")
    assert not cm.about_non_customers("If you are a member of our rewards program, we collect your purchase history.")


def test_bold_collected_header_and_no_rows():
    table = ("| **Category** | **Examples** | **Collected?** |\n"
             "| Sensory data. | Audio, electronic, visual, thermal, olfactory, or similar information. | NO |\n"
             "| Identifiers. | Name, email address. | YES |\n")
    found = {h["item"] for h in measure(table)[1]}
    assert "thermal or olfactory data" not in found and "email address" in found


def test_click_here_server_logs_and_device_information():
    found = {h["item"] for h in measure("## Information We Collect\n- Please click here to change your settings.\n"
                                        "- Log files with your IP address and timestamps.\n- Device information.\n")[1]}
    assert not found & {"clickstream", "crash and diagnostic data"}
    assert "device information" in found
    found = {h["item"] for h in measure("## Information We Collect\n- Pages viewed and links clicked.\n- Crash reports.\n")[1]}
    assert {"clickstream", "crash and diagnostic data"} <= found


def test_wish_to_receive_is_not_collection_and_choices_sections_are_skipped():
    assert measure("If you no longer wish to receive notifications, you can adjust your preferences in settings.")[1] == []
    assert measure("**Your Choices**\nWe respect your communication preferences and email settings.")[1] == []


def test_evidence_shows_the_matched_words_on_long_lines():
    line = "## Data We Collect " + "You provide data to create an account with us. " * 20 + \
           "If you sync your calendars with our Services, we will collect your calendar information about meetings."
    hit = next(h for h in measure(line)[1] if h["item"] == "calendar data")
    assert "calendar" in hit["evidence"] and len(hit["evidence"]) <= 402


def test_click_lists_and_collect_with_receive_clause_still_count():
    found = {h["item"] for h in measure("We record interactions such as pages visited, clicks, scrolling and mouse movements.")[1]}
    assert "clickstream" in found
    found = {h["item"] for h in measure("The Container Store collects your mobile phone number when you choose to receive text messages from us.")[1]}
    assert "phone number" in found


def test_applicant_sentence_inside_a_paragraph_is_left_out():
    para = ("We collect your name and email address when you create an account. Our job applicant tools also collect "
            "your educational background and employment history.")
    found = {h["item"] for h in measure(para)[1]}
    assert "email address" in found and "education level" not in found


# --- round-3 spot-check error ------------------------------------------------------------------

def test_review_as_a_verb_is_not_user_content():
    for text in ["Before signing up, we collect your location. Please review the Zendrive Privacy Policy we collect under.",
                 "We collect your email address so we can respond to your questions or comments.",
                 "We collect information; you should review the privacy policies of those third parties we collect from."]:
        assert "user content" not in {h["item"] for h in measure(text)[1]}, text
    for text in ["We collect the information you provide when you review or comment on one of our products.",
                 "We collect product reviews and photos you upload.",
                 "We collect information when you post a review or submit a rebate form or review."]:
        assert "user content" in {h["item"] for h in measure(text)[1]}, text
