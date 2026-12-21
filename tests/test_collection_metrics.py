"""Tests for src/04_collection_metrics.py on synthetic policy text (real spaCy, no network)."""

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("cm", SRC / "04_collection_metrics.py")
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
    """(row, counted hits); hits left out as legal definition lists are dropped here."""
    row, hits = cm.measure(text, ITEMS, NLP)
    return row, [{k: v for k, v in h.items() if k != "counted"} for h in hits if h["counted"]]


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
    # a Wayback copy is replaced by the live page, and kept as archived_url
    assert s.loc["precise geolocation", "url"] == "https://a.com/s"
    assert s.loc["precise geolocation", "archived_url"] == "https://web.archive.org/web/2026/https://a.com/s"
    assert s.loc["email address", "archived_url"] == ""
    assert cm.live_and_archived("http://web.archive.org/web/20261111201953/https://x.com/p") == \
        ("https://x.com/p", "http://web.archive.org/web/20261111201953/https://x.com/p")



def test_draw_sample_places_a_short_bullet_by_its_whole_line(tmp_path, monkeypatch):
    monkeypatch.setattr(cm, "ROOT", tmp_path)
    (tmp_path / "p.md").write_text("We collect your name, driver’s license number, and passport number to verify you.")
    (tmp_path / "s.md").write_text("Government-issued identification numbers, including:\n● Driver’s license number*\n")
    manifest = pd.DataFrame([
        {"company": "A", "doc_type": "policy", "quality": "ok", "text_path": "p.md", "url": "https://a.com/p", "final_url": ""},
        {"company": "A", "doc_type": "state_notice", "quality": "ok", "text_path": "s.md", "url": "https://a.com/s.pdf", "final_url": ""}])
    hits = pd.DataFrame([{"company": "A", "item": "driver's license", "category": "Government IDs", "context": "section",
                          "evidence": "● Driver's license number*"}])
    s = cm.draw_sample(hits, 1, manifest=manifest)
    assert s.loc[0, "doc"] == "state_notice" and s.loc[0, "url"] == "https://a.com/s.pdf"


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


# --- sensitive data: refusals and legal definition lists -----------------------------------------

def test_refusals_are_not_collection():
    for text in ["Dine does not intend to collect any Special Category Data, such as your racial or ethnic origin or sexual orientation.",
                 "We ask that you not send us any sensitive personal data (e.g., social security numbers, health information).",
                 "Please do not send us sensitive information such as your religion or genetic data."]:
        assert measure(text)[1] == [], text


def test_pasted_legal_lists_count_the_category_not_the_examples():
    verbatim = ("| Protected classification characteristics under California or federal law | Age (40 years or older), race, "
                "color, ancestry, national origin, citizenship, religion or creed, marital status, medical condition, physical "
                "or mental disability, sex (including gender), sexual orientation, veteran or military status, genetic information | Yes |")
    r, hits = measure("| Category | Examples | Collected? |\n|---|---|---|\n" + verbatim)
    found = {h["item"] for h in hits}
    assert not found & {"race or ethnicity", "sexual orientation", "genetic data", "marital status"}
    assert r["cat_Protected classifications"] and not r["cat_Genetic data"]
    left = {h["item"] for h in cm.measure("| Category | Examples | Collected? |\n|---|---|---|\n" + verbatim, ITEMS, NLP)[1]
            if not h["counted"]}
    assert "genetic data" in left
    definition = ("Sensitive personal information means information that reveals your social security number, precise "
                  "geolocation, racial or ethnic origin, religious beliefs, union membership, genetic data, health, sex life or "
                  "sexual orientation.")
    assert measure(definition)[1] == []


def test_edited_lists_are_the_companys_own():
    edited = ("In particular, Allegiant collects, and has collected, the following categories of personal information:\n"
              "| Category | Examples |\n|---|---|\n"
              "| C. Protected classification characteristics under state or federal law | Age, race, color, national origin, "
              "citizenship, marital status, gender, disability, veteran or military status |")
    found = {h["item"] for h in measure(edited)[1]}
    assert {"marital status", "veteran or military status"} <= found
    gdpr_in_other_cell = ("| Profile information you choose to share, such as your religion, ethnic background and height | "
                          "Your consent for special category data (racial or ethnic origin, political opinions, religious or "
                          "philosophical beliefs, trade union membership, genetic data, biometric data, health data or sex life or "
                          "sexual orientation) |")
    found = {h["item"] for h in measure("## Information We Collect\n" + gdpr_in_other_cell)[1]}
    assert {"religion", "weight and height"} <= found and not found & {"sex life", "genetic data"}


def test_hits_are_tagged_statement_or_example():
    text = ("## Information We Collect\n- We collect your email address when you register.\n"
            "- **Identifiers**, such as your name and postal address.\n")
    row, hits = cm.measure(text, ITEMS, NLP)
    kinds = {h["item"]: h["kind"] for h in hits}
    assert kinds["email address"] == "statement" and kinds["postal address"] == "example"
    assert row["items_strict"] < row["items"]


def test_own_sensitive_lists_still_count():
    text = ("We collect the following categories of Sensitive Personal Information (as defined under California law): "
            "account log-in, credit card number, video and audio data, government identification, precise geolocation, "
            "and health information.")
    found = {h["item"] for h in measure(text)[1]}
    assert "precise location" in found and "health information" in found


