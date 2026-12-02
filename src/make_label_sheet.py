"""Build the hand-labeling workbook for the validation sample (METHODOLOGY.md §6).

Reads data/validation_sample.csv and writes data/validation_labels.xlsx with three sheets:

* Guide       - how to label, with a decision rule for every field
* Companies   - one row per company: policy scope, purpose linkage, practice flags,
                and (for blanket policies) the purpose buckets that apply to all data
* Categories  - one row per company x CCPA category: collected, disclosed to service
                providers, shared, sold, purpose buckets, evidence quote

Labels are made from the policy text alone, without looking at any extractor's output.
The workbook is never overwritten once it exists (labels are hand work). --migrate rebuilds it in the
current layout and copies every value already entered (by column name); --force rebuilds an empty one.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_CSV = ROOT / "data" / "validation_sample.csv"
OUTPUT_XLSX = ROOT / "data" / "validation_labels.xlsx"

# CCPA personal information categories (Cal. Civ. Code § 1798.140(v)) and CPRA sensitive
# personal information (§ 1798.140(ae)), as listed in METHODOLOGY.md §4.
CATEGORIES = [
    ("PI", "Identifiers", "name, email, postal address, phone, IP address, account name, device or advertising ID"),
    ("PI", "Customer records", "signature, physical characteristics, bank or card number, insurance (Cal. Civ. Code § 1798.80(e))"),
    ("PI", "Protected classifications", "age, sex or gender, race, marital status, veteran or disability status"),
    ("PI", "Commercial information", "purchases, products considered, purchasing histories or tendencies"),
    ("PI", "Biometric information", "face, fingerprint, voiceprint, gait; any use, not only identification"),
    ("PI", "Internet / network activity", "browsing and search history, interactions with sites, apps and ads; cookies"),
    ("PI", "Geolocation", "location from IP address, ZIP code, or the device (any precision)"),
    ("PI", "Sensory data", "audio, electronic, visual, thermal, olfactory: call recordings, photos, video"),
    ("PI", "Professional / employment", "job title, employer, work history (as a customer, not as an applicant)"),
    ("PI", "Education information", "school records (FERPA-type), degrees"),
    ("PI", "Inferences / profiles", "preferences, characteristics, predispositions, behavior, attitudes drawn from other data"),
    ("SPI", "Government IDs", "SSN, driver's license, state ID, passport"),
    ("SPI", "Account log-in and password", "username or account number combined with password or security code"),
    ("SPI", "Precise geolocation", "location within 1,850 feet: GPS, device location services"),
    ("SPI", "Race, religion, union, citizenship", "racial or ethnic origin, religious or philosophical beliefs, union membership, citizenship or immigration status"),
    ("SPI", "Contents of messages", "contents of mail, email or texts, unless the company is the intended recipient"),
    ("SPI", "Genetic data", "DNA, genetic test results"),
    ("SPI", "Biometrics to identify", "biometric data processed to uniquely identify a person (face ID, fingerprint login)"),
    ("SPI", "Health information", "health, medical, fitness or wellness data, pregnancy, prescriptions"),
    ("SPI", "Sex life or sexual orientation", "sex life, sexual orientation"),
    ("SPI", "Neural data", "information from measuring nervous system activity"),
]

FLAGS = [
    ("session_replay", "Records keystrokes, mouse movements, clicks or form entries (session replay)."),
    ("data_broker_enrichment", "Obtains information about the person from data brokers or similar third parties."),
    ("ai_training", "Uses personal information to train AI or machine-learning models."),
    ("device_sensors", "The product itself uses cameras, microphones, Bluetooth or Wi-Fi scanning, or similar sensors."),
    ("rights_all_us", "Deletion or opt-out rights offered to all U.S. residents, not only some states."),
    ("honors_gpc", "Says it honors Global Privacy Control (or browser opt-out preference signals)."),
    ("arbitration", "Mandatory arbitration or class-action waiver (in the policy or terms it incorporates)."),
]

YN = '"Y,N,unclear"'
YN_BLANK = '"Y,N"'

GUIDE = [
    ("Purpose", "Hand labels to measure how accurately the automated extractor reads policies. Label from the policy text only; "
                "don't look at any extractor output first."),
    ("Which rows", "The pilot is rows 1-10 (column 'pilot' = TRUE). Label those first; rows 11-25 complete the validation set later."),
    ("Where to read", "Open the files named in 'policy_text' and 'state_notice_text' (paths in this repo). Start with the state notice: "
                      "California notices must list categories, sale/sharing and purposes, often as a table. Then search the policy "
                      "(Ctrl+F) for the rest."),
    ("Unit", "Label the company: everything its policy and state notice say together."),
    ("collected", "Y if the policy says the company collects this category, from any source, including 'may collect'. "
                  "N if the policy is silent or says it doesn't. 'unclear' only if the wording is genuinely ambiguous."),
    ("disclosed_business_purpose", "Y if the category is disclosed to service providers, contractors or processors (CCPA 'disclosed for a business purpose')."),
    ("shared", "Y if the policy says the category is 'shared' for cross-context behavioral / targeted advertising (CCPA 'share'). "
               "Includes ad cookies and pixels described as sharing. 'We do not share for targeted advertising' = N."),
    ("sold", "Y if the policy says the category is sold, or 'sold' in the CCPA sense (including to ad partners for value). "
             "'We do not sell' = N. Silence = N."),
    ("sold_or_shared", "Y if the category is sold or shared (either). Use it when a table has one combined \"Sold or Shared\" "
                       "column: then mark sold and shared 'unclear' (unless the policy says which elsewhere) and sold_or_shared Y. "
                       "You can leave it blank when sold or shared is already Y or both are N; it's filled in from them."),
    ("Blanket statements", "If a statement covers all personal information ('we may sell or share your personal information'), apply it to "
                           "every category marked collected, and note 'blanket' in the notes."),
    ("Purpose buckets", "deliver: needed to provide what the customer asked for (orders, accounts, support, security, legal). "
                        "improve: analytics, research, product improvement, personalization. "
                        "monetize: advertising, marketing, sale, sharing with partners for their marketing. "
                        "Mark every bucket the policy gives for that category (Y), others N. Full rules: data/purpose_map.csv and METHODOLOGY.md §4."),
    ("Blanket purposes", "If the policy gives one list of purposes for all data (purpose_linkage = blanket), fill the three blanket_* columns on "
                         "the Companies sheet and leave the per-category purpose columns empty."),
    ("Evidence columns", "Each label has its own evidence column right after it (evidence_collected, evidence_disclosed, evidence_shared, "
                         "evidence_sold, evidence_sold_or_shared; on the Companies sheet, <flag>_evidence). Paste the shortest sentence "
                         "that supports that label (keep under ~25 words). Required for every Y; useful for 'unclear'."),
    ("policy_scope", "product: written for this product. brand: covers the brand's products and services. "
                     "parent: one policy for a whole parent company (e.g. P&G for Oral-B)."),
    ("Time", "Expect 20-40 minutes per company. Fill 'done' = Y when a company is finished."),
]


# Each label is followed by its own evidence column, so it's clear which quote supports which answer.
STATE_EVIDENCE = [("collected", "evidence_collected"), ("disclosed_business_purpose", "evidence_disclosed"),
                  ("shared", "evidence_shared"), ("sold", "evidence_sold"), ("sold_or_shared", "evidence_sold_or_shared")]
CAT_COLS = (["label_order", "company", "kind", "category"] + [c for pair in STATE_EVIDENCE for c in pair]
            + ["purpose_deliver", "purpose_improve", "purpose_monetize", "notes"])
COMP_COLS = (["label_order", "pilot", "company", "utility_tier", "policy_url", "policy_text", "state_notice_text",
              "policy_scope", "purpose_linkage"] + [c for f, _ in FLAGS for c in (f, f"{f}_evidence")]
             + ["blanket_deliver", "blanket_improve", "blanket_monetize", "notes", "done"])
FILLED_IN = {"label_order", "pilot", "company", "utility_tier", "policy_url", "policy_text", "state_notice_text", "kind", "category"}


def _letter(cols: list[str], name: str) -> str:
    from openpyxl.utils import get_column_letter
    return get_column_letter(cols.index(name) + 1)


def _validate(ws, cols: list[str], names: list[str], formula: str, last_row: int) -> None:
    dv = DataValidation(type="list", formula1=formula, allow_blank=True)
    ws.add_data_validation(dv)
    for name in names:
        col = _letter(cols, name)
        dv.add(f"{col}2:{col}{last_row}")


def build(sample: pd.DataFrame, out: Path, existing: dict | None = None) -> None:
    """Write the workbook. `existing` = {"Companies": {company: {col: value}},
    "Categories": {(company, category): {col: value}}} is copied into the matching cells."""
    existing = existing or {"Companies": {}, "Categories": {}}
    wb = Workbook()
    bold, wrap = Font(bold=True), Alignment(wrap_text=True, vertical="top")
    head_fill = PatternFill("solid", fgColor="DDE7F0")
    evidence_fill = PatternFill("solid", fgColor="F3F3F3")

    guide = wb.active
    guide.title = "Guide"
    guide.append(["Topic", "Rule"])
    for row in GUIDE:
        guide.append(list(row))
    guide.append([])
    guide.append(["Category", "Includes"])
    for kind, name, desc in CATEGORIES:
        guide.append([f"{name} ({'sensitive' if kind == 'SPI' else 'personal'})", desc])
    guide.append([])
    guide.append(["Flag", "Y when the policy says"])
    for name, desc in FLAGS:
        guide.append([name, desc])
    guide.column_dimensions["A"].width = 34
    guide.column_dimensions["B"].width = 120
    for row in guide.iter_rows():
        for cell in row:
            cell.alignment = wrap
        if row[0].value in ("Topic", "Category", "Flag"):
            for cell in row:
                cell.font, cell.fill = bold, head_fill

    comp = wb.create_sheet("Companies")
    comp.append(COMP_COLS)
    for r in sample.to_dict("records"):
        base = {"label_order": r["label_order"], "pilot": bool(r["pilot"]), "company": r["company"],
                "utility_tier": r["utility_tier"], "policy_url": r["url"], "policy_text": r["policy_text"],
                "state_notice_text": r["state_notice_text"]}
        old = existing["Companies"].get(r["company"], {})
        comp.append([base.get(c, old.get(c, "")) for c in COMP_COLS])
    n = len(sample) + 1
    _validate(comp, COMP_COLS, ["policy_scope"], '"product,brand,parent"', n)
    _validate(comp, COMP_COLS, ["purpose_linkage"], '"per_category,blanket"', n)
    _validate(comp, COMP_COLS, [f for f, _ in FLAGS], YN, n)
    _validate(comp, COMP_COLS, ["blanket_deliver", "blanket_improve", "blanket_monetize", "done"], YN_BLANK, n)

    cat = wb.create_sheet("Categories")
    cat.append(CAT_COLS)
    for r in sample.to_dict("records"):
        for kind, name, _ in CATEGORIES:
            base = {"label_order": r["label_order"], "company": r["company"],
                    "kind": "sensitive" if kind == "SPI" else "personal", "category": name}
            old = existing["Categories"].get((r["company"], name), {})
            cat.append([base.get(c, old.get(c, "")) for c in CAT_COLS])
    m = len(sample) * len(CATEGORIES) + 1
    _validate(cat, CAT_COLS, [s for s, _ in STATE_EVIDENCE], YN, m)
    _validate(cat, CAT_COLS, ["purpose_deliver", "purpose_improve", "purpose_monetize"], YN_BLANK, m)

    for ws, cols in ((comp, COMP_COLS), (cat, CAT_COLS)):
        for cell in ws[1]:
            cell.font, cell.fill, cell.alignment = bold, head_fill, Alignment(wrap_text=True, vertical="top")
        for i, name in enumerate(cols, 1):
            letter = _letter(cols, name)
            if "evidence" in name:
                ws.column_dimensions[letter].width = 40
                for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    for cell in row:
                        cell.fill, cell.alignment = evidence_fill, wrap
            elif name in ("company", "category", "notes", "policy_url", "policy_text", "state_notice_text"):
                ws.column_dimensions[letter].width = 30
            else:
                ws.column_dimensions[letter].width = 13
        ws.freeze_panes = "E2" if ws is cat else "D2"
        ws.auto_filter.ref = ws.dimensions
    wb.save(out)


def read_existing(path: Path) -> dict:
    """Every value entered in an existing workbook, keyed by company (and category) and column name.
    An old single evidence_quote column is kept in notes, so nothing is lost."""
    existing = {"Companies": {}, "Categories": {}}
    comp = pd.read_excel(path, sheet_name="Companies", dtype=str).fillna("")
    for r in comp.to_dict("records"):
        existing["Companies"][r["company"]] = {k: v for k, v in r.items() if k not in FILLED_IN and v != ""}
    cat = pd.read_excel(path, sheet_name="Categories", dtype=str).fillna("")
    for r in cat.to_dict("records"):
        vals = {k: v for k, v in r.items() if k not in FILLED_IN and v != ""}
        if vals.get("evidence_quote"):
            vals["notes"] = "; ".join(x for x in (vals.get("notes", ""), "evidence: " + vals.pop("evidence_quote")) if x)
        existing["Categories"][(r["company"], r["category"])] = vals
    return existing


def main(force: bool = False, migrate: bool = False) -> None:
    lock = OUTPUT_XLSX.with_name(f".~lock.{OUTPUT_XLSX.name}#")
    if lock.exists():
        sys.exit(f"{OUTPUT_XLSX.name} is open in LibreOffice. Save and close it first.")
    sample = pd.read_csv(SAMPLE_CSV, keep_default_na=False)
    if OUTPUT_XLSX.exists() and migrate:
        existing = read_existing(OUTPUT_XLSX)
        backup = OUTPUT_XLSX.with_name(OUTPUT_XLSX.stem + ".backup.xlsx")
        backup.write_bytes(OUTPUT_XLSX.read_bytes())
        build(sample, OUTPUT_XLSX, existing)
        kept = sum(len(v) for v in existing["Companies"].values()) + sum(len(v) for v in existing["Categories"].values())
        print(f"Rebuilt {OUTPUT_XLSX.relative_to(ROOT)} in the current layout; kept {kept} entered values "
              f"(backup: {backup.relative_to(ROOT)}).")
        return
    if OUTPUT_XLSX.exists() and not force:
        sys.exit(f"{OUTPUT_XLSX.relative_to(ROOT)} already exists and may hold labels; not overwriting "
                 "(--migrate keeps its values in the new layout; --force rebuilds it empty).")
    build(sample, OUTPUT_XLSX)
    print(f"Saved {OUTPUT_XLSX.relative_to(ROOT)}: {len(sample)} companies x {len(CATEGORIES)} categories.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="rebuild an empty workbook even if one exists")
    parser.add_argument("--migrate", action="store_true", help="rebuild in the current layout, keeping all entered values")
    args = parser.parse_args()
    main(args.force, args.migrate)
