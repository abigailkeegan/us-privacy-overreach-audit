"""Build the hand-labeling workbook for the validation sample (METHODOLOGY.md §6).

Reads data/validation_sample.csv and writes data/validation_labels.xlsx with three sheets:

* Guide       - how to label, with a decision rule for every field
* Companies   - one row per company: policy scope, purpose linkage, practice flags,
                and (for blanket policies) the purpose buckets that apply to all data
* Categories  - one row per company x CCPA category: collected, disclosed to service
                providers, shared, sold, purpose buckets, evidence quote

Labels are made from the policy text alone, without looking at any extractor's output.
The workbook is never overwritten once it exists (labels are hand work); pass --force to
rebuild an empty one.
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
    ("evidence_quote", "Paste the shortest sentence that supports the label (keep under ~25 words). Required for every Y."),
    ("policy_scope", "product: written for this product. brand: covers the brand's products and services. "
                     "parent: one policy for a whole parent company (e.g. P&G for Oral-B)."),
    ("Time", "Expect 20-40 minutes per company. Fill 'done' = Y when a company is finished."),
]


def build(sample: pd.DataFrame, out: Path) -> None:
    wb = Workbook()
    bold, wrap = Font(bold=True), Alignment(wrap_text=True, vertical="top")
    head_fill = PatternFill("solid", fgColor="DDE7F0")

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
    comp_cols = (["label_order", "pilot", "company", "utility_tier", "policy_url", "policy_text", "state_notice_text",
                  "policy_scope", "purpose_linkage"] + [f for f, _ in FLAGS]
                 + ["blanket_deliver", "blanket_improve", "blanket_monetize", "notes", "done"])
    comp.append(comp_cols)
    for r in sample.to_dict("records"):
        comp.append([r["label_order"], bool(r["pilot"]), r["company"], r["utility_tier"], r["url"], r["policy_text"],
                     r["state_notice_text"]] + [""] * (len(comp_cols) - 7))
    n = len(sample) + 1
    validations = [
        ('"product,brand,parent"', ["H"]),
        ('"per_category,blanket"', ["I"]),
        (YN, [chr(ord("J") + i) for i in range(len(FLAGS))]),
        (YN_BLANK, [chr(ord("J") + len(FLAGS) + i) for i in range(3)] + [chr(ord("J") + len(FLAGS) + 4)]),
    ]
    for formula, cols in validations:
        dv = DataValidation(type="list", formula1=formula, allow_blank=True)
        comp.add_data_validation(dv)
        for col in cols:
            dv.add(f"{col}2:{col}{n}")

    cat = wb.create_sheet("Categories")
    cat_cols = ["label_order", "company", "kind", "category", "collected", "disclosed_business_purpose", "shared", "sold",
                "sold_or_shared", "purpose_deliver", "purpose_improve", "purpose_monetize", "evidence_quote", "notes"]
    cat.append(cat_cols)
    for r in sample.to_dict("records"):
        for kind, name, _ in CATEGORIES:
            cat.append([r["label_order"], r["company"], "sensitive" if kind == "SPI" else "personal", name] + [""] * 10)
    m = len(sample) * len(CATEGORIES) + 1
    dv = DataValidation(type="list", formula1=YN, allow_blank=True)
    cat.add_data_validation(dv)
    for col in "EFGHI":
        dv.add(f"{col}2:{col}{m}")
    dv2 = DataValidation(type="list", formula1=YN_BLANK, allow_blank=True)
    cat.add_data_validation(dv2)
    for col in "JKL":
        dv2.add(f"{col}2:{col}{m}")

    for ws, widths in ((comp, {"C": 26, "E": 40, "F": 34, "G": 34, "T": 40}),
                       (cat, {"B": 26, "D": 30, "F": 14, "M": 60, "N": 30})):
        for cell in ws[1]:
            cell.font, cell.fill, cell.alignment = bold, head_fill, Alignment(wrap_text=True, vertical="top")
        for col, w in widths.items():
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "E2" if ws is cat else "D2"
        ws.auto_filter.ref = ws.dimensions
    wb.save(out)


def main(force: bool = False) -> None:
    if OUTPUT_XLSX.exists() and not force:
        sys.exit(f"{OUTPUT_XLSX.relative_to(ROOT)} already exists and may hold labels; not overwriting (use --force).")
    sample = pd.read_csv(SAMPLE_CSV, keep_default_na=False)
    build(sample, OUTPUT_XLSX)
    print(f"Saved {OUTPUT_XLSX.relative_to(ROOT)}: {len(sample)} companies x {len(CATEGORIES)} categories.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="rebuild an empty workbook even if one exists")
    main(parser.parse_args().force)