def test_sample_pools():
    hits = pd.DataFrame([{"company": "A", "item": "genetic data", "category": "Genetic data", "context": "table", "evidence": "x", "counted": True},
                         {"company": "A", "item": "email address", "category": "Identifiers", "context": "table", "evidence": "x", "counted": True},
                         {"company": "B", "item": "religion", "category": "Race, religion, union, citizenship", "context": "definition_list",
                          "evidence": "x", "counted": False}])
    assert list(cm.sample_pool(hits)["item"]) == ["genetic data", "email address"]
    assert list(cm.sample_pool(hits, "sensitive")["item"]) == ["genetic data"]
    assert list(cm.sample_pool(hits, "left_out")["item"]) == ["religion"]
    with pytest.raises(SystemExit):
        cm.sample_pool(hits, "missed_fixes")             # drawn once; can be scored, not redrawn
    with pytest.raises(SystemExit):
        cm.sample_pool(hits, "sample_fixes")


def test_score_sample_splits_added_and_removed_hits():
    sample = pd.DataFrame({"context": ["section"] * 4, "change": ["added", "added", "removed", "removed"],
                           "correct": ["Y", "N", "N", "Y"]})
    assert cm.score_sample(sample)["by_change"] == {"added": "1/2", "removed": "1/2"}


def test_shared_policies_are_found_after_redirects():
    manifest = pd.DataFrame([
        {"company": "Verizon", "doc_type": "policy", "quality": "ok", "final_url": "https://www.verizon.com/about/privacy/full-privacy-policy#acc-item-57"},
        {"company": "Frontier", "doc_type": "policy", "quality": "ok", "final_url": "https://verizon.com/about/privacy/full-privacy-policy/"},
        {"company": "Other", "doc_type": "policy", "quality": "ok", "final_url": "https://other.com/privacy"}])
    assert cm.shared_policies(manifest) == {"verizon.com/about/privacy/full-privacy-policy": ["Frontier", "Verizon"]}


# --- sensitive and left-out spot-check errors ------------------------------------------------------

def test_password_warnings_and_request_instructions_are_not_collection():
    assert measure("You are responsible for maintaining the confidentiality of your password, and for any access by "
                   "someone else that has obtained your password.")[1] == []
    assert measure("To exercise these rights, call our toll-free number. You will be required to verify your request via "
                   "your account credentials.")[1] == []


def test_messages_to_the_company_are_not_sensitive_message_contents():
    found = {h["item"] for h in measure("If you contact us, we may collect your name and the content of your communication.")[1]}
    assert "message contents" not in found and "messages to the company" in found
    assert measure("Reply STOP to our text messages to stop receiving SMS.")[1] == []
    found = {h["item"] for h in measure("## Information We Collect\n- Your direct message contents and metadata.")[1]}
    assert "message contents" in found


def test_workout_commands_are_not_fitness_data_and_however_clauses_count():
    found = {h["item"] for h in measure("We may use your voice to follow workout commands; we collect voice data if you opt in.")[1]}
    assert "fitness and activity data" not in found
    text = ("## Information We Collect\n- Fitness Data. We do not collect health or medical information, however, some "
            "regulations may classify some of our data as health-related, for example heart rate, if you connect a monitor.")
    assert "heart rate" in {h["item"] for h in measure(text)[1]}


def test_refusal_with_intentionally_and_b2b_notice_are_left_out():
    assert measure("We do not intentionally collect genetic data, biometric data, or health data from or about our users.")[1] == []
    text = ("## Information We Collect\n- Your email address.\n"
            "This business-to-business notice (the “B2B Notice”) describes how we process information about business contacts.\n"
            "**What Personal Information We Collect**\n- Your phone number and job title.\n"
            "**Return to top of B2B Notice**\n")
    found = {h["item"] for h in measure(text)[1]}
    assert "email address" in found and "phone number" not in found


def test_rights_tables_and_employee_only_rows_are_left_out():
    table = ("| Category | Collected? | Sources |\n|---|---|---|\n"
             "| Government IDs: a consumer's social security, driver's license, state identification card, or passport number. | "
             "Yes, from California Residents who are Prospective Employees themselves. | Service providers |\n"
             "| Identifiers, such as your email address | Yes | Directly from you |\n")
    found = {h["item"] for h in measure(table)[1]}
    assert "passport" not in found and "email address" in found
    rights = ("| *Right to Access* You have the right to know what personal data we have collected, including your account "
              "credentials. | To make a request, call our toll-free number and verify your request with your login credentials. |")
    assert measure("| Right | How |\n|---|---|\n" + rights)[1] == []


def test_may_obtain_headings_and_identity_verification_for_collection():
    text = ("The types of personal information we may obtain directly from you include:\n"
            "- **Sensitive Personal Information**, including your social security number, login credentials, and precise geolocation;\n")
    assert "precise location" in {h["item"] for h in measure(text)[1]}
    row = ("| Category | Collected? |\n|---|---|\n| **Sensitive Personal Information** If you are a provider, we may collect "
           "your social security number and a username or account number to verify your identity. | Yes |")
    assert "username" in {h["item"] for h in measure(row)[1]}


def test_long_collection_lead_ins_open_a_section():
    text = ("Personal information you may provide to us through the Service or otherwise includes:\n"
            "- Contact data, such as your first and last name, email address, and phone number.\n")
    assert {"email address", "phone number"} <= {h["item"] for h in measure(text)[1]}


def test_outside_parties_collecting_are_not_the_company():
    for text in ["These entities may use cookies, web beacons and device identifiers to collect information about your use of the Services.",
                 "Third-party pixels may collect data such as your IP address, browser type and pages visited.",
                 "Cookies collect information about the pages you view."]:
        assert measure(text)[1] == [], text
    assert "IP address" in {h["item"] for h in measure("We and our partners collect your IP address and browser type.")[1]}


