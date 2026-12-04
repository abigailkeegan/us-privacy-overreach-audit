"""Stage 4a: rule-based extraction (METHODOLOGY.md §4, "Stage 1 — local, no API cost").

For each company, reads its privacy policy and state notice text (data/policies/) and extracts:

* readability: words, reading minutes (200 wpm), Flesch-Kincaid grade
* for each of the 21 CCPA categories: collected, disclosed_business_purpose, shared, sold,
  and purpose buckets (via data/purpose_map.csv), each with the line it came from
* practice flags: session replay, data broker enrichment, AI training, device sensors,
  rights for all U.S. residents, Global Privacy Control, arbitration

This is the transparent baseline: every value is a regex hit on a line you can read. It is
measured against hand labels (data/validation_labels.xlsx) before any LLM extraction is
added, so the project knows what the cheap, fully reproducible method gets right.

How lines are read:
* Markdown tables (CCPA disclosure tables) are read column by column: a row naming a
  category, under a header like "Sold or Shared" or "Disclosed for a business purpose", with
  a value that isn't "No"/"None"/"N/A", sets that state.
* Other lines: a category keyword in a line that also says collect / sell / share
  (for advertising) / service providers sets that state, unless the verb is negated
  ("we do not sell").
* Blanket statements ("we may sell your personal information") apply to every collected
  category.

Outputs: data/extracted_rules_categories.csv, data/extracted_rules_companies.csv
"""

import argparse
import re
from pathlib import Path

import pandas as pd
import textstat

from purpose_map import classify

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_CSV = ROOT / "data" / "scrape_manifest.csv"
CATEGORIES_CSV = ROOT / "data" / "extracted_rules_categories.csv"
COMPANIES_CSV = ROOT / "data" / "extracted_rules_companies.csv"

# Category name (as in make_label_sheet.CATEGORIES) -> keyword regex.
CATEGORY_PATTERNS = {
    "Identifiers": r"\bidentifiers?\b|\bemail address|\bphone number|\bpostal address|\bIP address|\bdevice (id|identifier)|\badvertising (id|identifier)",
    "Customer records": r"customer records|1798\.80|personal records|\bsignature\b|\b(credit|debit) card|\bbank account|\binsurance (policy|number|information)",
    "Protected classifications": r"protected classification|characteristics of protected|\bmarital status|\bveteran|\bdisabilit(y|ies)|\bgender\b|\bdate of birth|\bage\b",
    "Commercial information": r"commercial information|purchas(e|ing) histor|\bproducts? (or services )?(purchased|obtained|considered)|transaction (history|information)|records of (personal property|products)",
    "Biometric information": r"\bbiometric",
    "Internet / network activity": r"internet (or other )?(electronic )?(network )?activity|browsing histor|search histor|interactions? with (our|a|an) (website|app|advertisement)|\bcookies?\b|\bpixels?\b",
    "Geolocation": r"geolocation|location (data|information)|\blocation\b",
    "Sensory data": r"sensory (data|information)|audio, electronic, visual|\b(audio|video|call) recordings?|\bvoice recordings?|\bphotographs?\b|\bthermal\b",
    "Professional / employment": r"professional or employment|employment[- ]related|\bjob title|\bemployer\b|professional information",
    "Education information": r"education information|educational (information|records|background)|\bFERPA\b",
    "Inferences / profiles": r"\binferences?\b|\bprofiles?\b.{0,40}\b(preferences|characteristics|behavior)|consumer profile",
    "Government IDs": r"social security|\bSSN\b|driver'?s licen[cs]e|passport|government[- ]issued|state identification",
    "Account log-in and password": r"\b(log-?in|account) credentials|\bpasswords?\b|security (code|question)|account log-?in",
    "Precise geolocation": r"precise (geo)?location|\bGPS\b|exact location",
    "Race, religion, union, citizenship": r"racial|ethnic origin|\brace\b|religio|philosophical beliefs|union membership|citizenship|immigration status",
    "Contents of messages": r"contents? of (your |a consumer'?s )?(mail|email|e-mail|text|messages|communications)",
    "Genetic data": r"\bgenetic\b|\bDNA\b",
    "Biometrics to identify": r"biometric (information|data)? ?(processed |used )?(for the purpose of |to )?(uniquely )?identif|face ?(id|recognition|print)|fingerprint|voiceprint",
    "Health information": r"\bhealth\b|\bmedical\b|\bprescriptions?\b|\bpregnan|\bfitness (data|information)|\bheart rate",
    "Sex life or sexual orientation": r"sex life|sexual orientation",
    "Neural data": r"neural data",
}
CATEGORIES = list(CATEGORY_PATTERNS)
# sold_or_shared: Y when either is Y, or a combined "Sold or Shared" table column lists the category.
STATES = ("collected", "disclosed_business_purpose", "shared", "sold", "sold_or_shared")
SENSITIVE = set(CATEGORIES[11:])
_CAT_RE = {c: re.compile(p, re.IGNORECASE) for c, p in CATEGORY_PATTERNS.items()}

