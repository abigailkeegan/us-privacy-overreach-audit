"""Tests for src/policy_text.py (shared text helpers used by stage 5)."""

import importlib.util
import sys
from pathlib import Path

import pandas as pd

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
spec = importlib.util.spec_from_file_location("pt", SRC / "policy_text.py")
pt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pt)


def test_column_kind_reads_bold_headers_and_ignores_notes():
    assert pt.column_kind("**Collected?**") == {"collected"}
    assert "sold" not in pt.column_kind("When and to whom we disclose *If the disclosure is considered a sale, it appears in bold")


def test_lines_keeps_table_rows_whole_and_splits_sentences():
    assert pt.lines("We collect data. We share it.\n| Identifiers | Yes. Also this |") == [
        "We collect data.", "We share it.", "| Identifiers | Yes. Also this |"]


def test_company_texts_counts_a_duplicate_state_notice_once(tmp_path, monkeypatch):
    monkeypatch.setattr(pt, "ROOT", tmp_path)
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
    texts = pt.company_texts(m)
    assert texts["A"].count("We collect identifiers") == 1
    assert "different text" in texts["B"]


def test_staff_notices_are_cut_to_the_next_document():
    text = ("## Privacy Policy for Customers\nWe collect your email.\n## Privacy Notice for U.S. Applicants and Employees\n"
            "## 1. Personal Data We Collect\nYour salary.\n## Privacy Rights and Choices\nMore staff text.\n"
            "## Terms of Use\nTerms text.\n")
    out = pt.drop_staff_notices(text)
    assert "We collect your email." in out and "Terms text." in out
    assert "salary" not in out and "More staff text" not in out
    # a title that covers customers too is not cut, nor is a bullet linking to a staff notice
    both = "## Privacy Policy for U.S. Customers & Privacy Notice for U.S. Applicants and Employees\nIntro.\n- Applicant Privacy Notice\n"
    assert pt.drop_staff_notices(both) == both.rstrip("\n")
    sub = "### Job Applicant Privacy Addendum\n**Personal Information We Collect**\nResume.\n**Your Privacy Rights**\nStaff rights.\n"
    assert "Resume" not in pt.drop_staff_notices(sub) and "Staff rights" not in pt.drop_staff_notices(sub)