def test_as_defined_by_lists_are_legal_but_own_lists_citing_the_law_are_not():
    assert measure("As defined by the Frameworks Principles, certain personal data, such as information about medical or health "
                   "conditions, racial or ethnic origin, political opinions, religious beliefs, or sexual orientation, is sensitive.")[1] == []
    own = ("We collect the following categories of Sensitive Personal Information (as defined under California law): account "
           "log-in, credit card number, government identification, precise geolocation, and health information.")
    assert "precise location" in {h["item"] for h in measure(own)[1]}


# --- round-4 spot-check errors -----------------------------------------------------------------

def test_company_names_rental_usage_and_vehicle_temperatures_are_not_items():
    found = {h["item"] for h in measure("## Information We Collect\n- Information you give Ancestry when you create an account.")[1]}
    assert "national origin" not in found
    found = {h["item"] for h in measure("## Information We Collect\n- Contact us at usprivacyrequests@ancestry.com about your data.")[1]}
    assert "national origin" not in found
    found = {h["item"] for h in measure("## Information We Collect\n- Vehicle data such as tire pressure, thermal information and torque.")[1]}
    assert "thermal or olfactory data" not in found
    found = {h["item"] for h in measure("## Information We Collect\n- Your ancestry and national origin; website or app usage information; "
                                        "thermal imaging from our cameras.")[1]}
    sensory = measure("| Category | Examples | Collected? |\n|---|---|---|\n| Sensory data | Audio, electronic, visual, thermal, olfactory, or similar information | Yes |")
    assert "thermal or olfactory data" not in {h["item"] for h in sensory[1]} and sensory[0]["cat_Sensory data"]
    assert {"national origin", "app or website usage", "thermal or olfactory data"} <= found


def test_a_paragraph_ending_in_a_collection_lead_in_opens_the_list_below():
    text = ("Your interactions with Weber result in the collection of information about you. In particular, Weber has "
            "collected the following categories of personal information from some or all of its consumers within the last "
            "twelve (12) months:\n"
            "- Personal Information including personal identifiers, your name, address, email address, phone number.\n"
            "- Commercial information including your purchase history.\n")
    assert {"email address", "phone number", "purchase history"} <= {h["item"] for h in measure(text)[1]}


def test_lead_ins_about_applicants_or_purposes_do_not_open_a_list():
    text = ("We care about privacy. When you apply for employment with Whisker, we may collect the following categories of information:\n"
            "- Your employment history and phone number.\n")
    assert "phone number" not in {h["item"] for h in measure(text)[1]}
    text = ("We value your trust. Any Sensitive Personal Information we collect may be used for the following purposes:\n"
            "- To verify your identity using your passport.\n")
    assert "passport" not in {h["item"] for h in measure(text)[1]}


def test_applicant_lead_in_under_a_collection_heading_skips_its_list():
    text = ("### 1. Information We Collect\n"
            "When you apply for employment with Whisker, we may collect the following categories of information:\n"
            "- Contact details (name, email, phone number, address),\n"
            "- Government Identifiers, such as Social Security numbers and passport details.\n")
    found = {h["item"] for h in measure(text)[1]}
    assert not found & {"Social Security number", "passport", "phone number"}


def test_application_process_lead_ins_skip_their_list():
    text = ("### 2. Sensitive and Biometric Information\n"
            "We may collect the following categories of sensitive personal information during the application process:\n"
            "- Government Identifiers, such as Social Security numbers and passport details.\n")
    assert not {h["item"] for h in measure(text)[1]} & {"Social Security number", "passport"}


def test_lead_in_lists_are_tagged_for_sampling():
    text = ("Your interactions with us result in collection. In particular, we have collected the following categories of "
            "personal information:\n- Your email address and phone number.\n")
    hits = measure(text)[1]
    assert {h["context"] for h in hits} == {"lead_in"}
    pool = cm.sample_pool(pd.DataFrame([{**h, "company": "A", "counted": True} for h in hits]), "lead_in")
    assert len(pool) == len(hits)


# --- lead-in spot-check errors -----------------------------------------------------------------

def test_username_is_not_a_name():
    found = {h["item"] for h in measure("## Information We Collect\n- Choices you make, such as your username and language.")[1]}
    assert "name" not in found and "username" in found


def test_a_lead_in_list_continues_through_explanations_and_ends_at_rights():
    text = ("We care about you. In the last 12 months, we have collected the following categories of personal information:\n"
            "I) Your identity and contact information, such as name and phone number;\n"
            "We collect this information when you place an order.\n"
            "IV) If you need an invoice, the email address for receiving it needs to be provided.\n"
            "**6.1 Access and Deletion -** Depending on where you live, you may have the right to access or delete your data.\n"
            "If you request that your data be deleted, you will not be able to log in again.\n"
            "This will include any coupon codes, points, and address book entries associated with your profile.\n")
    found = {h["item"] for h in measure(text)[1]}
    assert {"name", "phone number", "email address"} <= found
    assert "contacts and address book" not in found


def test_address_book_means_phone_contacts():
    found = {h["item"] for h in measure("## Information We Collect\n- Your device address book, if you've chosen to share it with us.")[1]}
    assert "contacts and address book" in found
    found = {h["item"] for h in measure("## Information We Collect\n- Coupon codes, points and address book entries in your profile.")[1]}
    assert "contacts and address book" not in found


def test_a_passing_opt_out_mention_does_not_end_a_lead_in_list():
    text = ("Overview. Within the last 12 months, we may collect the following categories of personal information:\n"
            "1. **Identifiers:** Name, email address, phone number.\n"
            "Unless you opt out as described in Your Right to Opt-Out, we may also share hashed versions of your email.\n"
            "1. **Audio Recordings:** Including consumer service calls.\n")
    assert "audio recordings" in {h["item"] for h in measure(text)[1]}