COLLECT = re.compile(r"\b(collect\w*|obtain\w*|gather\w*|receiv\w*|process\w*|categor(y|ies) of personal)", re.I)
SELL = re.compile(r"\b(sell|sells|sold|sale|sales)\b", re.I)
# In prose, a sale has to be stated: "we sell", "we may sell", "is sold", "sale of your personal information".
SELL_AFFIRM = re.compile(r"\bwe\b[^.;]{0,40}?\b(sell|sold)\b|\b(is|are|was|were|be|been)\s+(also\s+)?sold\b"
                         r"|\bsale of (your |consumers'? )?(personal|data)", re.I)
# Rights and opt-out language mentions sales and sharing without stating them; so do questions and
# pointers to other sections.
RIGHTS_TALK = re.compile(r"opt[- ]?out|right to (opt|limit|request|know|delete)|do not sell (or share )?my|your (privacy )?choices"
                         r"|\bplease (see|view|refer)|\b(see|view) (appendix|section|the table)"
                         # Right-to-know enumerations and conditionals describe what a request returns, not a
                         # practice: "the purposes for which we collected or sold...", "If we have sold ... we will explain".
                         r"|\bfor which (we|the business)\b[^.;]{0,30}\b(sold|shared)\b|\b(if|whether) (we|the business)\b[^.;]{0,40}\b(sold|sell|shared|share)\b"
                         r"|\bcategories of\b[^.;]{0,60}\b(that|to whom|which)\b[^.;]{0,20}\b(we|the business)\b[^.;]{0,20}\b(sold|shared)\b", re.I)
SHARE_ADS = re.compile(r"\bshar(e|ed|es|ing)\b.{0,80}\b(cross[- ]context|behavio(u)?ral|targeted|interest[- ]based) advertising"
                       r"|\b(cross[- ]context|targeted|behavio(u)?ral) advertising\b.{0,80}\bshar(e|ed|es|ing)\b", re.I)
SERVICE_PROVIDERS = re.compile(r"\b(service providers?|contractors?|processors?|vendors?)\b", re.I)
NEGATION = re.compile(r"\b(do|does|did|will|have|has|shall)\s+not\b|\bnever\b|\bn't\b|\bno longer\b", re.I)
# Boilerplate about the company itself being sold or merged, not about selling people's data.
CORPORATE_TRANSACTION = re.compile(r"merger|acquisition|acquired|reorganization|bankruptcy|insolvency|divestiture|change of control"
                                   r"|corporate transaction|sale of (all or )?(substantially all |a portion of |part of |some or all of )?"
                                   r"(our|its|the|a) (assets|business|company|stock|brand)"
                                   r"|\bassets\b.{0,60}\bsold\b|sold to another (company|entity|business)", re.I)
BLANKET_PI = re.compile(r"\b(your |the )?personal (information|data)\b", re.I)

FLAG_PATTERNS = {
    "session_replay": r"session replay|keystroke|mouse movements?|record\w* (your )?(clicks|sessions|interactions)",
    "data_broker_enrichment": r"data brokers?|data (aggregators|resellers)|(public|commercial) databases|data append|enrich\w*",
    "ai_training": r"(train|training|develop|improve)\w*\b.{0,60}\b(artificial intelligence|\bAI\b|machine[- ]learning|models?)",
    "device_sensors": r"\b(camera|microphone|bluetooth|wi-?fi (network|scan)|accelerometer|gyroscope|sensors?)\b",
    "rights_all_us": r"(all|any) (u\.?s\.?|united states) (residents|consumers|users)|regardless of (where|your state|the state)|no matter where you live",
    "honors_gpc": r"global privacy control|\bGPC\b|opt-?out preference signal",
    "arbitration": r"\barbitration\b|class[- ]action waiver|waive\w* .{0,30}class action",
}
_FLAG_RE = {f: re.compile(p, re.IGNORECASE) for f, p in FLAG_PATTERNS.items()}
NO_VALUE = re.compile(r"^\s*(no|none|n/?a|-|—|–|not (sold|shared|disclosed|applicable)|we do not\b.*|x?\s*)\s*$", re.I)


# --- text helpers ---------------------------------------------------------------------------

