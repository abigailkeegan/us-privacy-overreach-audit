"""Tests for src/make_label_sheet.py: the per-field evidence layout and the migration that keeps labels."""

import sys
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import make_label_sheet as mls  # noqa: E402

SAMPLE = pd.DataFrame([{"label_order": 1, "pilot": True, "company": "Bowflex", "utility_tier": "Tier 1a",
                        "url": "https://x/p", "policy_text": "a.md", "state_notice_text": "b.md"}])


def old_layout(path):
    wb = Workbook()
    wb.active.title = "Guide"
    comp = wb.create_sheet("Companies")
    comp.append(["label_order", "pilot", "company", "utility_tier", "policy_url", "policy_text", "state_notice_text",
                 "policy_scope", "purpose_linkage", "honors_gpc", "notes", "done"])
    comp.append([1, True, "Bowflex", "Tier 1a", "https://x/p", "a.md", "b.md", "parent", "blanket", "Y", "JHT policy", ""])
    cat = wb.create_sheet("Categories")
    cat.append(["label_order", "company", "kind", "category", "collected", "shared", "sold", "sold_or_shared",
                "evidence_quote", "notes"])
    cat.append([1, "Bowflex", "personal", "Identifiers", "Y", "unclear", "unclear", "Y", "| Identifiers | marketers |", ""])
    wb.save(path)


def test_new_layout_puts_evidence_next_to_each_label(tmp_path):
    mls.build(SAMPLE, tmp_path / "w.xlsx")
    cols = list(pd.read_excel(tmp_path / "w.xlsx", sheet_name="Categories").columns)
    assert cols[cols.index("sold") + 1] == "evidence_sold"
    assert cols[cols.index("collected") + 1] == "evidence_collected"
    comp = list(pd.read_excel(tmp_path / "w.xlsx", sheet_name="Companies").columns)
    assert comp[comp.index("honors_gpc") + 1] == "honors_gpc_evidence"


def test_migrate_keeps_every_entered_value(tmp_path, monkeypatch):
    path = tmp_path / "labels.xlsx"
    old_layout(path)
    sample_csv = tmp_path / "sample.csv"
    SAMPLE.to_csv(sample_csv, index=False)
    monkeypatch.setattr(mls, "OUTPUT_XLSX", path)
    monkeypatch.setattr(mls, "SAMPLE_CSV", sample_csv)
    monkeypatch.setattr(mls, "ROOT", tmp_path)
    mls.main(migrate=True)
    comp = pd.read_excel(path, sheet_name="Companies", dtype=str).fillna("").set_index("company")
    assert comp.loc["Bowflex", "policy_scope"] == "parent" and comp.loc["Bowflex", "honors_gpc"] == "Y"
    assert comp.loc["Bowflex", "notes"] == "JHT policy"
    cat = pd.read_excel(path, sheet_name="Categories", dtype=str).fillna("").set_index("category")
    row = cat.loc["Identifiers"]
    assert (row["collected"], row["sold"], row["sold_or_shared"]) == ("Y", "unclear", "Y")
    assert "| Identifiers | marketers |" in row["notes"]            # old single evidence column kept
    assert (tmp_path / "labels.backup.xlsx").exists()


def test_refuses_while_open_in_libreoffice(tmp_path, monkeypatch):
    path = tmp_path / "labels.xlsx"
    old_layout(path)
    (tmp_path / ".~lock.labels.xlsx#").write_text("lock")
    monkeypatch.setattr(mls, "OUTPUT_XLSX", path)
    with pytest.raises(SystemExit):
        mls.main(migrate=True)