# --- low-outlier fixes -------------------------------------------------------------------------

def test_follow_on_sentences_spell_out_a_collection_sentence():
    text = ("We collect device and connection-specific information when you use our Services. This includes your hardware "
            "model, operating system, and IP address.")
    assert {"IP address", "operating system"} <= {h["item"] for h in measure(text)[1]}
    assert measure("We value your trust. This includes your IP address.")[1] == []


def test_we_may_collect_headings_and_category_subheadings():
    found = {h["item"] for h in measure("**We May Collect the Following Categories of Personal Data**\n- Your email address.\n")[1]}
    assert "email address" in found
    text = ("Personal Information We May Collect\n- Identifiers such as a name and postal address\n"
            "Commercial information, including:\n- Purchase history\n")
    assert "purchase history" in {h["item"] for h in measure(text)[1]}


def test_for_example_sentences_are_not_follow_ons():
    text = ("We collect information about your visits to our site. For example, if you visit another website and provide your "
            "ZIP code, you may see advertising for our products.")
    assert "ZIP or postal code" not in {h["item"] for h in measure(text)[1]}


# --- recall-fixes spot-check errors ------------------------------------------------------------

def test_glossary_entries_and_generic_cookie_descriptions_are_not_collection():
    text = ("## Information We Collect\n"
            "- **Profiling** means analysis of an individual's personality, behavior, interests and habits to make predictions.\n"
            "We use cookies to collect certain information automatically. Tracking Technologies allow a website to recognize "
            "your device and can serve several purposes, such as storing language preferences.\n")
    found = {h["item"] for h in measure(text)[1]}
    assert "cookies" in found
    assert not found & {"language and time zone", "predictions and propensities"}
    assert "language and time zone" in {h["item"] for h in measure("## Information We Collect\n- We use cookies to store your language preferences.")[1]}


def test_coupons_offered_are_not_coupons_used():
    found = {h["item"] for h in measure("## Information We Collect\n- We currently offer price discounts, coupons, and other perks to members.")[1]}
    assert "coupons and offers used" not in found
    found = {h["item"] for h in measure("## Information We Collect\n- Purchase history, including the coupons you redeem.")[1]}
    assert "coupons and offers used" in found


# --- recall -----------------------------------------------------------------------------------

def test_uncounted_mentions_list_items_named_but_not_counted():
    text = "## Information We Collect\n- Your email address.\n## Marketing\nWe may send offers to your phone number."
    row, hits = cm.measure(text, ITEMS, NLP)
    missed = {m["item"] for m in cm.uncounted_mentions(text, ITEMS, hits)}
    assert "phone number" in missed and "email address" not in missed


def test_recall_estimate():
    est = cm.recall_estimate(counted=1000, pool=500, miss_rate=0.2, low=0.1, high=0.3, precision=0.9)
    assert round(est["recall"], 3) == round(900 / (900 + 100), 3)
    assert est["low"] < est["recall"] < est["high"]


def test_score_sample_accepts_the_recall_column_name():
    s = pd.DataFrame({"context": ["missed"] * 3, "policy_says_collected": ["Y", "N", "N"]})
    assert cm.score_sample(s)["correct"] == 1


def items_in(text):
    return {h["item"] for h in measure(text)[1]}


def test_numbered_collection_headings_pdf_bullets_and_curly_apostrophes():
    assert "search history" in items_in("**1. Personal Information Collection**\nPersonal Information includes:\n- your search history\n")
    pdf = ("Categories of Personal Data We Collect\nWe collect the following types of personal data:\n"
           "o Government IDs. Identifiers such as driver’s license and passport information\n")
    assert "driver's license" in items_in(pdf)


def test_examples_include_continues_a_collection_sentence():
    text = ("Information Collected Automatically\nWe may automatically collect information about your device and usage.\n"
            "Examples include:\n- IP address\n- Device identifiers\n")
    assert {"IP address", "device identifier"} <= items_in(text)
    prose = "We collect information when you use the app.\n\nExamples include:\n- IP address\n"
    assert "IP address" in items_in(prose)
    purpose = "We use your information for many reasons.\n\nExamples include:\n- IP address\n"
    assert "IP address" not in items_in(purpose)


def test_data_subheadings_keep_a_collection_section_open():
    text = ("## What Information Do We Collect?\n**Information Shared in Communication With Us**\n- Contents of chats\n"
            "**Device Information**\nIP address, unique device identifiers\n")
    found = items_in(text)
    assert {"device information", "IP address", "device identifier"} <= found
    uses = "## Information We Collect\n- Your email address\n**How We Use Your Information**\n- your phone number for reminders\n"
    assert "phone number" not in items_in(uses)


def test_company_tables_under_a_collection_heading():
    text = ("The personal data that we process about you will mainly fall into one of the following categories:\n"
            "| Preference data |  | Information such as your allergies and interests |\n")
    assert "allergies and dietary needs" in items_in(text)
    assert "allergies and dietary needs" not in items_in("## Contact us\n| Preference data | your allergies |\n")


def test_we_use_cookies_counts_for_tracking_items_only():
    found = items_in("We use technologies like cookies and pixel tags to remember your location and improve our Services.")
    assert {"cookies", "pixels and web beacons"} <= found and "location" not in found
    assert "cookies" not in items_in("Third parties use cookies on their own sites.")
    assert "cookies" not in items_in("We do not use cookies.")