def lines(text: str) -> list[str]:
    """Sentences and table rows: split prose at sentence ends, keep table rows whole."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("|"):
            out.append(line)
        else:
            out.extend(s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line) if s.strip())
    return out


def negated(line: str, verb: re.Pattern) -> bool:
    """True if a negation comes before the verb in the same line ("we do not sell",
    "Identifiers: Not Sold", "no personal information is sold")."""
    m = verb.search(line)
    if not m:
        return False
    before = line[max(0, m.start() - 60):m.start()]
    return bool(NEGATION.search(before) or re.search(r"\b(not|no|none)\b(\s+\S+){0,2}\s*$", before, re.I))


def table_cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def column_kind(header: str) -> set[str]:
    # Only the header's main phrase: Nissan's "When and to Whom Nissan Discloses the Data *If the
    # disclosure is considered a 'sale' ... it appears in Bold" is a disclosure column, not a sale column.
    h = re.split(r"\\?\*|\(", re.sub(r"^[\s*_]+|[\s*_]+$", "", header))[0].lower()   # **Collected?** is bold, not a note
    kinds = set()
    if re.search(r"\bsold\b|\bsale\b|\bsell", h):
        kinds.add("sold")
    if re.search(r"\bshar", h) and not re.search(r"business purpose", h):
        kinds.add("shared")
    if re.search(r"business purpose|disclos|service provider|recipients", h):
        kinds.add("disclosed_business_purpose")
    if re.search(r"collect", h):
        kinds.add("collected")
    return kinds


# --- extraction -----------------------------------------------------------------------------

def finish_sold_or_shared(cats: dict) -> None:
    """sold_or_shared is Y whenever sold or shared is Y (a combined column sets it directly)."""
    for c in cats.values():
        if c["sold_or_shared"][0] != "Y":
            for state in ("sold", "shared"):
                if c[state][0] == "Y":
                    c["sold_or_shared"] = c[state]
                    break


def extract_company(text: str) -> tuple[dict, dict]:
    """Returns (categories, flags): categories[cat][field] = (value, evidence),
    flags[flag] = (value, evidence)."""
    states = STATES
    cats = {c: {s: ("N", "") for s in states} | {"purposes": set(), "purpose_evidence": ""} for c in CATEGORIES}
    blanket = {s: "" for s in ("sold", "shared", "disclosed_business_purpose")}
    header: list[str] = []

    def mark(cat, state, evidence):
        if cats[cat][state][0] != "Y":
            cats[cat][state] = ("Y", evidence[:300])

    def mark_unclear(cat, state, evidence):
        if cats[cat][state][0] == "N":
            cats[cat][state] = ("unclear", evidence[:300])

    for line in lines(text):
        in_cats = [c for c in CATEGORIES if _CAT_RE[c].search(line)]
        if line.startswith("|"):
            cells = table_cells(line)
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue                                         # separator row
            if not in_cats and any(column_kind(c) for c in cells):
                header = cells                                   # a header row
                continue
            if in_cats:
                for cat in in_cats:
                    mark(cat, "collected", line)                 # listed in a disclosure table
                for i, cell in enumerate(cells):
                    if i < len(header) and cell and not NO_VALUE.match(cell):
                        kinds = column_kind(header[i]) - {"collected"}
                        if {"sold", "shared"} <= kinds:
                            # A combined "Sold or Shared" column proves one of the two, not which:
                            # sold and shared each stay unclear unless another column or sentence says.
                            kinds -= {"sold", "shared"}
                            for cat in in_cats:
                                mark(cat, "sold_or_shared", line)
                                mark_unclear(cat, "sold", line)
                                mark_unclear(cat, "shared", line)
                        for state in kinds:
                            for cat in in_cats:
                                mark(cat, state, line)
            continue

        header = []
        if re.match(r"^(#+\s|\*\*[^*]+\*\*$)", line) or len(line.split()) < 5:
            continue                                             # a heading names a topic; it doesn't state a practice
        if CORPORATE_TRANSACTION.search(line):
            continue                                             # merger/acquisition boilerplate
        talk = RIGHTS_TALK.search(line) or line.rstrip(" *_").endswith("?")
        sells = not talk and SELL_AFFIRM.search(line) and not negated(line, SELL)
        shares = not talk and SHARE_ADS.search(line) and not negated(line, re.compile(r"\bshar", re.I))
        discloses = SERVICE_PROVIDERS.search(line) and re.search(r"\b(disclos|shar|provid|transfer)\w*", line, re.I) \
            and not negated(line, re.compile(r"\b(disclos|shar)", re.I))
        if not in_cats:
            if BLANKET_PI.search(line):
                if sells:
                    blanket["sold"] = blanket["sold"] or line
                if shares:
                    blanket["shared"] = blanket["shared"] or line
                if discloses:
                    blanket["disclosed_business_purpose"] = blanket["disclosed_business_purpose"] or line
            continue
        collects = COLLECT.search(line) and not negated(line, COLLECT)
        buckets = classify(line) - {"unmapped", "review"}
        for cat in in_cats:
            if collects:
                mark(cat, "collected", line)
            if sells:
                mark(cat, "sold", line)
            if shares:
                mark(cat, "shared", line)
            if discloses:
                mark(cat, "disclosed_business_purpose", line)
            if buckets and cats[cat]["collected"][0] == "Y":
                cats[cat]["purposes"] |= buckets
                cats[cat]["purpose_evidence"] = cats[cat]["purpose_evidence"] or line[:300]

    # Data that's sold, shared or disclosed was necessarily collected.
    for cat in CATEGORIES:
        if cats[cat]["collected"][0] != "Y":
            for state in ("sold", "shared", "sold_or_shared", "disclosed_business_purpose"):
                if cats[cat][state][0] == "Y":
                    mark(cat, "collected", cats[cat][state][1])
                    break

    for state, evidence in blanket.items():
        if evidence:
            for cat in CATEGORIES:
                if cats[cat]["collected"][0] == "Y":
                    mark(cat, state, "[blanket] " + evidence)

    finish_sold_or_shared(cats)
    flags = {}
    for flag, pattern in _FLAG_RE.items():
        hit = next((l for l in lines(text) if pattern.search(l) and not negated(l, pattern)), "")
        flags[flag] = ("Y" if hit else "N", hit[:300])
    return cats, flags


def _shingles(text: str, k: int = 8) -> set[str]:
    words = re.sub(r"[^a-z0-9]+", " ", text.lower()).split()
    return {" ".join(words[i:i + k]) for i in range(max(0, len(words) - k + 1))}


def _mostly_inside(text: str, other: str, share: float = 0.8) -> bool:
    """True if at least `share` of text's 8-word sequences also occur in other (formatting ignored)."""
    a = _shingles(text)
    return bool(a) and len(a & _shingles(other)) >= share * len(a)