def test_rights_sentences_skip_only_themselves_in_a_paragraph():
    para = ("Cookies and other technologies. We use technologies like cookies to provide our Services. "
            "You can opt out of some cookies in your browser.")
    assert "cookies" in items_in(para)
    assert "demographic information" in items_in("Subject to your choices, we collect geodemographic information about you.")
    rights = ("You can opt out of interest-based ads. Ads may then be less relevant to your interests. "
              "We will verify the email address you provide.")
    assert not items_in(rights) & {"interests", "email address"}


def test_childrens_privacy_boilerplate_is_not_collection():
    text = ("We collect your name. If we learn that we have collected personal information from a child under 13, "
            "we will delete it. We do not knowingly solicit or collect information from children under the age of 13.")
    found = items_in(text)
    assert "name" in found and not found & {"age or date of birth", "children's information"}


def test_new_item_wordings():
    found = items_in("We collect content you contribute such as images, text, and videos, the URLs of any pages you visit, "
                     "comments you post in online forums, and geodemographic information.")
    assert {"photos", "video recordings", "pages viewed", "user content", "demographic information"} <= found
    assert "product and device usage data" in items_in("We collect data to analyze how the appliance operates.")


def test_fixes_after_the_added_hits_sample():
    # a pet's weight, name or health isn't the customer's; "pet owner" is
    pets = items_in("We also may collect information about your pet(s), including name, breed, gender, weight, and prescriptions. "
                    "We collect pet profile details (pet's name, weight, age). We collect pet information that identifies "
                    "the pet owner, such as the GPS location of your mobile device.")
    assert "pet information" in pets and "GPS" in pets and not pets & {"weight and height", "gender or sex", "prescriptions and medications"}
    # "handle" as a verb isn't a username
    assert "username" not in items_in("Here we describe how we collect, use, and handle your personal data.")
    assert "username" in items_in("We collect your name and social media handle.")
    # a parent believing a minor's data was collected
    assert "age or date of birth" not in items_in("We collect your email address. If a user or their parent or legal guardian "
                                                  "believes we have collected any Personal Information of a minor (under the age of 18), "
                                                  "please contact us.")
    # what is shared with someone else under a sharing lead-in
    shared = items_in("## Information We Collect\nWe collect your email address.\n\nOnce you give consent, the Data Recipient "
                      "may get access to the following personal data, such as:\n\nUsage-related and technical data:\n\n"
                      "1. IP address and high-level location\n")
    assert "email address" in shared and "IP address" not in shared
    # a unique identifier defined as the device identifier
    ids = items_in("We collect your IP address, UDID or other unique identifier (“Device Identifier”).")
    assert "device identifier" in ids and "cookie identifier" not in ids
    # content governed by the Terms of Use; sleep stages
    assert "user content" not in items_in("If you submit content to us (through email), your content is governed by our Terms of Use.")
    assert "sleep data" in items_in("Your device collects heart rate, sleep stages, and active minutes.")



def test_fixes_after_the_sensitive_checks():
    # partial denials drop their sentence or clause, not the rest
    whirl = items_in("## Information We Collect\nWe may offer device-based authentication such as fingerprint or face unlock as a "
                     "log-in method. We are notified as to whether the authentication was successful, but we do not have "
                     "access to the fingerprint or facial data.")
    assert "fingerprints" not in whirl and "facial geometry" not in whirl
    assert "voiceprint" not in items_in("We do not generate voiceprints or other biometric identifiers from audio recordings.")
    whoop = items_in("## Information We Collect\n- Payment data (including name, email address, payment card information) and "
                     "your transaction history, although WHOOP does not have access to payment card numbers.")
    assert {"email address", "transaction history"} <= whoop
    # device fingerprinting, location services, in-app messages
    assert "fingerprints" not in items_in('We collect data to create a "fingerprint" of your browser through device fingerprinting.')
    assert "real-time location" not in items_in("We collect location data when you enable location services.")
    assert "real-time location" in items_in("We collect the real-time geo-location of your device.")
    assert "message contents" not in items_in("We collect your comments when you contact us by email or in-app messages.")
    # consent rights and a foreign-law definition are not collection
    assert "genetic data" not in items_in("- **Right to consent to our collection of sensitive personal information.** You have a "
                                          "right to consent prior to our collection of any of the following: genetic or "
                                          "biometric data; precise geolocation.")
    taiwan = items_in('We collect your name. Definition of "personal data" under the Taiwan Personal Data Protection Act refers '
                      "to a natural person's name, passport number, fingerprints, marital status, medical records, genetic "
                      "data, sex life, criminal records and other information.")
    assert "name" in taiwan and not taiwan & {"passport", "fingerprints", "genetic data", "sex life"}
    # "processes the following" and "listed below" open a list
    oura = items_in("Oura processes the following personal data categories when you use our Services:\n\n"
                    "1. Measured data such as heart rate and temperature data\n")
    assert "heart rate" in oura
    below = items_in("We may collect or receive the categories of personal information listed below, which may depend on "
                     "the products you use.\n\n- **Biometric Information**, such as voice prints and face geometry.\n")
    assert {"voiceprint", "facial geometry"} <= below
    # the company's own cookies
    assert "pages viewed" in items_in("We use the following types of cookies:\n\n- Analytics Cookies. These cookies collect "
                                      "information about how you use our Services, including webpages you visit.")


def items_in(text):
    return {h["item"] for h in measure(text)[1]}


def test_you_must_or_need_to_provide_is_collection():
    # LinkedIn: "To create an account you need to provide data including ... general location (e.g., city), and a password."
    found = items_in("#### Registration\n\nTo create an account you need to provide data including your name, "
                     "email address and/or mobile number, general location (e.g., city), and a password.")
    assert {"approximate location", "password"} <= found
    assert "bank account" in items_in("To use the card you will need to provide your checking account and driver's license.")


def test_what_the_company_scan_measures_is_collected():
    found = items_in("This scan will measure your body's muscle mass and fat percentage, based on your height and weight.")
    assert "weight and height" in found


def test_table_row_whose_second_cell_says_we_collect():
    # Best Western: a row under "Use and processing of the information we collect" (a heading about uses).
    text = ("## Use and processing of the information we collect\n\n"
            "| Context | Types of information | Primary purpose |\n|---|---|---|\n"
            "| Rewards program | We collect your contact information, reservation history, and redemption details. "
            "| We use your information to run the program. |\n")
    assert "loyalty and rewards activity" in items_in(text)
    header = ("| Category | Have we collected this category in the last 12 months? |\n|---|---|\n"
              "| A consumer's genetic data. | No |\n")
    assert "genetic data" not in items_in(header)       # a header that asks "have we collected" stays a header


def test_third_party_collection_under_its_own_policy_is_left_out():
    # Niantic: a payment processor collecting under its own privacy policy.
    text = ("Some external service providers may also collect Personal Data directly from you (for example, a payment "
            "processor may request your billing and financial information) as a Third-Party Service in accordance "
            "with their own privacy policy. Such external Third-Party Service does not share your financial "
            "information, like credit card number, with us.")
    assert not items_in(text) & {"income or financial information", "payment card number"}


def test_customer_records_statute_wording_is_not_a_physical_description():
    statute = "| Customer records | Name, signature, physical characteristics or description, address. | Yes |"
    assert "physical description" not in items_in(statute)
    own = "| Personal Records | Signature, physical characteristics or description (such as any size preferences you may have set). | Yes |"
    assert "physical description" in items_in(own)


def test_spotcheck_files_are_numbered_and_dated(tmp_path, monkeypatch):
    monkeypatch.setattr(cm, "SPOTCHECK_DIR", tmp_path)
    today = cm.date.today().isoformat()
    assert cm.spotcheck_path(1).name == f"spotcheck_01_{today}_collection_round1.xlsx"
    for name in ("spotcheck_01_2026-12-02_collection_round1.csv", "spotcheck_02_2026-12-09_missed.csv",
                 "spotcheck_03_2026-12-13_missed_fixes.csv", "spotcheck_app_loyalty.csv"):
        (tmp_path / name).touch()
    assert cm.spotcheck_path(1).name == "spotcheck_01_2026-12-02_collection_round1.csv"
    assert cm.spotcheck_path(1, "missed").name == "spotcheck_02_2026-12-09_missed.csv"       # not missed_fixes
    assert cm.spotcheck_path(2).name == f"spotcheck_04_{today}_collection_round2.xlsx"        # the next number
    (tmp_path / "spotcheck_05_2026-12-20_missed.csv").touch()
    with pytest.raises(SystemExit):
        cm.spotcheck_path(1, "missed")


def test_feedback_and_survey_responses_are_separate_items():
    head = "## Information We Collect\n"
    assert items_in(head + "- Your feedback about our stores.") == {"feedback"}
    assert items_in(head + "- Your feedback provided through surveys.") == {"survey responses"}


def test_purposes_in_a_we_collect_row_are_not_collected():
    def row(*cells):
        return items_in("| Context | Information | Use |\n|---|---|---|\n| " + " | ".join(cells) + " |\n")
    # Best Western and Macy's: the words come from what the information is used for.
    found = row("Web logs", "We collect information about your visit, including your browser type and operating system.",
                "We use the information to administer sweepstakes and let you redeem offers.")
    assert "browser type" in found and not found & {"sweepstakes and contest entries", "coupons and offers used"}
    assert row("Marketing", "Administer contests, sweepstakes and surveys using information we collect from you.", "") == set()
    # Yelp: a business owner's details are not customer data.
    assert row("Business Information", "If you represent a business, we may collect your home address and phone number.", "") == set()


def test_request_sentence_drops_itself_not_the_whole_row():
    text = ("| Account Information | When your account is created, we collect certain information, including your gender and "
            "birth date. If someone created an account in your name, you can request its removal. | We show ads based on "
            "your interests. |\n")
    assert {"gender or sex", "age or date of birth"} <= items_in(text) and "interests" not in items_in(text)
    assert items_in("| Right to know | You can request the categories we collected, such as your gender. | Email us. |") == set()


def test_narrowed_patterns_after_the_rule_fixes_sample():
    head = "## Information We Collect\n"
    assert "security questions" not in items_in(head + "- Your credit card number, expiration date and security code.")
    assert "security questions" in items_in(head + "- Your password and security questions.")
    assert "loyalty and rewards activity" not in items_in(head + "- Purchase or redemption information from some merchants.")
    assert "loyalty and rewards activity" in items_in(head + "- Rewards program data, such as your redemption history.")
    assert "coupons and offers used" not in items_in(head + "- Your phone number, to earn and redeem rewards.")
    care = items_in(head + "- Your interactions with the customer care team, including your comments.")
    assert "messages to the company" in care and "user content" not in care


def test_round_5_errors():
    head = "## Information We Collect\n"
    assert "age or date of birth" not in items_in(head + "- Information about your dwelling, including its age, size and type.")
    assert "age or date of birth" in items_in(head + "- Your age and gender.")
    assert "insurance information" not in items_in(head + "- Your social insurance number.")
    assert "insurance information" in items_in(head + "- Your health insurance information.")
    assert "device information" not in items_in(head + "- Location derived from device information.")
    # an employer named as a source or another party is not data about the reader's job
    assert "employer" not in items_in(head + "- Information from your employer, if it sponsors your account.")
    assert "employer" not in items_in(head + "- Business partners, such as your doctor, coach or employer.")
    for own in ("Your job title and employer.", "Your employer's name.", "Information about your job and employer.",
                "Your current or former employer."):
        assert "employer" in items_in(head + "- " + own), own
    assert items_in(head + "- **Contact Information**. If you are a company or other organization that we engage with, we may "
                    "collect your postal address and government identifier.") == set()