def company_texts(manifest: pd.DataFrame, companies: list[str] | None = None) -> dict[str, str]:
    """Policy + state notice text per company (quality ok only)."""
    ok = manifest[(manifest["quality"] == "ok") & (manifest["text_path"] != "")]
    if companies:
        ok = ok[ok["company"].isin(companies)]
    texts = {}
    for company, docs in ok.groupby("company", sort=False):
        parts = []
        for path in dict.fromkeys(docs.sort_values("doc_type")["text_path"]):   # policy first; no duplicates
            text = (ROOT / path).read_text(errors="replace")
            # A state notice that is the policy itself, or a section of it (a "#california" link whose section
            # wasn't extracted separately), would count the same words twice.
            if any(_mostly_inside(text, p) for p in parts):
                continue
            parts.append(text)
        texts[company] = "\n\n".join(parts)
    return texts


def run(manifest: pd.DataFrame, companies: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    tiers = dict(zip(manifest["company"], manifest["utility_tier"]))
    cat_rows, comp_rows = [], []
    for company, text in company_texts(manifest, companies).items():
        cats, flags = extract_company(text)
        words = len(text.split())
        comp_rows.append({"company": company, "utility_tier": tiers.get(company, ""), "words": words,
                          "reading_minutes": round(words / 200, 1),
                          "fk_grade": round(textstat.flesch_kincaid_grade(text[:200000]), 1),
                          **{f: v for f, (v, _) in flags.items()},
                          **{f"{f}_evidence": e for f, (_, e) in flags.items()}})
        for cat in CATEGORIES:
            c = cats[cat]
            row = {"company": company, "kind": "sensitive" if cat in SENSITIVE else "personal", "category": cat}
            for state in STATES:
                row[state], row[f"{state}_evidence"] = c[state]
            for b in ("deliver", "improve", "monetize"):
                row[f"purpose_{b}"] = "Y" if b in c["purposes"] else "N"
            row["purpose_evidence"] = c["purpose_evidence"]
            cat_rows.append(row)
    return pd.DataFrame(cat_rows), pd.DataFrame(comp_rows)


def main(companies: list[str] | None = None) -> None:
    cats, comps = run(pd.read_csv(MANIFEST_CSV, keep_default_na=False), companies)
    cats.to_csv(CATEGORIES_CSV, index=False)
    comps.to_csv(COMPANIES_CSV, index=False)
    print(f"Extracted {comps['company'].nunique()} companies -> {CATEGORIES_CSV.relative_to(ROOT)}, "
          f"{COMPANIES_CSV.relative_to(ROOT)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--companies", nargs="+", help="only these companies")
    main(parser.parse_args().companies)