def test_use_list_inside_a_collection_section_is_not_collection():
    # KinderCare: numbered plain-text titles leave the collection section open.
    text = ("## Information We Collect\n- Your email address.\n\n"
            "We use your information to fulfill our contract with you and provide you with our Services, such as:\n\n"
            "- Processing your financial information;\n- Collecting your phone number at pickup.\n\n"
            "Your date of birth.\n")
    assert items_in(text) == {"email address", "phone number", "age or date of birth"}
    # Withings: "we process the ... following categories" introduces what is collected.
    assert "postal address" in items_in("## Information We Collect\nWe process the same Personal Information as mentioned in the "
                                        "Policy, in the following categories of Personal Information:\n- Your postal address.")


def test_non_precise_location_is_not_precise():
    head = "## Information We Collect\n"
    row, hits = measure(head + "- Non-precise location data, such as your city.")
    assert "precise location" not in {h["item"] for h in hits} and not row["cat_Precise geolocation"]
    assert "GPS" not in items_in(head + "- General location information, not precise GPS.")
    for both in ("Precise or non-precise geolocation data.", "Your precise geolocation."):
        assert "precise location" in items_in(head + "- " + both), both


def test_childs_details_count_only_as_childrens_information():
    head = "## Information We Collect\n"
    child = {"children's information"}
    assert items_in(head + "- Your child's first name, date of birth, height and allergies.") == child
    assert items_in(head + "- Identifiers of the child like IP address, Epic account ID and device IDs.") == child
    assert items_in(head + "- Your child's personal data that you choose to provide (e.g. height, weight).") == child
    row, _ = measure(head + "- Your child's health information.")
    assert row["cat_Children's information"] and not row["cat_Health information"]
    assert row["sensitive_items"] == row["sensitive_breadth"] == 1
    # the customer's own data starts again after the child's, and words about both stay the customer's
    assert items_in(head + "- Your baby's birth date, your email address.") == child | {"email address"}
    assert "health information" in items_in(head + "- Information about yourself or your baby, including health information.")
    assert "precise location" in items_in(head + "- Information from children, and precise geolocation data.")
    # the site isn't for children, or what happens if it is
    for none in ("We do not collect the date of birth of children under the age of 13.",
                 "If we are informed that we have collected the name of a child, we will delete it."):
        assert items_in(head + "- " + none) == set(), none


def test_government_id_is_its_own_item():
    head = "## Information We Collect\n"
    assert items_in(head + "- Government identifiers.") == {"government ID"}
    assert items_in(head + "- Your state identification card.") == {"state ID"}


def test_a_defined_term_and_public_chat():
    head = "## Information We Collect\n"
    assert "Social Security number" not in items_in(
        head + 'The term "Covered Information" is defined to include (1) first and last name and (2) social security number.')
    assert "message contents" not in items_in(head + "- Content publicly posted on the Service (such as in chat messages).")
    assert "message contents" in items_in(head + "- Your chat messages with other users.")


def test_sample_spreadsheet_bolds_the_match_and_reads_back(tmp_path):
    from openpyxl import load_workbook
    sample = pd.DataFrame([{"matched": "email address", "evidence": "We collect your email address when you sign up.", "correct": "Y"},
                           {"matched": "", "evidence": "=We collect data.", "correct": ""}])
    path = tmp_path / "s.xlsx"
    cm.write_sample(sample, path)
    cell = load_workbook(path, rich_text=True).active["B2"].value
    assert [(str(x), bool(getattr(x, "font", None) and x.font.b)) for x in cell] == [
        ("We collect your ", False), ("email address", True), (" when you sign up.", False)]
    assert cm.read_sample(path).to_dict("records") == sample.to_dict("records")


def test_matched_words_are_the_ones_that_counted():
    items = cm.load_items()
    assert cm.matched_words("weight and height", "Your child's height, and your weight.", items) == "weight"
    assert cm.matched_words("children's information", "Your child's first name and age", items) != ""


def test_photos_and_video_of_a_child_count_as_photos_and_video():
    _, hits = measure("## Information We Collect\n- Your baby's picture, height and date of birth.\n"
                      "| Baby's Sensory Data | Photos, videos or recordings of your baby's environment |")
    found = {h["item"] for h in hits}
    assert {"photos", "video recordings", "children's information"} <= found
    assert not {"weight and height", "age or date of birth"} & found


def test_precision_by_tier_counts_only_marked_rows(tmp_path, monkeypatch):
    metrics = tmp_path / "m.csv"
    pd.DataFrame({"company": ["A", "B"], "utility_tier": ["Tier 1a", "Tier 3"]}).to_csv(metrics, index=False)
    monkeypatch.setattr(cm, "METRICS_CSV", metrics)
    out = cm.precision_by_tier(pd.DataFrame({"company": ["A", "A", "B", "B"], "correct": ["Y", "N", "y", ""]}))
    assert out.set_index("tier")[["correct", "marked"]].to_dict("index") == {"Tier 1a": {"correct": 1, "marked": 2},
                                                                          "Tier 3": {"correct": 1, "marked": 1}}


@pytest.mark.parametrize("text, expected", [
    # a heading inside a bullet, naming the company (Apple)
    ("- ## Personal Data Apple Collects from You At Apple we collect only what we need.\n"
     "- **Contact Information**. Data such as name, email address, physical address, phone number", {"email address", "postal address"}),
    # each category's "Elements:" list, with a purposes list in between (Wyndham)
    ("**Information Categories**\n\nWe collect Personal Information as described below.\n\n**Contact Information**\n\n- **Elements:**\n"
     "  - Sample data elements include real name, alias, postal address\n- **Purposes:**\n  - To contact you\n\n"
     "**Financial Information**\n\n- **Elements:**\n  - Sample data elements include credit or debit card number",
     {"postal address", "payment card number"}),
    # categories listed with their purposes (Expedia)
    ("We collect and use the following categories of personal data for the following purposes:\n\n"
     "Identification data – including first name, surname, email address - Platform Usage and Booking Purposes",
     {"name", "email address"}),
    # a short lead-in that reads like a heading (Audi)
    ("Use of the website\n\nThe relevant personal data include:\n\n- **private contact data** (e.g. title, sex, name, telephone numbers)",
     {"phone number", "gender or sex"}),
    # "Categories of personal data and source" (Polestar), "we will process your ..." and registering with a phone number (Signal)
    ("Categories of personal data and source\n\nFrom you: Name, e-mail address, telephone number", {"email address", "phone number"}),
    ("For you to log in, we will process your name, email address and password.", {"email address", "password"}),
    ("To create an account you must register for our Services using your phone number.", {"phone number"}),
])
def test_lists_introduced_in_other_ways(text, expected):
    _, hits = measure(text)
    assert expected <= {h["item"] for h in hits}


def test_purposes_lead_in_still_closes_a_list():
    _, hits = measure("We use your information for the following purposes:\n\n- To send your order to your postal address")
    assert "postal address" not in {h["item"] for h in hits}


@pytest.mark.parametrize("text, expected", [
    ("## What information does Adobe collect about me?\n\n**Adobe ID, registration, and customer support**\n\n"
     "Identifiers and contact information, such as:\n\n- Postal or Physical Address;\n- Phone number;", {"postal address", "phone number"}),
    ("In the course of its business, FedEx will need to process Personal Data. As a rule, the Personal Data that you provide "
     "directly to FedEx when using our services are:\n\n- **Contact information.**\nThis may include your name, email address "
     "and phone number;", {"email address", "phone number"}),
])
def test_smaller_subheadings_and_provided_data_leads(text, expected):
    _, hits = measure(text)
    assert expected <= {h["item"] for h in hits}


def test_a_subheading_on_another_topic_still_closes_the_section():
    _, hits = measure("## Information we collect\n\nWe collect your name.\n\n**How we share information**\n\n"
                      "- With shipping companies, your postal address")
    assert "postal address" not in {h["item"] for h in hits}


def test_lettered_subsections_stay_in_the_collection_section():
    _, hits = measure("### 2. PERSONAL DATA WE COLLECT AND HOW WE USE IT\n\nWe collect data about you.\n\n### A. VEHICLES\n\n"
                      "- Vehicle identification number (VIN), license plate number\n\n### 3. DATA RETENTION\n\n- your email address")
    items = {h["item"] for h in hits}
    assert "vehicle identification number" in items and "email address" not in items


def test_a_lead_in_inside_a_section_keeps_its_subsections_open():
    _, hits = measure("### 2. PERSONAL DATA WE COLLECT AND HOW WE USE IT\n\n"
                      "We may collect personal data about you from different sources and in various ways, including:\n\n"
                      "- Directly from you.\n\n### A. VEHICLES\n\n- Vehicle identification number (VIN), license plate number")
    assert "vehicle identification number" in {h["item"] for h in hits}


def test_a_subheading_about_what_is_needed_to_use_the_service_stays_open():
    _, hits = measure("## 3. PERSONAL INFORMATION WE COLLECT.\n\n### 3.1 Personal Information Needed to Use the Platform.\n\n"
                      "#### 3.1.1 Contact Information.\n\nSuch as your first name, last name, phone number, postal address.")
    assert "postal address" in {h["item"] for h in hits}


def test_a_policy_laid_out_as_one_table():
    _, hits = measure("| 1. | COLLECTION |\n| --- | --- |\n| | We collect Personal Data that you provide on our websites. |\n"
                      "| name age gender email address | phone number passport number |\n"
                      "| 2. | PURPOSES We use your Personal Data for these purposes. |\n| | To recommend new hobbies |")
    items = {h["item"] for h in hits}
    assert {"email address", "passport"} <= items and "interests" not in items


@pytest.mark.parametrize("text, expected", [
    ("Category of Personal Information\n\n(A) Identifiers such as a real name, postal address, email address", {"postal address"}),
    ("<u>Categories of Personal Data</u>\n\n**Personal and Online Identifiers:** name, email address", {"email address"}),
    ("Cameo may collect personal information from you when you:\n\n- create an account, such as your email address", {"email address"}),
    ("**How Marcus Collects Data.**\n\nWhen you buy tickets you give us your email address.", {"email address"}),
    ("#### Personal data that is processed when you sync your Garmin device:\n\n- your IP address", {"IP address"}),
])
def test_more_collection_headings(text, expected):
    _, hits = measure(text)
    assert expected <= {h["item"] for h in hits}


def test_category_headings_reopen_after_a_source_subheading():
    _, hits = measure("## Categories of Personal Information We Collect\n\n## Identifiers\n\nReal name, alias\n\n"
                      "- ### Source From you when you choose to provide it\n\n## Commercial Information\n\n"
                      "Your purchase history\n\n## How We Share Information\n\n- your email address")
    items = {h["item"] for h in hits}
    assert "transaction history" in items or "purchase history" in items
    assert "email address" not in items
